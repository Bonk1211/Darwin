"""Atomic, validated Postgres persistence. Schema is installed only by reviewed migrations."""
from __future__ import annotations

from psycopg import sql
import asyncio
import hashlib
import json
import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, TypeVar

from psycopg import AsyncConnection, Error as DatabaseError, OperationalError
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool, PoolTimeout
from pydantic import BaseModel, TypeAdapter

from app.contracts import (CONTRACT_VERSION, MAX_RECIPE_BYTES, MAX_SNAPSHOT_SCENES, CommandReceipt, EngineEvent, GenerationRecord,
                           GenerationSummary, GenerationTrigger, MusicReadyPayload, SceneClientResult, SceneRecord, SceneSummary)
from app.state import WorldState

SCHEMA_VERSION = 2
EVENT_ADAPTER: TypeAdapter = TypeAdapter(EngineEvent)
T = TypeVar('T')
# Inherited only within one SQL callback; callbacks must not spawn tasks or perform external I/O.
_ACTIVE: ContextVar[tuple | None] = ContextVar('darwin_transaction', default=None)


class StoreError(Exception):
    pass


class StoreUnavailable(StoreError):
    """Retryable database failure; never includes connection strings or raw database errors."""


class RuntimeOwnershipLost(StoreUnavailable):
    """Only a new runtime may acquire the writer lock after the owner connection fails."""


class SessionNotFound(StoreError):
    pass


class CommandIdReused(StoreError):
    """Same command ID with a different body."""


class RevisionConflict(StoreError):
    def __init__(self, current_revision: int):
        super().__init__(f'Stored revision is {current_revision}.')
        self.current_revision = current_revision


def body_sha256(body: BaseModel | dict) -> str:
    """Canonical hash of a validated request body (key order and whitespace do not matter)."""
    data = body.model_dump(mode='json') if isinstance(body, BaseModel) else body
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@dataclass
class EventDraft:
    """An event to persist inside a commit. The store fills contract_version, event_id, session_id,
    branch_id, revision (the committed state's) and timestamp.

    * `source_refs`: indexes of EARLIER drafts in the same commit; their assigned event IDs are
      written to `payload['source_event_ids']` (used by milestone.recorded).
    * `milestone_id`/`milestone_kind`: record the milestone (dedupe by session + milestone_id).
      If it was already recorded, this draft is skipped (no event)."""
    type: str
    payload: dict[str, Any]
    command_id: str | None = None
    generation_id: str | None = None
    scene_id: str | None = None
    source_refs: tuple[int, ...] = ()
    milestone_id: str | None = None
    milestone_kind: str | None = None


@dataclass
class CommitResult:
    events: list  # list[EngineEvent], in event_id order
    milestone_ids: list[str] = field(default_factory=list)  # newly recorded milestones
    assigned: list[int | None] = field(default_factory=list)  # event ID per draft (None = skipped milestone)


@dataclass(frozen=True)
class MilestoneRow:
    milestone_id: str
    kind: str
    event_id: int  # the milestone.recorded event that carried it


GenerationWrite = GenerationRecord | Callable[[list[int | None]], GenerationRecord]
"""A generation to upsert in a commit, or a callable receiving the event ID assigned to each draft
of the same commit (None for a skipped duplicate milestone), so a record can reference its own events."""


# ---------------------------------------------------------------------------- shared event drafts

def committed(command_id: str) -> EventDraft:
    return EventDraft('command.committed', {'command_id': command_id}, command_id=command_id)


def rejected(command_id: str, rejection) -> EventDraft:
    return EventDraft('command.rejected', {'command_id': command_id, 'code': rejection.code, 'message': rejection.message},
                      command_id=command_id)


def rule_event_drafts(result, command_id: str | None, lead: list[EventDraft], *, generation_id: str | None = None,
                      scene_id: str | None = None) -> list[EventDraft]:
    """Ordered events for one rules.RuleResult commit: `lead` (command.committed/rejected), one
    outcome.committed per outcome, objective.completed per completed objective, milestone.recorded
    per milestone (source = its outcome event), command.rejected per arrival rejection (original
    interact command ID), then world.changed when the revision advanced. Motion alone: no events."""
    drafts = list(lead)
    base = len(drafts)
    env = {'generation_id': generation_id, 'scene_id': scene_id}
    for outcome in result.outcomes:
        drafts.append(EventDraft('outcome.committed', outcome.model_dump(mode='json'), command_id=command_id, **env))
    for objective_id in result.completed_objective_ids:
        drafts.append(EventDraft('objective.completed', {'objective_id': objective_id}, command_id=command_id, **env))
    for milestone in result.milestones:
        drafts.append(EventDraft('milestone.recorded', {'milestone_id': milestone.dedupe_key, 'kind': milestone.kind},
                                 command_id=command_id, source_refs=(base + milestone.outcome_index,),
                                 milestone_id=milestone.dedupe_key, milestone_kind=milestone.kind, **env))
    for arrival in result.arrival_rejections:
        drafts.append(rejected(arrival.command_id, arrival.rejection))
    if result.world_changed:
        drafts.append(EventDraft('world.changed', {'revision': result.state.revision}, command_id=command_id, **env))
    return drafts


@dataclass
class SnapshotRead:
    state: WorldState
    last_event_id: int
    scene_summaries: list[SceneSummary]
    generation_summaries: list[GenerationSummary]
    background_music: MusicReadyPayload | None = None


def _json(value):
    return Jsonb(value.model_dump(mode='json') if isinstance(value, BaseModel) else value)


def validate_db_url(url: str, *, local_only: bool = False) -> dict:
    if not url:
        raise StoreError('SUPABASE_DB_URL is required; the live backend has no local fallback.')
    try:
        values = conninfo_to_dict(url)
    except Exception:
        raise StoreError('Invalid Postgres connection configuration.') from None
    host = values.get('host', '')
    local = host in {'localhost', '127.0.0.1', '::1'}
    if local_only and (not local or values.get('hostaddr', host) not in {'localhost', '127.0.0.1', '::1'}):
        raise StoreError('Database tests require a loopback-only DARWIN_TEST_DB_URL.')
    if not host or ',' in host or (values.get('hostaddr') and not local):
        raise StoreError('Use one explicit Postgres host from the connection setup.')
    if not local and values.get('sslmode') != 'verify-full':
        raise StoreError('Hosted Postgres requires sslmode=verify-full and a trusted certificate.')
    if not local and values.get('port') == '6543':
        raise StoreError('Use a Direct or session-mode connection, not transaction pooling.')
    return values


class Store:
    def __init__(self, db_url: str):
        self._url = db_url
        self.pool: AsyncConnectionPool | None = None
        self._owner: AsyncConnection | None = None
        self._owner_check = asyncio.Lock()
        self._ownership_lost = False

    async def open(self) -> None:
        validate_db_url(self._url)
        self.pool = AsyncConnectionPool(self._url, min_size=1, max_size=4, timeout=5, open=False,
                                       kwargs={'autocommit': True, 'row_factory': dict_row, 'connect_timeout': 5})
        try:
            await self.pool.open(wait=True, timeout=5)
            async with self.pool.connection() as db:
                row = await (await db.execute('SELECT version FROM darwin.schema_meta WHERE singleton')).fetchone()
                if row is None or row['version'] != SCHEMA_VERSION:
                    raise StoreError('Database schema is unavailable or unsupported; apply the reviewed migration.')
                role = await (await db.execute("SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole, "
                                              "pg_has_role(current_user, 'darwin_runtime', 'MEMBER') AS runtime "
                                              'FROM pg_roles WHERE rolname = current_user')).fetchone()
                if any(role[k] for k in ('rolsuper', 'rolbypassrls', 'rolcreatedb', 'rolcreaterole')) or not role['runtime']:
                    raise StoreError('SUPABASE_DB_URL must use the restricted darwin_runtime login.')
        except (DatabaseError, PoolTimeout):
            await self.close()
            raise StoreUnavailable('Postgres startup failed; verify the server-only connection and migration.') from None
        except BaseException:
            await self.close()
            raise

    async def acquire_runtime_owner(self) -> None:
        try:
            self._owner = await AsyncConnection.connect(self._url, autocommit=True, row_factory=dict_row, connect_timeout=5, options='-c statement_timeout=5000')
            row = await (await self._owner.execute('SELECT pg_try_advisory_lock(68421, 1) AS owned')).fetchone()
            if not row['owned']:
                await self._owner.close()
                self._owner = None
                raise StoreError('Another Darwin runtime owns this database; only one backend may run.')
            self._ownership_lost = False
        except DatabaseError:
            raise StoreUnavailable('Could not acquire database runtime ownership.') from None

    async def check_owner(self) -> None:
        async with self._owner_check:
            # A disconnected request must not cancel the shared advisory-lock connection.
            check = asyncio.create_task(self._check_owner_connection())
            cancellation = None
            while not check.done():
                try:
                    await asyncio.shield(check)
                except asyncio.CancelledError as error:
                    cancellation = error
                except Exception:
                    break
            if cancellation is not None:
                if not check.cancelled():
                    check.exception()
                raise cancellation
            check.result()

    async def _check_owner_connection(self) -> None:
        if self._owner is None or self._ownership_lost:
            raise RuntimeOwnershipLost('Database runtime ownership is unavailable; restart to recover safely.')
        try:
            row = await (await self._owner.execute("SELECT EXISTS(SELECT 1 FROM pg_locks WHERE locktype='advisory' "
                          'AND pid=pg_backend_pid() AND classid=68421 AND objid=1 AND granted) AS owned')).fetchone()
            if not row['owned']:
                raise OperationalError('ownership lost')
        except DatabaseError:
            self._ownership_lost = True
            raise RuntimeOwnershipLost('Database runtime ownership was lost; restart to recover safely.') from None

    async def close(self) -> None:
        try:
            async with self._owner_check:
                owner, self._owner = self._owner, None
                if owner is not None:
                    try:
                        # A session pooler can retain the database session after TCP closes.
                        if not owner.closed:
                            await owner.execute('SELECT pg_advisory_unlock(68421, 1)')
                    finally:
                        await owner.close()
        finally:
            pool, self.pool = self.pool, None
            if pool is not None:
                await pool.close()

    @asynccontextmanager
    async def _connection(self, *, write: bool = False, session_id: str | None = None, snapshot: bool = False):
        active = _ACTIVE.get()
        if active is not None and active[0] is self:
            if session_id is not None and active[2] is not None and session_id != active[2]:
                raise StoreError('A transaction cannot mutate another session.')
            yield active[1]
            return
        if self.pool is None:
            raise StoreUnavailable('Postgres is not connected.')
        if write:
            await self.check_owner()
        try:
            async with self.pool.connection() as db:
                async with db.transaction():
                    if snapshot:
                        await db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                    await db.execute("SET LOCAL lock_timeout = '2s'")
                    await db.execute("SET LOCAL statement_timeout = '5s'")
                    if write and session_id is not None:
                        await self._session_row(db, session_id, lock=True)
                    token = _ACTIVE.set((self, db, session_id, []))
                    try:
                        yield db
                        if write:
                            await self.check_owner()
                    finally:
                        _ACTIVE.reset(token)
        except (DatabaseError, PoolTimeout):
            raise StoreUnavailable('Database operation failed; retry with the original command ID.') from None

    async def transact(self, session_id: str, fn: Callable[[AsyncConnection], Awaitable[T]]) -> T:
        """Lock the session and run one SQL-only callback; all nested Store calls share its transaction."""
        started = time.perf_counter()
        result = None
        finished = False
        markers = []
        try:
            async with self._connection(write=True, session_id=session_id) as db:
                markers = _ACTIVE.get()[3]
                result = await fn(db)
                finished = True
            logging.getLogger(__name__).info('database.transaction session=%s duration_ms=%.3f', session_id, (time.perf_counter()-started)*1000)
            return result
        except StoreUnavailable:
            # A lost COMMIT response is resolved by persisted identities, never by replaying the callback.
            if finished and markers:
                # Immutable event envelopes also resolve engine commits that have no player command.
                durable = [m for m in markers if m[0] in ('receipt', 'event')]
                for (kind, sid, identity), expected in {tuple(m[:3]): m[3] for m in durable or markers}.items():
                    if kind == 'receipt':
                        prior = await self.get_receipt(sid, identity)
                        matches = prior is not None and prior[0] == expected
                    elif kind == 'event':
                        prior = await self.get_event(sid, identity)
                        matches = prior is not None and prior.model_dump(mode='json') == expected
                    elif kind == 'scene':
                        prior = await self.get_scene(sid, identity)
                        matches = prior is not None and prior.model_dump(mode='json') == expected
                    elif kind == 'generation':
                        prior = await self.get_generation(sid, identity)
                        matches = prior is not None and prior.model_dump(mode='json') == expected
                    else:
                        prior = await self.load_state(sid)
                        matches = prior.model_dump(mode='json') == expected
                    if not matches:
                        raise
                return result
            raise

    @staticmethod
    async def _session_row(db, session_id: str, *, lock=False):
        sql = 'SELECT * FROM darwin.sessions WHERE session_id = %s' + (' FOR UPDATE' if lock else '')
        row = await (await db.execute(sql, (session_id,))).fetchone()
        if row is None:
            raise SessionNotFound(session_id)
        state = WorldState.model_validate(row['state'])
        if (state.session_id, state.branch_id, state.revision, state.movement_seq) != (
                row['session_id'], row['branch_id'], row['revision'], row['movement_seq']):
            raise StoreError('Stored session counters or identity do not match its validated state.')
        return row

    async def find_session_by_create_command(self, command_id: str) -> tuple[str, str] | None:
        async with self._connection() as db:
            row = await (await db.execute('SELECT session_id, body_hash FROM darwin.creation_receipts WHERE command_id=%s', (command_id,))).fetchone()
        return None if row is None else (row['session_id'], row['body_hash'])

    async def find_replay(self, source_session_id: str, command_id: str) -> tuple[str, str] | None:
        async with self._connection() as db:
            row = await (await db.execute('SELECT new_session_id, body_hash FROM darwin.replay_receipts '
                                         'WHERE source_session_id=%s AND command_id=%s', (source_session_id, command_id))).fetchone()
        return None if row is None else (row['new_session_id'], row['body_hash'])

    async def create_session(self, command_id: str, body_hash: str, state: WorldState, *, label: str | None = None,
                             events=(), timestamp: datetime | None = None, replay_of: str | None = None,
                             initializer: Callable[[str], Awaitable[None]] | None = None) -> tuple[str, bool]:
        state = WorldState.model_validate(state.model_dump())
        async def lookup():
            return await (self.find_replay(replay_of, command_id) if replay_of else self.find_session_by_create_command(command_id))
        try:
            async with self._connection(write=True) as db:
                await db.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))',
                                 (f'replay:{replay_of}:{command_id}' if replay_of else f'create:{command_id}',))
                prior = await lookup()
                if prior:
                    if prior[1] != body_hash:
                        raise CommandIdReused(command_id)
                    return prior[0], False
                await db.execute('INSERT INTO darwin.sessions(session_id,branch_id,scenario_id,state,revision,movement_seq,label,created_at) '
                                 'VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
                                 (state.session_id,state.branch_id,state.scenario_id,_json(state),state.revision,state.movement_seq,label,timestamp or state.simulated_at))
                if replay_of:
                    await db.execute('INSERT INTO darwin.replay_receipts(source_session_id,command_id,body_hash,new_session_id) VALUES(%s,%s,%s,%s)',
                                     (replay_of,command_id,body_hash,state.session_id))
                else:
                    await db.execute('INSERT INTO darwin.creation_receipts(command_id,body_hash,session_id) VALUES(%s,%s,%s)',
                                     (command_id,body_hash,state.session_id))
                await self._write_events(db,state.session_id,state.branch_id,state.revision,list(events),timestamp or state.simulated_at,0)
                if initializer is not None:
                    await initializer(state.session_id)
            return state.session_id, True
        except StoreUnavailable:
            prior = await lookup()
            if prior and prior[1] == body_hash:
                return prior[0], False
            raise

    async def session_ids(self) -> list[str]:
        async with self._connection() as db:
            rows = await (await db.execute('SELECT session_id FROM darwin.sessions ORDER BY created_at,session_id')).fetchall()
        return [r['session_id'] for r in rows]

    async def has_session(self, session_id: str) -> bool:
        async with self._connection() as db:
            return await (await db.execute('SELECT 1 FROM darwin.sessions WHERE session_id=%s',(session_id,))).fetchone() is not None

    async def load_state(self, session_id: str) -> WorldState:
        async with self._connection() as db:
            return WorldState.model_validate((await self._session_row(db,session_id))['state'])

    async def snapshot_with_cursor(self, session_id: str) -> SnapshotRead:
        async with self._connection(snapshot=True) as db:
            row = await self._session_row(db,session_id)
            # Prefer scenes needed to rebuild the world, then retain the newest terminal history.
            rows = await (await db.execute(
                "SELECT scene_id, generation_id, status FROM ("
                " SELECT scene_id, generation_id, status, created_at FROM darwin.scenes WHERE session_id=%s"
                " ORDER BY (status IN ('active', 'awaiting_client')) DESC, created_at DESC, scene_id DESC LIMIT %s"
                ") visible ORDER BY created_at, scene_id", (session_id, MAX_SNAPSHOT_SCENES))).fetchall()
            generations = await self.list_generation_summaries(session_id)
            state = WorldState.model_validate(row['state'])
            music = None
            active = await self.get_generation(session_id, state.active_generation_id) if state.active_generation_id else None
            if active is not None and active.status in ('active', 'completed'):
                latest = await (await db.execute(
                    "SELECT event FROM darwin.events WHERE session_id=%s AND event->>'type'='music.ready' "
                    "AND event->>'generation_id'=%s ORDER BY event_id DESC LIMIT 1",
                    (session_id, state.active_generation_id))).fetchone()
                if latest:
                    candidate = MusicReadyPayload.model_validate(latest['event']['payload'])
                    if candidate.branch_id == state.branch_id and candidate.requires_revision <= state.revision:
                        music = candidate
            return SnapshotRead(state,row['last_event_id'],
                                [SceneSummary.model_validate(r) for r in rows],generations,music)

    async def commit(self, session_id: str, expected_prev_revision: int, new_state, event_drafts: list[EventDraft], *,
                     timestamp: datetime, command: tuple[str,str,CommandReceipt] | None = None,
                     scenes=(), generations=(), kv=(), readiness=()) -> CommitResult:
        active = _ACTIVE.get()
        if active is None or active[0] is not self:
            async def apply(db):
                return await self.commit(session_id, expected_prev_revision, new_state, event_drafts, timestamp=timestamp,
                                         command=command, scenes=scenes, generations=generations, kv=kv, readiness=readiness)
            return await self.transact(session_id, apply)
        async with self._connection(write=True,session_id=session_id) as db:
            session = await self._session_row(db,session_id)
            if command is not None:
                prior = await self.get_receipt(session_id,command[0])
                if prior is not None:
                    if prior[0] != command[1]:
                        raise CommandIdReused(command[0])
                    return CommitResult(events=[])
            if session['revision'] != expected_prev_revision:
                raise RevisionConflict(session['revision'])
            if callable(new_state):
                new_state = new_state(session['last_event_id']+1)
            if new_state is not None:
                new_state = WorldState.model_validate(new_state.model_dump())
                if new_state.session_id != session_id or new_state.branch_id != session['branch_id']:
                    raise StoreError('State belongs to another session or branch.')
                if new_state.revision < expected_prev_revision or new_state.movement_seq < session['movement_seq']:
                    raise StoreError('State counters cannot go backwards.')
                await db.execute('UPDATE darwin.sessions SET state=%s,revision=%s,movement_seq=%s WHERE session_id=%s',
                                 (_json(new_state),new_state.revision,new_state.movement_seq,session_id))
            revision = new_state.revision if new_state is not None else expected_prev_revision
            result = await self._write_events(db,session_id,session['branch_id'],revision,event_drafts,timestamp,session['last_event_id'])
            for item in generations:
                record = item(list(result.assigned)) if callable(item) else item
                await self._save_generation(db,session_id,record)
            for scene in scenes:
                await self._save_scene(db,session_id,scene)
            for scene_id,body in readiness:
                await self._mark_scene_result(db,session_id,scene_id,body)
            for key,value in kv:
                await self._put_kv(db,session_id,key,value)
            if command:
                cid,body_hash,receipt=command
                receipt=CommandReceipt.model_validate(receipt.model_dump())
                if receipt.command_id != cid:
                    raise StoreError('Receipt command ID does not match.')
                await db.execute('INSERT INTO darwin.receipts(session_id,command_id,body_hash,receipt) VALUES(%s,%s,%s,%s)',
                                 (session_id,cid,body_hash,_json(receipt)))
                _ACTIVE.get()[3].append(('receipt',session_id,cid,body_hash))
            if new_state is not None:
                _ACTIVE.get()[3].append(('state',session_id,None,new_state.model_dump(mode='json')))
            for event in result.events:
                _ACTIVE.get()[3].append(('event',session_id,event.event_id,event.model_dump(mode='json')))
            return result

    async def _write_events(self,db,sid,branch,revision,drafts,timestamp,last_id) -> CommitResult:
        result=CommitResult(events=[])
        for draft in drafts:
            if draft.milestone_id and await (await db.execute('SELECT 1 FROM darwin.milestone_claims WHERE session_id=%s AND milestone_id=%s',
                                                            (sid,draft.milestone_id))).fetchone():
                result.assigned.append(None)
                continue
            payload=dict(draft.payload)
            if draft.source_refs:
                if any(i<0 or i>=len(result.assigned) or result.assigned[i] is None for i in draft.source_refs):
                    raise StoreError('source_refs must point to earlier persisted drafts.')
                payload['source_event_ids']=list(payload.get('source_event_ids',[]))+[result.assigned[i] for i in draft.source_refs]
            last_id+=1
            event=EVENT_ADAPTER.validate_python(dict(contract_version=CONTRACT_VERSION,event_id=last_id,session_id=sid,
                branch_id=branch,revision=revision,timestamp=timestamp,type=draft.type,command_id=draft.command_id,
                generation_id=draft.generation_id,scene_id=draft.scene_id,payload=payload))
            await db.execute('INSERT INTO darwin.events(session_id,event_id,event) VALUES(%s,%s,%s)',(sid,last_id,_json(event)))
            if draft.milestone_id:
                await db.execute('INSERT INTO darwin.milestone_claims(session_id,milestone_id,kind,event_id) VALUES(%s,%s,%s,%s)',
                                 (sid,draft.milestone_id,draft.milestone_kind or draft.type,last_id))
                result.milestone_ids.append(draft.milestone_id)
            result.assigned.append(last_id)
            result.events.append(event)
        await db.execute('UPDATE darwin.sessions SET last_event_id=%s WHERE session_id=%s',(last_id,sid))
        return result

    async def last_event_id(self,session_id: str) -> int:
        async with self._connection() as db:
            return (await self._session_row(db,session_id))['last_event_id']

    async def events_after(self,session_id: str,cursor: int,limit: int=500) -> list:
        async with self._connection() as db:
            await self._session_row(db,session_id)
            rows=await (await db.execute('SELECT event FROM darwin.events WHERE session_id=%s AND event_id>%s ORDER BY event_id LIMIT %s',
                                        (session_id,cursor,limit))).fetchall()
        return [EVENT_ADAPTER.validate_python(r['event']) for r in rows]

    async def get_receipt(self,session_id: str,command_id: str) -> tuple[str,CommandReceipt] | None:
        async with self._connection() as db:
            row=await (await db.execute('SELECT body_hash,receipt FROM darwin.receipts WHERE session_id=%s AND command_id=%s',
                                       (session_id,command_id))).fetchone()
        return None if row is None else (row['body_hash'],CommandReceipt.model_validate(row['receipt']))

    async def recent_events(self,session_id: str,types: tuple[str,...],limit: int=20) -> list:
        async with self._connection() as db:
            rows=await (await db.execute("SELECT event FROM darwin.events WHERE session_id=%s AND event->>'type'=ANY(%s) ORDER BY event_id DESC LIMIT %s",
                                        (session_id,list(types),limit))).fetchall()
        return [EVENT_ADAPTER.validate_python(r['event']) for r in reversed(rows)]

    async def get_event(self,session_id: str,event_id: int):
        async with self._connection() as db:
            row=await (await db.execute('SELECT event FROM darwin.events WHERE session_id=%s AND event_id=%s',(session_id,event_id))).fetchone()
        return None if row is None else EVENT_ADAPTER.validate_python(row['event'])

    async def list_milestones(self,session_id: str,*,unclaimed: bool=False) -> list[MilestoneRow]:
        async with self._connection() as db:
            sql='SELECT milestone_id,kind,event_id FROM darwin.milestone_claims WHERE session_id=%s'
            if unclaimed:
                sql+=' AND generation_id IS NULL'
            rows=await (await db.execute(sql+' ORDER BY event_id',(session_id,))).fetchall()
        return [MilestoneRow(**r) for r in rows]

    async def session_label(self,session_id: str) -> str | None:
        async with self._connection() as db:
            return (await self._session_row(db,session_id))['label']

    async def milestone_recorded(self,session_id: str,milestone_id: str) -> bool:
        async with self._connection() as db:
            return await (await db.execute('SELECT 1 FROM darwin.milestone_claims WHERE session_id=%s AND milestone_id=%s',
                                           (session_id,milestone_id))).fetchone() is not None

    async def _save_generation(self,db,sid,record: GenerationRecord) -> None:
        record=GenerationRecord.model_validate(record.model_dump())
        session=await self._session_row(db,sid)
        if record.branch_id != session['branch_id']:
            raise StoreError('Generation belongs to another branch.')
        await db.execute('INSERT INTO darwin.generations(session_id,generation_id,status,parent_generation_id,scene_id,record) '
                         'VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(session_id,generation_id) DO UPDATE SET '
                         'status=excluded.status,scene_id=excluded.scene_id,record=excluded.record',
                         (sid,record.generation_id,record.status,record.parent_generation_id,record.scene_id,_json(record)))
        if len(record.trigger.milestone_ids)>32:
            raise StoreError('A generation can claim at most 32 milestones.')
        for milestone in record.trigger.milestone_ids:
            updated=await db.execute('UPDATE darwin.milestone_claims SET generation_id=%s WHERE session_id=%s AND milestone_id=%s '
                                     'AND (generation_id IS NULL OR generation_id=%s)',(record.generation_id,sid,milestone,record.generation_id))
            if updated.rowcount!=1:
                raise StoreError('Milestone is missing or already claimed by another generation.')
        _ACTIVE.get()[3].append(('generation',sid,record.generation_id,record.model_dump(mode='json')))

    async def save_generation(self,session_id: str,record: GenerationRecord) -> None:
        await self.transact(session_id, lambda db: self._save_generation(db,session_id,record))

    async def list_generations(self,session_id: str) -> list[GenerationRecord]:
        async with self._connection() as db:
            rows=await (await db.execute('SELECT record FROM darwin.generations WHERE session_id=%s ORDER BY created_at,generation_id',(session_id,))).fetchall()
        return [GenerationRecord.model_validate(r['record']) for r in rows]

    async def get_generation(self,session_id: str,generation_id: str) -> GenerationRecord | None:
        async with self._connection() as db:
            row=await (await db.execute('SELECT record FROM darwin.generations WHERE session_id=%s AND generation_id=%s',(session_id,generation_id))).fetchone()
        return None if row is None else GenerationRecord.model_validate(row['record'])

    async def list_generation_summaries(self,session_id: str) -> list[GenerationSummary]:
        return [GenerationSummary(generation_id=r.generation_id,parent_generation_id=r.parent_generation_id,status=r.status,
                selected_candidate_id=r.selection.selected_candidate_id if r.selection else None) for r in await self.list_generations(session_id)]

    async def _save_scene(self,db,sid,record: SceneRecord) -> None:
        record=SceneRecord.model_validate(record.model_dump())
        recipe=record.recipe
        if len(recipe.model_dump_json().encode())>MAX_RECIPE_BYTES:
            raise StoreError('Scene recipe exceeds 64 KiB.')
        session=await self._session_row(db,sid)
        generation=await self.get_generation(sid,recipe.generation_id)
        previous=await self.get_scene(sid,recipe.scene_id)
        if generation is None or recipe.branch_id!=session['branch_id']:
            raise StoreError('Scene identity does not match its session and generation.')
        if (previous is None or record.status == 'active') and generation.scene_id != recipe.scene_id:
            raise StoreError('A new or active scene must match the generation selection.')
        if previous is not None:
            if previous.recipe!=recipe:
                raise StoreError('Scene recipes are immutable.')
            await db.execute('UPDATE darwin.scenes SET status=%s,error_code=%s WHERE session_id=%s AND scene_id=%s',
                             (record.status,record.error_code,sid,recipe.scene_id))
        else:
            await db.execute('INSERT INTO darwin.scenes(session_id,scene_id,generation_id,candidate_id,recipe,status,error_code) VALUES(%s,%s,%s,%s,%s,%s,%s)',
                             (sid,recipe.scene_id,recipe.generation_id,recipe.candidate_id,_json(recipe),record.status,record.error_code))
        _ACTIVE.get()[3].append(('scene',sid,recipe.scene_id,record.model_dump(mode='json')))

    async def save_scene(self,session_id: str,record: SceneRecord) -> None:
        await self.transact(session_id, lambda db: self._save_scene(db,session_id,record))

    async def get_scene(self,session_id: str,scene_id: str) -> SceneRecord | None:
        async with self._connection() as db:
            row=await (await db.execute('SELECT recipe,status,error_code FROM darwin.scenes WHERE session_id=%s AND scene_id=%s',(session_id,scene_id))).fetchone()
        return None if row is None else SceneRecord.model_validate(row)

    async def list_scenes(self,session_id: str,statuses: tuple[str,...] | None=None) -> list[SceneRecord]:
        async with self._connection() as db:
            rows=await (await db.execute('SELECT recipe,status,error_code FROM darwin.scenes WHERE session_id=%s ORDER BY created_at,scene_id',(session_id,))).fetchall()
        return [SceneRecord.model_validate(r) for r in rows if statuses is None or r['status'] in statuses]

    async def _mark_scene_result(self,db,sid,scene_id,body: SceneClientResult) -> None:
        body=SceneClientResult.model_validate(body.model_dump())
        scene=await self.get_scene(sid,scene_id)
        if scene is None or scene.recipe.generation_id!=body.generation_id:
            raise StoreError('Readiness does not match the stored scene generation.')
        await db.execute('INSERT INTO darwin.client_readiness(session_id,scene_id,client_id,result) VALUES(%s,%s,%s,%s) '
                         'ON CONFLICT(session_id,scene_id,client_id) DO UPDATE SET result=excluded.result,updated_at=now()',
                         (sid,scene_id,body.client_id,_json(body)))

    async def _put_kv(self,db,sid,key,value) -> None:
        prefix,_,generation_id=key.partition(':')
        if prefix=='presel':
            state=WorldState.model_validate(value.model_dump() if isinstance(value,BaseModel) else value)
            if state.session_id!=sid:
                raise StoreError('Checkpoint belongs to another session.')
            prior=await self.get_kv(sid,key)
            if prior is not None:
                if WorldState.model_validate(prior)!=state:
                    raise StoreError('Preselection snapshots are immutable.')
                return
            session=await self._session_row(db,sid)
            await db.execute('INSERT INTO darwin.preselection_snapshots(session_id,generation_id,state,revision,last_event_id) VALUES(%s,%s,%s,%s,%s)',
                             (sid,generation_id,_json(state),state.revision,session['last_event_id']))
        elif prefix in ('agent_run','agent_narrative'):
            await db.execute(sql.SQL('UPDATE darwin.generations SET {}=%s WHERE session_id=%s AND generation_id=%s').format(sql.Identifier(prefix)), (_json(value),sid,generation_id))
        elif prefix=='dialogue':
            await db.execute('UPDATE darwin.generations SET dialogue_status=%s WHERE session_id=%s AND generation_id=%s',(_json(value),sid,generation_id))
        else:
            raise StoreError('Unsupported engine bookkeeping key.')

    async def put_kv(self,session_id: str,key: str,value) -> None:
        async with self._connection(write=True,session_id=session_id) as db:
            await self._put_kv(db,session_id,key,value)

    async def get_kv(self,session_id: str,key: str):
        prefix,_,generation_id=key.partition(':')
        async with self._connection() as db:
            if prefix=='presel':
                row=await (await db.execute('SELECT state AS value FROM darwin.preselection_snapshots WHERE session_id=%s AND generation_id=%s',(session_id,generation_id))).fetchone()
            elif prefix in ('agent_run','agent_narrative'):
                row=await (await db.execute(sql.SQL('SELECT {} AS value FROM darwin.generations WHERE session_id=%s AND generation_id=%s').format(sql.Identifier(prefix)),(session_id,generation_id))).fetchone()
            elif prefix=='dialogue':
                row=await (await db.execute('SELECT dialogue_status AS value FROM darwin.generations WHERE session_id=%s AND generation_id=%s',(session_id,generation_id))).fetchone()
            else:
                raise StoreError('Unsupported engine bookkeeping key.')
        return None if row is None else row['value']

    async def pending_trigger(self,session_id: str) -> GenerationTrigger | None:
        async with self._connection() as db:
            row=await (await db.execute('SELECT trigger FROM darwin.pending_triggers WHERE session_id=%s',(session_id,))).fetchone()
        return None if row is None or row['trigger'] is None else GenerationTrigger.model_validate(row['trigger'])

    async def save_pending_trigger(self,session_id: str,trigger: GenerationTrigger | None) -> None:
        if trigger is not None:
            trigger=GenerationTrigger.model_validate(trigger.model_dump())
        async with self._connection(write=True,session_id=session_id) as db:
            await db.execute('INSERT INTO darwin.pending_triggers(session_id,trigger) VALUES(%s,%s) '
                             'ON CONFLICT(session_id) DO UPDATE SET trigger=excluded.trigger',(session_id,_json(trigger) if trigger else None))

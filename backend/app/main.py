"""Authoritative contract v3 API backed by transactional Postgres and trusted scene recipes."""
from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.exceptions import HTTPException

from app import rules
from app.clock import Clock, SystemClock
from app.config import Settings
from app.contracts import (
    CONTRACT_VERSION,
    SceneClientResult,
    Command,
    CommandReceipt,
    CommandRejection,
    CreateSessionRequest,
    ErrorResponse,
    Evidence,
    AgentRunRecord, GenerationRecord, GenerationRouteMap, RouteMapCheckpoint,
    HealthResponse,
    InterventionRequest,
    SceneRecord,
    ReplayRequest,
    ReplayResponse,
    SayCommand,
    SetGoalCommand,
    WorldSnapshot,
)
from app.director import DirectorProvider, director_from_env
from app.engine import Engine, EngineError, selected
from app.route_preview import proposal_route
from app.scenario import initial_state
from app.state import WorldState, to_snapshot
from app.store import (
    CommandIdReused, EventDraft, RevisionConflict, RuntimeOwnershipLost, SessionNotFound, Store, StoreUnavailable, body_sha256, committed, rejected, rule_event_drafts,
)

logger = logging.getLogger(__name__)

MAX_CATCH_UP_COMMITS = 10_000
BACKLOG_PAGE = 500


# ---------------------------------------------------------------------- errors

class ApiFailure(HTTPException):
    def __init__(self, status: int, code: str, message: str, *, retryable: bool = False, current_revision: int | None = None):
        detail: dict[str, Any] = {'code': code, 'message': message, 'retryable': retryable}
        if current_revision is not None:
            detail['current_revision'] = current_revision
        super().__init__(status, detail=detail)


def api_error(status: int, code: str, message: str, retryable: bool = False, current_revision: int | None = None):
    raise ApiFailure(status, code, message, retryable=retryable, current_revision=current_revision)


# ---------------------------------------------------------------------- Phase 4 hook

@dataclass(frozen=True)
class CommitInfo:
    """Passed to every commit listener after a successful commit (already persisted and broadcast).

    reason: 'session_created' | 'command' | 'settle' | 'recovery' | 'engine' | 'intervention' | 'replay'.
    events: the persisted EngineEvents of this commit, in event_id order (empty for movement-only
            commits). milestone_ids: milestones newly recorded by this commit.
    state: the committed WorldState. command/receipt: set for reason == 'command'.
    """
    session_id: str
    reason: str
    events: list
    milestone_ids: list[str]
    state: WorldState
    command: Any = None
    receipt: CommandReceipt | None = None


CommitListener = Callable[[CommitInfo], Awaitable[None]]
"""Listeners run sequentially on the event loop, outside the session lock (so they may commit via
the runtime), after the HTTP-visible work is done. Keep them quick: spawn a task for model
work. Exceptions are logged and swallowed; they never undo a commit."""


# ---------------------------------------------------------------------- event building
# committed / rejected / rule_event_drafts live in app.store (shared with app.engine).

def settle_event_drafts(before: WorldState, result: rules.RuleResult) -> list[EventDraft]:
    """Events for a scheduler commit. Outcomes carry the active movement's command ID. When the
    route of an approach-interact ends and its pending interaction succeeded on arrival,
    `command.committed` for that interact command leads (its effect commits now)."""
    m = before.movement
    command_id = m.command_id if m is not None else None
    lead = []
    pending = getattr(m, 'pending_interaction', None)
    if (pending is not None and result.state.movement is None
            and not any(a.command_id == command_id for a in result.arrival_rejections)):
        lead.append(committed(command_id))
    return rule_event_drafts(result, command_id, lead)


def sse_frame(event) -> str:
    return f'id: {event.event_id}\nevent: engine_event\ndata: {event.model_dump_json()}\n\n'


# ---------------------------------------------------------------------- broker

class TooManySubscribers(Exception):
    pass


class Subscription:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.closed = False


class EventBroker:
    """Track bounded live subscribers; event content is always polled from committed storage."""

    def __init__(self, max_subscribers: int):
        self.max_subscribers = max_subscribers
        self._subs: dict[str, set[Subscription]] = {}

    def count(self, session_id: str) -> int:
        return len(self._subs.get(session_id, ()))

    def subscribe(self, session_id: str) -> Subscription:
        if self.count(session_id) >= self.max_subscribers:
            raise TooManySubscribers(session_id)
        sub = Subscription(session_id)
        self._subs.setdefault(session_id, set()).add(sub)
        return sub

    def unsubscribe(self, sub: Subscription) -> None:
        subs = self._subs.get(sub.session_id)
        if subs is not None:
            subs.discard(sub)
            if not subs:
                self._subs.pop(sub.session_id, None)

    def _close(self, sub: Subscription) -> None:
        sub.closed = True
        self.unsubscribe(sub)

    def close_all(self) -> None:
        for subs in list(self._subs.values()):
            for sub in list(subs):
                self._close(sub)


# ---------------------------------------------------------------------- runtime

def default_ids(prefix: str) -> str:
    return f'{prefix}_{uuid.uuid4().hex[:20]}'


class EngineRuntime:
    def __init__(self, *, settings: Settings, clock: Clock, id_factory: Callable[[str], str] = default_ids):
        self.settings = settings
        self.clock = clock
        self.ids = id_factory
        self.store: Store | None = None
        self.broker = EventBroker(settings.sse_max_subscribers)
        self.commit_listeners: list[CommitListener] = []
        self._locks: dict[str, asyncio.Lock] = {}
        self._create_lock = asyncio.Lock()
        self._scheduler: asyncio.Task | None = None
        self._commit_infos: ContextVar[list[CommitInfo] | None] = ContextVar("commit_infos", default=None)
        self._due: dict[str, datetime] = {}

    # -------------------------------------------------- lifecycle

    async def start(self, store: Store) -> None:
        self.store = store
        for session_id in await store.session_ids():
            async def recover(state, now, sid=session_id):
                # Never replay movement accumulated while this runtime was offline.
                update = {'movement': None, 'simulated_at': now}
                if state.movement is not None:
                    update['movement_seq'] = state.movement_seq + 1
                new = WorldState.model_validate({**state.model_dump(), **update})
                info = await self.commit(sid, state, new, [], reason='recovery', now=now)
                return None, [info]
            await self.run_locked(session_id, recover, catch_up=False)
        self._scheduler = asyncio.create_task(self._schedule(), name='settle-scheduler')

    async def stop(self) -> None:
        if self._scheduler is not None:
            self._scheduler.cancel()
            await asyncio.gather(self._scheduler, return_exceptions=True)
        self._due.clear()
        self.broker.close_all()

    # -------------------------------------------------- helpers

    def lock(self, session_id: str) -> asyncio.Lock:
        lock = self._locks.get(session_id)
        if lock is None:
            lock = self._locks[session_id] = asyncio.Lock()
        return lock

    async def require_session(self, session_id: str) -> None:
        if not await self.store.has_session(session_id):
            api_error(404, 'SESSION_NOT_FOUND', 'Unknown session ID.')

    async def commit(self, session_id, before, new_state, drafts, *, reason, now, command=None,
                     body_hash=None, receipt=None, scenes=(), generations=(), kv=(), readiness=()) -> CommitInfo:
        record = (command.command_id, body_hash, receipt) if command is not None and receipt is not None else None
        result = await self.store.commit(session_id, before.revision, new_state, drafts, timestamp=now, command=record,
                                         scenes=list(scenes), generations=list(generations), kv=list(kv), readiness=list(readiness))
        state = new_state if isinstance(new_state, WorldState) else await self.store.load_state(session_id)
        info = CommitInfo(session_id, reason, result.events, result.milestone_ids, state, command, receipt)
        pending = self._commit_infos.get()
        if pending is not None:
            pending.append(info)
        return info

    async def run_locked(self, session_id, fn, *, catch_up=True):
        """Keep receipts, world changes and evidence inside one database session-row lock."""
        infos = []
        async def transaction(_connection):
            token = self._commit_infos.set(infos)
            try:
                now = self.clock.now()
                if catch_up:
                    await self._catch_up(session_id, now)
                try:
                    result, _made = await fn(await self.store.load_state(session_id), now)
                except (ApiFailure, EngineError) as error:
                    # A legitimate elapsed-time advance survives a refused new command.
                    result = error
                return result, rules.next_settle_at(await self.store.load_state(session_id))
            finally:
                self._commit_infos.reset(token)
        async with self.lock(session_id):
            result, due = await self.store.transact(session_id, transaction)
            self.schedule_at(session_id, due)
        await self._notify(infos)
        if isinstance(result, (ApiFailure, EngineError)):
            raise result
        return result

    async def _notify(self, infos: list[CommitInfo]) -> None:
        for info in infos:
            for listener in list(self.commit_listeners):
                try:
                    await listener(info)
                except Exception:  # noqa: BLE001 - listeners never undo commits
                    logger.exception('commit listener failed session=%s reason=%s', info.session_id, info.reason)

    # -------------------------------------------------- settle scheduler

    async def _catch_up(self, session_id: str, now: datetime) -> list[CommitInfo]:
        infos = []
        for _ in range(MAX_CATCH_UP_COMMITS):
            state = await self.store.load_state(session_id)
            due = rules.next_settle_at(state)
            if due is None or due > now:
                return infos
            result = rules.advance(state, due)
            if not (result.world_changed or result.movement_changed or result.outcomes):
                raise RuntimeError('Settle made no progress.')
            infos.append(await self.commit(session_id, state, result.state, settle_event_drafts(state, result), reason='settle', now=now))
        raise RuntimeError('Settle catch-up bound exceeded.')

    async def advance_elapsed(self, session_id: str, now: datetime) -> WorldState:
        await self._catch_up(session_id, now)
        state = await self.store.load_state(session_id)
        result = rules.advance(state, now)
        if result.state != state:
            await self.commit(session_id, state, result.state, settle_event_drafts(state, result), reason='settle', now=now)
        return result.state

    def schedule_at(self, session_id: str, due: datetime | None) -> None:
        if due is None:
            self._due.pop(session_id, None)
        else:
            self._due[session_id] = due

    async def _schedule(self) -> None:
        while True:
            await asyncio.sleep(0.05)
            try:
                await self.tick()
            except RuntimeOwnershipLost:
                logger.error('Settle scheduler stopped after database ownership loss.')
                return
            except StoreUnavailable:
                logger.warning('Settle transaction unavailable; retrying.')
                await asyncio.sleep(0.5)

    async def settle_due(self, session_id: str) -> list[CommitInfo]:
        async def settle(_state, now):
            infos = await self._catch_up(session_id, now)
            return infos, infos
        return await self.run_locked(session_id, settle, catch_up=False)

    def next_due(self, session_id: str | None = None) -> datetime | None:
        if session_id is not None:
            return self._due.get(session_id)
        return min(self._due.values(), default=None)

    async def tick(self) -> int:
        """Deterministic driver for FakeClock tests: settle every session whose due time has passed."""
        settled = 0
        while True:
            now = self.clock.now()
            ready = sorted(sid for sid, due in self._due.items() if due <= now)
            if not ready:
                return settled
            for session_id in ready:
                await self.settle_due(session_id)
                settled += 1

    # -------------------------------------------------- sessions and snapshots

    async def create_session(self, body: CreateSessionRequest) -> WorldSnapshot:
        body_hash = body_sha256(body)
        async with self._create_lock:
            found = await self.store.find_session_by_create_command(body.command_id)
            if found is not None:
                session_id, created = found[0], False
                if found[1] != body_hash:
                    api_error(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
            else:
                state = initial_state(self.ids('s'), self.ids('b'), self.clock.now())
                try:
                    session_id, created = await self.store.create_session(body.command_id, body_hash, state)
                except CommandIdReused:
                    api_error(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
        if created:
            await self._notify([CommitInfo(session_id, 'session_created', [], [], await self.store.load_state(session_id))])
        return await self.snapshot(session_id)

    async def snapshot(self, session_id: str) -> WorldSnapshot:
        await self.settle_due(session_id)
        read = await self.store.snapshot_with_cursor(session_id)
        state = read.state
        view = rules.advance(state, self.clock.now())
        if not view.world_changed and not view.outcomes:
            state = view.state
        return to_snapshot(state, last_event_id=read.last_event_id, scene_summaries=read.scene_summaries,
                           generation_summaries=read.generation_summaries, background_music=read.background_music)

    async def handle_command(self, session_id: str, cmd) -> CommandReceipt:
        body_hash = body_sha256(cmd)
        async def command(state, now):
            prior = await self.store.get_receipt(session_id, cmd.command_id)
            if prior is not None:
                if prior[0] != body_hash:
                    api_error(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
                return prior[1].model_copy(update={'status': 'duplicate'}), []
            await self._catch_up(session_id, now)
            state = await self.store.load_state(session_id)
            if isinstance(cmd, (SetGoalCommand, SayCommand)):
                # Stated evidence does not pass through the input-only rules command union.
                state = await self.advance_elapsed(session_id, now)
                info = await self._world_command(session_id, state, cmd, body_hash, now)
            else:
                if cmd.input_seq <= state.last_input_seq:
                    state = await self.advance_elapsed(session_id, now)
                info = await self._input_command(session_id, state, cmd, body_hash, now)
            return info.receipt, [info]
        return await self.run_locked(session_id, command, catch_up=False)

    async def _input_command(self, session_id: str, state: WorldState, cmd, body_hash: str, now: datetime) -> CommitInfo:
        result = rules.apply_command(state, cmd, now)
        new = result.state
        if result.accepted:
            lead = [committed(cmd.command_id)] if (result.outcomes or result.world_changed) else []
        else:
            lead = [rejected(cmd.command_id, result.rejection)]
        receipt = CommandReceipt(command_id=cmd.command_id, status='accepted' if result.accepted else 'rejected', scene_id=None,
                                 revision=new.revision, movement_seq=new.movement_seq, movement=new.movement,
                                 rejection=None if result.accepted else result.rejection)
        return await self.commit(session_id, state, new, rule_event_drafts(result, cmd.command_id, lead), reason='command', now=now,
                           command=cmd, body_hash=body_hash, receipt=receipt)

    async def _world_command(self, session_id: str, state: WorldState, cmd, body_hash: str, now: datetime) -> CommitInfo:
        if cmd.expected_revision != state.revision:
            api_error(409, 'STALE_REVISION', 'Refresh the world snapshot.', retryable=True, current_revision=state.revision)

        def receipt_for(s: WorldState, rejection: CommandRejection | None = None) -> CommandReceipt:
            return CommandReceipt(command_id=cmd.command_id, status='rejected' if rejection else 'accepted', scene_id=None,
                                  revision=s.revision, movement_seq=s.movement_seq, movement=s.movement, rejection=rejection)

        if isinstance(cmd, SayCommand):
            if cmd.payload.entity_id not in {e.entity_id for e in state.entities}:
                rejection = CommandRejection(code='INVALID_TARGET', message=f'Unknown entity {cmd.payload.entity_id}.')
                return await self.commit(session_id, state, state, [rejected(cmd.command_id, rejection)], reason='command', now=now,
                                   command=cmd, body_hash=body_hash, receipt=receipt_for(state, rejection))
            # Recorded (receipt + command.committed) with no world effect; NPC dialogue comes in Phase 4.
            return await self.commit(session_id, state, state, [committed(cmd.command_id)], reason='command', now=now,
                               command=cmd, body_hash=body_hash, receipt=receipt_for(state))

        # set_goal: stated (never verified) evidence that references its own command.committed event.
        new_revision = state.revision + 1

        def with_goal(first_event_id: int) -> WorldState:
            data = state.model_dump()
            for item in data['evidence']:
                if item['kind'] == 'stated':
                    item['superseded'] = True  # a newer instruction supersedes earlier stated intent
            data['evidence'].append(Evidence(evidence_id=f'ev_{first_event_id}', source_event_id=first_event_id, kind='stated',
                                             text=cmd.payload.text, predicates=[], superseded=False).model_dump())
            data['revision'] = new_revision
            return WorldState.model_validate(data)

        drafts = [committed(cmd.command_id), EventDraft('world.changed', {'revision': new_revision}, command_id=cmd.command_id)]
        receipt = CommandReceipt(command_id=cmd.command_id, status='accepted', scene_id=None, revision=new_revision,
                                 movement_seq=state.movement_seq, movement=state.movement, rejection=None)
        return await self.commit(session_id, state, with_goal, drafts, reason='command', now=now, command=cmd, body_hash=body_hash,
                           receipt=receipt)

    # -------------------------------------------------- SSE

    async def stream(self, session_id: str, after: int, is_disconnected=None) -> AsyncIterator[str]:
        """Read committed events in short polls; no connection is held during sleeps or yields."""
        sub = self.broker.subscribe(session_id)
        last, heartbeat = after, asyncio.get_running_loop().time()
        try:
            while not sub.closed:
                if is_disconnected is not None and await is_disconnected():
                    return
                page = await self.store.events_after(session_id, last, BACKLOG_PAGE)
                for event in page:
                    yield sse_frame(event)
                    last = event.event_id
                now = asyncio.get_running_loop().time()
                if now - heartbeat >= self.settings.sse_heartbeat_s:
                    yield ': heartbeat\n\n'
                    heartbeat = now
                if len(page) < BACKLOG_PAGE:
                    await asyncio.sleep(self.settings.sse_poll_s)
        finally:
            self.broker.unsubscribe(sub)


# ---------------------------------------------------------------------- app

def create_app(*, clock: Clock | None = None, settings: Settings | None = None, director: DirectorProvider | None = None,
               autorun: bool = True, id_factory: Callable[[str], str] = default_ids) -> FastAPI:
    settings = settings or Settings.from_env()
    clock = clock or SystemClock()
    owns_director = director is None
    director = director or director_from_env()
    runtime = EngineRuntime(settings=settings, clock=clock, id_factory=id_factory)
    engine = Engine(runtime, director=director, settings=settings, autorun=autorun)
    from app.agent_team import AgentTeam
    engine.team = AgentTeam.from_env() if owns_director and director.name != 'fake' else None
    runtime.commit_listeners.append(engine.on_commit)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store = Store(settings.db_url)
        try:
            await store.open()
            await store.acquire_runtime_owner()
            await runtime.start(store)
            await engine.start()
            yield
        finally:
            await engine.stop()
            if engine.team is not None: await engine.team.close()
            await runtime.stop()
            await store.close()
            if owns_director and hasattr(director, 'close'):
                await director.close()

    app = FastAPI(
        title='Darwin Engine API',
        version='3.0.0',
        description='Authoritative Darwin Engine backend (contract v3): durable sessions, deterministic commands and SSE.',
        # Python versions use different default reason phrases for HTTP 422.
        responses={code: {'model': ErrorResponse} for code in (403, 404, 409, 429, 503)}
        | {422: {'model': ErrorResponse, 'description': 'Request validation failed.'}},
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.clock = clock
    app.state.director = director
    app.state.demo_tools_enabled = settings.demo_tools_enabled
    app.state.engine_runtime = runtime
    app.state.engine = engine
    app.state.commit_listeners = runtime.commit_listeners  # the engine is registered first

    @app.get('/assets/{asset_id}.mp3', response_class=FileResponse)
    async def audio_asset(asset_id: str):
        path = engine.audio_assets.path(asset_id)
        if path is None:
            api_error(404, 'AUDIO_NOT_FOUND', 'Audio is unavailable.')
        return FileResponse(path, media_type='audio/mpeg', headers={'Cache-Control': 'public, max-age=31536000, immutable'})

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {
            'code': 'HTTP_ERROR', 'message': str(exc.detail), 'retryable': False,
        }
        return JSONResponse({'error': detail}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError):
        # Do not echo raw request bodies, which may contain private player input.
        return JSONResponse({'error': {'code': 'INVALID_REQUEST', 'message': f'Request does not match contract v{CONTRACT_VERSION}.', 'retryable': False}}, status_code=422)

    @app.exception_handler(SessionNotFound)
    async def missing_session(_request: Request, _exc: SessionNotFound):
        return JSONResponse({'error': {'code': 'SESSION_NOT_FOUND', 'message': 'Unknown session ID.', 'retryable': False}}, status_code=404)

    @app.exception_handler(EngineError)
    async def engine_error(_request: Request, exc: EngineError):
        detail: dict[str, Any] = {'code': exc.code, 'message': exc.message, 'retryable': exc.retryable}
        if exc.current_revision is not None:
            detail['current_revision'] = exc.current_revision
        return JSONResponse({'error': detail}, status_code=exc.status)

    @app.exception_handler(StoreUnavailable)
    async def unavailable(_request: Request, _exc: StoreUnavailable):
        return JSONResponse({'error': {'code': 'PERSISTENCE_UNAVAILABLE',
                            'message': 'Persistence is unavailable; retry with the original command ID.',
                            'retryable': True}}, status_code=503)

    @app.exception_handler(RevisionConflict)
    async def revision_conflict(_request: Request, exc: RevisionConflict):
        return JSONResponse({'error': {'code': 'STALE_REVISION', 'message': 'Refresh the world snapshot.', 'retryable': True,
                                       'current_revision': exc.current_revision}}, status_code=409)

    def require_demo_tools():
        # A dependency runs before body validation: disabled tools are forbidden whatever the request says.
        if not app.state.demo_tools_enabled:
            api_error(403, 'DEMO_TOOLS_DISABLED', 'Judge tools are disabled by backend configuration.')

    @app.get('/api/v1/health', response_model=HealthResponse)
    async def health():
        # A scripted/fake Director is labelled `mock`; status never claims a provider is reachable.
        raw = director.status() if hasattr(director, 'status') else 'not_configured'
        fake = raw not in ('configured', 'not_configured')
        await runtime.store.check_owner()
        await runtime.store.session_ids()
        if runtime._scheduler.done():
            raise StoreUnavailable('Settle scheduler is unavailable.')
        return {'status': 'mock' if fake else ('ok' if raw == 'configured' else 'degraded'), 'contract_version': 3,
                'renderer': 'threejs', 'demo_tools_enabled': app.state.demo_tools_enabled,
                'director_status': 'configured' if fake else raw}

    @app.post('/api/v1/sessions', response_model=WorldSnapshot, status_code=201)
    async def create_session(body: CreateSessionRequest):
        return await runtime.create_session(body)

    @app.get('/api/v1/sessions/{session_id}', response_model=WorldSnapshot)
    async def get_session(session_id: str):
        return await runtime.snapshot(session_id)

    @app.post('/api/v1/sessions/{session_id}/commands', response_model=CommandReceipt, status_code=202)
    async def command(session_id: str, body: Command):
        return await runtime.handle_command(session_id, body)

    @app.get('/api/v1/sessions/{session_id}/generations/{generation_id}', response_model=GenerationRecord)
    async def generation(session_id: str, generation_id: str):
        await runtime.require_session(session_id)
        record = await runtime.store.get_generation(session_id, generation_id)
        if record is None:
            api_error(404, 'GENERATION_NOT_FOUND', 'Unknown generation ID.')
        return record

    @app.get('/api/v1/sessions/{session_id}/generations/{generation_id}/route-map', response_model=GenerationRouteMap)
    async def generation_route_map(session_id: str, generation_id: str):
        await runtime.require_session(session_id)
        record = await runtime.store.get_generation(session_id, generation_id)
        if record is None:
            api_error(404, 'GENERATION_NOT_FOUND', 'Unknown generation ID.')
        raw = await runtime.store.get_kv(session_id, f'presel:{generation_id}')
        plan = selected(record)
        checkpoint = None
        path = []
        if raw is not None:
            source = WorldState.model_validate(raw)
            if (source.session_id == session_id and source.branch_id == record.branch_id
                    and source.revision == record.source_revision):
                checkpoint = RouteMapCheckpoint(revision=source.revision, navigation=source.navigation,
                                                entities=source.entities, player_position=source.player_position)
                # The source world stays immutable. Intervention reselections have
                # their own forecast computed from the actual revised world.
                revised = record.reselection_route
                if (revised is not None and plan is not None and revised.candidate_id == plan.candidate_id
                        and revised.revision == record.pre_selection_revision):
                    path = revised.path
                elif plan is not None and source.revision == record.pre_selection_revision:
                    path = await asyncio.to_thread(proposal_route, source, plan)
        return GenerationRouteMap(contract_version=3, session_id=session_id, branch_id=record.branch_id,
                                  generation_id=generation_id, candidate_id=plan.candidate_id if plan else None,
                                  checkpoint=checkpoint, path=path)

    @app.get('/api/v1/sessions/{session_id}/generations/{generation_id}/agents', response_model=AgentRunRecord | None)
    async def agent_run(session_id: str, generation_id: str):
        await runtime.require_session(session_id)
        record = await runtime.store.get_generation(session_id, generation_id)
        if record is None: api_error(404, 'GENERATION_NOT_FOUND', 'Unknown generation ID.')
        return await runtime.store.get_kv(session_id, f'agent_run:{generation_id}')

    @app.get('/api/v1/sessions/{session_id}/scenes/{scene_id}', response_model=SceneRecord)
    async def scene(session_id: str, scene_id: str):
        await runtime.require_session(session_id)
        record = await runtime.store.get_scene(session_id, scene_id)
        if record is None:
            api_error(404, 'SCENE_NOT_FOUND', 'Unknown scene ID.')
        return record

    @app.post('/api/v1/sessions/{session_id}/scenes/{scene_id}/client-result', response_model=CommandReceipt, status_code=202)
    async def client_result(session_id: str, scene_id: str, body: SceneClientResult):
        return await engine.client_result(session_id, scene_id, body)

    @app.post('/api/v1/sessions/{session_id}/interventions', response_model=CommandReceipt, status_code=202,
              dependencies=[Depends(require_demo_tools)])
    async def intervention(session_id: str, body: InterventionRequest):
        """Judge/debug fact change (allowlist: dragon.can_hear). Revalidates the pending generation."""
        await runtime.require_session(session_id)
        return await engine.intervene(session_id, body)

    @app.post('/api/v1/sessions/{session_id}/replays', response_model=ReplayResponse, status_code=201,
              dependencies=[Depends(require_demo_tools)])
    async def replay(session_id: str, body: ReplayRequest):
        """Labelled replay in a NEW session from the generation's pre-selection snapshot."""
        await runtime.require_session(session_id)
        return ReplayResponse(session_id=await engine.replay(session_id, body))

    @app.get('/api/v1/sessions/{session_id}/events', response_class=StreamingResponse, responses={200: {
        'content': {'text/event-stream': {}},
        'description': 'Persisted events strictly after the cursor, then live events; heartbeat comments keep the stream open.'}})
    async def events(
        session_id: str,
        request: Request,
        after: Annotated[int, Query(ge=0)] = 0,
        last_event_id: Annotated[str | None, Header()] = None,
    ):
        await runtime.require_session(session_id)
        if last_event_id is not None:
            if not last_event_id.isascii() or not last_event_id.isdigit() or len(last_event_id) > 18:
                api_error(422, 'INVALID_CURSOR', 'Last-Event-ID must be a nonnegative integer.')
            after = max(after, int(last_event_id))
        if after > await runtime.store.last_event_id(session_id):
            api_error(409, 'SNAPSHOT_REQUIRED', 'Event cursor is unavailable; reload the snapshot.', True)
        if runtime.broker.count(session_id) >= settings.sse_max_subscribers:
            api_error(429, 'TOO_MANY_STREAMS', 'Too many event streams are open for this session.', True)
        return StreamingResponse(runtime.stream(session_id, after, request.is_disconnected), media_type='text/event-stream',
                                 headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

    return app


app = create_app()

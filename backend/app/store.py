"""Durable session storage on stdlib sqlite3 (WAL, one connection, short transactions).

Single-worker app: one connection guarded by a threading lock; every public method is one short
transaction and never awaits. The world commit path is `commit`: it compares the stored revision,
writes the new WorldState, assigns per-session event IDs, writes the events, records milestones
(deduplicated by session + milestone_id) and stores the command receipt in ONE transaction.
Callers broadcast the returned events only after `commit` returns (persist before broadcast).

Schema (version 1, created idempotently):
  meta(key PK, value)                                      schema_version
  sessions(session_id PK, branch_id, scenario_id, create_command_id UNIQUE, create_body_sha256, label, created_at)
  world_state(session_id PK, revision, state_json, updated_at)
  events(session_id, event_id, type, revision, event_json)               PK(session_id, event_id)
  commands(session_id, command_id, body_sha256, receipt_json, created_at) PK(session_id, command_id)
  milestones(session_id, milestone_id, kind, event_id)                    PK(session_id, milestone_id)
  generations(session_id, generation_id, seq, status, record_json)        PK(session_id, generation_id)
  jobs(session_id, job_id, seq, status, job_json)                         PK(session_id, job_id)
  assets(asset_id, ext, session_id, sha256, byte_size, created_at)        PK(asset_id, ext)
  engine_kv(session_id, key, value_json)                                  PK(session_id, key)

`engine_kv` (added in Phase 4, created idempotently, so schema_version stays 1) holds engine
bookkeeping that has no contract shape: pre-selection WorldState snapshots for replays
(`presel:<generation_id>`) and per-line dialogue delivery status (`dialogue:<generation_id>`).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, TypeAdapter

from app.contracts import CONTRACT_VERSION, CommandReceipt, EngineEvent, GenerationRecord, GenerationSummary, JobRecord
from app.state import WorldState

SCHEMA_VERSION = 1
EVENT_ADAPTER: TypeAdapter = TypeAdapter(EngineEvent)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    branch_id TEXT NOT NULL,
    scenario_id TEXT NOT NULL,
    create_command_id TEXT NOT NULL UNIQUE,
    create_body_sha256 TEXT NOT NULL,
    label TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS world_state (
    session_id TEXT PRIMARY KEY REFERENCES sessions(session_id),
    revision INTEGER NOT NULL,
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    event_id INTEGER NOT NULL,
    type TEXT NOT NULL,
    revision INTEGER NOT NULL,
    event_json TEXT NOT NULL,
    PRIMARY KEY (session_id, event_id)
);
CREATE TABLE IF NOT EXISTS commands (
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    command_id TEXT NOT NULL,
    body_sha256 TEXT NOT NULL,
    receipt_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (session_id, command_id)
);
CREATE TABLE IF NOT EXISTS milestones (
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    milestone_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    event_id INTEGER NOT NULL,
    PRIMARY KEY (session_id, milestone_id)
);
CREATE TABLE IF NOT EXISTS generations (
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    generation_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    status TEXT NOT NULL,
    record_json TEXT NOT NULL,
    PRIMARY KEY (session_id, generation_id)
);
CREATE TABLE IF NOT EXISTS jobs (
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    job_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    status TEXT NOT NULL,
    job_json TEXT NOT NULL,
    PRIMARY KEY (session_id, job_id)
);
CREATE TABLE IF NOT EXISTS assets (
    asset_id TEXT NOT NULL,
    ext TEXT NOT NULL CHECK (ext IN ('glb', 'mp3')),
    session_id TEXT,
    sha256 TEXT NOT NULL,
    byte_size INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (asset_id, ext)
);
CREATE TABLE IF NOT EXISTS engine_kv (
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    key TEXT NOT NULL,
    value_json TEXT NOT NULL,
    PRIMARY KEY (session_id, key)
);
"""


class StoreError(Exception):
    pass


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
    job_id: str | None = None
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
                      job_id: str | None = None) -> list[EventDraft]:
    """Ordered events for one rules.RuleResult commit: `lead` (command.committed/rejected), one
    outcome.committed per outcome, objective.completed per completed objective, milestone.recorded
    per milestone (source = its outcome event), command.rejected per arrival rejection (original
    interact command ID), then world.changed when the revision advanced. Motion alone: no events."""
    drafts = list(lead)
    base = len(drafts)
    env = {'generation_id': generation_id, 'job_id': job_id}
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
    jobs: list[JobRecord]
    generation_summaries: list[GenerationSummary]


def _iso(value: datetime) -> str:
    return value.isoformat()


class Store:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute('PRAGMA journal_mode=WAL')
            self._conn.execute('PRAGMA synchronous=NORMAL')
            self._conn.execute('PRAGMA foreign_keys=ON')
            self._conn.execute('PRAGMA busy_timeout=5000')
            self._migrate()

    # ------------------------------------------------------------------ plumbing

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute('BEGIN IMMEDIATE')
            try:
                yield self._conn
            except BaseException:
                self._conn.execute('ROLLBACK')
                raise
            else:
                self._conn.execute('COMMIT')

    def _migrate(self) -> None:
        with self._tx() as db:
            for statement in _SCHEMA.split(';'):
                if statement.strip():
                    db.execute(statement)
            row = db.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
            if row is None:
                db.execute("INSERT INTO meta (key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
            elif int(row['value']) != SCHEMA_VERSION:
                raise StoreError(f'Unsupported database schema version {row["value"]}; expected {SCHEMA_VERSION}.')

    @staticmethod
    def _session_row(db: sqlite3.Connection, session_id: str) -> sqlite3.Row:
        row = db.execute('SELECT * FROM sessions WHERE session_id = ?', (session_id,)).fetchone()
        if row is None:
            raise SessionNotFound(session_id)
        return row

    @staticmethod
    def _last_event_id(db: sqlite3.Connection, session_id: str) -> int:
        return db.execute('SELECT COALESCE(MAX(event_id), 0) FROM events WHERE session_id = ?', (session_id,)).fetchone()[0]

    @staticmethod
    def _state(db: sqlite3.Connection, session_id: str) -> WorldState:
        row = db.execute('SELECT state_json FROM world_state WHERE session_id = ?', (session_id,)).fetchone()
        if row is None:
            raise SessionNotFound(session_id)
        return WorldState.model_validate_json(row['state_json'])

    # ------------------------------------------------------------------ sessions

    def find_session_by_create_command(self, command_id: str) -> tuple[str, str] | None:
        """(session_id, body_sha256) of the session created by `command_id`, if any."""
        with self._lock:
            row = self._conn.execute('SELECT session_id, create_body_sha256 FROM sessions WHERE create_command_id = ?', (command_id,)).fetchone()
        return None if row is None else (row['session_id'], row['create_body_sha256'])

    def create_session(self, command_id: str, body_hash: str, state: WorldState, *, label: str | None = None,
                       events: list[EventDraft] = (), timestamp: datetime | None = None) -> tuple[str, bool]:
        """Create a session idempotently. Returns (session_id, created). Same command ID and body →
        the existing session (created=False); same ID, different body → CommandIdReused."""
        timestamp = timestamp or state.simulated_at
        with self._tx() as db:
            row = db.execute('SELECT session_id, create_body_sha256 FROM sessions WHERE create_command_id = ?', (command_id,)).fetchone()
            if row is not None:
                if row['create_body_sha256'] != body_hash:
                    raise CommandIdReused(command_id)
                return row['session_id'], False
            db.execute('INSERT INTO sessions (session_id, branch_id, scenario_id, create_command_id, create_body_sha256, label, created_at) '
                       'VALUES (?, ?, ?, ?, ?, ?, ?)',
                       (state.session_id, state.branch_id, state.scenario_id, command_id, body_hash, label, _iso(timestamp)))
            db.execute('INSERT INTO world_state (session_id, revision, state_json, updated_at) VALUES (?, ?, ?, ?)',
                       (state.session_id, state.revision, state.model_dump_json(), _iso(timestamp)))
            self._write_events(db, state.session_id, state.branch_id, state.revision, list(events), timestamp)
        return state.session_id, True

    def session_ids(self) -> list[str]:
        with self._lock:
            return [row[0] for row in self._conn.execute('SELECT session_id FROM sessions ORDER BY rowid')]

    def has_session(self, session_id: str) -> bool:
        with self._lock:
            return self._conn.execute('SELECT 1 FROM sessions WHERE session_id = ?', (session_id,)).fetchone() is not None

    def load_state(self, session_id: str) -> WorldState:
        with self._lock:
            return self._state(self._conn, session_id)

    def snapshot_with_cursor(self, session_id: str, *, max_jobs: int = 20) -> SnapshotRead:
        """State, last_event_id, jobs and generation summaries read in ONE transaction."""
        with self._tx() as db:
            state = self._state(db, session_id)
            last = self._last_event_id(db, session_id)
            jobs = [JobRecord.model_validate_json(r['job_json']) for r in db.execute(
                'SELECT job_json FROM (SELECT job_json, seq FROM jobs WHERE session_id = ? ORDER BY seq DESC LIMIT ?) ORDER BY seq',
                (session_id, max_jobs))]
            summaries = self._summaries(db, session_id)
        return SnapshotRead(state=state, last_event_id=last, jobs=jobs, generation_summaries=summaries)

    # ------------------------------------------------------------------ commits and events

    def commit(self, session_id: str, expected_prev_revision: int,
               new_state: WorldState | Callable[[int], WorldState] | None, event_drafts: list[EventDraft], *,
               timestamp: datetime, command: tuple[str, str, CommandReceipt] | None = None,
               jobs: list[JobRecord] = (), generations: list[GenerationWrite] = (),
               kv: list[tuple[str, Any]] = ()) -> CommitResult:
        """Atomically write the new state, numbered events, milestones and the command receipt.

        `new_state` may be a callable receiving the first event ID this commit will assign (so a
        state can reference its own command event, e.g. stated Evidence). `None` keeps the stored
        state (event-only commit, e.g. job progress). `command` is (command_id, body_sha256, receipt).
        `jobs`/`generations`/`kv` are upserted in the same transaction as their events (a generation
        may be a callable receiving the assigned event IDs, see GenerationWrite).
        Raises RevisionConflict if the stored revision differs from `expected_prev_revision`.
        """
        with self._tx() as db:
            session = self._session_row(db, session_id)
            row = db.execute('SELECT revision FROM world_state WHERE session_id = ?', (session_id,)).fetchone()
            if row['revision'] != expected_prev_revision:
                raise RevisionConflict(row['revision'])
            first_id = self._last_event_id(db, session_id) + 1
            if callable(new_state):
                new_state = new_state(first_id)
            if new_state is not None:
                if new_state.session_id != session_id:
                    raise StoreError('State belongs to another session.')
                if new_state.revision < expected_prev_revision:
                    raise StoreError('Revision cannot go backwards.')
                db.execute('UPDATE world_state SET revision = ?, state_json = ?, updated_at = ? WHERE session_id = ?',
                           (new_state.revision, new_state.model_dump_json(), _iso(timestamp), session_id))
                revision = new_state.revision
            else:
                revision = expected_prev_revision
            for job in jobs:
                self._upsert_job(db, session_id, job)
            result = self._write_events(db, session_id, session['branch_id'], revision, event_drafts, timestamp)
            for record in generations:
                self._upsert_generation(db, session_id, record(list(result.assigned)) if callable(record) else record)
            for key, value in kv:
                self._put_kv(db, session_id, key, value)
            if command is not None:
                command_id, body_hash, receipt = command
                db.execute('INSERT INTO commands (session_id, command_id, body_sha256, receipt_json, created_at) VALUES (?, ?, ?, ?, ?)',
                           (session_id, command_id, body_hash, receipt.model_dump_json(), _iso(timestamp)))
        return result

    def _write_events(self, db: sqlite3.Connection, session_id: str, branch_id: str, revision: int,
                      drafts: list[EventDraft], timestamp: datetime) -> CommitResult:
        next_id = self._last_event_id(db, session_id) + 1
        assigned: list[int | None] = []
        out = CommitResult(events=[])
        for draft in drafts:
            payload = dict(draft.payload)
            if draft.source_refs:
                sources = [assigned[i] for i in draft.source_refs]
                if any(s is None for s in sources):
                    raise StoreError('source_refs must point at earlier persisted drafts.')
                payload['source_event_ids'] = list(payload.get('source_event_ids', [])) + sources
            if draft.milestone_id is not None:
                cursor = db.execute('INSERT OR IGNORE INTO milestones (session_id, milestone_id, kind, event_id) VALUES (?, ?, ?, ?)',
                                    (session_id, draft.milestone_id, draft.milestone_kind or draft.type, next_id))
                if cursor.rowcount == 0:
                    assigned.append(None)  # already recorded: one-shot, no new event
                    out.assigned.append(None)
                    continue
                out.milestone_ids.append(draft.milestone_id)
            event = EVENT_ADAPTER.validate_python({
                'contract_version': CONTRACT_VERSION, 'event_id': next_id, 'session_id': session_id,
                'branch_id': branch_id, 'revision': revision, 'timestamp': timestamp, 'type': draft.type,
                'command_id': draft.command_id, 'generation_id': draft.generation_id, 'job_id': draft.job_id,
                'payload': payload,
            })
            db.execute('INSERT INTO events (session_id, event_id, type, revision, event_json) VALUES (?, ?, ?, ?, ?)',
                       (session_id, next_id, draft.type, revision, event.model_dump_json()))
            assigned.append(next_id)
            out.assigned.append(next_id)
            out.events.append(event)
            next_id += 1
        return out

    def last_event_id(self, session_id: str) -> int:
        with self._lock:
            self._session_row(self._conn, session_id)
            return self._last_event_id(self._conn, session_id)

    def events_after(self, session_id: str, cursor: int, limit: int = 500) -> list:
        with self._lock:
            rows = self._conn.execute('SELECT event_json FROM events WHERE session_id = ? AND event_id > ? ORDER BY event_id LIMIT ?',
                                      (session_id, cursor, limit)).fetchall()
        return [EVENT_ADAPTER.validate_json(row['event_json']) for row in rows]

    def get_receipt(self, session_id: str, command_id: str) -> tuple[str, CommandReceipt] | None:
        """(body_sha256, original receipt) for a recorded command, else None."""
        with self._lock:
            row = self._conn.execute('SELECT body_sha256, receipt_json FROM commands WHERE session_id = ? AND command_id = ?',
                                     (session_id, command_id)).fetchone()
        return None if row is None else (row['body_sha256'], CommandReceipt.model_validate_json(row['receipt_json']))

    def recent_events(self, session_id: str, types: tuple[str, ...], limit: int = 20) -> list:
        """The latest `limit` persisted events of the given types, in event_id order."""
        marks = ','.join('?' for _ in types)
        with self._lock:
            rows = self._conn.execute(f'SELECT event_json FROM events WHERE session_id = ? AND type IN ({marks}) '
                                      'ORDER BY event_id DESC LIMIT ?', (session_id, *types, limit)).fetchall()
        return [EVENT_ADAPTER.validate_json(row['event_json']) for row in reversed(rows)]

    def get_event(self, session_id: str, event_id: int):
        with self._lock:
            row = self._conn.execute('SELECT event_json FROM events WHERE session_id = ? AND event_id = ?',
                                     (session_id, event_id)).fetchone()
        return None if row is None else EVENT_ADAPTER.validate_json(row['event_json'])

    def list_milestones(self, session_id: str) -> list[MilestoneRow]:
        """Recorded milestones in the order they were committed."""
        with self._lock:
            rows = self._conn.execute('SELECT milestone_id, kind, event_id FROM milestones WHERE session_id = ? ORDER BY event_id',
                                      (session_id,)).fetchall()
        return [MilestoneRow(row['milestone_id'], row['kind'], row['event_id']) for row in rows]

    def session_label(self, session_id: str) -> str | None:
        with self._lock:
            return self._session_row(self._conn, session_id)['label']

    def milestone_recorded(self, session_id: str, milestone_id: str) -> bool:
        with self._lock:
            return self._conn.execute('SELECT 1 FROM milestones WHERE session_id = ? AND milestone_id = ?',
                                      (session_id, milestone_id)).fetchone() is not None

    def record_milestone(self, session_id: str, milestone_id: str, kind: str, event_id: int) -> bool:
        """Record a milestone outside a commit; False when it was already recorded."""
        with self._tx() as db:
            self._session_row(db, session_id)
            cursor = db.execute('INSERT OR IGNORE INTO milestones (session_id, milestone_id, kind, event_id) VALUES (?, ?, ?, ?)',
                                (session_id, milestone_id, kind, event_id))
            return cursor.rowcount == 1

    # ------------------------------------------------------------------ generations and jobs

    @staticmethod
    def _upsert_generation(db: sqlite3.Connection, session_id: str, record: GenerationRecord) -> None:
        seq = db.execute('SELECT COALESCE(MAX(seq), 0) + 1 FROM generations WHERE session_id = ?', (session_id,)).fetchone()[0]
        db.execute('INSERT INTO generations (session_id, generation_id, seq, status, record_json) VALUES (?, ?, ?, ?, ?) '
                   'ON CONFLICT (session_id, generation_id) DO UPDATE SET status = excluded.status, record_json = excluded.record_json',
                   (session_id, record.generation_id, seq, record.status, record.model_dump_json()))

    def save_generation(self, session_id: str, record: GenerationRecord) -> None:
        with self._tx() as db:
            self._session_row(db, session_id)
            self._upsert_generation(db, session_id, record)

    def list_generations(self, session_id: str) -> list[GenerationRecord]:
        """Every generation record of a session, oldest first."""
        with self._lock:
            rows = self._conn.execute('SELECT record_json FROM generations WHERE session_id = ? ORDER BY seq', (session_id,)).fetchall()
        return [GenerationRecord.model_validate_json(row['record_json']) for row in rows]

    def get_generation(self, session_id: str, generation_id: str) -> GenerationRecord | None:
        with self._lock:
            row = self._conn.execute('SELECT record_json FROM generations WHERE session_id = ? AND generation_id = ?',
                                     (session_id, generation_id)).fetchone()
        return None if row is None else GenerationRecord.model_validate_json(row['record_json'])

    @staticmethod
    def _summaries(db: sqlite3.Connection, session_id: str) -> list[GenerationSummary]:
        out = []
        for row in db.execute('SELECT record_json FROM generations WHERE session_id = ? ORDER BY seq', (session_id,)):
            record = GenerationRecord.model_validate_json(row['record_json'])
            out.append(GenerationSummary(generation_id=record.generation_id, parent_generation_id=record.parent_generation_id,
                                         status=record.status,
                                         selected_candidate_id=record.selection.selected_candidate_id if record.selection else None))
        return out

    def list_generation_summaries(self, session_id: str) -> list[GenerationSummary]:
        with self._lock:
            return self._summaries(self._conn, session_id)

    @staticmethod
    def _upsert_job(db: sqlite3.Connection, session_id: str, job: JobRecord) -> None:
        seq = db.execute('SELECT COALESCE(MAX(seq), 0) + 1 FROM jobs WHERE session_id = ?', (session_id,)).fetchone()[0]
        db.execute('INSERT INTO jobs (session_id, job_id, seq, status, job_json) VALUES (?, ?, ?, ?, ?) '
                   'ON CONFLICT (session_id, job_id) DO UPDATE SET status = excluded.status, job_json = excluded.job_json',
                   (session_id, job.job_id, seq, job.status, job.model_dump_json()))

    def save_job(self, session_id: str, job: JobRecord) -> None:
        with self._tx() as db:
            self._session_row(db, session_id)
            self._upsert_job(db, session_id, job)

    def get_job(self, session_id: str, job_id: str) -> JobRecord | None:
        with self._lock:
            row = self._conn.execute('SELECT job_json FROM jobs WHERE session_id = ? AND job_id = ?', (session_id, job_id)).fetchone()
        return None if row is None else JobRecord.model_validate_json(row['job_json'])

    def list_jobs(self, session_id: str, statuses: tuple[str, ...] | None = None) -> list[JobRecord]:
        with self._lock:
            rows = self._conn.execute('SELECT status, job_json FROM jobs WHERE session_id = ? ORDER BY seq', (session_id,)).fetchall()
        return [JobRecord.model_validate_json(r['job_json']) for r in rows if statuses is None or r['status'] in statuses]

    # ------------------------------------------------------------------ engine bookkeeping

    @staticmethod
    def _put_kv(db: sqlite3.Connection, session_id: str, key: str, value: Any) -> None:
        raw = value.model_dump_json() if isinstance(value, BaseModel) else json.dumps(value, sort_keys=True)
        db.execute('INSERT INTO engine_kv (session_id, key, value_json) VALUES (?, ?, ?) '
                   'ON CONFLICT (session_id, key) DO UPDATE SET value_json = excluded.value_json', (session_id, key, raw))

    def put_kv(self, session_id: str, key: str, value: Any) -> None:
        with self._tx() as db:
            self._session_row(db, session_id)
            self._put_kv(db, session_id, key, value)

    def get_kv(self, session_id: str, key: str) -> Any | None:
        """The stored JSON value (parsed), or None."""
        with self._lock:
            row = self._conn.execute('SELECT value_json FROM engine_kv WHERE session_id = ? AND key = ?', (session_id, key)).fetchone()
        return None if row is None else json.loads(row['value_json'])

    # ------------------------------------------------------------------ asset registry

    def register_asset(self, asset_id: str, ext: str, *, sha256: str, byte_size: int, created_at: datetime,
                       session_id: str | None = None) -> None:
        """Register an immutable published file `<asset_dir>/<asset_id>.<ext>`. Re-registering the
        same ID with different content is refused."""
        with self._tx() as db:
            row = db.execute('SELECT sha256, byte_size FROM assets WHERE asset_id = ? AND ext = ?', (asset_id, ext)).fetchone()
            if row is not None:
                if (row['sha256'], row['byte_size']) != (sha256, byte_size):
                    raise StoreError('Assets are immutable; this ID is already registered with other content.')
                return
            db.execute('INSERT INTO assets (asset_id, ext, session_id, sha256, byte_size, created_at) VALUES (?, ?, ?, ?, ?, ?)',
                       (asset_id, ext, session_id, sha256, byte_size, _iso(created_at)))

    def get_asset(self, asset_id: str, ext: str) -> dict | None:
        with self._lock:
            row = self._conn.execute('SELECT asset_id, ext, sha256, byte_size FROM assets WHERE asset_id = ? AND ext = ?',
                                     (asset_id, ext)).fetchone()
        return None if row is None else dict(row)

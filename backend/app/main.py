"""Darwin Engine HTTP API (contract v2): durable sessions, deterministic commands, SSE.

Architecture (single worker, one process):

* `Store` (SQLite) is the only persistence; `EngineRuntime.commit` is the only world commit path.
  Every commit writes state + numbered events (+ receipt) in one transaction, then broadcasts.
* One `asyncio.Lock` per session serialises every commit for that session (commands, settles,
  recovery), so two commits never race.
* Settle scheduler: after each locked operation the runtime asks `rules.next_settle_at(state)` and
  arms one timer task per session (`clock.sleep_until(due)` -> `settle_due`). Commands and snapshot
  reads first "catch up": they commit every due consequence <= now one by one, exactly as the timer
  would have. Tests use `FakeClock` (timers never fire) and call `await runtime.tick()`.
* SSE: subscribe to the broker first, then replay persisted events after the cursor, then stream
  live events, dropping any event ID already sent (no gap, no duplicate).
* Phase 4: `app.engine.Engine` is registered as a commit listener (`CommitInfo`) and owns
  orchestration (Director, Darwin selection, the single build queue, activation, judge tools).
  `create_app(director=..., builder=..., autorun=...)` injects the Director provider and the build
  adapter; `autorun=False` (tests) defers background work until `await app.state.engine.drain()`.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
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
    ClientAssetResult,
    Command,
    CommandReceipt,
    CommandRejection,
    CreateSessionRequest,
    ErrorResponse,
    Evidence,
    GenerationRecord,
    HealthResponse,
    InterventionRequest,
    JobError,
    JobRecord,
    ReplayRequest,
    ReplayResponse,
    SayCommand,
    SetGoalCommand,
    WorldSnapshot,
)
from app.director import DirectorProvider, OpenAIDirector
from app.engine import Engine, EngineError
from app.scenario import initial_state
from app.state import WorldState, to_snapshot
from app.store import (
    CommandIdReused, EventDraft, RevisionConflict, SessionNotFound, Store, body_sha256, committed, rejected, rule_event_drafts,
)

logger = logging.getLogger(__name__)

ASSET_ID = re.compile(r'^[A-Za-z0-9_-]{1,100}$')
ASSET_MEDIA = {'glb': 'model/gltf-binary', 'mp3': 'audio/mpeg'}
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
the runtime), after the HTTP-visible work is done. Keep them quick: spawn a task for model/builder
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

_CLOSE = object()


class TooManySubscribers(Exception):
    pass


class Subscription:
    def __init__(self, session_id: str, queue_size: int):
        self.session_id = session_id
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=queue_size + 1)  # +1 slot for the close sentinel
        self.closed = False


class EventBroker:
    """In-memory fan-out of already-persisted events. Bounded: at most `max_subscribers` per session
    and `queue_size` queued events per subscriber; a subscriber that falls behind is closed and the
    client resumes from its cursor (replayed from SQLite)."""

    def __init__(self, max_subscribers: int, queue_size: int):
        self.max_subscribers = max_subscribers
        self.queue_size = queue_size
        self._subs: dict[str, set[Subscription]] = {}

    def count(self, session_id: str) -> int:
        return len(self._subs.get(session_id, ()))

    def subscribe(self, session_id: str) -> Subscription:
        if self.count(session_id) >= self.max_subscribers:
            raise TooManySubscribers(session_id)
        sub = Subscription(session_id, self.queue_size)
        self._subs.setdefault(session_id, set()).add(sub)
        return sub

    def unsubscribe(self, sub: Subscription) -> None:
        subs = self._subs.get(sub.session_id)
        if subs is not None:
            subs.discard(sub)
            if not subs:
                self._subs.pop(sub.session_id, None)

    def publish(self, session_id: str, events: list) -> None:
        for sub in list(self._subs.get(session_id, ())):
            for event in events:
                if sub.queue.qsize() >= self.queue_size:
                    self._close(sub)
                    break
                sub.queue.put_nowait(event)

    def _close(self, sub: Subscription) -> None:
        sub.closed = True
        while not sub.queue.empty():
            sub.queue.get_nowait()
        sub.queue.put_nowait(_CLOSE)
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
        self.broker = EventBroker(settings.sse_max_subscribers, settings.sse_queue_size)
        self.commit_listeners: list[CommitListener] = []
        self._locks: dict[str, asyncio.Lock] = {}
        self._create_lock = asyncio.Lock()
        self._timers: dict[str, asyncio.Task] = {}
        self._due: dict[str, datetime] = {}

    # -------------------------------------------------- lifecycle

    async def start(self, store: Store) -> None:
        """Startup recovery: sessions reload from SQLite, unfinished jobs are failed as INTERRUPTED
        (never silently completed), and settle timers are re-armed."""
        self.store = store
        for session_id in store.session_ids():
            async with self.lock(session_id):
                infos = self._fail_interrupted_jobs(session_id)
                self._reschedule(session_id)
            await self._notify(infos)

    async def stop(self) -> None:
        timers = list(self._timers.values())
        self._timers.clear()
        self._due.clear()
        for task in timers:
            task.cancel()
        for task in timers:
            try:
                await task
            except BaseException:  # noqa: BLE001 - cancelled or already logged
                pass
        self.broker.close_all()

    def _fail_interrupted_jobs(self, session_id: str) -> list[CommitInfo]:
        jobs = self.store.list_jobs(session_id, ('queued', 'running'))
        if not jobs:
            return []
        now = self.clock.now()
        failed, drafts = [], []
        for job in jobs:
            failed.append(job.model_copy(update={
                'status': 'failed', 'updated_at': now,
                'error': JobError(code='INTERRUPTED', message='The server restarted before this job finished; it was not completed.'),
                # A running build may have left the worker mid-operation: report unknown instead of guessing.
                'worker_state': 'unknown' if job.status == 'running' else job.worker_state,
            }))
            drafts.append(EventDraft('job.updated', {'job_id': job.job_id, 'status': 'failed', 'stage': job.stage},
                                     job_id=job.job_id, generation_id=job.generation_id))
        state = self.store.load_state(session_id)
        return [self.commit(session_id, state, None, drafts, reason='recovery', now=now, jobs=failed)]

    # -------------------------------------------------- helpers

    def lock(self, session_id: str) -> asyncio.Lock:
        lock = self._locks.get(session_id)
        if lock is None:
            lock = self._locks[session_id] = asyncio.Lock()
        return lock

    def require_session(self, session_id: str) -> None:
        if not self.store.has_session(session_id):
            api_error(404, 'SESSION_NOT_FOUND', 'Unknown session ID.')

    def commit(self, session_id: str, before: WorldState, new_state: WorldState | Callable[[int], WorldState] | None,
               drafts: list[EventDraft], *, reason: str, now: datetime, command=None, body_hash: str | None = None,
               receipt: CommandReceipt | None = None, jobs=(), generations=(), kv=()) -> CommitInfo:
        """The single world commit path. The caller must hold `self.lock(session_id)`.
        Persists (state, events, milestones, receipt, jobs, generations, engine kv) atomically, then broadcasts."""
        record = (command.command_id, body_hash, receipt) if command is not None and receipt is not None else None
        result = self.store.commit(session_id, before.revision, new_state, drafts, timestamp=now, command=record,
                                   jobs=list(jobs), generations=list(generations), kv=list(kv))
        self.broker.publish(session_id, result.events)  # persisted first, then broadcast
        state = new_state if isinstance(new_state, WorldState) else self.store.load_state(session_id)
        return CommitInfo(session_id, reason, result.events, result.milestone_ids, state, command, receipt)

    async def run_locked(self, session_id: str, fn: Callable[[WorldState, datetime], tuple[Any, list[CommitInfo]]], *,
                         catch_up: bool = True) -> Any:
        """Run `fn(state, now)` under the session lock, after committing everything due (unless
        `catch_up=False`, used by startup recovery). `fn` returns (result, commit_infos); every commit is
        notified to listeners after the lock is released. Exceptions from `fn` propagate (commits
        already made are still notified)."""
        self.require_session(session_id)
        infos: list[CommitInfo] = []
        try:
            async with self.lock(session_id):
                now = self.clock.now()
                if catch_up:
                    infos += self._catch_up(session_id, now)
                result, made = fn(self.store.load_state(session_id), now)
                infos += made
                self._reschedule(session_id)
                return result
        finally:
            await self._notify(infos)

    async def _notify(self, infos: list[CommitInfo]) -> None:
        for info in infos:
            for listener in list(self.commit_listeners):
                try:
                    await listener(info)
                except Exception:  # noqa: BLE001 - listeners never undo commits
                    logger.exception('commit listener failed session=%s reason=%s', info.session_id, info.reason)

    # -------------------------------------------------- settle scheduler

    def _catch_up(self, session_id: str, now: datetime) -> list[CommitInfo]:
        """Commit each settled consequence due at or before `now`, one commit per due tick."""
        infos = []
        for _ in range(MAX_CATCH_UP_COMMITS):
            state = self.store.load_state(session_id)
            due = rules.next_settle_at(state)
            if due is None or due > now:
                return infos
            result = rules.advance(state, due)
            if not (result.world_changed or result.movement_changed or result.outcomes):
                logger.error('settle made no progress session=%s due=%s', session_id, due.isoformat())
                return infos
            infos.append(self.commit(session_id, state, result.state, settle_event_drafts(state, result), reason='settle', now=now))
        logger.error('settle catch-up bound reached session=%s', session_id)
        return infos

    def _reschedule(self, session_id: str) -> None:
        """Arm (or clear) this session's single timer at rules.next_settle_at. Caller holds the lock."""
        due = rules.next_settle_at(self.store.load_state(session_id))
        current = self._timers.get(session_id)
        if (due is not None and self._due.get(session_id) == due and current is not None
                and not current.done() and current is not asyncio.current_task()):
            return  # already armed for this time
        old = self._timers.pop(session_id, None)
        if old is not None and old is not asyncio.current_task():
            old.cancel()
        self._due.pop(session_id, None)
        if due is not None:
            self._due[session_id] = due
            self._timers[session_id] = asyncio.create_task(self._timer(session_id, due), name=f'settle:{session_id}')

    async def _timer(self, session_id: str, due: datetime) -> None:
        await self.clock.sleep_until(due)
        try:
            await self.settle_due(session_id)
        except Exception:  # noqa: BLE001
            logger.exception('settle failed session=%s', session_id)

    async def settle_due(self, session_id: str) -> list[CommitInfo]:
        """Commit everything due by clock.now() for one session and re-arm its timer."""
        async with self.lock(session_id):
            infos = self._catch_up(session_id, self.clock.now())
            self._reschedule(session_id)
        await self._notify(infos)
        return infos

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
            found = self.store.find_session_by_create_command(body.command_id)
            if found is not None:
                session_id, created = found[0], False
                if found[1] != body_hash:
                    api_error(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
            else:
                state = initial_state(self.ids('s'), self.ids('b'), self.clock.now())
                try:
                    session_id, created = self.store.create_session(body.command_id, body_hash, state)
                except CommandIdReused:
                    api_error(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
        if created:
            await self._notify([CommitInfo(session_id, 'session_created', [], [], self.store.load_state(session_id))])
        return await self.snapshot(session_id)

    async def snapshot(self, session_id: str) -> WorldSnapshot:
        """Commit anything due, then read state + cursor + jobs + generations in one transaction."""
        self.require_session(session_id)
        now = self.clock.now()
        async with self.lock(session_id):
            infos = self._catch_up(session_id, now)
            self._reschedule(session_id)
            read = self.store.snapshot_with_cursor(session_id, max_jobs=self.settings.max_snapshot_jobs)
        await self._notify(infos)
        state = read.state
        view = rules.advance(state, now)  # presentation: integrate motion to now (nothing is due yet)
        if not view.world_changed and not view.outcomes:
            state = view.state
        return to_snapshot(state, last_event_id=read.last_event_id, jobs=read.jobs, generation_summaries=read.generation_summaries)

    # -------------------------------------------------- commands

    async def handle_command(self, session_id: str, cmd) -> CommandReceipt:
        self.require_session(session_id)
        body_hash = body_sha256(cmd)
        infos: list[CommitInfo] = []
        try:
            async with self.lock(session_id):
                prior = self.store.get_receipt(session_id, cmd.command_id)
                if prior is not None:  # dedupe before any revision/input checks; no new effect
                    if prior[0] != body_hash:
                        api_error(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
                    return prior[1].model_copy(update={'status': 'duplicate'})
                now = self.clock.now()
                infos += self._catch_up(session_id, now)
                state = self.store.load_state(session_id)
                if isinstance(cmd, (SetGoalCommand, SayCommand)):
                    info = self._world_command(session_id, state, cmd, body_hash, now)
                else:
                    info = self._input_command(session_id, state, cmd, body_hash, now)
                infos.append(info)
                self._reschedule(session_id)
                return info.receipt
        finally:
            await self._notify(infos)

    def _input_command(self, session_id: str, state: WorldState, cmd, body_hash: str, now: datetime) -> CommitInfo:
        result = rules.apply_command(state, cmd, now)
        new = result.state
        if result.accepted:
            lead = [committed(cmd.command_id)] if (result.outcomes or result.world_changed) else []
        else:
            lead = [rejected(cmd.command_id, result.rejection)]
        receipt = CommandReceipt(command_id=cmd.command_id, status='accepted' if result.accepted else 'rejected', job_id=None,
                                 revision=new.revision, movement_seq=new.movement_seq, movement=new.movement,
                                 rejection=None if result.accepted else result.rejection)
        return self.commit(session_id, state, new, rule_event_drafts(result, cmd.command_id, lead), reason='command', now=now,
                           command=cmd, body_hash=body_hash, receipt=receipt)

    def _world_command(self, session_id: str, state: WorldState, cmd, body_hash: str, now: datetime) -> CommitInfo:
        if cmd.expected_revision != state.revision:
            api_error(409, 'STALE_REVISION', 'Refresh the world snapshot.', retryable=True, current_revision=state.revision)

        def receipt_for(s: WorldState, rejection: CommandRejection | None = None) -> CommandReceipt:
            return CommandReceipt(command_id=cmd.command_id, status='rejected' if rejection else 'accepted', job_id=None,
                                  revision=s.revision, movement_seq=s.movement_seq, movement=s.movement, rejection=rejection)

        if isinstance(cmd, SayCommand):
            if cmd.payload.entity_id not in {e.entity_id for e in state.entities}:
                rejection = CommandRejection(code='INVALID_TARGET', message=f'Unknown entity {cmd.payload.entity_id}.')
                return self.commit(session_id, state, state, [rejected(cmd.command_id, rejection)], reason='command', now=now,
                                   command=cmd, body_hash=body_hash, receipt=receipt_for(state, rejection))
            # Recorded (receipt + command.committed) with no world effect; NPC dialogue comes in Phase 4.
            return self.commit(session_id, state, state, [committed(cmd.command_id)], reason='command', now=now,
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
        receipt = CommandReceipt(command_id=cmd.command_id, status='accepted', job_id=None, revision=new_revision,
                                 movement_seq=state.movement_seq, movement=state.movement, rejection=None)
        return self.commit(session_id, state, with_goal, drafts, reason='command', now=now, command=cmd, body_hash=body_hash,
                           receipt=receipt)

    # -------------------------------------------------- SSE

    async def stream(self, session_id: str, after: int,
                     is_disconnected: Callable[[], Awaitable[bool]] | None = None) -> AsyncIterator[str]:
        """Replay persisted events after `after`, then live events. Subscribes BEFORE reading the
        backlog and drops event IDs already sent, so nothing is lost or duplicated in between.
        Ends when the client disconnects (checked at each heartbeat) or the broker closes it."""
        sub = self.broker.subscribe(session_id)
        try:
            last = after
            while True:
                page = self.store.events_after(session_id, last, BACKLOG_PAGE)
                for event in page:
                    yield sse_frame(event)
                    last = event.event_id
                if len(page) < BACKLOG_PAGE:
                    break
            while True:
                try:
                    item = await asyncio.wait_for(sub.queue.get(), timeout=self.settings.sse_heartbeat_s)
                except TimeoutError:
                    if is_disconnected is not None and await is_disconnected():
                        return
                    yield ': heartbeat\n\n'
                    continue
                if item is _CLOSE:
                    return
                if item.event_id <= last:
                    continue
                if item.event_id > last + 1:  # defensive: fill any gap from the store
                    for event in self.store.events_after(session_id, last, item.event_id - last - 1):
                        yield sse_frame(event)
                        last = event.event_id
                yield sse_frame(item)
                last = item.event_id
        finally:
            self.broker.unsubscribe(sub)


# ---------------------------------------------------------------------- app

def create_app(*, clock: Clock | None = None, settings: Settings | None = None, director: DirectorProvider | None = None,
               builder: Callable | None = None, autorun: bool = True,
               id_factory: Callable[[str], str] = default_ids) -> FastAPI:
    """`director`: defaults to OpenAIDirector.from_env(). `builder`: an async
    `build_asset(request, emit_progress) -> BuildResult`; defaults to Member 3's adapter, reported
    as `not_configured` in health while that default is used. `autorun=False` defers engine/build work
    until `await app.state.engine.drain()` (deterministic tests)."""
    from builder import build_asset as default_builder

    settings = settings or Settings.from_env()
    clock = clock or SystemClock()
    director = director or OpenAIDirector.from_env()
    runtime = EngineRuntime(settings=settings, clock=clock, id_factory=id_factory)
    engine = Engine(runtime, director=director, builder=builder or default_builder, settings=settings, autorun=autorun,
                    builder_configured=builder is not None and builder is not default_builder)
    runtime.commit_listeners.append(engine.on_commit)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.ensure_dirs()
        store = Store(settings.db_path)
        try:
            await runtime.start(store)
            await engine.start()
            yield
        finally:
            await engine.stop()
            await runtime.stop()
            store.close()

    app = FastAPI(
        title='Darwin Engine API',
        version='2.0.0',
        description='Authoritative Darwin Engine backend (contract v2 draft): durable sessions, deterministic commands and SSE.',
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
    app.state.builder_queue = engine.queue
    app.state.commit_listeners = runtime.commit_listeners  # the engine is registered first

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {
            'code': 'HTTP_ERROR', 'message': str(exc.detail), 'retryable': False,
        }
        return JSONResponse({'error': detail}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError):
        # Do not echo raw request bodies, which may contain private player input.
        return JSONResponse({'error': {'code': 'INVALID_REQUEST', 'message': 'Request does not match contract v2.', 'retryable': False}}, status_code=422)

    @app.exception_handler(SessionNotFound)
    async def missing_session(_request: Request, _exc: SessionNotFound):
        return JSONResponse({'error': {'code': 'SESSION_NOT_FOUND', 'message': 'Unknown session ID.', 'retryable': False}}, status_code=404)

    @app.exception_handler(EngineError)
    async def engine_error(_request: Request, exc: EngineError):
        detail: dict[str, Any] = {'code': exc.code, 'message': exc.message, 'retryable': exc.retryable}
        if exc.current_revision is not None:
            detail['current_revision'] = exc.current_revision
        return JSONResponse({'error': detail}, status_code=exc.status)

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
        builder_status = engine.builder_status
        status = 'degraded' if builder_status == 'unknown' else ('mock' if fake else 'ok')
        return {'status': status, 'contract_version': 2, 'builder_status': builder_status,
                'demo_tools_enabled': app.state.demo_tools_enabled, 'director_status': 'configured' if fake else raw}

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
        runtime.require_session(session_id)
        record = runtime.store.get_generation(session_id, generation_id)
        if record is None:
            api_error(404, 'GENERATION_NOT_FOUND', 'Unknown generation ID.')
        return record

    @app.get('/api/v1/sessions/{session_id}/jobs/{job_id}', response_model=JobRecord)
    async def job(session_id: str, job_id: str):
        runtime.require_session(session_id)
        record = runtime.store.get_job(session_id, job_id)
        if record is None:
            api_error(404, 'JOB_NOT_FOUND', 'Unknown job ID.')
        return record

    @app.post('/api/v1/sessions/{session_id}/jobs/{job_id}/client-result', response_model=CommandReceipt, status_code=202)
    async def client_result(session_id: str, job_id: str, body: ClientAssetResult):
        """Browser load acknowledgement. Necessary but not sufficient: `loaded` activates only after the
        backend revalidates the plan against the latest state. Idempotent by command_id."""
        runtime.require_session(session_id)
        if runtime.store.get_job(session_id, job_id) is None:
            api_error(404, 'JOB_NOT_FOUND', 'Unknown job ID.')
        return await engine.client_result(session_id, job_id, body)

    @app.post('/api/v1/sessions/{session_id}/interventions', response_model=CommandReceipt, status_code=202,
              dependencies=[Depends(require_demo_tools)])
    async def intervention(session_id: str, body: InterventionRequest):
        """Judge/debug fact change (allowlist: dragon.can_hear). Revalidates the pending generation."""
        runtime.require_session(session_id)
        return await engine.intervene(session_id, body)

    @app.post('/api/v1/sessions/{session_id}/replays', response_model=ReplayResponse, status_code=201,
              dependencies=[Depends(require_demo_tools)])
    async def replay(session_id: str, body: ReplayRequest):
        """Labelled replay in a NEW session from the generation's pre-selection snapshot."""
        runtime.require_session(session_id)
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
        runtime.require_session(session_id)
        if last_event_id is not None:
            if not last_event_id.isascii() or not last_event_id.isdigit() or len(last_event_id) > 18:
                api_error(422, 'INVALID_CURSOR', 'Last-Event-ID must be a nonnegative integer.')
            after = max(after, int(last_event_id))
        if after > runtime.store.last_event_id(session_id):
            api_error(409, 'SNAPSHOT_REQUIRED', 'Event cursor is unavailable; reload the snapshot.', True)
        if runtime.broker.count(session_id) >= settings.sse_max_subscribers:
            api_error(429, 'TOO_MANY_STREAMS', 'Too many event streams are open for this session.', True)
        return StreamingResponse(runtime.stream(session_id, after, request.is_disconnected), media_type='text/event-stream',
                                 headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

    def asset_file(asset_id: str, ext: Literal['glb', 'mp3']):
        """Serve only registered, immutable files by ID; a request never chooses a filesystem path."""
        if not ASSET_ID.fullmatch(asset_id):
            api_error(404, 'ASSET_NOT_FOUND', 'Unknown asset ID.')
        record = runtime.store.get_asset(asset_id, ext)
        root = settings.asset_dir.resolve()
        path = settings.asset_dir / f'{asset_id}.{ext}'
        if record is None or path.is_symlink() or not path.is_file() or path.resolve().parent != root:
            api_error(404, 'ASSET_NOT_FOUND', 'Unknown asset ID.')
        data = path.read_bytes()
        if len(data) != record['byte_size'] or hashlib.sha256(data).hexdigest() != record['sha256']:
            logger.error('asset content changed after registration asset=%s.%s', asset_id, ext)
            api_error(404, 'ASSET_NOT_FOUND', 'Unknown asset ID.')
        return FileResponse(path, media_type=ASSET_MEDIA[ext], headers={'Cache-Control': 'public, max-age=31536000, immutable'})

    @app.get('/assets/{asset_id}.glb')
    async def asset(asset_id: str):
        return asset_file(asset_id, 'glb')

    @app.get('/assets/{audio_id}.mp3')
    async def audio(audio_id: str):
        return asset_file(audio_id, 'mp3')

    return app


app = create_app()

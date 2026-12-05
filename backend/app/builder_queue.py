"""The single serial build consumer (Phase 4). Exactly one per app; one Blender operation at a time.

Lifecycle of one queued build (all persistence happens in the engine hooks, under the session lock):

    enqueue -> hooks.job_starting (skip unless the job is still queued and wanted)
            -> builder(request, progress)  raced against the deadline
               progress   -> hooks.job_progress (real stages only)
               returns    -> hooks.job_succeeded / hooks.job_failed(BuilderError.failure)
               deadline   -> hooks.job_failed(BUILD_TIMEOUT, worker_state=unknown); the call is NOT
                             cancelled (a timeout does not prove Blender stopped). The queue is blocked
                             until that call actually returns (-> hooks.job_late) or `reset()`.

Worker state: idle -> busy -> idle | unknown. `unknown` (timeout, BuilderError with
worker_state=unknown, or an unexpected adapter exception) blocks every further build until the
in-flight call returns with a known state or an operator calls `reset()` after confirming Blender
stopped. Restarting the server also starts the worker idle (in-flight jobs are marked INTERRUPTED).

Scheduling is injected (`spawn`): production spawns asyncio tasks; tests run the same work
deterministically through `Engine.drain()`. The deadline wait is `deadline_sleep(when)` (the clock's
`sleep_until` by default) so tests can expire a deadline without waiting.
"""
from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal, Protocol

from app.contracts import BuildFailure, BuildProgress, BuildRequest, BuildResult

logger = logging.getLogger(__name__)

Builder = Callable[[BuildRequest, Callable[[BuildProgress], Awaitable[None]]], Awaitable[BuildResult]]
WorkerState = Literal['idle', 'busy', 'unknown']


@dataclass(frozen=True)
class QueuedBuild:
    session_id: str
    job_id: str
    request: BuildRequest


Outcome = tuple[Literal['ok'], BuildResult] | tuple[Literal['error'], BuildFailure]


class QueueHooks(Protocol):
    async def job_starting(self, item: QueuedBuild) -> bool: ...

    async def job_progress(self, item: QueuedBuild, progress: BuildProgress) -> None: ...

    async def job_succeeded(self, item: QueuedBuild, result: BuildResult) -> None: ...

    async def job_failed(self, item: QueuedBuild, failure: BuildFailure) -> None: ...

    async def job_late(self, item: QueuedBuild, outcome: Outcome) -> None: ...


def _builder_error_type():
    try:
        from builder import BuilderError
    except ImportError:  # pragma: no cover - the adapter package ships with the backend
        return ()
    return BuilderError


class BuilderQueue:
    def __init__(self, builder: Builder, *, hooks: QueueHooks, clock, spawn: Callable[[Callable[[], Awaitable[Any]]], None],
                 deadline_sleep: Callable[[datetime], Awaitable[None]] | None = None):
        self.builder = builder
        self.hooks = hooks
        self.clock = clock
        self.spawn = spawn
        self.deadline_sleep = deadline_sleep or clock.sleep_until
        self.worker_state: WorkerState = 'idle'
        self.paused = False  # operator hold: queued jobs wait (e.g. while Blender is being restarted)
        self._pending: deque[QueuedBuild] = deque()
        self._lock = asyncio.Lock()
        self._current: QueuedBuild | None = None
        self._timed_out = False
        self._orphan: tuple[QueuedBuild, asyncio.Task] | None = None  # timed-out call still running
        self._BuilderError = _builder_error_type()

    # ------------------------------------------------------------------ public

    @property
    def blocked(self) -> bool:
        return self.worker_state == 'unknown'

    @property
    def pending_job_ids(self) -> list[str]:
        return [item.job_id for item in self._pending]

    def enqueue(self, item: QueuedBuild) -> None:
        if item.job_id in self.pending_job_ids or (self._current is not None and self._current.job_id == item.job_id):
            return
        self._pending.append(item)
        self.spawn(self.pump)

    def has_work(self) -> bool:
        """True when `pump()` would make progress now (used by Engine.drain)."""
        if self._lock.locked():
            return False
        if self._orphan is not None and self._orphan[1].done():
            return True
        return bool(self._pending) and not self.blocked and not self.paused

    def hold(self) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False
        self.spawn(self.pump)

    def reset(self) -> None:
        """Operator reset after confirming the builder stopped: clear the unknown gate. A still-running
        timed-out call is not cancelled; its eventual result is recorded as late and never activates."""
        if self.worker_state == 'unknown':
            logger.warning('builder.reset worker_state unknown -> idle (operator confirmed)')
            self.worker_state = 'idle'
        self.spawn(self.pump)

    async def wait_orphan(self) -> None:
        """Test/ops helper: wait until a timed-out builder call has actually returned."""
        if self._orphan is not None:
            await asyncio.wait({self._orphan[1]})

    async def pump(self) -> bool:
        """Run queued builds one at a time until the queue is empty or blocked. Returns True if it did anything."""
        if self._lock.locked():
            return False  # the running pump loop re-checks the queue before it exits (no await in between)
        did = False
        async with self._lock:
            while True:
                if self._orphan is not None and self._orphan[1].done():
                    await self._settle_orphan()
                    did = True
                    continue
                if self.blocked or self.paused or not self._pending:
                    return did
                item = self._pending.popleft()
                did = True
                await self._run_one(item)

    async def stop(self) -> None:
        self._pending.clear()

    # ------------------------------------------------------------------ internals

    async def _call(self, item: QueuedBuild) -> Outcome:
        async def progress(update: BuildProgress) -> None:
            if self._current is item and not self._timed_out:
                try:
                    await self.hooks.job_progress(item, update)
                except Exception:  # noqa: BLE001 - never fail a build because progress could not be recorded
                    logger.exception('builder.progress_failed job=%s', item.job_id)

        try:
            return 'ok', await self.builder(item.request, progress)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001
            if self._BuilderError and isinstance(error, self._BuilderError):
                return 'error', error.failure
            logger.exception('builder.crashed job=%s', item.job_id)
            # The adapter failed unexpectedly: Blender's state cannot be known.
            return 'error', BuildFailure(code='BUILDER_CRASHED', message='The builder adapter failed unexpectedly; worker state is unknown.',
                                         worker_state='unknown')

    async def _run_one(self, item: QueuedBuild) -> None:
        if not await self.hooks.job_starting(item):
            return
        self._current, self._timed_out = item, False
        self.worker_state = 'busy'
        call = asyncio.create_task(self._call(item), name=f'build:{item.job_id}')
        deadline = self.clock.now() + timedelta(seconds=item.request.deadline_seconds)
        timer = asyncio.create_task(self.deadline_sleep(deadline), name=f'build-deadline:{item.job_id}')
        try:
            done, _ = await asyncio.wait({call, timer}, return_when=asyncio.FIRST_COMPLETED)
        except asyncio.CancelledError:
            timer.cancel()
            raise
        if call in done:
            timer.cancel()
            self._current = None
            kind, value = call.result()
            if kind == 'ok':
                self.worker_state = 'idle'
                await self._hook(self.hooks.job_succeeded, item, value)
            else:
                self.worker_state = 'unknown' if value.worker_state == 'unknown' else 'idle'
                await self._hook(self.hooks.job_failed, item, value)
            return
        # Deadline first: report honestly, keep the call running, block the queue.
        self._timed_out = True
        self._current = None
        self.worker_state = 'unknown'
        self._orphan = (item, call)
        call.add_done_callback(lambda _task: self.spawn(self.pump))
        await self.hooks.job_failed(item, BuildFailure(
            code='BUILD_TIMEOUT',
            message=f'No build result within {item.request.deadline_seconds} s. The builder may still be running; '
                    'further builds are blocked until it returns or an operator resets it.',
            worker_state='unknown'))

    @staticmethod
    async def _hook(hook, item: QueuedBuild, value) -> None:
        """Persisting an outcome must not kill the consumer loop; a failure is logged and the job keeps
        its last persisted status (restart recovery marks it INTERRUPTED)."""
        try:
            await hook(item, value)
        except Exception:  # noqa: BLE001
            logger.exception('builder.hook_failed hook=%s job=%s', getattr(hook, '__name__', hook), item.job_id)

    async def _settle_orphan(self) -> None:
        item, call = self._orphan
        self._orphan = None
        try:
            outcome = call.result()
        except BaseException:  # noqa: BLE001 - cancelled at shutdown
            outcome = 'error', BuildFailure(code='BUILDER_CRASHED', message='The timed-out builder call ended abnormally.',
                                            worker_state='unknown')
        if self.worker_state == 'unknown':
            known = not (outcome[0] == 'error' and outcome[1].worker_state == 'unknown')
            self.worker_state = 'idle' if known else 'unknown'
        await self._hook(self.hooks.job_late, item, outcome)

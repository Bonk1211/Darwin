"""Injectable clocks. Every time-dependent part of the app reads `clock.now()` (aware UTC).

`SystemClock` is wall time. `FakeClock` only moves when a test calls `advance`/`set`, and its
`sleep_until` never wakes on its own: tests drive the settle scheduler explicitly with
`await app.state.engine_runtime.tick()` (no sleeps, fully deterministic).
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Protocol


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError('Clock times must be aware UTC datetimes.')
    return value.astimezone(timezone.utc)


class Clock(Protocol):
    def now(self) -> datetime: ...

    async def sleep_until(self, when: datetime) -> None: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)

    async def sleep_until(self, when: datetime) -> None:
        delay = (when - self.now()).total_seconds()
        if delay > 0:
            await asyncio.sleep(delay)


class FakeClock:
    """Manual clock for tests. Thread-safe enough for TestClient use (assignments only)."""

    def __init__(self, start: datetime | None = None):
        self._now = _utc(start or datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc))

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> datetime:
        if seconds < 0:
            raise ValueError('FakeClock cannot go backwards.')
        self._now = self._now + timedelta(microseconds=round(seconds * 1_000_000))
        return self._now

    def set(self, when: datetime) -> datetime:
        when = _utc(when)
        if when < self._now:
            raise ValueError('FakeClock cannot go backwards.')
        self._now = when
        return self._now

    async def sleep_until(self, when: datetime) -> None:
        # Never wakes by itself; the task is cancelled on reschedule/shutdown. Tests call tick().
        await asyncio.Event().wait()

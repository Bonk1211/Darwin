"""Shared fixtures for API tests: temp SQLite DB, FakeClock, deterministic IDs, no real Director.

Apps are built with `autorun=False`: engine work (Director calls) waits until a test calls
`api.drain()`, so event order is deterministic and tests never sleep. Contract v3 has no builder:
a test plays the browser by posting scene readiness (`Api.scene_result`)."""
import itertools
from dataclasses import dataclass, field

import pytest
from fastapi.testclient import TestClient

from app.clock import FakeClock
from app.config import Settings
from app.director import OpenAIDirector
from app.main import create_app


def counter_ids():
    counter = itertools.count(1)
    return lambda prefix: f'{prefix}_{next(counter)}'


def build_app(settings: Settings, clock: FakeClock, director=None):
    return create_app(clock=clock, settings=settings, id_factory=counter_ids(), autorun=False,
                      director=director or OpenAIDirector(api_key=None, model=None))


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(db_path=tmp_path / 'runtime' / 'darwin.sqlite3', demo_tools_enabled=False, sse_heartbeat_s=0.05)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@dataclass
class Api:
    """Thin driver over TestClient: one session, auto-increasing input_seq, deterministic settling."""
    client: TestClient
    clock: FakeClock
    sid: str | None = None
    seq: int = 0
    n: int = 0
    receipts: list = field(default_factory=list)

    @property
    def app(self):
        return self.client.app

    @property
    def runtime(self):
        return self.client.app.state.engine_runtime

    @property
    def store(self):
        return self.runtime.store

    @property
    def base(self) -> str:
        return f'/api/v1/sessions/{self.sid}'

    def run(self, fn, *args):
        """Run an async callable on the app's event loop."""
        return self.client.portal.call(fn, *args)

    def create(self, command_id: str = 'cmd_create') -> dict:
        response = self.client.post('/api/v1/sessions', json={'command_id': command_id, 'seed': 'dragon_demo'})
        assert response.status_code == 201, response.text
        self.sid = response.json()['session_id']
        self.seq = response.json()['last_input_seq']
        return response.json()

    def snapshot(self) -> dict:
        response = self.client.get(self.base)
        assert response.status_code == 200, response.text
        return response.json()

    def post(self, body: dict):
        return self.client.post(f'{self.base}/commands', json=body)

    def send(self, cmd_type: str, payload: dict, *, command_id: str | None = None, seq: int | None = None) -> dict:
        if seq is None:
            self.seq += 1
            seq = self.seq
        self.n += 1
        body = {'command_id': command_id or f'cmd_{self.n}', 'input_seq': seq, 'type': cmd_type, 'payload': payload}
        response = self.post(body)
        assert response.status_code == 202, response.text
        self.receipts.append(response.json())
        return response.json()

    def move_to(self, destination, **kw) -> dict:
        return self.send('move_to', {'destination': list(destination)}, **kw)

    def move_input(self, direction, **kw) -> dict:
        return self.send('move_input', {'direction': list(direction)}, **kw)

    def interact(self, entity_id: str, interaction_id: str, approach: bool = True, **kw) -> dict:
        return self.send('interact', {'entity_id': entity_id, 'interaction_id': interaction_id, 'approach': approach}, **kw)

    def world(self, cmd_type: str, payload: dict, expected_revision: int, command_id: str | None = None):
        self.n += 1
        return self.post({'command_id': command_id or f'cmd_{self.n}', 'expected_revision': expected_revision,
                          'type': cmd_type, 'payload': payload})

    def wait(self, seconds: float) -> None:
        self.clock.advance(seconds)
        self.run(self.runtime.tick)

    def settle(self) -> None:
        """Advance the fake clock to each scheduled settle time until motion stops."""
        for _ in range(10_000):
            due = self.runtime.next_due(self.sid)
            if due is None:
                return
            self.clock.set(max(self.clock.now(), due))
            self.run(self.runtime.tick)
        raise AssertionError('motion never settled')

    @property
    def engine(self):
        return self.client.app.state.engine

    def drain(self) -> None:
        """Run all deferred engine work (Director calls, late proposals) to quiescence."""
        self.run(self.engine.drain)

    def scene_result(self, scene_id: str, generation_id: str, *, status: str = 'ready', command_id: str = 'cmd_ready',
                     client_id: str = 'client_1', error_code: str | None = None):
        """The browser's readiness callback for a prepared scene (the test plays the Three.js client)."""
        if status == 'failed' and error_code is None:
            error_code = 'RENDER_FAILED'
        body = {'command_id': command_id, 'client_id': client_id, 'generation_id': generation_id, 'status': status,
                'error_code': error_code}
        return self.client.post(f'{self.base}/scenes/{scene_id}/client-result', json=body)

    def events(self, after: int = 0) -> list[dict]:
        return [event.model_dump(mode='json') for event in self.store.events_after(self.sid, after, 10_000)]


@pytest.fixture
def api(settings, clock):
    with TestClient(build_app(settings, clock)) as client:
        yield Api(client=client, clock=clock)

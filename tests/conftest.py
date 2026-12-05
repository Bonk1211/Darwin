"""Shared fixtures for API tests: temp SQLite DB, FakeClock, deterministic IDs, no real Director or Blender.

Apps are built with `autorun=False`: engine work (Director calls, builds) waits until a test calls
`api.drain()`, so event order is deterministic and tests never sleep."""
import asyncio
import itertools
import json
import struct
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.clock import FakeClock
from app.config import Settings
from app.contracts import BuildFailure, BuildProgress, BuildRequest, BuildResult
from app.director import OpenAIDirector
from app.main import create_app


def counter_ids():
    counter = itertools.count(1)
    return lambda prefix: f'{prefix}_{next(counter)}'


def build_app(settings: Settings, clock: FakeClock, director=None, builder=None):
    return create_app(clock=clock, settings=settings, id_factory=counter_ids(), autorun=False, builder=builder,
                      director=director or OpenAIDirector(api_key=None, model=None))


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(db_path=tmp_path / 'runtime' / 'darwin.sqlite3', asset_dir=tmp_path / 'runtime' / 'assets',
                    build_dir=tmp_path / 'runtime' / 'builds', demo_tools_enabled=False, sse_heartbeat_s=0.05)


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
        """Run all deferred engine/build work (Director calls, builds, late results) to quiescence."""
        self.run(self.engine.drain)

    def events(self, after: int = 0) -> list[dict]:
        return [event.model_dump(mode='json') for event in self.store.events_after(self.sid, after, 10_000)]


@pytest.fixture
def api(settings, clock):
    with TestClient(build_app(settings, clock)) as client:
        yield Api(client=client, clock=clock)


# ---------------------------------------------------------------------------- fake builder (tests only)

def glb_bytes(size: tuple[float, float, float] = (3.0, 0.4, 3.0)) -> bytes:
    """A minimal valid glTF 2.0 binary: one triangle mesh spanning `size` (x, y, z) around the origin."""
    x, y, z = (v / 2 for v in size)
    positions = struct.pack('<9f', -x, -y, -z, x, -y, -z, x, y, z)
    document = {
        'asset': {'version': '2.0', 'generator': 'darwin-tests'},
        'buffers': [{'byteLength': len(positions)}],
        'bufferViews': [{'buffer': 0, 'byteOffset': 0, 'byteLength': len(positions)}],
        'accessors': [{'bufferView': 0, 'componentType': 5126, 'count': 3, 'type': 'VEC3',
                       'min': [-x, -y, -z], 'max': [x, y, z]}],
        'meshes': [{'primitives': [{'attributes': {'POSITION': 0}}]}],
        'nodes': [{'mesh': 0}], 'scenes': [{'nodes': [0]}], 'scene': 0,
    }
    raw = json.dumps(document, separators=(',', ':')).encode()
    raw += b' ' * (-len(raw) % 4)
    binary = positions + b'\0' * (-len(positions) % 4)
    total = 12 + 8 + len(raw) + 8 + len(binary)
    return (b'glTF' + struct.pack('<II', 2, total) + struct.pack('<II', len(raw), 0x4E4F534A) + raw
            + struct.pack('<II', len(binary), 0x004E4942) + binary)


def check_glb(data: bytes) -> None:
    magic, version, length = data[:4], *struct.unpack_from('<II', data, 4)
    assert (magic, version, length) == (b'glTF', 2, len(data))


class DeadlineSwitch:
    """Injected as BuilderQueue.deadline_sleep: a deadline expires only when a test fires it."""

    def __init__(self):
        self.armed = 0
        self.waiters: list[asyncio.Event] = []

    async def __call__(self, when) -> None:
        if self.armed:
            self.armed -= 1
            return
        event = asyncio.Event()
        self.waiters.append(event)
        await event.wait()

    def fire(self) -> None:
        live = [e for e in self.waiters if not e.is_set()]
        if live:
            live[0].set()
        else:
            self.armed += 1


class FakeBuilder:
    """Scripted stand-in for Member 3's adapter (FAKE: never a real Blender build).

    Modes per call (popped from `script`, default 'ok'):
      'ok'      emit modeling/exporting/checking, write a valid GLB inside the job dir, return its result;
      'hold'    like ok, but wait for `release` first (an in-flight build the test controls);
      'timeout' fire the deadline switch, then wait for `release` (Blender hangs past the deadline);
      'unknown' raise BuilderError(worker_state='unknown'); 'idle_error' raise BuilderError(worker_state='idle');
      callable  mutate(result, path) -> result for invalid-output tests.
    """

    def __init__(self, build_dir: Path, script=(), switch: DeadlineSwitch | None = None):
        self.build_dir = build_dir
        self.script = list(script)
        self.switch = switch
        self.requests: list[BuildRequest] = []
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.finished: list[str] = []

    async def __call__(self, request: BuildRequest, emit_progress) -> BuildResult:
        from builder import BuilderError
        self.requests.append(request)
        mode = self.script.pop(0) if self.script else 'ok'
        self.started.set()
        if mode == 'timeout':
            self.switch.fire()
            await self.release.wait()
        if mode in ('unknown', 'idle_error'):
            state = 'unknown' if mode == 'unknown' else 'idle'
            raise BuilderError(BuildFailure(code='BLENDER_DISCONNECTED', message='Fake: MCP connection lost mid-build.', worker_state=state))
        if mode == 'hold':
            await self.release.wait()
        for stage in ('modeling', 'exporting', 'checking'):
            await emit_progress(BuildProgress(stage=stage, message=f'Fake builder {stage}.'))
        length, height, width = request.spec.dimensions_m
        data = glb_bytes((length, height, width))
        job_dir = self.build_dir / request.job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        path = job_dir / f'{request.asset_id}.glb'
        path.write_bytes(data)
        result = BuildResult(job_id=request.job_id, asset_id=request.asset_id, local_path=str(path), byte_size=len(data),
                             triangle_count=1,
                             bounds_m={'min': (-length / 2, -height, -width / 2), 'max': (length / 2, 0.0, width / 2)},
                             anchors={'entry': (-length / 2, 0.0, 0.0), 'exit': (length / 2, 0.0, 0.0)}, warnings=[])
        if callable(mode):
            result = mode(result, path)
        self.finished.append(request.job_id)
        return result

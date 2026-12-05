"""Backend settings from the environment. Never reads or logs secret values beyond what the
Director adapter needs; only the Director's configured/not_configured status is exposed.

Environment:
* DARWIN_DB_PATH            SQLite file (default <repo>/runtime/darwin.sqlite3; directory created on startup)
* DARWIN_DEMO_TOOLS_ENABLED strictly "true" or "false" (default false). Local feature gate, not authentication.
* OPENAI_API_KEY / DARWIN_DIRECTOR_MODEL / DARWIN_DIRECTOR_TIMEOUT_SECONDS  read by app.director only.
* DARWIN_DIRECTOR            "openai" (default) or "rehearsal" (scripted FakeDirector, health status "mock").

Contract v3 has no builder, asset directory or file publication: scenes are validated recipes
rendered by trusted Three.js templates in the frontend.
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_DIR = REPO_ROOT / 'runtime'


def _demo_tools(env: Mapping[str, str]) -> bool:
    gate = env.get('DARWIN_DEMO_TOOLS_ENABLED', 'false').lower()
    if gate not in {'true', 'false'}:
        raise ValueError('DARWIN_DEMO_TOOLS_ENABLED must be true or false')
    return gate == 'true'


def _path(env: Mapping[str, str], key: str, default: Path) -> Path:
    raw = env.get(key, '').strip()
    return Path(raw).expanduser() if raw else default


@dataclass(frozen=True)
class Settings:
    db_path: Path = RUNTIME_DIR / 'darwin.sqlite3'
    demo_tools_enabled: bool = False
    sse_heartbeat_s: float = 15.0
    sse_max_subscribers: int = 8  # per session
    sse_queue_size: int = 256  # per subscriber; overflow closes the stream (client resumes by cursor)
    max_snapshot_scenes: int = 64  # WorldSnapshot.scene_summaries bound (active/pending scenes always included)
    director_total_timeout_s: float = 30.0  # one deadline around both Director attempts
    max_generations_per_session: int = 50  # hard bound on model work per session

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> 'Settings':
        env = os.environ if env is None else env
        return cls(
            db_path=_path(env, 'DARWIN_DB_PATH', RUNTIME_DIR / 'darwin.sqlite3'),
            demo_tools_enabled=_demo_tools(env),
        )

    def ensure_dirs(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

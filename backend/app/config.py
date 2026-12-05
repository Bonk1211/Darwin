"""Backend settings from the environment. Never reads or logs secret values beyond what the
Director adapter needs; only the Director's configured/not_configured status is exposed.

Environment:
* DARWIN_DB_PATH            SQLite file (default <repo>/runtime/darwin.sqlite3; directory created on startup)
* DARWIN_ASSET_DIR          immutable published assets (default <repo>/runtime/assets)
* DARWIN_BUILD_DIR          trusted builder output root (default <repo>/runtime/builds). Each job writes only
                            inside `<DARWIN_BUILD_DIR>/<job_id>/`; no request field ever supplies a path.
* DARWIN_DEMO_TOOLS_ENABLED strictly "true" or "false" (default false). Local feature gate, not authentication.
* OPENAI_API_KEY / DARWIN_DIRECTOR_MODEL / DARWIN_DIRECTOR_TIMEOUT_SECONDS  read by app.director only.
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
    asset_dir: Path = RUNTIME_DIR / 'assets'
    demo_tools_enabled: bool = False
    sse_heartbeat_s: float = 15.0
    sse_max_subscribers: int = 8  # per session
    sse_queue_size: int = 256  # per subscriber; overflow closes the stream (client resumes by cursor)
    max_snapshot_jobs: int = 20
    # Phase 4 orchestration. Build limits are the agreed starting caps (BuildLimits upper bounds), not measurements.
    build_dir: Path = RUNTIME_DIR / 'builds'
    build_deadline_s: int = 30  # BuildRequest.deadline_seconds (contract maximum 30)
    build_max_objects: int = 30
    build_max_triangles: int = 20000
    build_max_bytes: int = 10 * 1024 * 1024
    max_generations_per_session: int = 50  # hard bound on model work per session

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> 'Settings':
        env = os.environ if env is None else env
        return cls(
            db_path=_path(env, 'DARWIN_DB_PATH', RUNTIME_DIR / 'darwin.sqlite3'),
            asset_dir=_path(env, 'DARWIN_ASSET_DIR', RUNTIME_DIR / 'assets'),
            build_dir=_path(env, 'DARWIN_BUILD_DIR', RUNTIME_DIR / 'builds'),
            demo_tools_enabled=_demo_tools(env),
        )

    def ensure_dirs(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.asset_dir.mkdir(parents=True, exist_ok=True)
        self.build_dir.mkdir(parents=True, exist_ok=True)

    def job_dir(self, job_id: str) -> Path:
        """The only directory a build for `job_id` may write to (job IDs are server-assigned)."""
        return self.build_dir / job_id

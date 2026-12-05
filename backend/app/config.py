"""Server-only settings. A missing Postgres DSN fails at lifespan startup."""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    db_url: str = field(default='', repr=False)
    demo_tools_enabled: bool = False
    sse_heartbeat_s: float = 15.0
    sse_poll_s: float = 0.25
    sse_max_subscribers: int = 8
    sse_queue_size: int = 256
    max_generations_per_session: int = 50

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> 'Settings':
        env = os.environ if env is None else env
        gate = env.get('DARWIN_DEMO_TOOLS_ENABLED', 'false').lower()
        if gate not in {'true', 'false'}:
            raise ValueError('DARWIN_DEMO_TOOLS_ENABLED must be true or false')
        return cls(db_url=env.get('SUPABASE_DB_URL', '').strip(), demo_tools_enabled=gate == 'true')

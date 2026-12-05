"""Run the existing suite against disposable databases on the local Postgres cluster."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
import sys

from dotenv import dotenv_values
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))

from app.store import validate_db_url


def main() -> int:
    url = os.environ.get('DARWIN_TEST_DB_URL') or dotenv_values(
        ROOT / 'runtime' / 'postgres-local.env'
    ).get('DARWIN_TEST_DB_URL')
    if not url:
        raise SystemExit('Configure a loopback-only DARWIN_TEST_DB_URL; see supabase/README.md.')
    validate_db_url(url, local_only=True)
    os.environ['DARWIN_TEST_DB_URL'] = url
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    return pytest.main([
        str(ROOT / 'tests'), '-o', f'cache_dir={ROOT / "runtime" / "pytest-cache"}', *sys.argv[1:]
    ])


if __name__ == '__main__':
    raise SystemExit(main())

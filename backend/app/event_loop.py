"""Uvicorn event loop compatible with Psycopg's async connections on Windows."""
import asyncio
import sys


def loop_factory() -> asyncio.AbstractEventLoop:
    if sys.platform == 'win32':
        return asyncio.SelectorEventLoop()
    return asyncio.new_event_loop()

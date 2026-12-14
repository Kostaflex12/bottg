"""Psycopg on Windows requires SelectorEventLoop, including Python 3.14."""
import asyncio
import sys


def loop_factory():
    loop = asyncio.SelectorEventLoop() if sys.platform == 'win32' else asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    return loop


def run(coroutine):
    with asyncio.Runner(loop_factory=loop_factory) as runner:
        return runner.run(coroutine)

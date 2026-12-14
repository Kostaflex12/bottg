from contextlib import asynccontextmanager
from unittest.mock import AsyncMock
import pytest
from app.bot.middlewares.database import DataBaseMiddleware


@pytest.mark.parametrize('fails', [False, True])
async def test_transaction_and_release(fails):
    events = []
    class Connection:
        @asynccontextmanager
        async def transaction(self):
            events.append('begin')
            try:
                yield
            except Exception:
                events.append('rollback')
                raise
            else:
                events.append('commit')
    conn = Connection()
    class Pool:
        @asynccontextmanager
        async def connection(self):
            events.append('acquire')
            try:
                yield conn
            finally:
                events.append('release')
    async def handler(event, data):
        assert data['conn'] is conn
        if fails:
            raise RuntimeError('handler failed')
        return 42
    if fails:
        with pytest.raises(RuntimeError):
            await DataBaseMiddleware()(handler, None, {'db_pool': Pool()})
    else:
        assert await DataBaseMiddleware()(handler, None, {'db_pool': Pool()}) == 42
    assert events == ['acquire', 'begin', 'rollback' if fails else 'commit', 'release']

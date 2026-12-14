"""Real-service tests: unique isolated schema and Redis key, never delete user data."""
import asyncio
import os
import uuid
from types import SimpleNamespace

import pytest
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from redis.asyncio import Redis

from config.config import load_config
from migrations.create_tables import SQL
from app.infrastructure.database import db

pytestmark = [pytest.mark.integration,
              pytest.mark.skipif(os.getenv('RUN_INTEGRATION') != '1', reason='Set RUN_INTEGRATION=1 with PostgreSQL/Redis running')]


@pytest.fixture
async def database():
    config = load_config(require_token=False)
    schema = 'test_echo_' + uuid.uuid4().hex
    async with await psycopg.AsyncConnection.connect(**config.postgres, autocommit=True, row_factory=dict_row) as conn:
        await conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        try:
            await conn.execute(sql.SQL('SET search_path TO {}').format(sql.Identifier(schema)))
            async with conn.transaction():
                await conn.execute(SQL)
            yield conn, config, schema
        finally:
            await conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))


async def test_migration_upsert_ban_statistics_and_rollback(database):
    conn, _, _ = database
    await conn.execute(SQL)  # Idempotent migration.
    user = SimpleNamespace(id=9876543210, username='Alice')
    async with conn.transaction():
        row = await db.ensure_user(conn, user, 'en', {user.id})
        assert row['role'] == 'admin' and row['language'] == 'en'
        await db.add_activity(conn, user.id)
        await db.add_activity(conn, user.id)
    assert (await db.top_users(conn))[0]['actions'] == 2
    assert await db.set_ban(conn, 'aLiCe', True) == 'banned'
    assert await db.set_ban(conn, user.id, True) == 'already_banned'
    row = await db.ensure_user(conn, user, 'ru', set())
    assert row['banned'] is True and row['role'] == 'admin' and row['language'] == 'en'
    assert await db.set_ban(conn, user.id, False) == 'unbanned'
    assert await db.set_ban(conn, user.id, False) == 'not_banned'
    assert await db.set_ban(conn, 999, True) == 'no_user'
    assert await db.set_ban(conn, "Alice' OR TRUE--", True) == 'no_user'
    with pytest.raises(RuntimeError):
        async with conn.transaction():
            await db.add_activity(conn, user.id)
            await db.set_language(conn, user.id, 'ru')
            raise RuntimeError('rollback')
    assert (await db.top_users(conn))[0]['actions'] == 2
    assert (await db.get_user(conn, user.id))['language'] == 'en'
    for uid in range(1, 7):
        await db.ensure_user(conn, SimpleNamespace(id=uid, username=None), 'ru', set())
        for _ in range(uid):
            await db.add_activity(conn, uid)
    top = await db.top_users(conn)
    assert len(top) == 5
    assert [row['actions'] for row in top] == [6, 5, 4, 3, 2]
    # Count on the next UTC day creates a new row.
    await conn.execute("UPDATE activity SET activity_date = CURRENT_DATE - 1 WHERE user_id = %s", (user.id,))
    await db.add_activity(conn, user.id)
    count = await (await conn.execute('SELECT count(*) AS n FROM activity WHERE user_id = %s', (user.id,))).fetchone()
    assert count['n'] == 2


async def test_concurrent_activity_is_atomic(database):
    conn, config, schema = database
    uid = 8765432109
    await db.ensure_user(conn, SimpleNamespace(id=uid,username=None), 'ru', set())
    async def add():
        async with await psycopg.AsyncConnection.connect(**config.postgres) as other:
            await other.execute(sql.SQL('SET search_path TO {}').format(sql.Identifier(schema)))
            await db.add_activity(other, uid)
    await asyncio.gather(*(add() for _ in range(10)))
    assert (await db.top_users(conn))[0]['actions'] == 10


async def test_redis_fsm_survives_new_client():
    from aiogram.fsm.storage.base import StorageKey, DefaultKeyBuilder
    from aiogram.fsm.storage.redis import RedisStorage
    config = load_config(require_token=False)
    keys = DefaultKeyBuilder(prefix='test_echo_' + uuid.uuid4().hex, with_bot_id=True)
    key = StorageKey(bot_id=123456789,chat_id=42,user_id=42)
    first = RedisStorage(redis=Redis(**config.redis),key_builder=keys)
    try:
        await first.set_state(key, 'LangSG:lang')
        await first.set_data(key, {'selected_language':'en', 'language_message_id':123})
    finally:
        await first.close()
    second = RedisStorage(redis=Redis(**config.redis),key_builder=keys)
    try:
        assert await second.get_state(key) == 'LangSG:lang'
        assert (await second.get_data(key))['selected_language'] == 'en'
    finally:
        await second.set_state(key, None)
        await second.set_data(key, {})
        await second.close()

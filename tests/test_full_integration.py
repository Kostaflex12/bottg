"""Entire dispatcher -> real PostgreSQL/Redis; only Telegram API is replaced."""
import os
import uuid
from datetime import datetime, timezone

import pytest
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from redis.asyncio import Redis
from aiogram import Bot
from aiogram.fsm.storage.redis import RedisStorage, RedisEventIsolation
from aiogram.fsm.storage.base import DefaultKeyBuilder
from aiogram.types import Update

from config.config import load_config
from app.bot.bot import build_dispatcher
from migrations.create_tables import SQL
from tests.test_dispatcher import Session

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv('RUN_INTEGRATION') != '1', reason='Set RUN_INTEGRATION=1')]


async def test_full_start_language_ban_and_statistics():
    config = load_config(require_token=False)
    schema = 'test_echo_' + uuid.uuid4().hex
    keys = DefaultKeyBuilder(prefix=schema, with_bot_id=True)
    session = Session()
    bot = Bot('123456789:TEST_TOKEN_FOR_LOCAL_TESTS_ONLY', session=session)
    storage = RedisStorage(redis=Redis(**config.redis),key_builder=keys)
    isolation = RedisEventIsolation(redis=storage.redis,key_builder=keys)
    dp = build_dispatcher(storage,isolation,legacy=True)
    async with await psycopg.AsyncConnection.connect(**config.postgres,autocommit=True) as setup:
        await setup.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        try:
            options = {**config.postgres, 'options':f'-c timezone=UTC -c search_path={schema}',
                       'autocommit':True,'row_factory':dict_row}
            async with AsyncConnectionPool(kwargs=options,open=False) as pool:
                async with pool.connection() as conn:
                    await conn.execute(SQL)
                number = 0
                async def feed(uid, text=None, callback=None, mid=None):
                    nonlocal number
                    number += 1
                    who = dict(id=uid,is_bot=False,first_name='Test',language_code='ru')
                    message = dict(message_id=mid or number,date=datetime.now(timezone.utc),
                                   chat={'id':uid,'type':'private'},from_user=who,text=text)
                    if callback:
                        payload = {'callback_query':dict(id=str(number),from_user=who,chat_instance='test',data=callback,message=message)}
                    else:
                        if text.startswith('/'):
                            message['entities'] = [dict(type='bot_command',offset=0,length=len(text.split()[0]))]
                        payload = {'message':message}
                    session.calls.clear()
                    await dp.feed_update(bot,Update(update_id=number,**payload),db_pool=pool,admin_ids={1})
                await feed(1,'/start')
                await feed(2,'/start')
                await feed(2,'/lang')
                state = dp.fsm.get_context(bot=bot,chat_id=2,user_id=2)
                mid = (await state.get_data())['language_message_id']
                await feed(2,callback='lang:en',mid=mid)
                await feed(2,callback='lang:save',mid=mid)
                async with pool.connection() as conn:
                    row = await (await conn.execute('SELECT language FROM users WHERE user_id=2')).fetchone()
                    assert row['language'] == 'en'
                await feed(1,'/ban 2')
                await feed(2,'ignored')
                assert session.calls == []
                await feed(1,'/unban 2')
                await feed(2,'echo after unban')
                assert any(getattr(c,'text',None) == 'echo after unban' for c in session.calls)
                await feed(1,'/statistics')
                assert any('Топ-5' in getattr(c,'text','') for c in session.calls)
                async with pool.connection() as conn:
                    row = await (await conn.execute('SELECT SUM(actions) AS n FROM activity WHERE user_id=2')).fetchone()
                    assert row['n'] == 5  # start, lang, preview, save, echo; ban is ignored.
        finally:
            for uid in (1,2):
                await dp.fsm.get_context(bot=bot,chat_id=uid,user_id=uid).clear()
            await storage.close()
            await bot.session.close()
            await setup.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))

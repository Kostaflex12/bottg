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
from app.bot.handlers import events as ui

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_INTEGRATION") != "1", reason="Set RUN_INTEGRATION=1"),
]


async def test_meetings():
    config = load_config(require_token=False)
    schema = "test_echo_" + uuid.uuid4().hex
    keys = DefaultKeyBuilder(prefix=schema, with_bot_id=True)
    session = Session()
    bot = Bot("123456789:TEST_TOKEN_FOR_LOCAL_TESTS_ONLY", session=session)
    storage = RedisStorage(redis=Redis(**config.redis), key_builder=keys)
    isolation = RedisEventIsolation(redis=storage.redis, key_builder=keys)
    dp = build_dispatcher(storage, isolation)
    async with await psycopg.AsyncConnection.connect(**config.postgres, autocommit=True) as setup:
        await setup.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            options = {
                **config.postgres,
                "options": f"-c timezone=UTC -c search_path={schema}",
                "autocommit": True,
                "row_factory": dict_row,
            }
            async with AsyncConnectionPool(kwargs=options, open=False) as pool:
                async with pool.connection() as conn:
                    await conn.execute(SQL)
                number = 0

                async def feed(uid, text=None, callback=None, mid=None, **extra):
                    nonlocal number
                    number += 1
                    who = dict(id=uid, is_bot=False, first_name="Test", language_code="ru")
                    message = dict(
                        message_id=mid or number,
                        date=datetime.now(timezone.utc),
                        chat={"id": uid, "type": "private"},
                        from_user=who,
                        text=text,
                        **extra,
                    )
                    if callback:
                        payload = {
                            "callback_query": dict(
                                id=str(number),
                                from_user=who,
                                chat_instance="test",
                                data=callback,
                                message=message,
                            )
                        }
                    else:
                        if text and text.startswith("/"):
                            message["entities"] = [
                                dict(type="bot_command", offset=0, length=len(text.split()[0]))
                            ]
                        payload = {"message": message}
                    session.calls.clear()
                    await dp.feed_update(
                        bot, Update(update_id=number, **payload), db_pool=pool, admin_ids={1}
                    )

                def last():
                    return session.calls[-1]

                async def pick(uid, action):
                    state = dp.fsm.get_context(bot=bot, chat_id=uid, user_id=uid)
                    s = await state.get_data()
                    await feed(uid, callback=f"pick:{s['nonce']}:{s['idx']}:{action}", mid=55)

                for uid in (1, 2):
                    await feed(uid, "/start")
                    assert last().reply_markup.keyboard[0][0].text == "Запустить"
                    await feed(uid, "Запустить")
                    phone = dict(phone_number=f"+7900000000{uid}", first_name="Test", user_id=99)
                    await feed(uid, contact=phone)
                    assert last().reply_markup.keyboard[0][0].request_contact
                    phone["user_id"] = uid
                    await feed(uid, contact=phone)
                    if uid == 1:
                        assert last().text == "Администрирование"
                        await feed(uid, ui.BACK)
                        await feed(uid, ui.PROFILE)
                    await feed(uid, "Неверно1")
                    assert "буквы" in last().text
                    for t in ["Иван", "Тестов", "Муж", "25"]:
                        await feed(uid, t)
                    for a in [0, 0, 1, "done"]:
                        await pick(uid, a)
                    await feed(uid, ui.SKIP)
                    await feed(uid, ui.SKIP)
                    assert "сохранена" in last().text
                await feed(1, ui.MATCH)
                assert last().text == "Иван Тестов, 25"
                await feed(1, callback="add:2")
                await feed(1, callback="chat:2")
                await feed(1, "Тест")
                assert last().chat_id == 2 and last().__api_method__ == "copyMessage"
                await feed(1, ui.BACK)
                await feed(1, ui.CREATE)
                await feed(1, "Встреча")
                await feed(1, "31.02.2027")
                assert "Проверьте" in last().text
                for t in ["01.01.2027", "12:00"]:
                    await feed(1, t)
                await pick(1, 0)
                await pick(1, "done")
                for t in ["Астрахань", ui.SKIP, ui.SKIP]:
                    await feed(1, t)
                await pick(1, 0)
                await pick(1, "done")
                await feed(1, ui.SAVE)
                assert last().chat_id == 2 and "Встреча" in last().text
                await feed(2, ui.THEIRS)
                assert "Встреча" in last().text
                await feed(2, callback="join:1")
                assert "участвуете" in last().text
                await feed(2, ui.THEIRS)
                assert len(last().reply_markup.inline_keyboard[0]) == 1
                await feed(1, callback="list:1")
                assert "Тестов" in last().text
                await feed(2, ui.USERS)
                assert last().__api_method__ != "sendDocument"
                await feed(1, ui.LOAD)
                assert session.calls[0].__api_method__ == "sendDocument"
                await feed(1, ui.CANCEL)
                async with pool.connection() as conn:
                    for kind in ["events", "users"]:
                        assert (await ui.report(conn, kind, "test")).startswith(b"PK")
                await feed(1, ui.ADD)
                await feed(1, "+79000000002")
                await feed(2, "/admin")
                assert last().text == "Администрирование"
                await feed(1, ui.REMOVE)
                await feed(1, "+79000000002")
                await feed(2, "/admin")
                assert last().text == "Главное меню"
        finally:
            for uid in (1, 2):
                await dp.fsm.get_context(bot=bot, chat_id=uid, user_id=uid).clear()
            await storage.close()
            await bot.session.close()
            await setup.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

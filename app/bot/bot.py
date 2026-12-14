import logging
from contextlib import AsyncExitStack

from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand
from aiogram.fsm.storage.redis import RedisStorage, RedisEventIsolation
from aiogram.fsm.storage.base import DefaultKeyBuilder
from redis.asyncio import Redis

from app.bot.handlers import admin, events, others, settings, user
from app.bot.middlewares.database import DataBaseMiddleware
from app.bot.middlewares.shadow_ban import ShadowBanMiddleware
from app.bot.middlewares.statistics import ActivityCounterMiddleware
from app.bot.middlewares.lang_settings import LangSettingsMiddleware
from app.bot.middlewares.i18n import TranslatorMiddleware
from app.infrastructure.database.connection import make_pool


def build_dispatcher(storage, isolation=None, *, legacy=False):
    dp = Dispatcher(storage=storage, events_isolation=isolation)
    if legacy:
        dp.include_routers(
            settings.make_router(), admin.make_router(), user.make_router(), others.make_router()
        )
    else:
        dp.include_routers(admin.make_router(verified=True), events.make_router())
    for middleware in (
        DataBaseMiddleware(),
        ShadowBanMiddleware(),
        ActivityCounterMiddleware(),
        LangSettingsMiddleware(),
        TranslatorMiddleware(),
    ):
        dp.update.middleware(middleware)
    return dp


async def main(config):
    async with AsyncExitStack() as stack:
        redis = Redis(**config.redis)
        stack.push_async_callback(redis.aclose)
        await redis.ping()
        pool = make_pool(config)
        stack.push_async_callback(pool.close)
        await pool.open(wait=True, timeout=15)
        async with pool.connection() as conn:
            await conn.execute("SELECT user_id FROM users LIMIT 0")
            await conn.execute("SELECT actions FROM activity LIMIT 0")
            await conn.execute("SELECT starts FROM events LIMIT 0")
        bot = Bot(config.token)
        stack.push_async_callback(bot.session.close)
        await bot.set_my_commands(
            [
                BotCommand(command=c, description=d)
                for c, d in [
                    ("start", "Войти в бот"),
                    ("menu", "Главное меню"),
                    ("events", "Мероприятия"),
                    ("cancel", "Отменить действие"),
                    ("help", "Помощь"),
                ]
            ]
        )
        keys = DefaultKeyBuilder(with_bot_id=True)
        storage = RedisStorage(redis=redis, key_builder=keys)
        isolation = RedisEventIsolation(redis=redis, key_builder=keys, lock_kwargs={"timeout": 120})
        dp = build_dispatcher(storage, isolation)
        # Explicit updates includes lifecycle events, handled by middleware.
        logging.info("PostgreSQL и Redis доступны. Запуск polling.")
        await dp.start_polling(
            bot,
            db_pool=pool,
            admin_ids=config.admin_ids,
            allowed_updates=["message", "callback_query", "my_chat_member"],
            close_bot_session=False,
        )

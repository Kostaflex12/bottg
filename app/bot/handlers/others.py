from aiogram import Router
from aiogram.exceptions import TelegramBadRequest


async def echo(message, i18n):
    try:
        await message.send_copy(chat_id=message.chat.id)
    except TypeError:
        await message.answer(i18n['no_echo'])
    except TelegramBadRequest as exc:
        if 'can\'t be copied' not in exc.message.lower() and 'cannot be copied' not in exc.message.lower():
            raise
        await message.answer(i18n['no_echo'])


async def unknown_callback(callback, i18n):
    await callback.answer(i18n['stale'])


def make_router():
    router = Router(name='others')
    router.message.register(echo)
    router.callback_query.register(unknown_callback)
    return router

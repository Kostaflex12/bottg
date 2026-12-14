from aiogram import Router
from aiogram.filters import Command, CommandStart
from app.bot.handlers.settings import remove_old_keyboard
from app.bot.i18n.translator import translate
from app.bot.keyboards.menu_button import set_menu
from app.infrastructure.database.db import set_alive


async def start(message, bot, state, conn, user_row):
    await remove_old_keyboard(bot, message.chat.id, state)
    text = translate(user_row['language'])
    await set_alive(conn, message.from_user.id, True)
    await set_menu(bot, message.chat.id, text, user_row['role'])
    await message.answer(text['start'])
    await state.clear()


async def help_command(message, i18n, user_row):
    text = i18n['help']
    if user_row['role'] == 'admin':
        text += i18n['admin_help']
    await message.answer(text)


def make_router():
    router = Router(name='user')
    router.message.register(start, CommandStart())
    router.message.register(help_command, Command('help'))
    return router

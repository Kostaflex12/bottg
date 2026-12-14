from aiogram import F, Router
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Message

from app.bot.i18n.translator import TRANSLATIONS, translate
from app.bot.keyboards.keyboards import language_keyboard
from app.bot.keyboards.menu_button import set_menu
from app.bot.states.states import LangSG
from app.infrastructure.database.db import set_language


async def remove_old_keyboard(bot, chat_id, state):
    message_id = (await state.get_data()).get('language_message_id')
    if message_id:
        try:
            await bot.edit_message_reply_markup(chat_id=chat_id, message_id=message_id, reply_markup=None)
        except TelegramBadRequest as exc:
            # Deleted/unchanged messages are harmless; other API errors must propagate.
            if not any(s in exc.message.lower() for s in (
                'message to edit not found', 'message is not modified', "message can't be edited")):
                raise


async def show_language(message, state, selected):
    text = translate(selected)
    sent = await message.answer(text['lang'], reply_markup=language_keyboard(text, selected))
    await state.set_data({'language_message_id': sent.message_id, 'selected_language': selected})
    await state.set_state(LangSG.lang)


async def repeat_language(message, bot, state, user_row):
    selected = (await state.get_data()).get('selected_language') or user_row['language']
    await remove_old_keyboard(bot, message.chat.id, state)
    await show_language(message, state, selected)


async def open_language(message, state, user_row):
    await show_language(message, state, user_row['language'])


async def language_callback(callback, bot, state, conn, user_row, i18n):
    data = await state.get_data()
    if (await state.get_state() != LangSG.lang.state
            or not isinstance(callback.message, Message)
            or callback.message.message_id != data.get('language_message_id')):
        await callback.answer(translate(user_row['language'])['stale'])
        return
    action = callback.data.removeprefix('lang:')
    if action in TRANSLATIONS:
        if action != data.get('selected_language'):
            text = translate(action)
            await callback.message.edit_text(text['lang'], reply_markup=language_keyboard(text, action))
            await state.update_data(selected_language=action)
    elif action == 'save':
        selected = data.get('selected_language', user_row['language'])
        if selected not in TRANSLATIONS:
            await callback.answer(i18n['stale'])
            return
        if selected != user_row['language']:
            await set_language(conn, callback.from_user.id, selected)
        text = translate(selected)
        await set_menu(bot, callback.message.chat.id, text, user_row['role'])
        await callback.message.edit_text(text['saved'], reply_markup=None)
        await state.clear()
    elif action == 'cancel':
        text = translate(user_row['language'])
        await callback.message.edit_text(text['cancelled'].format(text[user_row['language']]), reply_markup=None)
        await state.clear()
    else:
        await callback.answer(i18n['stale'])
        return
    await callback.answer()


def make_router():
    router = Router(name='settings')
    router.message.register(repeat_language, StateFilter(LangSG.lang), ~CommandStart())
    router.message.register(open_language, Command('lang'))
    router.callback_query.register(language_callback, F.data.startswith('lang:'))
    return router

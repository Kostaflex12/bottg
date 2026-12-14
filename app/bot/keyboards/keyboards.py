from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from app.bot.i18n.translator import TRANSLATIONS


def language_keyboard(i18n, selected):
    rows = [[InlineKeyboardButton(
        text=f"{'🔘' if locale == selected else '⚪'} {i18n[locale]}",
        callback_data=f'lang:{locale}')]
        for locale in sorted(TRANSLATIONS)]
    rows.append([InlineKeyboardButton(text=i18n['save'], callback_data='lang:save'),
                 InlineKeyboardButton(text=i18n['cancel'], callback_data='lang:cancel')])
    return InlineKeyboardMarkup(inline_keyboard=rows)

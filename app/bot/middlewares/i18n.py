from aiogram import BaseMiddleware
from app.bot.i18n.translator import translate


class TranslatorMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        language = data.get('selected_language') or data['user_row']['language']
        data['i18n'] = translate(language)
        return await handler(event, data)

from aiogram import BaseMiddleware
from app.bot.states.states import LangSG


class LangSettingsMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        state = data['state']
        data['selected_language'] = None
        if await state.get_state() == LangSG.lang.state:
            data['selected_language'] = (await state.get_data()).get('selected_language')
        return await handler(event, data)

from aiogram import BaseMiddleware
from app.infrastructure.database.db import add_activity


class ActivityCounterMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        result = await handler(event, data)
        await add_activity(data['conn'], data['user_row']['user_id'])
        return result

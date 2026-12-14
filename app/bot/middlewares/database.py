from aiogram import BaseMiddleware


class DataBaseMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        async with data['db_pool'].connection() as conn:
            async with conn.transaction():
                data['conn'] = conn
                return await handler(event, data)

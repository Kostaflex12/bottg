import logging
from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramAPIError
from app.bot.handlers.events import card


class DataBaseMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        async with data["db_pool"].connection() as conn:
            async with conn.transaction():
                data["conn"] = conn
                data["pending"] = []
                result = await handler(event, data)
        # Deliver only after the new event and permissions have been committed.
        for uid, organizer, meeting in data["pending"]:
            try:
                await data["bot"].send_message(
                    uid, f"👋 Привет! {organizer} приглашает вас на мероприятие."
                )
                await card(data["bot"], uid, meeting)
            except TelegramAPIError:
                logging.warning("Invitation delivery failed for event %s", meeting["id"])
        return result

from aiogram import BaseMiddleware
from app.bot.i18n.translator import normalize_language
from app.infrastructure.database.db import ensure_user, get_user, set_alive, add_activity


class ShadowBanMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = data.get('event_from_user')
        chat = data.get('event_chat')
        # The document describes a private-chat bot. Group updates are excluded.
        if user is None or chat is None or chat.type != 'private':
            return None
        conn = data['conn']
        row = await get_user(conn, user.id)
        # Track lifecycle even for banned users; do not reply to a blocking user.
        if event.my_chat_member:
            if row:
                await set_alive(conn, user.id, event.my_chat_member.new_chat_member.status != 'kicked')
                if not row['banned']:
                    await add_activity(conn, user.id)
            return None
        if row and row['banned']:
            if event.callback_query:
                await event.callback_query.answer()
            return None
        row = await ensure_user(conn, user, normalize_language(user.language_code), data['admin_ids'])
        data['user_row'] = row
        return await handler(event, data)

from aiogram import Router
from aiogram.filters import Command
from app.bot.filters.filters import UserRoleFilter, parse_target
from app.infrastructure.database.db import set_ban, top_users


async def ban_command(message, command, conn, i18n):
    target = parse_target(command.args)
    if target is None:
        await message.answer(i18n["usage"].format("/" + command.command, "/" + command.command))
        return
    result = await set_ban(conn, target, command.command == "ban")
    await message.answer(i18n[result])


async def statistics(message, conn, i18n):
    rows = await top_users(conn)
    lines = [
        f"{i}. {('@' + r['username']) if r['username'] else r['user_id']} ({r['user_id']}): {r['actions']}"
        for i, r in enumerate(rows, 1)
    ]
    await message.answer(i18n["statistics"].format("\n".join(lines) or i18n["empty"]))


def make_router(verified=False):
    router = Router(name="admin")
    router.message.filter(UserRoleFilter("admin"))
    if verified:

        async def authorized(message, user_row):
            return bool(user_row.get("phone"))

        router.message.filter(authorized)
    router.message.register(ban_command, Command("ban", "unban"))
    router.message.register(statistics, Command("statistics"))
    return router

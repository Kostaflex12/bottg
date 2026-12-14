from aiogram.types import BotCommand, BotCommandScopeChat


async def set_menu(bot, chat_id, i18n, role):
    names = ['start', 'help', 'lang']
    if role == 'admin':
        names += ['ban', 'unban', 'statistics']
    await bot.set_my_commands(
        commands=[BotCommand(command=n, description=i18n[f'menu_{n}']) for n in names],
        scope=BotCommandScopeChat(chat_id=chat_id),
    )

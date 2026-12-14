import re
from aiogram.filters import BaseFilter


class UserRoleFilter(BaseFilter):
    def __init__(self, *roles):
        self.roles = frozenset(roles)

    async def __call__(self, event, user_row):
        return user_row['role'] in self.roles


def parse_target(args):
    if not args or not args.strip():
        return None
    first = args.split()[0]
    if re.fullmatch(r'[0-9]+', first):
        value = int(first)
        return value if 0 < value <= 2**63 - 1 else None
    if re.fullmatch(r'@[A-Za-z0-9_]{1,32}', first):
        return first[1:]
    return None

"""Local operator command. Changes only an existing user's DB role."""
import argparse
import psycopg
from app.runtime import run
from config.config import load_config


async def set_role(user_id, role):
    config = load_config(require_token=False)
    async with await psycopg.AsyncConnection.connect(**config.postgres) as conn:
        cursor = await conn.execute('UPDATE users SET role = %s WHERE user_id = %s RETURNING user_id', (role, user_id))
        if await cursor.fetchone() is None:
            raise SystemExit('Пользователь не найден. Сначала отправьте боту /start.')
    print(f'Роль {role} установлена для {user_id}. Отправьте /start для обновления меню.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('user_id', type=int)
    parser.add_argument('role', choices=['admin', 'user'])
    args = parser.parse_args()
    run(set_role(args.user_id, args.role))

from pathlib import Path
import psycopg

from app.runtime import run
from config.config import load_config

SQL = Path(__file__).with_name('001_initial.sql').read_text(encoding='utf-8')


async def migrate(config):
    async with await psycopg.AsyncConnection.connect(**config.postgres) as conn:
        async with conn.transaction():
            await conn.execute('SELECT pg_advisory_xact_lock(74023119)')
            await conn.execute(SQL)


if __name__ == '__main__':
    run(migrate(load_config(require_token=False)))
    print('Миграция завершена: users, activity. Повторный запуск безопасен.')

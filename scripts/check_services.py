from redis.asyncio import Redis
from app.runtime import run
from config.config import load_config
from app.infrastructure.database.connection import make_pool


async def check():
    config = load_config(require_token=False)
    pool = make_pool(config)
    try:
        await pool.open(wait=True, timeout=15)
        async with pool.connection() as conn:
            await conn.execute('SELECT user_id FROM users LIMIT 0')
            await conn.execute('SELECT actions FROM activity LIMIT 0')
        print('PostgreSQL: подключение и таблицы OK')
    finally:
        await pool.close()
    async with Redis(**config.redis) as redis:
        await redis.ping()
        print('Redis: подключение OK')


if __name__ == '__main__':
    run(check())

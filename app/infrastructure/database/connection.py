from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool


def make_pool(config):
    return AsyncConnectionPool(
        kwargs={**config.postgres, 'autocommit': True, 'row_factory': dict_row},
        min_size=1, max_size=10, timeout=15, open=False,
        check=AsyncConnectionPool.check_connection,
    )

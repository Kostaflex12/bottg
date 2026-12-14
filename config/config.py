"""Configuration from the project-root .env; OS environment takes priority."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def parse_admin_ids(value: str) -> frozenset[int]:
    try:
        ids = frozenset(int(x.strip()) for x in value.split(',') if x.strip())
    except ValueError:
        raise ValueError('ADMIN_IDS: укажите числовые Telegram ID через запятую') from None
    if any(x <= 0 or x > 2**63 - 1 for x in ids):
        raise ValueError('ADMIN_IDS: ID должен быть положительным BIGINT')
    return ids


@dataclass(frozen=True)
class Config:
    token: str = field(repr=False)
    admin_ids: frozenset[int]
    postgres: dict = field(repr=False)
    redis: dict = field(repr=False)
    log_level: str = 'INFO'


def load_config(path: Path | str = ROOT / '.env', *, require_token=True) -> Config:
    load_dotenv(path, override=False)
    token = os.getenv('BOT_TOKEN', '').strip()
    if require_token:
        from aiogram.utils.token import validate_token, TokenValidationError
        try:
            validate_token(token)
        except TokenValidationError:
            raise ValueError('Заполните BOT_TOKEN в .env токеном от @BotFather') from None
        if 'PASTE' in token or 'YOUR' in token:
            raise ValueError('Замените пример BOT_TOKEN в .env')
    def required(name):
        value = os.getenv(name, '').strip()
        if not value:
            raise ValueError(f'Заполните {name} в .env')
        return value
    def port(name, default):
        value = int(os.getenv(name, default))
        if not 1 <= value <= 65535:
            raise ValueError(f'{name}: допустимы порты 1–65535')
        return value
    username = os.getenv('REDIS_USERNAME', 'default')
    if username != 'default':
        raise ValueError('REDIS_USERNAME должен быть default для данного docker-compose.yml')
    db = int(os.getenv('REDIS_DATABASE', '1'))
    if not 0 <= db <= 15:
        raise ValueError('REDIS_DATABASE: используйте 0–15')
    return Config(
        token=token, admin_ids=parse_admin_ids(os.getenv('ADMIN_IDS', '')),
        postgres=dict(dbname=os.getenv('POSTGRES_DB', 'echo_bot'),
                      host=os.getenv('POSTGRES_HOST', '127.0.0.1'),
                      port=port('POSTGRES_PORT', '5432'),
                      user=os.getenv('POSTGRES_USER', 'echo_bot'),
                      password=required('POSTGRES_PASSWORD'),
                      connect_timeout=10, options='-c timezone=UTC'),
        redis=dict(host=os.getenv('REDIS_HOST', '127.0.0.1'),
                   port=port('REDIS_PORT', '6379'), db=db,
                   username=username, password=required('REDIS_PASSWORD'),
                   socket_connect_timeout=10, socket_timeout=10),
        log_level=os.getenv('LOG_LEVEL', 'INFO').upper(),
    )

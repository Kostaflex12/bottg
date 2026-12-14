"""Real aiogram routing and FSM with fake Telegram transport and database calls."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation
from aiogram.types import Message, Update

from app.bot.bot import build_dispatcher
from app.bot.middlewares import shadow_ban, statistics as stats_mw
from app.bot.handlers import admin, settings, user


class Session(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls = []
        self.next_id = 500

    async def close(self):
        pass

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if method.__api_method__ in ('sendMessage', 'editMessageText'):
            self.next_id += 1
            return Message(message_id=getattr(method, 'message_id', None) or self.next_id,
                           date=datetime.now(timezone.utc), chat={'id': method.chat_id, 'type': 'private'},
                           text=method.text)
        return True

    async def stream_content(self, *args, **kwargs):
        yield b''


class Pool:
    @asynccontextmanager
    async def connection(self):
        yield self

    @asynccontextmanager
    async def transaction(self):
        yield


class Harness:
    def __init__(self, monkeypatch):
        self.rows = {}
        self.activity = []
        self.bans = []
        self.session = Session()
        self.bot = Bot('123456789:TEST_TOKEN_FOR_LOCAL_TESTS_ONLY', session=self.session)
        self.dp = build_dispatcher(MemoryStorage(), SimpleEventIsolation(), legacy=True)
        self.number = 0
        async def get(conn, uid):
            return self.rows.get(uid)
        async def ensure(conn, tguser, language, admins):
            self.rows.setdefault(tguser.id, dict(user_id=tguser.id, username=tguser.username,
                language=language, role='admin' if tguser.id in admins else 'user', banned=False, is_alive=True))
            return self.rows[tguser.id]
        async def alive(conn, uid, value):
            self.rows[uid]['is_alive'] = value
        async def language(conn, uid, value):
            self.rows[uid]['language'] = value
        async def activity(conn, uid):
            self.activity.append(uid)
        async def ban(conn, target, value):
            self.bans.append((target, value))
            return 'banned' if value else 'unbanned'
        monkeypatch.setattr(shadow_ban, 'get_user', get)
        monkeypatch.setattr(shadow_ban, 'ensure_user', ensure)
        monkeypatch.setattr(shadow_ban, 'set_alive', alive)
        monkeypatch.setattr(user, 'set_alive', alive)
        monkeypatch.setattr(settings, 'set_language', language)
        monkeypatch.setattr(stats_mw, 'add_activity', activity)
        monkeypatch.setattr(shadow_ban, 'add_activity', activity)
        monkeypatch.setattr(admin, 'set_ban', ban)
        monkeypatch.setattr(admin, 'top_users', AsyncMock(return_value=[dict(user_id=2,username='alice',actions=12)]))

    async def feed(self, uid=2, text=None, callback=None, message_id=None, status=None, lang='ru', chat_type='private'):
        self.number += 1
        who = dict(id=uid, is_bot=False, first_name='Tester', username='alice', language_code=lang)
        msg = dict(message_id=message_id or self.number, date=1700000000, chat={'id': uid, 'type':chat_type}, from_user=who)
        if status:
            botuser = dict(id=123456789, is_bot=True, first_name='TestBot')
            payload = {'my_chat_member':dict(chat=msg['chat'],from_user=who,date=1700000000,
                old_chat_member=dict(user=botuser,status='member'),
                new_chat_member=dict(user=botuser,status=status, **({'until_date':0} if status=='kicked' else {})))}
        elif callback:
            payload = {'callback_query':dict(id=str(self.number),from_user=who,chat_instance='test',data=callback,message=msg)}
        else:
            msg['text'] = text
            if text and text.startswith('/'):
                msg['entities'] = [{'type':'bot_command','offset':0,'length':len(text.split()[0])}]
            payload = {'message': msg}
        self.session.calls.clear()
        await self.dp.feed_update(self.bot, Update(update_id=self.number, **payload), db_pool=Pool(), admin_ids={1})
        return self.session.calls

    def texts(self):
        return [x.text for x in self.session.calls if hasattr(x, 'text') and x.text]

    async def state_data(self, uid=2):
        return await self.dp.fsm.get_context(bot=self.bot, chat_id=uid,user_id=uid).get_data()


@pytest.fixture
async def h(monkeypatch):
    harness = Harness(monkeypatch)
    yield harness
    await harness.dp.storage.close()
    await harness.bot.session.close()


async def test_start_help_echo_and_role(h):
    await h.feed(text='/start')
    assert h.rows[2]['role'] == 'user'
    assert len(h.activity) == 1
    assert 'PostgreSQL' in h.texts()[0]
    await h.feed(text='/help')
    assert '/ban' not in h.texts()[0]
    await h.feed(text='hello <b>world</b>')
    assert h.texts() == ['hello <b>world</b>']
    await h.feed(uid=1,text='/start')
    assert h.rows[1]['role'] == 'admin'
    await h.feed(uid=1,text='/help')
    assert '/statistics' in h.texts()[0]


async def test_admin_access_and_arguments(h):
    await h.feed(text='/ban 77')
    assert h.bans == []
    await h.feed(uid=1,text='/ban')
    assert 'Укажите' in h.texts()[0]
    await h.feed(uid=1,text='/ban @Alice')
    await h.feed(uid=1,text='/unban 77')
    assert h.bans == [('Alice',True),(77,False)]
    await h.feed(uid=1,text='/statistics')
    assert '@alice (2): 12' in h.texts()[0]


async def test_shadow_ban_and_lifecycle(h):
    await h.feed(text='/start')
    h.rows[2]['banned'] = True
    count = len(h.activity)
    calls = await h.feed(text='/start')
    assert calls == [] and len(h.activity) == count
    calls = await h.feed(callback='lang:en')
    assert [c.__api_method__ for c in calls] == ['answerCallbackQuery']
    await h.feed(status='kicked')
    assert h.rows[2]['is_alive'] is False
    await h.feed(status='member')
    assert h.rows[2]['is_alive'] is True


async def test_save_unchanged_language(h, monkeypatch):
    update = AsyncMock()
    monkeypatch.setattr(settings, 'set_language', update)
    await h.feed(text='/lang')
    msgid = (await h.state_data())['language_message_id']
    await h.feed(callback='lang:save', message_id=msgid)
    update.assert_not_awaited()
    assert await h.state_data() == {}
    assert any(c.__api_method__ == 'setMyCommands' for c in h.session.calls)


async def test_language_preview_save_stale_and_menu(h):
    await h.feed(text='/lang')
    msgid = (await h.state_data())['language_message_id']
    await h.feed(callback='lang:en',message_id=msgid)
    assert h.rows[2]['language'] == 'ru'
    assert h.texts()[0] == 'Choose the interface language:'
    await h.feed(callback='lang:en',message_id=msgid)
    assert [c.__api_method__ for c in h.session.calls] == ['answerCallbackQuery']
    await h.feed(callback='lang:save',message_id=msgid)
    assert h.rows[2]['language'] == 'en'
    assert await h.state_data() == {}
    menu = next(c for c in h.session.calls if c.__api_method__ == 'setMyCommands')
    assert menu.commands[0].description == 'Restart'
    await h.feed(callback='lang:ru',message_id=msgid)
    assert h.rows[2]['language'] == 'en'
    assert [c.__api_method__ for c in h.session.calls] == ['answerCallbackQuery']


async def test_cancel_and_start_use_saved_language(h):
    for finish in ('cancel','start'):
        await h.feed(text='/lang')
        msgid = (await h.state_data())['language_message_id']
        await h.feed(callback='lang:en',message_id=msgid)
        if finish == 'cancel':
            await h.feed(callback='lang:cancel',message_id=msgid)
            assert 'Язык остался прежним' in h.texts()[0]
        else:
            await h.feed(text='/start')
            assert h.texts()[0].startswith('Привет')
        assert h.rows[2]['language'] == 'ru'
        assert await h.state_data() == {}


async def test_message_in_language_mode_and_old_buttons(h):
    await h.feed(text='/lang')
    old = (await h.state_data())['language_message_id']
    await h.feed(text='/help')
    new = (await h.state_data())['language_message_id']
    assert new != old
    assert h.texts() == ['Выберите язык интерфейса:']
    await h.feed(callback='lang:save',message_id=old)
    assert (await h.state_data())['language_message_id'] == new


async def test_fallback_language_and_no_groups(h):
    await h.feed(text='/start',lang='de')
    assert h.rows[2]['language'] == 'ru'
    calls = await h.feed(uid=3,text='/start',chat_type='group')
    assert calls == [] and 3 not in h.rows

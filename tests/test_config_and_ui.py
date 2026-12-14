import pytest
from config.config import parse_admin_ids, load_config
from app.bot.filters.filters import parse_target
from app.bot.i18n.translator import normalize_language, TRANSLATIONS
from app.bot.keyboards.keyboards import language_keyboard


@pytest.mark.parametrize('value,expected', [('123, 456', frozenset({123,456})), ('', frozenset()), ('123,123', frozenset({123}))])
def test_admin_ids(value, expected):
    assert parse_admin_ids(value) == expected


@pytest.mark.parametrize('value', ['@someone', '-1', '0', str(2**63)])
def test_admin_ids_invalid(value):
    with pytest.raises(ValueError):
        parse_admin_ids(value)


@pytest.mark.parametrize('value,expected', [(None,None), ('',None), ('123456789012',123456789012),
    ('@Alice','Alice'), ('123 reason',123), ('0',None), ('-12',None), ('@',None),
    ('1 OR 1=1',1), ("@x';DROP",None), (str(2**63),None)])
def test_parse_target(value, expected):
    assert parse_target(value) == expected


@pytest.mark.parametrize('value,expected', [(None,'ru'), ('de','ru'), ('en-US','en'), ('ru','ru')])
def test_language(value, expected):
    assert normalize_language(value) == expected


def test_locales_and_keyboard():
    assert set(TRANSLATIONS['ru']) == set(TRANSLATIONS['en'])
    kb = language_keyboard(TRANSLATIONS['en'], 'en')
    buttons = [b for row in kb.inline_keyboard for b in row]
    assert [b.callback_data for b in buttons] == ['lang:en','lang:ru','lang:save','lang:cancel']
    assert sum(b.text.startswith('🔘') for b in buttons) == 1


def test_missing_token(tmp_path, monkeypatch):
    monkeypatch.delenv('BOT_TOKEN', raising=False)
    with pytest.raises(ValueError, match='BOT_TOKEN'):
        load_config(tmp_path / 'missing.env')

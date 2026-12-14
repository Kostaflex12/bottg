from locales.ru.txt import RU
from locales.en.txt import EN

TRANSLATIONS = {'ru': RU, 'en': EN}


def normalize_language(language):
    base = (language or '').lower().split('-')[0].split('_')[0]
    return base if base in TRANSLATIONS else 'ru'


def translate(language):
    return TRANSLATIONS[normalize_language(language)]

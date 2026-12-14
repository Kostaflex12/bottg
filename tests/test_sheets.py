from io import BytesIO

import pytest
from openpyxl import load_workbook
from app.bot.sheets import read_lists, workbook


def test_lists_roundtrip():
    file = workbook(['Интересы', 'Регионы'], [('Музыка', 'Москва'), ('музыка', 'Омск'), ('Спорт', None)])
    assert read_lists(BytesIO(file)) == [['Музыка', 'Спорт'], ['Москва', 'Омск']]


def test_empty_lists():
    assert read_lists(BytesIO(workbook(['Интересы', 'Регионы'], []))) == [[], []]


def test_excel_formula_is_text():
    sheet = load_workbook(BytesIO(workbook(['Название'], [('=1+2',)]))).active
    assert sheet['A2'].data_type == 's'


def test_numeric_catalog_rejected():
    with pytest.raises(ValueError):
        read_lists(BytesIO(workbook(['Интересы', 'Регионы'], [(123, 'Омск')])))

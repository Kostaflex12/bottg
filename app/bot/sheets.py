"""XLSX exchange. Telegram deep links never expose the bot token."""

from io import BytesIO
from zipfile import ZipFile
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def read_lists(data):
    with ZipFile(data) as archive:
        if sum(f.file_size for f in archive.infolist()) > 32_000_000:
            raise ValueError("size")
    data.seek(0)
    book = load_workbook(data, read_only=True, data_only=True)
    try:
        cols = [{}, {}]
        for n, row in enumerate(book.active.iter_rows(max_col=2, values_only=True)):
            if not n and tuple(str(v).strip().lower() for v in row) == ("интересы", "регионы"):
                continue
            for col, value in zip(cols, row):
                if value is None:
                    continue
                if not isinstance(value, str) or len(value.strip()) > 80:
                    raise ValueError("text")
                if value.strip():
                    col.setdefault(value.strip().casefold(), value.strip())
        return [list(c.values()) for c in cols]
    finally:
        book.close()


def workbook(headers, rows):
    book = Workbook()
    sheet = book.active
    sheet.title = "Данные"
    sheet.freeze_panes = "A2"
    sheet.append(headers)
    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor="174665")
        cell.font = Font(color="FFFFFF", bold=True)
        sheet.column_dimensions[get_column_letter(cell.column)].width = 28
    for row in rows:
        sheet.append(row)
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
                if cell.value.startswith("https://t.me/") and headers[cell.column - 1].startswith(
                    "Ссылка"
                ):
                    cell.hyperlink = cell.value
                    cell.style = "Hyperlink"
    sheet.auto_filter.ref = sheet.dimensions
    data = BytesIO()
    book.save(data)
    return data.getvalue()


def name(p):
    return p["first"] + " " + p["last"]


async def report(conn, kind, botname):
    link = f"https://t.me/{botname}?start="
    rows = []
    if kind == "users":
        headers = [
            "№ п/п",
            "Номер телефона",
            "Имя Фамилия",
            "Возраст",
            "Пол",
            "Регион",
            "Интересы",
            "Ссылка на фото",
        ]
        for u in await (
            await conn.execute("SELECT * FROM users WHERE phone IS NOT NULL ORDER BY id")
        ).fetchall():
            p = u["profile"] or {}
            rows.append(
                [
                    len(rows) + 1,
                    u["phone"],
                    name(p) if p else None,
                    p.get("age"),
                    p.get("sex"),
                    p.get("region"),
                    ", ".join(p.get("interests", [])),
                    link + "person_" + str(u["user_id"]) if p.get("photo") else None,
                ]
            )
    else:
        headers = [
            "№ п/п",
            "Название мероприятия",
            "Дата начала мероприятия",
            "Время начала мероприятия",
            "Интерес",
            "Адрес мероприятия",
            "Описание мероприятия",
            "Ссылка на изображение мероприятия",
            "Имя Фамилия организатора мероприятия",
            "Номер телефона организатора мероприятия",
            "Список участников мероприятия",
        ]
        events = await conn.execute("""SELECT e.*,u.profile,u.phone,
            ARRAY(SELECT p.profile FROM attendance a JOIN users p USING(user_id)
            WHERE a.event_id=e.id AND a.joined ORDER BY p.user_id) AS people
            FROM events e JOIN users u ON e.owner_id=u.user_id ORDER BY starts,e.id""")
        for e in await events.fetchall():
            d = e["details"]
            rows.append(
                [
                    len(rows) + 1,
                    d["title"],
                    d["date"],
                    d["time"],
                    ", ".join(d["interests"]),
                    d["address"],
                    d.get("description"),
                    link + "event_" + str(e["id"]) if d.get("photo") else None,
                    name(e["profile"]),
                    e["phone"],
                    ", ".join(name(p) for p in e["people"]),
                ]
            )
    return workbook(headers, rows)

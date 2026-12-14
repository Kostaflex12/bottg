"""Private Telegram conversations for profiles, friends and events."""

import asyncio
import re
from datetime import datetime
from itertools import zip_longest
from secrets import token_hex
from urllib.parse import quote

from aiogram import Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import (
    BufferedInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from psycopg.types.json import Jsonb
from app.bot.sheets import name, read_lists, report, workbook

PROFILE, SOCIAL, EVENTS, HELP, ADMIN = (
    "👤 Мой профиль",
    "💬 Общение",
    "📅 Мероприятия",
    "❓ Помощь",
    "⚙️ Администрирование",
)
FRIENDS, SEARCH, MATCH, FILTER = (
    "Друзья",
    "Поиск друзей",
    "Показать возможных друзей",
    "Условия поиска",
)
THEIRS, MINE, CREATE = "Мероприятия друзей", "Мои мероприятия", "Создать мероприятие"
LOAD, USERS, REPORT, ROLES = (
    "Загрузить списки",
    "Отчет по пользователям",
    "Отчет по мероприятиям",
    "Администраторы",
)
BACK, SKIP, SAVE, CANCEL, DONE = "Назад", "Пропустить", "Сохранить", "Отмена", "Готово"
ADD, REMOVE = "Добавить администратора", "Снять права"
AGES = ["15-20", "21-25", "26-30", "31-35", "36-40"]
STEPS = {
    "profile": ["first", "last", "sex", "age", "region", "interests", "photo", "location"],
    "event": [
        "title",
        "date",
        "time",
        "interests",
        "address",
        "description",
        "photo",
        "invite",
        "confirm",
    ],
    "filter": ["sex", "range", "interests", "region", "find"],
}
PROMPTS = dict(
    first="Введите ваше имя",
    last="Введите вашу фамилию",
    sex="Укажите пол",
    age="Укажите возраст цифрами",
    region="Выберите регион",
    interests="Выберите интересы",
    photo="Загрузите фото в формате JPG, JPEG или PNG",
    location="Укажите местоположение",
    title="Введите название мероприятия",
    date="Дата начала в формате дд.мм.гггг",
    time="Время начала в формате чч:мм по местному времени",
    address="Укажите адрес с городом или отправьте точку на карте",
    description="Добавьте описание мероприятия",
    invite="Пригласите друзей",
    confirm="Сохранить мероприятие?",
    range="Укажите возраст",
    find="Условия заданы",
)
HELP_TEXT = (
    "Создайте анкету в разделе «Мой профиль». В «Общении» найдите друзей по интересам. "
    "В разделе «Мероприятия» можно создать встречу, пригласить друзей или выбрать «Участвовать» в карточке. "
    "/menu — главное меню, /cancel — выйти без сохранения. Время указано для места встречи."
)


def keyboard(*rows):
    return ReplyKeyboardMarkup(
        resize_keyboard=True,
        keyboard=[
            [KeyboardButton(text=x) if isinstance(x, str) else x for x in row]
            for row in rows
            if row
        ],
    )


def inline(*rows):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t, **({"url": v} if v.startswith("https://") else {"callback_data": v})
                )
                for t, v in row
            ]
            for row in rows
            if row
        ]
    )


def label(p):
    return f"{name(p)}, {p['age']}"


def event_text(d):
    return "\n".join(
        filter(
            None,
            [
                f"📅 {d['title']}",
                f"🕒 {d['date']} · {d['time']}",
                "🏷 " + ", ".join(d["interests"]),
                "📍 " + d["address"],
                d.get("description"),
            ],
        )
    )


async def media(bot, uid, d):
    if d.get("photo"):
        send = bot.send_document if d.get("document") else bot.send_photo
        await send(uid, d["photo"])


async def card(bot, uid, e):
    d, eid = e["details"], e["id"]
    buttons = [("Смотреть на карте", f"map:{eid}")]
    if uid == e["owner_id"]:
        buttons.append(("Список участников", f"list:{eid}"))
    elif not e.get("joined"):
        buttons.append(("Участвовать", f"join:{eid}"))
    await media(bot, uid, d)
    await bot.send_message(uid, event_text(d), reply_markup=inline(buttons))


def number(s):
    if re.fullmatch(r"\+?[0-9 ()-]+", s):
        digits = re.sub(r"\D", "", s)
        if 7 <= len(digits) <= 15:
            return digits


class Dialog:
    def __init__(self, bot, state, conn, user, pending):
        self.bot, self.state, self.conn, self.u, self.pending = bot, state, conn, user, pending
        self.uid, self.p = user["user_id"], user["profile"]

    @property
    def admin(self):
        return self.u["role"] == "admin" and bool(self.u["phone"])

    async def one(self, sql, *args):
        return await (await self.conn.execute(sql, args)).fetchone()

    async def all(self, sql, *args):
        return await (await self.conn.execute(sql, args)).fetchall()

    async def say(self, text, markup=None):
        return await self.bot.send_message(self.uid, text, reply_markup=markup)

    async def home(self, text="Главное меню"):
        await self.state.clear()
        if not self.u["phone"]:
            return await self.phone()
        if not self.p and not self.admin:
            if text == "Регистрация отменена":
                return await self.say(text, keyboard(["Запустить"]))
            return await self.begin("profile")
        await self.say(
            text, keyboard([PROFILE, SOCIAL], [EVENTS, HELP], [ADMIN] if self.admin else [])
        )

    async def phone(self):
        await self.state.set_data({"mode": "phone"})
        await self.say(
            "Поделитесь своим номером через кнопку Telegram. Номер нужен для входа и проверки прав. "
            "Анкета видна другим пользователям, номер доступен администраторам.",
            keyboard([KeyboardButton(text="Предоставить номер", request_contact=True)]),
        )

    async def authorize(self, m):
        c = m.contact
        phone = c and number(c.phone_number)
        if not phone or c.user_id != self.uid:
            return await self.phone()
        await self.one("SELECT pg_advisory_xact_lock(hashtext(%s))", phone)
        if await self.one("SELECT 1 FROM users WHERE phone=%s AND user_id<>%s", phone, self.uid):
            return await self.say(
                "Этот номер уже связан с другой учётной записью. Обратитесь к администратору."
            )
        if self.u["role"] == "admin" and not self.u["phone"]:
            await self.conn.execute(
                "INSERT INTO administrators VALUES(%s) ON CONFLICT DO NOTHING", (phone,)
            )
        role = (
            "admin"
            if await self.one("SELECT 1 FROM administrators WHERE phone=%s", phone)
            else "user"
        )
        await self.conn.execute(
            "UPDATE users SET phone=%s,role=%s WHERE user_id=%s", (phone, role, self.uid)
        )
        self.u.update(phone=phone, role=role)
        if role == "admin":
            return await self.panel()
        await self.home()

    async def begin(self, mode):
        await self.state.set_data(dict(mode=mode, idx=0, d={}, nonce=token_hex(12)))
        await self.ask()

    async def ask(self):
        s = await self.state.get_data()
        mode, d = s["mode"], s["d"]
        key = STEPS[mode][s["idx"]]
        prompt = PROMPTS[key]
        rows = []
        if key in ("region", "interests", "invite"):
            await self.say(prompt, keyboard([CANCEL]))
            if key == "invite":
                options = [[u["user_id"], label(u["profile"])] for u in await self.friends()]
            else:
                options = [
                    [v, v]
                    for v in (await self.one("SELECT items FROM catalog WHERE kind=%s", key))[
                        "items"
                    ]
                ]
            await self.state.update_data(options=options, page=0)
            return await self.picker()
        if key == "sex":
            rows = [["Муж", "Жен"]]
            if mode == "profile":
                rows.append([SKIP])
        elif key == "range":
            rows = [AGES[:3], AGES[3:]]
        elif key in ("photo", "description"):
            rows = [[SKIP]]
        elif key in ("location", "address"):
            rows = [[KeyboardButton(text="Отправить геопозицию", request_location=True)]]
            if key == "location":
                rows.append([SKIP])
        elif key == "find":
            rows = [["Начать поиск"]]
        elif key == "confirm":
            await media(self.bot, self.uid, d)
            prompt = event_text(d) + f"\nПриглашений: {len(d.get('invite',[]))}\n\n" + prompt
            rows = [[SAVE]]
        await self.say(prompt, keyboard(*rows, [CANCEL]))

    async def picker(self, msg=None):
        s = await self.state.get_data()
        key = STEPS[s["mode"]][s["idx"]]
        options, page = s["options"], s["page"]
        prefix = f"pick:{s['nonce']}:{s['idx']}:"
        multi = key != "region" and s["mode"] != "filter"
        selected = s["d"].get(key, [])
        rows = []
        for i, (value, title) in enumerate(options[page : page + 8], page):
            mark = "✅ " if value in selected else ("Пригласить · " if key == "invite" else "")
            rows.append([(mark + title, prefix + str(i))])
        rows.append([("←", prefix + "prev")] if page else [])
        if page + 8 < len(options):
            rows[-1].append(("→", prefix + "next"))
        if multi:
            rows.append([(DONE, prefix + "done")])
        title = PROMPTS[key] if options else "Друзей пока нет. Нажмите «Готово»."
        if multi:
            title += f" · Выбрано {len(selected)}"
        if msg:
            await msg.edit_text(title, reply_markup=inline(*rows))
        else:
            await self.say(title, inline(*rows))

    async def pick(self, q, s):
        _, nonce, idx, action = q.data.split(":")
        if nonce != s.get("nonce") or idx != str(s.get("idx")) or "options" not in s:
            return await self.say("Этот выбор уже завершён.")
        key = STEPS[s["mode"]][s["idx"]]
        if action in ("prev", "next"):
            page = s["page"] + (8 if action == "next" else -8)
            if 0 <= page < len(s["options"]):
                await self.state.update_data(page=page)
                await self.picker(q.message)
            return
        d = s["d"]
        if action == "done":
            if key == "interests" and not d.get(key):
                return await self.say("Выберите хотя бы один интерес.")
        else:
            value = s["options"][int(action)][0]
            if key == "region" or s["mode"] == "filter":
                d[key] = value
            else:
                values = d.setdefault(key, [])
                if value in values:
                    values.remove(value)
                elif key == "interests" and len(", ".join(values + [value])) > 700:
                    return await self.say("Слишком много интересов. Завершите выбор.")
                else:
                    values.append(value)
                await self.state.update_data(d=d)
                return await self.picker(q.message)
        await q.message.edit_reply_markup(reply_markup=None)
        await self.advance(s)

    async def advance(self, s):
        mode, d = s["mode"], s["d"]
        if s["idx"] + 1 < len(STEPS[mode]):
            s.pop("options", None)
            s["idx"] += 1
            await self.state.set_data(s)
            return await self.ask()
        if mode == "profile":
            await self.conn.execute(
                "UPDATE users SET profile=%s WHERE user_id=%s", (Jsonb(d), self.uid)
            )
            self.p = d
            return await self.home("✅ Анкета сохранена")
        if mode == "filter":
            await self.state.clear()
            return await self.search(d)
        await self.save_event(s)

    async def answer(self, m, s, t):
        mode, d = s["mode"], s["d"]
        key = STEPS[mode][s["idx"]]
        if key in ("region", "interests", "invite"):
            return await self.picker()
        if key in ("first", "last") and not re.fullmatch("[А-Яа-яЁёA-Za-z]{1,60}", t):
            return await self.say("❗ Не похоже на имя или фамилию. Используйте только буквы.")
        if key == "age":
            if not re.fullmatch("[0-9]{1,3}", t) or not 1 <= int(t) <= 120:
                return await self.say("❗ Не похоже на возраст. Попробуйте ещё раз.")
            t = int(t)
        if key in ("date", "time"):
            pattern, fmt = (
                ("[0-9]{2}\\.[0-9]{2}\\.[0-9]{4}", "%d.%m.%Y")
                if key == "date"
                else ("[0-9]{2}:[0-9]{2}", "%H:%M")
            )
            try:
                if not re.fullmatch(pattern, t):
                    raise ValueError
                datetime.strptime(t, fmt)
            except ValueError:
                return await self.say("❗ Проверьте дату или время. " + PROMPTS[key])
        if key == "sex" and t not in (
            ["Муж", "Жен", SKIP] if mode == "profile" else ["Муж", "Жен"]
        ):
            return await self.say("Используйте кнопки для выбора пола.")
        if (
            (key == "range" and t not in AGES)
            or (key == "find" and t != "Начать поиск")
            or (key == "confirm" and t != SAVE)
        ):
            return await self.say("Выберите действие на клавиатуре.")
        if key in ("title", "address", "description"):
            if key == "address" and m.location:
                t = f"{m.location.latitude}, {m.location.longitude}"
                d["point"] = [m.location.latitude, m.location.longitude]
            limit = {"title": 120, "address": 300, "description": 1800}[key]
            if not t or len(t) > limit:
                return await self.say(f"Введите текст от 1 до {limit} символов.")
        if key == "photo" and t != SKIP:
            if m.photo:
                t = m.photo[-1].file_id
            elif (
                m.document
                and re.search(r"\.(jpg|jpeg|png)$", m.document.file_name or "", re.I)
                and (m.document.file_size or 0) <= 10_000_000
            ):
                data = await self.bot.download(m.document)
                if not data.read(8).startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
                    return await self.say(PROMPTS[key])
                d["document"] = True
                t = m.document.file_id
            else:
                return await self.say("❗ Нужен файл JPG, JPEG или PNG до 10 МБ.")
        if key == "location" and t != SKIP:
            if not m.location:
                return await self.say("Поделитесь геопозицией или пропустите этот шаг.")
            t = [m.location.latitude, m.location.longitude]
        if key not in ("find", "confirm") and not (
            key in ("photo", "location", "description", "sex") and t == SKIP
        ):
            d[key] = t
        await self.advance(s)

    async def friends(self):
        return await self.all(
            """SELECT u.* FROM friends f JOIN users u ON u.user_id=f.friend_id
            WHERE owner_id=%s AND NOT banned AND profile IS NOT NULL ORDER BY u.id""",
            self.uid,
        )

    async def people(self, users, add):
        if not users:
            return await self.say(
                "Пользователи не найдены. Попробуйте изменить условия поиска."
                if add
                else "Список друзей пока пуст."
            )
        for u in users:
            uid = u["user_id"]
            await self.say(
                label(u["profile"]),
                inline(
                    [("Чат", f"chat:{uid}")]
                    + ([("Добавить в друзья", f"add:{uid}")] if add else [])
                ),
            )

    async def search(self, d):
        low, high = map(int, d["range"].split("-"))
        choices = await self.all(
            """SELECT * FROM users WHERE NOT banned AND user_id<>%s
            AND profile->>'region'=%s AND (%s::text IS NULL OR profile->>'sex'=%s)
            AND (profile->>'age')::int BETWEEN %s AND %s AND (profile->'interests') ?| %s::text[]
            AND NOT EXISTS(SELECT 1 FROM friends WHERE owner_id=%s AND friend_id=users.user_id)
            ORDER BY id""",
            self.uid,
            d["region"],
            d.get("sex"),
            d.get("sex"),
            low,
            high,
            d["interests"] if isinstance(d["interests"], list) else [d["interests"]],
            self.uid,
        )
        await self.say("Результаты поиска", keyboard([FILTER], [BACK]))
        await self.people(choices, True)

    async def save_event(self, s):
        d = s["d"]
        starts = datetime.strptime(d["date"] + " " + d["time"], "%d.%m.%Y %H:%M")
        invited = set(d.pop("invite", []))
        e = await self.one(
            """INSERT INTO events(owner_id,starts,details,draft_id) VALUES(%s,%s,%s,%s)
            ON CONFLICT DO NOTHING RETURNING *""",
            self.uid,
            starts,
            Jsonb(d),
            s["nonce"],
        )
        if e:
            for friend in await self.friends():
                uid = friend["user_id"]
                if uid in invited:
                    await self.conn.execute(
                        "INSERT INTO attendance(event_id,user_id) VALUES(%s,%s)", (e["id"], uid)
                    )
                    self.pending.append((uid, label(self.p), e))
        await self.home("✅ Мероприятие сохранено в разделе «Мои мероприятия».")

    async def listings(self, own):
        rows = await self.all(
            """SELECT e.*,a.joined FROM events e LEFT JOIN attendance a ON
            a.event_id=e.id AND a.user_id=%s WHERE CASE WHEN %s THEN e.owner_id=%s ELSE
            e.owner_id<>%s AND (a.user_id IS NOT NULL OR EXISTS(
            SELECT 1 FROM friends f WHERE f.owner_id=e.owner_id AND f.friend_id=%s)) END ORDER BY starts,e.id""",
            self.uid,
            own,
            self.uid,
            self.uid,
            self.uid,
        )
        if not rows:
            return await self.say("Здесь пока нет мероприятий.")
        for e in rows:
            await card(self.bot, self.uid, e)

    async def callback(self, q):
        await q.answer()
        if not self.u["phone"]:
            return await self.phone()
        if q.data.startswith("pick:"):
            return await self.pick(q, await self.state.get_data())
        if not self.p:
            return await self.begin("profile")
        if not re.fullmatch(r"(chat|add|join|list|map):[0-9]{1,18}", q.data):
            return await self.say("Кнопка устарела. Нажмите /menu.")
        op, raw = q.data.split(":")
        uid = int(raw)
        if op in ("chat", "add"):
            target = await self.one(
                "SELECT profile FROM users WHERE user_id=%s AND NOT banned AND profile IS NOT NULL",
                uid,
            )
            if not target or uid == self.uid:
                return await self.say("Пользователь недоступен.")
            if op == "add":
                await self.conn.execute(
                    "INSERT INTO friends VALUES(%s,%s) ON CONFLICT DO NOTHING", (self.uid, uid)
                )
                return await self.say("✅ В списке друзей · " + label(target["profile"]))
            await self.state.set_data({"mode": "chat", "peer": uid})
            return await self.say(
                "Чат · "
                + label(target["profile"])
                + "\nСледующие сообщения будут отправлены собеседнику.",
                keyboard([BACK]),
            )
        e = await self.one(
            """SELECT e.* FROM events e WHERE id=%s AND (owner_id=%s OR
            EXISTS(SELECT 1 FROM friends WHERE owner_id=e.owner_id AND friend_id=%s) OR
            EXISTS(SELECT 1 FROM attendance WHERE event_id=e.id AND user_id=%s))""",
            uid,
            self.uid,
            self.uid,
            self.uid,
        )
        if not e:
            return await self.say("Мероприятие недоступно.")
        if op == "map":
            d = e["details"]
            url = "https://yandex.ru/maps/?text=" + quote(d["address"])
            if "point" in d:
                lat, lon = d["point"]
                await self.bot.send_location(self.uid, lat, lon)
                url = f"https://yandex.ru/maps/?pt={lon},{lat},pm2rdm&z=16"
            return await self.say(
                d["title"] + "\n📍 " + d["address"], inline([("Открыть Яндекс.Карты", url)])
            )
        if op == "list" and e["owner_id"] == self.uid:
            rows = await self.all(
                "SELECT profile FROM attendance JOIN users USING(user_id) WHERE event_id=%s AND joined",
                uid,
            )
            names = [label(u["profile"]) for u in rows]
            for i in range(0, len(names), 25):
                await self.say("\n".join(names[i : i + 25]))
            if not names:
                await self.say("Пока никто не записался.")
        if op == "join" and e["owner_id"] != self.uid:
            await self.conn.execute(
                """INSERT INTO attendance VALUES(%s,%s,true)
                ON CONFLICT(event_id,user_id) DO UPDATE SET joined=true""",
                (uid, self.uid),
            )
            try:
                await q.message.edit_reply_markup(
                    reply_markup=inline([("Смотреть на карте", "map:" + raw)])
                )
            except TelegramBadRequest:
                pass
            await self.say("✅ Вы участвуете · " + e["details"]["title"])

    async def panel(self):
        await self.state.clear()
        if self.admin:
            await self.say(
                "Администрирование",
                keyboard([LOAD], [USERS], [REPORT], [ROLES], [EVENTS, PROFILE], [BACK]),
            )
        else:
            await self.home()

    async def file(self, data, title):
        await self.bot.send_document(self.uid, BufferedInputFile(data, filename=title + ".xlsx"))

    async def administration(self, m, t, s):
        if t == ADMIN:
            return await self.panel()
        if t in (USERS, REPORT):
            kind = "users" if t == USERS else "events"
            return await self.file(
                await report(self.conn, kind, (await self.bot.me()).username), kind
            )
        if t == LOAD:
            cols = {r["kind"]: r["items"] for r in await self.all("SELECT * FROM catalog")}
            await self.file(
                workbook(["Интересы", "Регионы"], zip_longest(cols["interests"], cols["region"])),
                "lists",
            )
            await self.state.set_data({"mode": "upload"})
            return await self.say(
                "Отправьте .xlsx до 5 МБ. Столбец A — интересы, B — регионы. Оба списка будут заменены.",
                keyboard([CANCEL]),
            )
        if t == ROLES:
            phones = await self.all("SELECT phone FROM administrators ORDER BY phone")
            return await self.say(
                "Администраторы\n" + "\n".join("+" + p["phone"] for p in phones),
                keyboard([ADD], [REMOVE], [BACK]),
            )
        if t in (ADD, REMOVE):
            await self.state.set_data({"mode": "role", "grant": t == ADD})
            return await self.say(
                "Введите номер Telegram с кодом страны, например +79991234567.", keyboard([CANCEL])
            )
        if s.get("mode") == "role":
            phone = number(t)
            if not phone or phone == self.u["phone"]:
                return await self.say("Укажите корректный номер другого пользователя.")
            await self.one("SELECT pg_advisory_xact_lock(hashtext(%s))", phone)
            if s["grant"]:
                await self.conn.execute(
                    "INSERT INTO administrators VALUES(%s) ON CONFLICT DO NOTHING", (phone,)
                )
            else:
                await self.conn.execute("DELETE FROM administrators WHERE phone=%s", (phone,))
            await self.conn.execute(
                "UPDATE users SET role=%s WHERE phone=%s",
                ("admin" if s["grant"] else "user", phone),
            )
            await self.say("Список обновлён.")
            return await self.panel()
        if s.get("mode") == "upload":
            if (
                not m.document
                or not (m.document.file_name or "").lower().endswith(".xlsx")
                or (m.document.file_size or 0) > 5_000_000
            ):
                return await self.say("Загрузите файл Excel .xlsx до 5 МБ.")
            try:
                interests, regions = await asyncio.to_thread(
                    read_lists, await self.bot.download(m.document)
                )
            except Exception:
                return await self.say(
                    "Проверьте файл Excel. Используйте текст до 80 символов в каждой ячейке."
                )
            if not interests or not regions:
                return await self.say("Файл не содержит данных в одном или обоих столбцах.")
            for kind, values in [("interests", interests), ("region", regions)]:
                await self.conn.execute("UPDATE catalog SET items=%s WHERE kind=%s", (values, kind))
            await self.say("✅ Файл успешно загружен. Списки обновлены.")
            return await self.panel()
        await self.panel()

    async def message(self, m):
        t = (m.text or "").strip()
        s = await self.state.get_data()
        mode = s.get("mode")
        if t.split(" ")[0].split("@")[0] == "/start":
            await self.state.clear()
            match = re.fullmatch(r"/start (person|event)_([0-9]{1,18})", t)
            if match and self.admin:
                sql = (
                    "SELECT profile AS d FROM users WHERE user_id=%s"
                    if match[1] == "person"
                    else "SELECT details AS d FROM events WHERE id=%s"
                )
                row = await self.one(sql, int(match[2]))
                if row and row["d"] and row["d"].get("photo"):
                    await media(self.bot, self.uid, row["d"])
            if not self.u["phone"]:
                return await self.say(
                    "Здесь можно найти друзей по интересам, создать мероприятие и пригласить участников.",
                    keyboard(["Запустить"]),
                )
            return await self.home()
        if t == "/help":
            return await self.say(HELP_TEXT)
        if not self.u["phone"] or mode == "phone":
            return await self.authorize(m)
        if t in ("/cancel", "/menu", CANCEL, BACK, "/events", "/admin"):
            if t == "/events" and not self.p:
                await self.say("Сначала заполните анкету для участия и создания мероприятий.")
                return await self.begin("profile")
            if t == "/events" and self.p:
                await self.state.clear()
                return await self.say(EVENTS, keyboard([THEIRS], [MINE], [CREATE], [BACK]))
            if t == "/admin" and self.admin:
                return await self.panel()
            await self.home(
                "Регистрация отменена"
                if mode == "profile" and t in (CANCEL, "/cancel") and not self.p
                else "Главное меню"
            )
            if mode == "chat" and t == BACK:
                await self.people(await self.friends(), False)
            return
        if mode in STEPS:
            if mode == "profile" and t in (PROFILE, SOCIAL, EVENTS, HELP, ADMIN):
                return await self.ask()
            return await self.answer(m, s, t)
        if mode == "chat":
            if m.contact or m.location or t.startswith("/"):
                return await self.say(
                    "Используйте /menu для выхода. Контакты и геопозиция не пересылаются."
                )
            peer = s["peer"]
            if await self.one(
                "SELECT 1 FROM users WHERE user_id=%s AND NOT banned AND is_alive", peer
            ):
                try:
                    await m.copy_to(
                        peer,
                        reply_markup=inline(
                            [(f"Ответить · {name(self.p)[:40]}", f"chat:{self.uid}")]
                        ),
                    )
                    return
                except TelegramAPIError:
                    pass
            return await self.say("Не удалось доставить сообщение.")
        if t == HELP:
            return await self.say(HELP_TEXT)
        if self.admin and (
            mode in ("upload", "role")
            or t in (ADMIN, LOAD, USERS, REPORT, ROLES, ADD, REMOVE, "/admin")
        ):
            return await self.administration(m, t, s)
        if not self.p and t in (EVENTS, "/events", SOCIAL, PROFILE):
            await self.say("Сначала заполните анкету для участия и создания мероприятий.")
        if not self.p or t == "Редактировать данные":
            return await self.begin("profile")
        if t == PROFILE:
            p = self.p
            await media(self.bot, self.uid, p)
            return await self.say(
                "\n".join(
                    filter(None, [label(p), p.get("sex"), p["region"], ", ".join(p["interests"])])
                ),
                keyboard(["Редактировать данные"], [BACK]),
            )
        if t == SOCIAL:
            return await self.say(SOCIAL, keyboard([FRIENDS, SEARCH], [BACK]))
        if t == FRIENDS:
            return await self.people(await self.friends(), False)
        if t == SEARCH:
            return await self.say(SEARCH, keyboard([MATCH], [FILTER], [BACK]))
        if t == MATCH:
            age = self.p["age"]
            return await self.search(
                {
                    **self.p,
                    "range": next(
                        (r for r in AGES if int(r[:2]) <= age <= int(r[3:])), f"{age}-{age}"
                    ),
                }
            )
        if t == FILTER:
            return await self.begin("filter")
        if t in (EVENTS, "/events"):
            return await self.say(EVENTS, keyboard([THEIRS], [MINE], [CREATE], [BACK]))
        if t in (THEIRS, MINE):
            return await self.listings(t == MINE)
        if t == CREATE:
            return await self.begin("event")
        await self.home()


def make_router():
    router = Router(name="events")

    @router.message()
    async def message(message, bot, state, conn, user_row, pending):
        await Dialog(bot, state, conn, user_row, pending).message(message)

    @router.callback_query()
    async def callback(callback_query, bot, state, conn, user_row, pending):
        await Dialog(bot, state, conn, user_row, pending).callback(callback_query)

    return router

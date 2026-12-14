# Telegram эхо-бот с PostgreSQL и Redis

Готовый учебный проект по документу «Итог_БД_ТГ_aiogram.docx». Бот возвращает копии сообщений, хранит пользователей и статистику в PostgreSQL, позволяет выбрать русский или английский интерфейс, а администратору — банить пользователей и смотреть топ-5. Незавершённый выбор языка хранится в Redis и переживает перезапуск приложения.

Проект рассчитан на **Windows 10/11, обычный CPython 3.14 x64 и VS Code**. Python запускается на Windows, PostgreSQL 17 и Redis 7.4 — в Docker. Дополнительный pgAdmin доступен по желанию. Нужен интернет для установки библиотек, загрузки образов и работы Telegram.

## 1. Установите программы

1. Установите [Python 3.14 x64](https://www.python.org/downloads/windows/). Используйте обычную сборку, не free-threaded. В установщике включите добавление Python в PATH, если такой пункт есть.
2. Установите [Visual Studio Code](https://code.visualstudio.com/) и расширения **Python** и **Python Debugger** от Microsoft.
3. Установите [Docker Desktop для Windows](https://docs.docker.com/desktop/setup/install/windows-install/), включите рекомендуемый WSL 2 backend. Если установщик попросит перезагрузить компьютер — сделайте это. Запустите Docker Desktop, дождитесь запуска Linux engine.
4. Распакуйте ZIP, например в `C:\Projects\db_echo_bot`. В VS Code выберите **File → Open Folder** и откройте именно папку, где лежат `main.py`, `.env.example` и `docker-compose.yml`.
5. Откройте **Terminal → New Terminal**. Ниже все команды предназначены для **PowerShell** и выполняются из этой папки.

Проверьте:

```powershell
py -3.14 --version
docker version
docker compose version
```

В первой команде должно быть `Python 3.14.x`; `docker version` должен показывать и Client, и Server. Если `py` не найден, попробуйте `python --version`. Если это именно 3.14, заменяйте далее `py -3.14` на `python`. Если Docker не найден после установки, полностью перезапустите VS Code.

## 2. Подготовьте Python

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
```

`requirements-dev.txt` устанавливает и приложение, и тесты. Для запуска без тестов достаточно `requirements.txt`. Версии всех зависимостей зафиксированы после проверки на Python 3.14.6.

Нажмите **Ctrl+Shift+P → Python: Select Interpreter → Enter interpreter path** и выберите `C:\Projects\db_echo_bot\.venv\Scripts\python.exe` (с учётом вашего пути).

Активация окружения не требуется: команды явно используют нужный Python. Поэтому менять ExecutionPolicy PowerShell не нужно.

## 3. Создайте .env и впишите BOT_TOKEN

Выполните один раз:

```powershell
Copy-Item .env.example .env
```

Файл **`.env` должен находиться в корне проекта, рядом с `main.py`**, а не внутри `.venv`, `config` или `app`. Если `.env` уже существует, не перезаписывайте его этой командой.

Откройте `.env` в VS Code. В Telegram откройте официальный [@BotFather](https://t.me/BotFather), отправьте `/newbot`, задайте имя и username. Скопируйте выданный токен в строку:

```dotenv
BOT_TOKEN=сюда_полностью_вставьте_токен_от_BotFather
ADMIN_IDS=ваш_числовой_Telegram_ID
```

Не вставляйте токен в `main.py`, `README.md` или `.env.example`. Не присылайте его в чат. Если токен раскрыт, перевыпустите его через BotFather. В архиве настоящего токена нет.

`ADMIN_IDS` — **личный числовой ID пользователя**, не номер телефона, не `@username` и не ID бота из начала токена. Получить его можно через выбранного вами бота для просмотра Telegram ID. Другой способ без стороннего бота: сначала запустить проект с пустым `ADMIN_IDS=`, отправить `/start` и посмотреть `user_id` своей записи через pgAdmin (раздел 8). Затем назначить роль командой из раздела 5.

Для нескольких администраторов:

```dotenv
ADMIN_IDS=123456789,987654321
```

До первого запуска задайте собственные значения `POSTGRES_PASSWORD`, `REDIS_PASSWORD` и `PGADMIN_DEFAULT_PASSWORD`. Для простого локального запуска удобно использовать длинные пароли из латинских букв и цифр, без `$`, пробелов и кавычек. Остальные значения можно оставить:

```dotenv
POSTGRES_DB=echo_bot
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_USER=echo_bot
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_DATABASE=1
REDIS_USERNAME=default
```

Сохраните файл **Ctrl+S**. Переменные окружения Windows имеют приоритет над `.env`; не задавайте противоречащие значения в двух местах. Файл загружается по расположению проекта, а не случайной рабочей папке терминала.

## 4. Запустите базы и бота

```powershell
docker compose up -d --wait postgres redis
.\.venv\Scripts\python.exe -m migrations.create_tables
.\.venv\Scripts\python.exe -m scripts.check_services
.\.venv\Scripts\python.exe main.py
```

Ожидаемый результат: миграция завершена; `PostgreSQL ... OK`, `Redis ... OK`; затем сообщение о запуске polling. Миграции можно повторять: существующие данные не удаляются. Это начальная учебная миграция, а не автоматическое обновление любой произвольной старой схемы.

Терминал с ботом должен оставаться открытым. Найдите **своего созданного бота** в Telegram и отправьте `/start`, затем обычный текст. Бот должен вернуть текст. Отдельно проверьте фото, документ и стикер. Контент, который Telegram не разрешает копировать, обрабатывается понятным ответом.

Для отладки в VS Code можно остановить процесс сочетанием **Ctrl+C**, затем нажать **F5** и выбрать **Telegram echo bot**. Не запускайте одновременно две копии с одним токеном.

## 5. Администратор

Список `ADMIN_IDS` используется **при первом добавлении пользователя**, как в исходном документе. Затем роль хранится в `users.role`; обычный `/start` не перезаписывает роль и не снимает бан.

Если ваш ID был в `.env` до первого обращения, отправьте `/start`, затем `/help`: в справке должны быть `/ban`, `/unban`, `/statistics`.

Если вы уже обращались к боту до заполнения `ADMIN_IDS`, выполните в **новом терминале** из корня проекта, заменив пример своим ID:

```powershell
.\.venv\Scripts\python.exe -m scripts.set_role 123456789 admin
```

После этого отправьте `/start` в Telegram для обновления меню. Для снятия прав:

```powershell
.\.venv\Scripts\python.exe -m scripts.set_role 123456789 user
```

Команда работает только с существующей записью. Изменение `ADMIN_IDS` само по себе не изменяет роли уже зарегистрированных пользователей. После изменения `.env` перезапустите Python-процесс.

Администратор может отправлять:

```text
/ban 123456789
/ban @username
/unban 123456789
/unban @username
/statistics
```

Пользователь должен уже существовать в базе. Username изменяемый и может устареть, поэтому надёжнее использовать ID. Если одному username соответствуют несколько записей, бот попросит ID. Бан действует и на администратора: не баньте собственную единственную администраторскую запись. Если это случилось, в pgAdmin выполните `UPDATE users SET banned = false WHERE user_id = 123456789;`, подставив свой ID.

## 6. Язык и статистика

`/lang` открывает русский и английский языки с радио-кнопками. Нажатие языка меняет предварительный просмотр, **Сохранить** записывает его в PostgreSQL и обновляет Menu, **Отмена** оставляет старый язык. Пока выбор не закончен, любое сообщение кроме `/start` переносит клавиатуру вниз чата. `/start` отменяет выбор. Устаревшие кнопки не изменяют настройки.

Поддерживаются личные чаты. При первом контакте берётся язык Telegram; для неподдерживаемого или отсутствующего языка используется русский. Повторный `/start` сохраняет выбранный язык, роль и бан.

В `activity` хранится одна строка на пользователя в день **по UTC**. Обработанные сообщения и нажатия увеличивают счётчик; `/statistics` показывает пять самых активных пользователей за всё время. Текущий вызов `/statistics` попадёт в счётчик после формирования ответа, как в документе. Апдейты забаненного пользователя не учитываются. Известные пользователи учитываются также при блокировке/разблокировке бота; `is_alive` обновляется даже у забаненного пользователя.

## 7. Проверка проекта

Без Telegram и без запущенных баз:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Тесты взаимодействия с инфраструктурой будут пропущены. Чтобы выполнить **все** тесты, сначала запустите PostgreSQL и Redis и настройте `.env`, затем:

```powershell
$env:RUN_INTEGRATION="1"
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:RUN_INTEGRATION
```

Для тестов не нужен настоящий BOT_TOKEN. Они создают временную схему PostgreSQL со случайным именем и отдельные Redis-ключи, затем удаляют только их. Пользователь БД должен иметь право CREATE SCHEMA (пользователь, созданный данным Compose, имеет его). Telegram API заменён тестовым транспортом: тесты ничего не отправляют людям. Итоги выполненных проверок — в `VERIFICATION.md`.

Ручная проверка с настоящим токеном: `/start`, `/help`, текст/медиа; `/lang` → переключение → сохранение; отмена; `/start` из режима языка; администраторский бан второго аккаунта, отсутствие эхо у него, снятие бана; `/statistics`; блокировка/разблокировка бота и проверка `is_alive` в БД.

## 8. Просмотр БД через pgAdmin

```powershell
docker compose --profile admin up -d pgadmin
```

Откройте [http://localhost:5050](http://localhost:5050) и войдите с `PGADMIN_DEFAULT_EMAIL` и `PGADMIN_DEFAULT_PASSWORD` из `.env`.

Выберите **Register → Server**: Name — `Echo bot`; на вкладке Connection укажите Host — **postgres**, Port — **5432**, Maintenance database — значение `POSTGRES_DB`, Username — `POSTGRES_USER`, Password — `POSTGRES_PASSWORD`. Здесь нужен `postgres`, потому что pgAdmin работает в контейнере; Python на Windows подключается к `127.0.0.1`.

Откройте Query Tool и выполните:

```sql
SELECT user_id, username, role, language, is_alive, banned FROM users;
SELECT user_id, activity_date, actions FROM activity ORDER BY activity_date DESC;
```

## 9. Остановка и повторный запуск

Остановить бота: **Ctrl+C** в его терминале. Остановить инфраструктуру:

```powershell
docker compose stop
```

Позже снова выполните `docker compose up -d --wait postgres redis`, затем `.\.venv\Scripts\python.exe main.py`. Повторная установка зависимостей и создание `.env` не нужны. Таблицы, Redis FSM и pgAdmin сохраняются в именованных Docker volumes. **Не используйте `docker compose down -v`, если хотите сохранить данные.**

## 10. Если не запускается

| Сообщение или симптом | Что проверить |
| --- | --- |
| `py` не найден | Переоткройте VS Code; проверьте установку Python и `python --version`. |
| `ModuleNotFoundError` | Используйте `.\.venv\Scripts\python.exe`; установите `requirements-dev.txt`. |
| `Token is invalid` / `Unauthorized` | В `.env` нужен полный действующий токен BotFather, без пробелов. |
| Docker Server недоступен | Запустите Docker Desktop с Linux engine; дождитесь готовности. |
| Порт занят или запрещён Windows | В `.env` измените `POSTGRES_PORT`, например на `55432`, или `REDIS_PORT` на `16379`; повторите `docker compose up -d --wait postgres redis`. |
| `connection refused` / pool timeout | `docker compose ps`, затем `docker compose logs --tail 50 postgres redis`; проверьте порты и пароли `.env`. |
| `password authentication failed` после изменения пароля | Инициализированный PostgreSQL volume сохраняет прежний пароль. Верните его в `.env` либо измените пароль в самой БД. Не удаляйте volume с нужными данными. |
| `relation users does not exist` | Выполните `.\.venv\Scripts\python.exe -m migrations.create_tables`. |
| `Conflict: terminated by other getUpdates` | Остановите другие экземпляры того же бота, в том числе запущенные через F5. |
| Ошибка о webhook | Токен ранее использовался приложением с webhook. Удалите webhook в том приложении либо создайте отдельного тестового бота. |
| Нет команд администратора | Проверьте личный `user_id`, затем раздел 5 и команду `scripts.set_role`. |
| Бот молчит | Проверьте, запущен ли Python; личный ли чат; `banned` в БД; доступ к Telegram. |

## Устройство проекта

`main.py` — запуск; `config/` — настройки; `app/bot/handlers/` — команды; `middlewares/` — транзакции, бан, статистика, переводы; `keyboards/` — меню; `states/` — FSM; `app/infrastructure/database/` — psycopg и SQL; `migrations/` — создание таблиц; `locales/` — переводы; `scripts/` — диагностика и роли; `tests/` — проверки.

Схема обработки: Redis блокирует одновременную обработку действий одного пользователя → соединение из пула → транзакция PostgreSQL → проверка пользователя/бана → выбор перевода → обработчик → счётчик активности → commit/rollback → возврат соединения. Блокировка Redis рассчитана на обычные короткие обработчики, с таймаутом 120 секунд.

PostgreSQL-транзакция не является общей транзакцией с Redis и Telegram. При сетевом сбое уже отправленное сообщение невозможно «откатить», а состояние Redis может потребовать повторного `/start`. Проект сохраняет учебную архитектуру документа; не обещает exactly-once доставку. Миграция создаёт начальную схему; для последующего развития БД понадобятся отдельные версионированные миграции.

## Совместимость и соответствие документу

Полная карта требований и объяснение изменений — `REQUIREMENTS.md`. В документе прямо выбран первый вариант без ORM: psycopg, пул и SQL. Этот подход сохранён; SQLAlchemy не добавлялась.

Оригинальные зависимости 2025 года заменены проверенным набором для 3.14. Совместимость подтверждена установкой и выполнением тестов; также см. [aiogram на PyPI](https://pypi.org/project/aiogram/3.33.0/) и [документацию psycopg по Windows asyncio](https://www.psycopg.org/psycopg3/docs/advanced/async.html). В приложении используется `asyncio.Runner` с `SelectorEventLoop`, без устаревшей настройки event-loop policy.

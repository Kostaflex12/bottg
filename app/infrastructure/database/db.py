"""Parameterized SQL. Connections and transactions are owned by middleware."""


async def get_user(conn, user_id):
    cursor = await conn.execute('SELECT * FROM users WHERE user_id = %s', (user_id,))
    return await cursor.fetchone()


async def ensure_user(conn, user, language, admin_ids):
    # Preserve DB role, saved language and ban on subsequent /start.
    cursor = await conn.execute('''
        INSERT INTO users(user_id, username, language, role, is_alive, banned)
        VALUES (%s, %s, %s, %s, TRUE, FALSE)
        ON CONFLICT(user_id) DO UPDATE SET username = EXCLUDED.username
        RETURNING *
    ''', (user.id, user.username, language, 'admin' if user.id in admin_ids else 'user'))
    return await cursor.fetchone()


async def set_alive(conn, user_id, alive):
    await conn.execute('UPDATE users SET is_alive = %s WHERE user_id = %s', (alive, user_id))


async def set_language(conn, user_id, language):
    await conn.execute('UPDATE users SET language = %s WHERE user_id = %s', (language, user_id))


async def add_activity(conn, user_id):
    await conn.execute('''
        INSERT INTO activity(user_id) VALUES (%s)
        ON CONFLICT (user_id, activity_date)
        DO UPDATE SET actions = activity.actions + 1
    ''', (user_id,))


async def top_users(conn):
    cursor = await conn.execute('''
        SELECT u.user_id, u.username, SUM(a.actions) AS actions
        FROM users u JOIN activity a ON a.user_id = u.user_id
        GROUP BY u.user_id, u.username
        ORDER BY actions DESC, u.user_id ASC LIMIT 5
    ''')
    return await cursor.fetchall()


async def set_ban(conn, target, banned):
    if isinstance(target, int):
        cursor = await conn.execute('SELECT user_id, banned FROM users WHERE user_id = %s FOR UPDATE', (target,))
    else:
        cursor = await conn.execute(
            'SELECT user_id, banned FROM users WHERE lower(username) = lower(%s) ORDER BY user_id FOR UPDATE',
            (target,))
    rows = await cursor.fetchall()
    if not rows:
        return 'no_user'
    if len(rows) > 1:
        return 'ambiguous'
    row = rows[0]
    if row['banned'] == banned:
        return 'already_banned' if banned else 'not_banned'
    await conn.execute('UPDATE users SET banned = %s WHERE user_id = %s', (banned, row['user_id']))
    return 'banned' if banned else 'unbanned'

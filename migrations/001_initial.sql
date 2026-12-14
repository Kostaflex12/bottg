CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL UNIQUE,
    username VARCHAR(50),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    language VARCHAR(10) NOT NULL,
    role VARCHAR(30) NOT NULL CHECK (role IN ('user', 'admin')),
    is_alive BOOLEAN NOT NULL DEFAULT TRUE,
    banned BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE IF NOT EXISTS activity (
    id SERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(user_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    activity_date DATE NOT NULL DEFAULT CURRENT_DATE,
    actions INT NOT NULL DEFAULT 1 CHECK (actions > 0)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_activity_user_day ON activity(user_id, activity_date);
CREATE INDEX IF NOT EXISTS idx_users_username_lower ON users(lower(username));

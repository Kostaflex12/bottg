ALTER TABLE users ADD COLUMN IF NOT EXISTS phone TEXT UNIQUE,
 ADD COLUMN IF NOT EXISTS profile JSONB;
CREATE TABLE IF NOT EXISTS administrators(phone TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS catalog(kind TEXT PRIMARY KEY, items TEXT[] NOT NULL);
INSERT INTO catalog VALUES
 ('region', ARRAY['Астраханская область','Москва','Санкт-Петербург','Московская область','Волгоградская область','Краснодарский край','Республика Татарстан','Другой регион']),
 ('interests', ARRAY['Спорт','Музыка','Кино','Игры','Путешествия','Прогулки','Образование','Технологии','Искусство'])
ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS friends(
 owner_id BIGINT REFERENCES users(user_id), friend_id BIGINT REFERENCES users(user_id),
 PRIMARY KEY(owner_id,friend_id), CHECK(owner_id<>friend_id));
CREATE TABLE IF NOT EXISTS events(
 id BIGSERIAL PRIMARY KEY, owner_id BIGINT NOT NULL REFERENCES users(user_id),
 starts TIMESTAMP NOT NULL, details JSONB NOT NULL, draft_id TEXT UNIQUE NOT NULL);
CREATE INDEX IF NOT EXISTS events_owner_date ON events(owner_id,starts);
CREATE TABLE IF NOT EXISTS attendance(
 event_id BIGINT REFERENCES events(id), user_id BIGINT REFERENCES users(user_id),
 joined BOOLEAN NOT NULL DEFAULT false, PRIMARY KEY(event_id,user_id));

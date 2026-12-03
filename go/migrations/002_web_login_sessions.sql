-- Сессии входа в веб-панель: раньше жили в памяти процесса и умирали
-- при каждом перезапуске службы (вход «зависал» в ожидании подтверждения).
-- Теперьchallenge хранится в PostgreSQL и переживает перезапуск.
CREATE TABLE IF NOT EXISTS web_login_sessions (
    challenge        text PRIMARY KEY,
    browser_secret   text NOT NULL,
    telegram_url     text NOT NULL DEFAULT '',
    telegram_web_url text NOT NULL DEFAULT '',
    created_at       timestamptz NOT NULL DEFAULT now(),
    authenticated    boolean NOT NULL DEFAULT false,
    user_id          bigint,
    username         text
);
ALTER TABLE web_login_sessions OWNER TO sellbuy_go;

-- Cookie выданной сессии: по нему /api/me узнаёт пользователя (24 часа).
ALTER TABLE web_login_sessions ADD COLUMN IF NOT EXISTS session_cookie text;

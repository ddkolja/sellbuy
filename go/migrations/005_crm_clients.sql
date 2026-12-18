-- Раздел «Клиенты» панели. Персональные данные: доступ только роли admin на уровне API.
CREATE TABLE IF NOT EXISTS public.crm_clients (
    tg_id      BIGINT PRIMARY KEY,
    name       TEXT NOT NULL DEFAULT '',
    username   TEXT NOT NULL DEFAULT '',
    phone      TEXT NOT NULL DEFAULT '',
    role       TEXT NOT NULL DEFAULT '',
    stage      TEXT NOT NULL DEFAULT '',
    activity   TEXT NOT NULL DEFAULT '',
    interests  TEXT NOT NULL DEFAULT '',
    last_query TEXT NOT NULL DEFAULT '',
    referral   INT  NOT NULL DEFAULT 0,
    messages   INT  NOT NULL DEFAULT 0,
    first_date TEXT NOT NULL DEFAULT '',
    last_date  TEXT NOT NULL DEFAULT '',
    review     INT  NOT NULL DEFAULT 0,
    note       TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

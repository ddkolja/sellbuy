-- 003_new_system.sql — новая система: ingest, наценка, правило «до 9:00», sales
-- Всё на Go + PostgreSQL. 2026-11-15.

CREATE SCHEMA IF NOT EXISTS ingest;
CREATE SCHEMA IF NOT EXISTS sales;

-- Сырьё: каждое сообщение чата сохраняется ДО разбора. Идемпотентно по чату.
CREATE TABLE IF NOT EXISTS ingest.raw_messages (
    id          bigserial PRIMARY KEY,
    source_id   bigint,                    -- catalog.supplier_sources.id
    chat_id     bigint NOT NULL,
    message_id  bigint NOT NULL,
    posted_at   timestamptz,
    kind        text NOT NULL DEFAULT 'text',   -- text | photo | document
    text        text,
    file_path   text,                      -- скачанный файл (Excel и пр.)
    fetched_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (chat_id, message_id)
);
CREATE INDEX IF NOT EXISTS raw_messages_unprocessed ON ingest.raw_messages (id)
    WHERE file_path IS NULL;

-- Наценка правилами, не кодом. Приоритет: точная модель > бренд > категория > дефолт.
CREATE TABLE IF NOT EXISTS catalog.markup_rules (
    id            bigserial PRIMARY KEY,
    category_slug text,                    -- NULL = любое
    brand         text,                    -- NULL = любое
    model_name    text,                    -- NULL = любое
    percent       numeric(5,2) NOT NULL,   -- наценка от закупки
    round_to      integer NOT NULL DEFAULT 100,  -- округление розницы вверх
    active        boolean NOT NULL DEFAULT true,
    updated_at    timestamptz NOT NULL DEFAULT now()
);
INSERT INTO catalog.markup_rules (percent) VALUES (15)  -- дефолт, пока нет правил из панели
ON CONFLICT DO NOTHING;

-- Правило «цена живёт до 9:00»: время жизни задаёт valid_until
-- (парсер ставит завтрашние 09:00 по Москве), вью только фильтрует.
-- Условие «observed сегодня» из старой версии убрано — иначе вечерняя
-- цена исчезала бы в полночь вместо 9 утра.
CREATE OR REPLACE VIEW catalog.current_offers AS
SELECT o.id, o.variant_id, o.supplier_price_rub, o.retail_price_rub,
       o.observed_at, o.valid_until, sm.source_url, s.label AS source_label
FROM catalog.offers o
JOIN catalog.variants v ON v.id = o.variant_id
JOIN catalog.models m ON m.id = v.model_id
JOIN catalog.source_messages sm ON sm.id = o.message_id
JOIN catalog.supplier_sources s ON s.id = sm.source_id
WHERE o.state = 'accepted'
  AND v.status = 'active' AND m.status = 'active'
  AND s.enabled AND s.approved_at IS NOT NULL
  AND o.retail_price_rub IS NOT NULL
  AND (o.valid_until IS NULL OR o.valid_until > now());

-- Клиенты и заказы (бот и /api/v1/order пишут сюда)
CREATE TABLE IF NOT EXISTS sales.customers (
    id          bigserial PRIMARY KEY,
    telegram_id bigint UNIQUE,
    phone       text,
    name        text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sales.orders (
    id          bigserial PRIMARY KEY,
    customer_id bigint NOT NULL REFERENCES sales.customers(id),
    status      text NOT NULL DEFAULT 'new',   -- new|confirmed|done|cancelled
    total_rub   numeric(12,2),
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sales.order_items (
    id           bigserial PRIMARY KEY,
    order_id     bigint NOT NULL REFERENCES sales.orders(id),
    variant_id   bigint,
    display_name text NOT NULL,
    price_rub    numeric(12,2) NOT NULL,
    qty          integer NOT NULL DEFAULT 1
);

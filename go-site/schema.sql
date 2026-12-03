CREATE SCHEMA IF NOT EXISTS site;

CREATE TABLE IF NOT EXISTS site.pages (
    wp_id bigint UNIQUE,
    slug text PRIMARY KEY,
    title text NOT NULL,
    html text NOT NULL DEFAULT '',
    raw_content text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS site.products (
    wp_id bigint PRIMARY KEY,
    slug text NOT NULL UNIQUE,
    title text NOT NULL,
    description_html text NOT NULL DEFAULT '',
    short_description text NOT NULL DEFAULT '',
    sku text NOT NULL DEFAULT '',
    category text NOT NULL DEFAULT '',
    brand text NOT NULL DEFAULT '',
    model text NOT NULL DEFAULT '',
    regular_price numeric(12,2) NOT NULL DEFAULT 0,
    price_known boolean NOT NULL DEFAULT false,
    price_at bigint NOT NULL DEFAULT 0,
    manual boolean NOT NULL DEFAULT false,
    photos jsonb NOT NULL DEFAULT '[]'::jsonb,
    active boolean NOT NULL DEFAULT true,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS site_products_category_model_idx ON site.products (category, model);
CREATE INDEX IF NOT EXISTS site_products_search_idx ON site.products USING gin
    (to_tsvector('simple', title || ' ' || brand || ' ' || model));
CREATE SEQUENCE IF NOT EXISTS site.product_id_seq START WITH 100000;

CREATE TABLE IF NOT EXISTS site.media (
    wp_id bigint PRIMARY KEY,
    url text NOT NULL,
    relative_path text NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS site.legacy_orders (
    wp_id bigint PRIMARY KEY,
    payload jsonb NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS site.admin_users (
    username text PRIMARY KEY,
    salt bytea NOT NULL,
    password_hash bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS site.admin_sessions (
    token_hash bytea PRIMARY KEY,
    username text NOT NULL REFERENCES site.admin_users(username) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS site_admin_sessions_expiry_idx ON site.admin_sessions (expires_at);

CREATE TABLE IF NOT EXISTS site.notification_outbox (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id bigint NOT NULL UNIQUE REFERENCES sales.orders(id) ON DELETE CASCADE,
    attempts integer NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz,
    last_error text NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS site_notification_pending_idx
    ON site.notification_outbox (next_attempt_at) WHERE sent_at IS NULL;

-- SellBuy shared catalog storage. The existing bots continue using their current stores
-- until an explicitly tested cutover. Apply once with psql -v ON_ERROR_STOP=1.
BEGIN;

CREATE SCHEMA IF NOT EXISTS catalog;

CREATE TABLE catalog.categories (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    parent_id bigint REFERENCES catalog.categories(id),
    name text NOT NULL CHECK (btrim(name) <> ''),
    slug text NOT NULL UNIQUE CHECK (btrim(slug) <> ''),
    sort_order integer NOT NULL DEFAULT 0
);

-- A model is a navigation node, never a sellable catalog item.
CREATE TABLE catalog.models (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    category_id bigint NOT NULL REFERENCES catalog.categories(id),
    brand text NOT NULL CHECK (btrim(brand) <> ''),
    name text NOT NULL CHECK (btrim(name) <> ''),
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'active', 'retired')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (category_id, brand, name)
);

-- canonical_key preserves the existing bot's variant identity across imports.
-- specs stores confirmed, category-specific attributes (memory, colour, SIM,
-- plug, case compatibility, etc.); the import validates required attributes.
CREATE TABLE catalog.variants (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_id bigint NOT NULL REFERENCES catalog.models(id),
    canonical_key text NOT NULL UNIQUE CHECK (btrim(canonical_key) <> ''),
    display_name text NOT NULL CHECK (btrim(display_name) <> ''),
    specs jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(specs) = 'object'),
    verification_ref text,
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'active', 'retired')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (status <> 'active' OR (
        specs <> '{}'::jsonb AND
        verification_ref IS NOT NULL AND btrim(verification_ref) <> ''
    )),
    UNIQUE (model_id, display_name)
);

-- A source can be inserted only by an explicit operator action. No discovery
-- job should INSERT here. Approval is required before any price is public.
CREATE TABLE catalog.supplier_sources (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_type text NOT NULL CHECK (source_type IN ('telegram', 'excel', 'manual')),
    external_key text NOT NULL CHECK (btrim(external_key) <> ''),
    label text NOT NULL CHECK (btrim(label) <> ''),
    created_by text NOT NULL CHECK (btrim(created_by) <> ''),
    approved_by text,
    approved_at timestamptz,
    enabled boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (NOT enabled OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)),
    UNIQUE (source_type, external_key)
);

CREATE TABLE catalog.source_messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id bigint NOT NULL REFERENCES catalog.supplier_sources(id),
    external_id text NOT NULL CHECK (btrim(external_id) <> ''),
    source_url text,
    posted_at timestamptz,
    received_at timestamptz NOT NULL DEFAULT now(),
    content_hash text,
    UNIQUE (source_id, external_id)
);

-- An offer is tied to the exact message and line that contained the quote.
-- Replacement posts create new offers; the old ones expire without deleting
-- their history. Prices are integer RUB; zero and negative prices are invalid.
CREATE TABLE catalog.offers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    variant_id bigint NOT NULL REFERENCES catalog.variants(id),
    message_id bigint NOT NULL REFERENCES catalog.source_messages(id),
    source_line integer NOT NULL CHECK (source_line >= 0),
    supplier_price_rub integer NOT NULL CHECK (supplier_price_rub > 0),
    retail_price_rub integer CHECK (retail_price_rub > supplier_price_rub),
    state text NOT NULL DEFAULT 'quarantine'
        CHECK (state IN ('quarantine', 'accepted', 'rejected', 'expired')),
    review_reason text,
    observed_at timestamptz NOT NULL DEFAULT now(),
    valid_until timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (valid_until IS NULL OR valid_until > observed_at),
    CHECK (state <> 'accepted' OR retail_price_rub IS NOT NULL),
    UNIQUE (message_id, source_line, variant_id)
);

-- Trigger records both initial quotes and every subsequent price/state edit.
CREATE TABLE catalog.offer_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    offer_id bigint NOT NULL REFERENCES catalog.offers(id),
    supplier_price_rub integer NOT NULL,
    retail_price_rub integer,
    state text NOT NULL,
    reason text,
    changed_at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION catalog.record_offer_event() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' OR
       (OLD.supplier_price_rub, OLD.retail_price_rub, OLD.state)
       IS DISTINCT FROM
       (NEW.supplier_price_rub, NEW.retail_price_rub, NEW.state) THEN
        INSERT INTO catalog.offer_events
            (offer_id, supplier_price_rub, retail_price_rub, state, reason)
        VALUES (NEW.id, NEW.supplier_price_rub, NEW.retail_price_rub,
                NEW.state, NEW.review_reason);
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER offers_record_event
AFTER INSERT OR UPDATE ON catalog.offers
FOR EACH ROW EXECUTE FUNCTION catalog.record_offer_event();

CREATE TABLE catalog.customers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    telegram_user_id bigint UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE catalog.customer_requests (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id bigint REFERENCES catalog.customers(id),
    channel text NOT NULL CHECK (channel IN ('telegram', 'website', 'admin')),
    status text NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'answered', 'closed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    answered_at timestamptz
);

CREATE TABLE catalog.request_items (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id bigint NOT NULL REFERENCES catalog.customer_requests(id) ON DELETE CASCADE,
    variant_id bigint REFERENCES catalog.variants(id),
    model_id bigint REFERENCES catalog.models(id),
    requested_name text NOT NULL CHECK (btrim(requested_name) <> ''),
    quantity integer NOT NULL DEFAULT 1 CHECK (quantity > 0),
    CHECK (variant_id IS NOT NULL OR model_id IS NOT NULL)
);

CREATE INDEX offers_variant_state_idx ON catalog.offers (variant_id, state, observed_at DESC);
CREATE INDEX offers_message_idx ON catalog.offers (message_id);
CREATE INDEX offer_events_offer_time_idx ON catalog.offer_events (offer_id, changed_at DESC);
CREATE INDEX source_messages_source_time_idx ON catalog.source_messages (source_id, posted_at DESC);
CREATE INDEX requests_created_idx ON catalog.customer_requests (created_at DESC);
CREATE INDEX request_items_variant_idx ON catalog.request_items (variant_id);

-- This view is only a data eligibility filter. Customer opening hours are
-- enforced by the API/bot independently. Nothing with an unapproved source,
-- draft variant, stale quote, or unaccepted price can appear here.
CREATE VIEW catalog.current_offers AS
SELECT o.id, o.variant_id, o.supplier_price_rub, o.retail_price_rub,
       o.observed_at, o.valid_until, sm.source_url, s.label AS source_label
FROM catalog.offers o
JOIN catalog.variants v ON v.id = o.variant_id
JOIN catalog.models m ON m.id = v.model_id
JOIN catalog.source_messages sm ON sm.id = o.message_id
JOIN catalog.supplier_sources s ON s.id = sm.source_id
WHERE o.state = 'accepted' AND v.status = 'active' AND m.status = 'active'
  AND s.enabled AND s.approved_at IS NOT NULL
  AND o.retail_price_rub IS NOT NULL
  AND (o.valid_until IS NULL OR o.valid_until > now())
  AND (o.observed_at AT TIME ZONE 'Europe/Moscow')::date =
      (now() AT TIME ZONE 'Europe/Moscow')::date;

COMMIT;

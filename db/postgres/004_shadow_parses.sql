-- Only shadow comparisons live here. No customer-visible offer can be created
-- by the Go parser role during parity testing.
BEGIN;
CREATE TABLE catalog.shadow_parses (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id text NOT NULL UNIQUE CHECK (event_id ~ '^[0-9a-f]{32}$'),
    chat_id bigint NOT NULL,
    message_id bigint NOT NULL,
    kind text NOT NULL CHECK (kind IN ('text', 'excel')),
    confirmed_at text NOT NULL,
    python_count integer NOT NULL CHECK (python_count >= 0),
    go_count integer NOT NULL CHECK (go_count >= 0),
    prices_match boolean NOT NULL,
    variants_match boolean NOT NULL,
    candidates jsonb NOT NULL CHECK (jsonb_typeof(candidates) = 'array'),
    processed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX shadow_parses_processed_idx ON catalog.shadow_parses (processed_at DESC);
CREATE INDEX shadow_parses_discrepancy_idx ON catalog.shadow_parses (processed_at DESC)
    WHERE NOT variants_match;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sellbuy-shadow') THEN
        CREATE ROLE "sellbuy-shadow" LOGIN;
    END IF;
END $$;
GRANT CONNECT ON DATABASE sellbuy TO "sellbuy-shadow";
GRANT USAGE ON SCHEMA catalog TO "sellbuy-shadow";
GRANT SELECT, INSERT, UPDATE ON catalog.shadow_parses TO "sellbuy-shadow";
GRANT USAGE ON SEQUENCE catalog.shadow_parses_id_seq TO "sellbuy-shadow";
COMMIT;

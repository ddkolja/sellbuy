-- Exact Go matches are stored separately from customer-visible offers.
-- They remain quarantined until parity and source provenance are verified.
BEGIN;
CREATE TABLE catalog.shadow_quotes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id text NOT NULL REFERENCES catalog.shadow_parses(event_id) ON DELETE CASCADE,
    chat_id bigint NOT NULL,
    message_id bigint NOT NULL,
    line_number integer NOT NULL CHECK (line_number > 0),
    variant_id bigint NOT NULL REFERENCES catalog.variants(id),
    supplier_price_rub integer NOT NULL CHECK (supplier_price_rub > 0),
    region text,
    state text NOT NULL DEFAULT 'quarantine' CHECK (state = 'quarantine'),
    parsed_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (event_id, line_number, variant_id)
);
CREATE INDEX shadow_quotes_variant_time_idx
    ON catalog.shadow_quotes (variant_id, parsed_at DESC);
GRANT SELECT, INSERT, DELETE ON catalog.shadow_quotes TO "sellbuy-shadow";
GRANT USAGE ON SEQUENCE catalog.shadow_quotes_id_seq TO "sellbuy-shadow";
COMMIT;

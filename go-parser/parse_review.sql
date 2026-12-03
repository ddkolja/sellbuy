-- Сохраняем результат каждого разбора поставщика, в том числе позиции без совпадения.
-- Повторная обработка: UPDATE ingest.raw_messages SET processed_at = NULL WHERE id = ...;
CREATE TABLE IF NOT EXISTS catalog.parse_results (
    raw_message_id bigint PRIMARY KEY REFERENCES ingest.raw_messages(id) ON DELETE CASCADE,
    status text NOT NULL CHECK (status IN ('parsed', 'review', 'error')),
    offered_count integer NOT NULL DEFAULT 0,
    unmatched_count integer NOT NULL DEFAULT 0,
    ambiguous_count integer NOT NULL DEFAULT 0,
    error_text text NOT NULL DEFAULT '',
    parsed_at timestamptz NOT NULL DEFAULT now(),
    attempt_count integer NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS parse_results_review_idx
    ON catalog.parse_results (parsed_at DESC)
    WHERE status IN ('review', 'error');

CREATE TABLE IF NOT EXISTS catalog.parse_candidates (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    raw_message_id bigint NOT NULL REFERENCES ingest.raw_messages(id) ON DELETE CASCADE,
    source_id bigint NOT NULL,
    line_number integer NOT NULL,
    sheet_name text NOT NULL DEFAULT '',
    product_name text NOT NULL,
    price_rub integer NOT NULL,
    match_status text NOT NULL CHECK (match_status IN ('exact', 'unmatched', 'ambiguous')),
    variant_id bigint REFERENCES catalog.variants(id),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS parse_candidates_review_idx
    ON catalog.parse_candidates (created_at DESC)
    WHERE match_status IN ('unmatched', 'ambiguous');

CREATE INDEX IF NOT EXISTS parse_candidates_message_idx
    ON catalog.parse_candidates (raw_message_id);

GRANT SELECT, INSERT, UPDATE, DELETE ON catalog.parse_results, catalog.parse_candidates TO sellbuy_parser;
GRANT USAGE, SELECT ON SEQUENCE catalog.parse_candidates_id_seq TO sellbuy_parser;

CREATE TABLE IF NOT EXISTS catalog.variant_aliases (
    source_id bigint NOT NULL REFERENCES catalog.supplier_sources(id),
    raw_name text NOT NULL,
    variant_id bigint NOT NULL REFERENCES catalog.variants(id),
    approved_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (source_id, raw_name)
);

GRANT SELECT ON catalog.variant_aliases TO sellbuy_parser, sellbuy_site;

CREATE OR REPLACE FUNCTION catalog.approve_variant_alias(p_source_id bigint, p_raw_name text, p_variant_id bigint)
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path = catalog, ingest, pg_temp AS $$
DECLARE updated_count integer;
BEGIN
    IF length(trim(p_raw_name)) < 2 OR length(p_raw_name) > 300 OR NOT EXISTS (
        SELECT 1 FROM catalog.variants v JOIN catalog.models m ON m.id=v.model_id
        WHERE v.id=p_variant_id AND v.status IN ('active','draft') AND m.status='active'
    ) THEN
        RAISE EXCEPTION 'invalid alias or variant';
    END IF;
    INSERT INTO catalog.variant_aliases(source_id,raw_name,variant_id)
    VALUES(p_source_id,trim(p_raw_name),p_variant_id)
    ON CONFLICT(source_id,raw_name) DO UPDATE SET variant_id=EXCLUDED.variant_id,approved_at=now();
    UPDATE ingest.raw_messages SET processed_at=NULL
    WHERE id IN (SELECT DISTINCT raw_message_id FROM catalog.parse_candidates
                 WHERE source_id=p_source_id AND product_name=trim(p_raw_name));
    GET DIAGNOSTICS updated_count = ROW_COUNT;
    RETURN updated_count;
END $$;
REVOKE ALL ON FUNCTION catalog.approve_variant_alias(bigint,text,bigint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION catalog.approve_variant_alias(bigint,text,bigint) TO sellbuy_site;

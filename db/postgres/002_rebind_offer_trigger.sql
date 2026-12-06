-- Required when an existing installation was renamed from schema veranda
-- to catalog. PostgreSQL does not rewrite schema-qualified names inside
-- PL/pgSQL function bodies on ALTER SCHEMA ... RENAME.
BEGIN;
CREATE OR REPLACE FUNCTION catalog.record_offer_event() RETURNS trigger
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
COMMIT;

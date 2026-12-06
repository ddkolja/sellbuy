-- Run against an isolated database with 001_catalog.sql already applied.
BEGIN;
DO $$
DECLARE
    category_id bigint;
    model_id bigint;
    variant_id bigint;
    v_source_id bigint;
    v_message_id bigint;
    v_offer_id bigint;
    n integer;
BEGIN
    INSERT INTO catalog.categories(name, slug) VALUES ('Телефоны', 'phones') RETURNING id INTO category_id;
    INSERT INTO catalog.models(category_id, brand, name, status)
        VALUES (category_id, 'Apple', 'iPhone Test', 'active') RETURNING id INTO model_id;

    BEGIN
        INSERT INTO catalog.variants(model_id, canonical_key, display_name, status)
            VALUES (model_id, 'bad', 'iPhone Test', 'active');
        RAISE EXCEPTION 'Bare model was accepted as a variant';
    EXCEPTION WHEN check_violation THEN NULL;
    END;

    INSERT INTO catalog.variants(model_id, canonical_key, display_name, specs,
                                 verification_ref, status)
        VALUES (model_id, 'iphone-test-256-black-esim',
                'iPhone Test 256GB Black eSIM',
                '{"storage":"256GB","color":"Black","sim":"eSIM"}',
                'https://example.org/verified-variant', 'active')
        RETURNING id INTO variant_id;

    BEGIN
        INSERT INTO catalog.supplier_sources(source_type, external_key, label,
                                             created_by, enabled)
            VALUES ('telegram', 'test-chat', 'Test', 'admin', true);
        RAISE EXCEPTION 'Unapproved source was enabled';
    EXCEPTION WHEN check_violation THEN NULL;
    END;

    INSERT INTO catalog.supplier_sources(source_type, external_key, label, created_by)
        VALUES ('telegram', 'test-chat', 'Test', 'admin') RETURNING id INTO v_source_id;
    INSERT INTO catalog.source_messages(source_id, external_id)
        VALUES (v_source_id, 'test-message') RETURNING id INTO v_message_id;
    INSERT INTO catalog.offers(variant_id, message_id, source_line,
                               supplier_price_rub, retail_price_rub, state)
        VALUES (variant_id, v_message_id, 1, 100000, 110000, 'accepted')
        RETURNING id INTO v_offer_id;
    SELECT count(*) INTO n FROM catalog.current_offers WHERE id = v_offer_id;
    IF n <> 0 THEN RAISE EXCEPTION 'Unapproved source became public'; END IF;
    UPDATE catalog.supplier_sources
       SET approved_by = 'admin', approved_at = now(), enabled = true
     WHERE id = v_source_id;
    SELECT count(*) INTO n FROM catalog.current_offers WHERE id = v_offer_id;
    IF n <> 1 THEN RAISE EXCEPTION 'Approved current offer is missing'; END IF;
    UPDATE catalog.offers SET retail_price_rub = 112000 WHERE id = v_offer_id;
    SELECT count(*) INTO n FROM catalog.offer_events WHERE offer_id = v_offer_id;
    IF n <> 2 THEN RAISE EXCEPTION 'Price history has % rows, expected 2', n; END IF;
    UPDATE catalog.offers SET state = 'expired' WHERE id = v_offer_id;
    SELECT count(*) INTO n FROM catalog.current_offers WHERE id = v_offer_id;
    IF n <> 0 THEN RAISE EXCEPTION 'Expired offer remained public'; END IF;
END;
$$;
ROLLBACK;

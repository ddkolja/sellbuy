BEGIN;
INSERT INTO catalog.source_messages (source_id, external_id, source_url, posted_at, content_hash)
VALUES (14, '850141', 'https://t.me/c/3689456685/850141', '2026-12-17 20:59:00+03', md5('tg:-1003689456685:850141'))
ON CONFLICT DO NOTHING;
INSERT INTO catalog.offers (variant_id, message_id, source_line, supplier_price_rub, retail_price_rub, state, review_reason, observed_at, valid_until)
SELECT v.id, sm.id, 1, 83000, 83000*115/100+99, 'accepted', 'manual: Яндекс Станция Макс BORK Blue 🇷🇺 - 83000 (ГОРБУШКА VIP, 17.12 20:59)', '2026-12-17 20:59:00+03', now() + interval '24 hours'
FROM catalog.variants v, catalog.source_messages sm
WHERE v.canonical_key='spk-yandex-station-bork-blue' AND sm.source_id=14 AND sm.external_id='850141'
AND NOT EXISTS (SELECT 1 FROM catalog.offers o WHERE o.variant_id=v.id AND o.message_id=sm.id);
SELECT v.display_name, c.supplier_price_rub, c.retail_price_rub, c.source_label FROM catalog.current_offers c JOIN catalog.variants v ON v.id=c.variant_id WHERE v.canonical_key LIKE 'spk-yandex-station-bork%';
COMMIT;

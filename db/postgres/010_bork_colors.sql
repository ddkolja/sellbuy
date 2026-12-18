BEGIN;
UPDATE catalog.variants SET display_name='Яндекс Станция BORK Тёмно-синий', specs='{"identity":"Яндекс Станция BORK Тёмно-синий","sku":"YNDX-00061NV","zigbee":true}'::jsonb, updated_at=now()
WHERE canonical_key='spk-yandex-station-bork';
INSERT INTO catalog.variants (model_id, canonical_key, display_name, specs, verification_ref, status)
SELECT v.model_id, k.ckey, k.title, jsonb_build_object('identity',k.title,'zigbee',true), 'chat-demand:2026-12-18', 'active'
FROM catalog.variants v, (VALUES ('spk-yandex-station-bork-blue','Яндекс Станция BORK Синий'),('spk-yandex-station-bork-light-blue','Яндекс Станция BORK Светло-голубой')) k(ckey,title)
WHERE v.canonical_key='spk-yandex-station-bork'
ON CONFLICT (canonical_key) DO NOTHING;
UPDATE site.products SET title='Яндекс Станция BORK Тёмно-синий', sku='VB-SPK-YANDEX-STATION-BORK-NAVY', photos='[]'::jsonb WHERE slug='spk-yandex-station-bork';
INSERT INTO site.products (wp_id, slug, title, sku, category, brand, model, regular_price, price_known, manual, photos, active)
SELECT nextval('site.product_id_seq'), k.ckey, k.title, upper('VB-'||k.ckey), 'Умные колонки', 'Яндекс', 'Яндекс Станция BORK', 0, false, true, '[]'::jsonb, true
FROM (VALUES ('spk-yandex-station-bork-blue','Яндекс Станция BORK Синий'),('spk-yandex-station-bork-light-blue','Яндекс Станция BORK Светло-голубой')) k(ckey,title)
WHERE NOT EXISTS (SELECT 1 FROM site.products p WHERE p.title=k.title);
SELECT title, jsonb_array_length(photos) FROM site.products WHERE model='Яндекс Станция BORK' ORDER BY 1;
COMMIT;

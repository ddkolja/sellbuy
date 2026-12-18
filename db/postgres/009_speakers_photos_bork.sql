BEGIN;
INSERT INTO catalog.models (category_id, brand, name, status)
SELECT id, 'Яндекс', 'Яндекс Станция BORK', 'active' FROM catalog.categories WHERE name='Умные колонки'
ON CONFLICT (category_id, brand, name) DO UPDATE SET status='active';
INSERT INTO catalog.variants (model_id, canonical_key, display_name, specs, verification_ref, status)
SELECT m.id, 'spk-yandex-station-bork', 'Яндекс Станция BORK', '{"identity":"Яндекс Станция BORK","zigbee":true,"alice":"Алиса AI"}'::jsonb, 'chat-demand:2026-12-18', 'active'
FROM catalog.models m JOIN catalog.categories c ON c.id=m.category_id
WHERE c.name='Умные колонки' AND m.brand='Яндекс' AND m.name='Яндекс Станция BORK'
ON CONFLICT (canonical_key) DO NOTHING;
INSERT INTO site.products (wp_id, slug, title, sku, category, brand, model, regular_price, price_known, manual, photos, active)
SELECT nextval('site.product_id_seq'), 'spk-yandex-station-bork', 'Яндекс Станция BORK', 'VB-SPK-YANDEX-STATION-BORK', 'Умные колонки', 'Яндекс', 'Яндекс Станция BORK', 0, false, true, '[]'::jsonb, true
WHERE NOT EXISTS (SELECT 1 FROM site.products WHERE title='Яндекс Станция BORK');
UPDATE site.products SET photos = jsonb_build_array('/site-media/speakers/'||substr(slug,5)||'.webp')
WHERE slug IN ('spk-homepod-2-black','spk-homepod-mini-2-blue','spk-homepod-mini-2-green','spk-homepod-mini-2-midnight','spk-homepod-mini-2-pink','spk-homepod-mini-2-white',
 'spk-jbl-charge-5-blue','spk-jbl-charge-6-black','spk-jbl-charge-6-blue','spk-jbl-flip-6-black','spk-jbl-flip-7-black','spk-jbl-flip-7-blue','spk-jbl-flip-7-squad',
 'spk-jbl-partybox-club-120-black','spk-jbl-partybox-ultimate-black','spk-jbl-xtreme-4-black','spk-marshall-acton-iii-black','spk-marshall-acton-iii-cream',
 'spk-marshall-stanmore-iii-cream','spk-marshall-woburn-iii-black','spk-marshall-woburn-iii-brown','spk-marshall-woburn-iii-cream','spk-yandex-station-bork');
SELECT 'with_photo', count(*) FROM site.products WHERE sku LIKE 'VB-SPK-%' AND jsonb_array_length(photos)>0;
SELECT 'no_photo', string_agg(title, '; ') FROM site.products WHERE sku LIKE 'VB-SPK-%' AND jsonb_array_length(photos)=0;
COMMIT;

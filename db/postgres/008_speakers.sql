BEGIN;
CREATE TEMP TABLE new_spk(category text, brand text, model text, title text, ckey text) ON COMMIT DROP;
INSERT INTO new_spk VALUES
('Умные колонки','Apple','HomePod 2','HomePod 2 Black','spk-homepod-2-black'),
('Умные колонки','Apple','HomePod 2','HomePod 2 White','spk-homepod-2-white'),
('Умные колонки','Apple','HomePod mini 2','HomePod mini 2 Blue','spk-homepod-mini-2-blue'),
('Умные колонки','Apple','HomePod mini 2','HomePod mini 2 Green','spk-homepod-mini-2-green'),
('Умные колонки','Apple','HomePod mini 2','HomePod mini 2 Midnight','spk-homepod-mini-2-midnight'),
('Умные колонки','Apple','HomePod mini 2','HomePod mini 2 Pink','spk-homepod-mini-2-pink'),
('Умные колонки','Apple','HomePod mini 2','HomePod mini 2 White','spk-homepod-mini-2-white'),
('Умные колонки','Apple','HomePod mini','HomePod mini Gray','spk-homepod-mini-gray'),
('Акустика','JBL','JBL Flip 6','JBL Flip 6 Black','spk-jbl-flip-6-black'),
('Акустика','JBL','JBL Flip 7','JBL Flip 7 Black','spk-jbl-flip-7-black'),
('Акустика','JBL','JBL Flip 7','JBL Flip 7 Blue','spk-jbl-flip-7-blue'),
('Акустика','JBL','JBL Flip 7','JBL Flip 7 Squad','spk-jbl-flip-7-squad'),
('Акустика','JBL','JBL Charge 6','JBL Charge 6 Black','spk-jbl-charge-6-black'),
('Акустика','JBL','JBL Charge 6','JBL Charge 6 Blue','spk-jbl-charge-6-blue'),
('Акустика','JBL','JBL Charge 5','JBL Charge 5 Blue','spk-jbl-charge-5-blue'),
('Акустика','JBL','JBL Xtreme 4','JBL Xtreme 4 Black','spk-jbl-xtreme-4-black'),
('Акустика','JBL','JBL PartyBox 120','JBL PartyBox 120 Black','spk-jbl-partybox-120-black'),
('Акустика','JBL','JBL PartyBox Club 120','JBL PartyBox Club 120 Black','spk-jbl-partybox-club-120-black'),
('Акустика','JBL','JBL PartyBox 1000','JBL PartyBox 1000 Black','spk-jbl-partybox-1000-black'),
('Акустика','JBL','JBL PartyBox Ultimate','JBL PartyBox Ultimate Black','spk-jbl-partybox-ultimate-black'),
('Акустика','Marshall','Marshall Acton III','Marshall Acton III Black','spk-marshall-acton-iii-black'),
('Акустика','Marshall','Marshall Acton III','Marshall Acton III Cream','spk-marshall-acton-iii-cream'),
('Акустика','Marshall','Marshall Stanmore III','Marshall Stanmore III Cream','spk-marshall-stanmore-iii-cream'),
('Акустика','Marshall','Marshall Woburn III','Marshall Woburn III Black','spk-marshall-woburn-iii-black'),
('Акустика','Marshall','Marshall Woburn III','Marshall Woburn III Brown','spk-marshall-woburn-iii-brown'),
('Акустика','Marshall','Marshall Woburn III','Marshall Woburn III Cream','spk-marshall-woburn-iii-cream');
INSERT INTO catalog.models (category_id, brand, name, status)
SELECT DISTINCT c.id, n.brand, n.model, 'active' FROM new_spk n JOIN catalog.categories c ON c.name=n.category
ON CONFLICT (category_id, brand, name) DO UPDATE SET status='active';
INSERT INTO catalog.variants (model_id, canonical_key, display_name, specs, verification_ref, status)
SELECT m.id, n.ckey, n.title, jsonb_build_object('identity', n.title), 'chat-demand:2026-12-18', 'active'
FROM new_spk n JOIN catalog.categories c ON c.name=n.category
JOIN catalog.models m ON m.category_id=c.id AND m.brand=n.brand AND m.name=n.model
ON CONFLICT (canonical_key) DO NOTHING;
INSERT INTO site.products (wp_id, slug, title, sku, category, brand, model, regular_price, price_known, manual, photos, active)
SELECT nextval('site.product_id_seq'), lower(n.ckey), n.title, upper('VB-'||n.ckey), n.category, n.brand, n.model, 0, false, true, '[]'::jsonb, true
FROM new_spk n WHERE NOT EXISTS (SELECT 1 FROM site.products p WHERE p.title=n.title);
INSERT INTO catalog.variant_aliases (source_id, raw_name, variant_id, approved_at)
SELECT a.sid, a.raw, v.id, now() FROM (VALUES
(10,'Homepod 2 Black','HomePod 2 Black'),
(10,'Homepod 2 White','HomePod 2 White'),
(10,'Homepod Mini 2 Blue','HomePod mini 2 Blue'),
(10,'Homepod Mini 2 Green','HomePod mini 2 Green'),
(10,'Homepod Mini 2 Midnight','HomePod mini 2 Midnight'),
(10,'Homepod Mini 2 Pink','HomePod mini 2 Pink'),
(10,'Homepod Mini 2 White','HomePod mini 2 White'),
(10,'Homepod Mini Gray','HomePod mini Gray'),
(10,'JBL Flip 6 Black','JBL Flip 6 Black'),
(10,'Marshall Acton 3 Cream','Marshall Acton III Cream'),
(10,'Marshall Acton 3 black','Marshall Acton III Black'),
(10,'Marshall Stanmore 3 Cream','Marshall Stanmore III Cream'),
(10,'Marshall Woburn 3 Cream','Marshall Woburn III Cream'),
(10,'Marshall Woburn 3 black','Marshall Woburn III Black'),
(10,'Marshall Woburn 3 brown','Marshall Woburn III Brown')) AS a(sid, raw, title)
JOIN catalog.variants v ON v.display_name=a.title
ON CONFLICT (source_id, raw_name) DO NOTHING;
INSERT INTO catalog.variant_aliases (source_id, raw_name, variant_id, approved_at)
SELECT 10, a.raw, v.id, now() FROM (VALUES ('Marshall Major V Blue',16046),('Marshall Major V Cream',16048),('Marshall Major V Pitch Black',16049)) AS a(raw,vid)
JOIN catalog.variants v ON v.id=a.vid
ON CONFLICT (source_id, raw_name) DO NOTHING;
SELECT 'models',count(*) FROM catalog.models WHERE name IN (SELECT model FROM new_spk);
SELECT 'variants',count(*) FROM catalog.variants WHERE canonical_key IN (SELECT ckey FROM new_spk);
SELECT 'site',count(*) FROM site.products WHERE title IN (SELECT title FROM new_spk);
SELECT 'aliases',count(*) FROM catalog.variant_aliases WHERE source_id=10 AND approved_at>now()-interval '1 minute';
COMMIT;
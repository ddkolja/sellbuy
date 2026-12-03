-- Выполнять от postgres только после /tmp/veranda-export.json, полученного export_wp.php.
BEGIN;
INSERT INTO site.pages (wp_id, slug, title, html, raw_content)
SELECT (p->>'wp_id')::bigint, p->>'slug', p->>'title',
       COALESCE(p->>'html',''), COALESCE(p->>'raw_content','')
FROM jsonb_array_elements((pg_read_file('/tmp/veranda-export.json')::jsonb)->'pages') p
ON CONFLICT (slug) DO NOTHING;

INSERT INTO site.products (wp_id, slug, title, description_html, short_description, sku,
    category, brand, model, regular_price, price_known, price_at, manual, photos)
SELECT (p->>'wp_id')::bigint, p->>'slug', p->>'title',
       COALESCE(p->>'description_html',''), COALESCE(p->>'short_description',''),
       COALESCE(p->>'sku',''), COALESCE(p->>'category',''), COALESCE(p->>'brand',''),
       COALESCE(p->>'model',''), COALESCE((p->>'regular_price')::numeric,0),
       COALESCE((p->>'price_known')::boolean,false), COALESCE((p->>'price_at')::bigint,0),
       COALESCE((p->>'manual')::boolean,false), COALESCE(p->'photos','[]'::jsonb)
FROM jsonb_array_elements((pg_read_file('/tmp/veranda-export.json')::jsonb)->'products') p
ON CONFLICT (wp_id) DO NOTHING;

INSERT INTO site.media (wp_id,url,relative_path)
SELECT (m->>'wp_id')::bigint, COALESCE(m->>'url',''), COALESCE(m->>'relative_path','')
FROM jsonb_array_elements((pg_read_file('/tmp/veranda-export.json')::jsonb)->'media') m
ON CONFLICT (wp_id) DO NOTHING;

INSERT INTO site.legacy_orders (wp_id,payload)
SELECT (o->>'wp_id')::bigint, o
FROM jsonb_array_elements((pg_read_file('/tmp/veranda-export.json')::jsonb)->'orders') o
ON CONFLICT (wp_id) DO NOTHING;
COMMIT;

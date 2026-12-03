BEGIN;
INSERT INTO catalog.categories (name, slug, sort_order)
VALUES ('Игры', 'games', 15)
ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name;
INSERT INTO catalog.models (category_id, brand, name, status)
SELECT id, 'Rockstar Games', 'Grand Theft Auto VI', 'active'
FROM catalog.categories WHERE slug = 'games'
ON CONFLICT (category_id, brand, name) DO UPDATE SET status = 'active';
INSERT INTO catalog.variants (model_id, canonical_key, display_name, specs, verification_ref, status)
SELECT m.id, v.canonical_key, v.display_name, v.specs::jsonb,
       'https://support.rockstargames.com/articles/4QfG4FmZCf5W1gS8jy4UVT/grand-theft-auto-vi-platform-editions-and-versions', 'active'
FROM catalog.models m
JOIN (VALUES
  ('gta6-ps5-standard-eu-code', 'Grand Theft Auto VI — PS5 Standard Edition, Европа (код в коробке)', '{"platform":"PlayStation 5","edition":"Standard Edition","region":"Europe","format":"code-in-box"}'),
  ('gta6-ps5-standard-uae-code', 'Grand Theft Auto VI — PS5 Standard Edition, ОАЭ/Саудовская Аравия (код в коробке)', '{"platform":"PlayStation 5","edition":"Standard Edition","region":"Saudi Arabia and UAE","format":"code-in-box"}'),
  ('gta6-xbox-standard-code', 'Grand Theft Auto VI — Xbox Series X|S Standard Edition (код в коробке)', '{"platform":"Xbox Series X|S","edition":"Standard Edition","region":"region-free","format":"code-in-box"}')
) AS v(canonical_key, display_name, specs) ON true
WHERE m.name = 'Grand Theft Auto VI' AND m.brand = 'Rockstar Games'
ON CONFLICT (canonical_key) DO UPDATE
SET display_name = EXCLUDED.display_name, specs = EXCLUDED.specs,
    verification_ref = EXCLUDED.verification_ref, status = 'active', updated_at = now();
COMMIT;

INSERT INTO catalog.variant_photos (variant_id, files, updated_at)
SELECT id,
       '["gta6-rockstar-standard-2026.jpg","gta6-rockstar-vice-city-2026.jpg","gta6-rockstar-jason-2026.jpg","gta6-rockstar-lucia-2026.jpg"]'::jsonb,
       now()
FROM catalog.variants
WHERE canonical_key IN ('gta6-ps5-standard-eu-code', 'gta6-ps5-standard-uae-code', 'gta6-xbox-standard-code')
ON CONFLICT (variant_id) DO UPDATE SET files = EXCLUDED.files, updated_at = now();

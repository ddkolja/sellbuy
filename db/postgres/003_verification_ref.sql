-- Existing deployment: record the actual evidence source rather than implying
-- that every legacy curated variant has a manufacturer URL.
BEGIN;
ALTER TABLE catalog.variants RENAME COLUMN verification_url TO verification_ref;
COMMENT ON COLUMN catalog.variants.verification_ref IS
    'Evidence for a variant; legacy: references identify the curated Python catalog, not manufacturer confirmation.';
COMMIT;

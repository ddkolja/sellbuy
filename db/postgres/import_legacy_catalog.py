"""Import the existing curated SellBuy/Veranda catalog into PostgreSQL.

Models and exact variants come only from the current pricebot export. Prices
are intentionally excluded: supplier quotes need their own proven provenance.
No supplier source is added by this importer.
"""

import argparse
import csv
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path


DEFAULT_INPUT = Path('/opt/veranda-shop/private/veranda-catalog.json')
DEFAULT_OUTPUT = Path('/var/lib/sellbuy-catalog/catalog.json')


def category_slug(name):
    return 'category-' + hashlib.sha256(name.encode('utf-8')).hexdigest()[:12]


def quality_score(name):
    # Prefer canonical title casing in the two historical DualSense duplicates.
    words = name.split()
    return sum(bool(word and word[0].isupper()) for word in words)


def prepare(snapshot):
    selected = {}
    collisions = []
    bare = []
    for model in snapshot.get('models', []):
        category, brand, model_name = (model.get(k, '').strip() for k in ('category', 'brand', 'model'))
        if not all((category, brand, model_name)):
            continue
        for variant in model.get('variants', []):
            name = variant.get('name', '').strip()
            key = variant.get('key', '').strip()
            if not name or not key:
                continue
            row = (category, brand, model_name, name, key)
            if name.casefold() == model_name.casefold():
                bare.append(row)
            old = selected.get(key)
            if old:
                if old[:3] != row[:3] or old[3].casefold() != name.casefold():
                    raise ValueError(f'unsafe canonical key collision: {key}')
                collisions.append((old, row))
                if quality_score(name) <= quality_score(old[3]):
                    continue
            selected[key] = row
    return list(selected.values()), bare, collisions


def psql(script):
    command = ['runuser', '-u', 'postgres', '--', 'psql',
               '-v', 'ON_ERROR_STOP=1', '-q', '-A', '-t', '-d', 'sellbuy']
    result = subprocess.run(command, input=script, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def import_rows(rows):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='',
                                     prefix='sellbuy-catalog-', suffix='.csv', dir='/tmp',
                                     delete=False) as stream:
        path = Path(stream.name)
        writer = csv.writer(stream)
        for category, brand, model, name, key in rows:
            status = 'draft' if name.casefold() == model.casefold() else 'active'
            specs = json.dumps({'identity': name}, ensure_ascii=False, separators=(',', ':'))
            writer.writerow((category, brand, model, name, key, status, specs,
                             'legacy:pricebot/variant_catalog.py'))
    try:
        os.chmod(path, 0o644)  # Only curated product names; no customer data.
        script = r'''
BEGIN;
CREATE TEMP TABLE incoming (
    category text, brand text, model text, variant text, canonical_key text,
    status text, specs jsonb, verification_ref text
) ON COMMIT DROP;
\copy incoming FROM '__CSV__' WITH (FORMAT csv)
INSERT INTO catalog.categories (name, slug)
SELECT DISTINCT category, 'category-' || substr(encode(sha256(convert_to(category, 'UTF8')), 'hex'), 1, 12)
FROM incoming ON CONFLICT (slug) DO NOTHING;
INSERT INTO catalog.models (category_id, brand, name, status)
SELECT DISTINCT c.id, i.brand, i.model, 'active'
FROM incoming i JOIN catalog.categories c ON c.name = i.category
ON CONFLICT (category_id, brand, name) DO UPDATE SET status = 'active';
INSERT INTO catalog.variants
    (model_id, canonical_key, display_name, specs, verification_ref, status)
SELECT m.id, i.canonical_key, i.variant, i.specs, i.verification_ref, i.status
FROM incoming i
JOIN catalog.categories c ON c.name = i.category
JOIN catalog.models m ON m.category_id = c.id AND m.brand = i.brand AND m.name = i.model
ON CONFLICT (canonical_key) DO UPDATE SET
    model_id = EXCLUDED.model_id, display_name = EXCLUDED.display_name,
    specs = EXCLUDED.specs, verification_ref = EXCLUDED.verification_ref,
    status = EXCLUDED.status, updated_at = now();
UPDATE catalog.variants SET status = 'retired', updated_at = now()
WHERE verification_ref = 'legacy:pricebot/variant_catalog.py'
  AND canonical_key NOT IN (SELECT canonical_key FROM incoming);
-- Карантин брендов: парсер сопоставляет прайсы (draft), но витрина, бот и API их не показывают.
-- Импорт не должен возвращать такие бренды в active.
UPDATE catalog.models SET status = 'draft' WHERE lower(brand) = 'pitaka' AND status <> 'draft';
UPDATE catalog.variants v SET status = 'draft', updated_at = now()
FROM catalog.models m WHERE m.id = v.model_id AND lower(m.brand) = 'pitaka' AND v.status <> 'draft';
COMMIT;
'''.replace('__CSV__', str(path))
        psql(script)
    finally:
        path.unlink(missing_ok=True)


def export_projection(output, source_generated_at):
    # This query reads PostgreSQL after commit, rather than rebuilding from
    # the input file. The API therefore serves the database's actual state.
    query = r'''
SELECT json_build_object(
  'generated_at', now(),
  'models', COALESCE(json_agg(model_json ORDER BY category, brand, model), '[]'::json)
)
FROM (
 SELECT c.name AS category, m.brand, m.name AS model,
        json_build_object('id', m.id, 'category', c.name, 'brand', m.brand,
                          'model', m.name, 'variants',
            COALESCE((SELECT json_agg(json_build_object(
                'id', v.id, 'name', v.display_name, 'key', v.canonical_key,
                'price', NULL) ORDER BY v.display_name)
              FROM catalog.variants v
              WHERE v.model_id = m.id AND v.status = 'active'), '[]'::json)) AS model_json
 FROM catalog.models m JOIN catalog.categories c ON c.id = m.category_id
 WHERE m.status = 'active'
) models;
'''
    payload = psql(query)
    data = json.loads(payload)
    data['source_generated_at'] = source_generated_at
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                     prefix='.catalog-', suffix='.json',
                                     dir=output.parent, delete=False) as stream:
        temp = Path(stream.name)
        json.dump(data, stream, ensure_ascii=False, separators=(',', ':'))
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(temp, 0o644)  # Public catalog names only, no supplier or customer data.
    os.replace(temp, output)
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    snapshot = json.loads(args.input.read_text(encoding='utf-8'))
    rows, bare, collisions = prepare(snapshot)
    print(f'input_models={len(snapshot.get("models", []))} unique_variants={len(rows)} '
          f'bare_draft={len(bare)} casing_duplicates={len(collisions)}')
    if args.apply:
        import_rows(rows)
        projection = export_projection(args.output, snapshot.get('generated_at'))
        print(f'postgres_models={len(projection["models"])} '
              f'active_variants={sum(len(m["variants"]) for m in projection["models"])}')


if __name__ == '__main__':
    main()

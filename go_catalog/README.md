# SellBuy private Go catalog API

The current curated catalog is imported into PostgreSQL `sellbuy.catalog` by
`../db/postgres/import_legacy_catalog.py`. The importer writes a projection
read back from PostgreSQL to `/var/lib/sellbuy-catalog/catalog.json` only after
the transaction commits. The Go API reads that file in memory and reloads it
when it changes. It binds only to `127.0.0.1:8148` and is not a public site.

Routes:

- `GET /healthz`
- `GET /v1/catalog/categories`
- `GET /v1/catalog/models?category=...&brand=...&limit=20&offset=0`
- `GET /v1/catalog/variants?model_id=...&limit=20&offset=0`
- `GET /v1/catalog/search?q=...&limit=20&offset=0`

Responses are bounded to at most 50 rows. Draft variants are omitted, so
bare accessory names do not become sellable items. Prices remain `null` until
approved supplier quotes with provenance are migrated into PostgreSQL and
verified against the current price bot. The existing bot and website are not
connected to this API yet.

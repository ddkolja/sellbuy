# SellBuy PostgreSQL catalog schema

`001_catalog.sql` creates the new catalog schema without importing data or
changing the running bots. Models are navigation nodes; only verified variants
can become active. Supplier sources require explicit approval, and every offer
points to its source message and line. Price edits are recorded in `offer_events`.

For new installations, apply with
`psql -v ON_ERROR_STOP=1 -d sellbuy -f 001_catalog.sql`.
The existing server was initially created under another schema name; its
renamed trigger was corrected with `002_rebind_offer_trigger.sql`.
`003_verification_ref.sql` renames the existing evidence column so imported
legacy catalog entries are not mislabeled as manufacturer-verified URLs.

This first migration contains no prices, customers, or supplier sources. The
next step is a read-only backfill from the approved catalog and source registry,
followed by a side-by-side comparison before any application reads PostgreSQL.

The `current_offers` view filters unapproved and stale quotes. The application
must additionally enforce business hours and its price quality rules. An
active variant should eventually pass category-specific spec validation;
the current legacy import preserves its curated exact name as identity and
records that provenance explicitly. It does not claim manufacturer evidence.

`import_legacy_catalog.py --apply` reads the current curated pricebot export,
imports model and variant identities (never prices), and writes the private
Go API projection from PostgreSQL after the transaction commits. Exact
case-only duplicate keys are collapsed; bare model names remain drafts.
The import timer runs at minutes 05, 20, 35, and 50, after the existing
catalog export at minutes 00, 15, 30, and 45. Prices are never imported.

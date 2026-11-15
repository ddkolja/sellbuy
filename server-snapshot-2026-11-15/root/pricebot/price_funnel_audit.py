"""Read-only daily audit of iPhone quotes from supplier to site.

Run in the pricebot virtualenv. No price is changed and no message is sent.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sheets import (
    SHEET_ID, SHEET_PRICES, _fresh_price_rows, _get_client,
    get_catalog_positions,
)
from variant_catalog import DB_PATH, get_variants, normalize_variant

TZ = ZoneInfo('Europe/Moscow')
SITE_EXPORT = Path('/opt/veranda-shop/private/veranda-catalog.json')


def _local_date(stamp: str) -> str | None:
    try:
        value = datetime.fromisoformat(stamp)
        return value.astimezone(TZ).date().isoformat() if value.tzinfo else None
    except (TypeError, ValueError):
        return None


def audit(now: datetime | None = None) -> dict:
    now = (now or datetime.now(TZ)).astimezone(TZ)
    today = now.date().isoformat()
    models = [(cat, brand, model) for cat, brand, model in get_catalog_positions()
              if cat == 'Телефоны' and brand == 'Apple']
    report = {'at': now.isoformat(timespec='seconds'), 'day': today,
              'catalog_iphone_models': len(models)}

    with sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True, timeout=10) as db:
        source_rows = db.execute(
            "SELECT pi.full_name, pi.supplier_price, pi.updated_at, "
            "ps.is_active, ps.source_type "
            "FROM parser_items pi LEFT JOIN parser_sources ps "
            "ON ps.chat_title=pi.supplier "
            "WHERE pi.brand='Apple' AND lower(pi.full_name) LIKE '%iphone%'"
        )
        source_count = authorized = exact_rows = 0
        exact_variants: set[str] = set()
        unmatched_source_rows = 0
        for raw, cost, stamp, active, source_type in source_rows:
            if _local_date(stamp) != today:
                continue
            source_count += 1
            if not (active and source_type in ('new', 'updated') and cost and cost > 0):
                continue
            authorized += 1
            hits = []
            for category, brand, model in models:
                variant = normalize_variant(category, brand, model, raw)
                if variant and variant in get_variants(category, brand, model):
                    hits.append(variant)
            if len(hits) == 1:
                exact_rows += 1
                exact_variants.add(hits[0])
            else:
                unmatched_source_rows += 1
        report.update(source_rows=source_count, source_authorized_positive=authorized,
                      source_exact_rows=exact_rows,
                      source_exact_variants=len(exact_variants),
                      source_unmatched_rows=unmatched_source_rows)

        suspicious = {}
        for raw, reason in db.execute(
                "SELECT full_name, reason FROM parser_suspicious "
                "WHERE brand='Apple' AND category='Телефоны' "
                "AND lower(full_name) LIKE '%iphone%'"):
            for category, brand, model in models:
                variant = normalize_variant(category, brand, model, raw)
                if variant in exact_variants and variant in get_variants(category, brand, model):
                    suspicious.setdefault(variant, set()).add(reason)

    sheet = _get_client().open_by_key(SHEET_ID).worksheet(SHEET_PRICES).get_all_values()
    if not sheet:
        raise RuntimeError('PriceBot worksheet is empty, including its header')
    head = sheet[0]
    fields = ('Раздел', 'Бренд', 'Позиция', 'Дата цены', 'Товар')
    if any(field not in head for field in fields):
        raise RuntimeError('PriceBot worksheet is missing audit columns')
    cat_i, brand_i, model_i, date_i, product_i = (head.index(field) for field in fields)
    sheet_iphone = [row for row in sheet[1:]
                    if max(cat_i, brand_i, date_i, product_i) < len(row)
                    and row[cat_i] == 'Телефоны' and row[brand_i] == 'Apple']
    sheet_today = [row for row in sheet_iphone if _local_date(row[date_i]) == today]
    reader_today = _fresh_price_rows(sheet, now=now, require_customer_window=False)
    reader_now = _fresh_price_rows(sheet, now=now)
    accepted_today = [row for row in reader_today[1:]
                      if row[cat_i] == 'Телефоны' and row[brand_i] == 'Apple'] if reader_today else []
    accepted_now = [row for row in reader_now[1:]
                    if row[cat_i] == 'Телефоны' and row[brand_i] == 'Apple'] if reader_now else []
    exact_now = {
        variant
        for row in accepted_now
        if (variant := normalize_variant('Телефоны', 'Apple', row[model_i], row[product_i]))
    }
    sheet_variants = {
        variant
        for row in sheet_today
        if (variant := normalize_variant('Телефоны', 'Apple', row[model_i], row[product_i]))
    }
    missing = sorted(exact_variants - sheet_variants)
    quarantined = {variant: sorted(suspicious.get(variant, ()))
                   for variant in missing if suspicious.get(variant)}
    report.update(sheet_iphone_rows=len(sheet_iphone), sheet_iphone_today=len(sheet_today),
                  reader_iphone_today=len(accepted_today),
                  bot_iphone_visible_now=len(accepted_now),
                  bot_iphone_unique_variants_now=len(exact_now),
                  source_exact_missing_in_sheet=missing,
                  missing_in_quarantine=quarantined,
                  unexplained_missing=[variant for variant in missing if variant not in quarantined])

    if SITE_EXPORT.exists():
        site = json.loads(SITE_EXPORT.read_text(encoding='utf-8'))
        report['site_generated_at'] = site.get('generated_at')
        report['site_iphone_priced'] = sum(
            variant.get('price') is not None
            for model in site.get('models', [])
            if model.get('category') == 'Телефоны' and model.get('brand') == 'Apple'
            for variant in model.get('variants', [])
        )
    return report


if __name__ == '__main__':
    print(json.dumps(audit(), ensure_ascii=False, sort_keys=True))

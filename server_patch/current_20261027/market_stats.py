"""Fresh supplier-price snapshot for internal editorial notifications."""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

PRICES_PATH = Path('/root/sellbuybot/database.db')
MOSCOW = ZoneInfo('Europe/Moscow')


@dataclass(frozen=True)
class Offer:
    name: str
    supplier: str
    price: int
    updated: datetime


def fresh_offers(model: str, path: Path = PRICES_PATH,
                 now: datetime | None = None) -> list[Offer]:
    """Return positive-price rows for this exact model updated today in Moscow."""
    now = now or datetime.now(MOSCOW)
    if not path.exists():
        raise FileNotFoundError(f'Parser database missing: {path}')
    tokens = [token.casefold() for token in model.split()]
    if not tokens:
        return []
    db = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
    try:
        clauses = ' AND '.join('LOWER(full_name) LIKE ?' for _ in tokens)
        rows = db.execute(
            f'SELECT full_name, supplier, supplier_price, updated_at FROM parser_items WHERE {clauses}',
            tuple(f'%{token}%' for token in tokens),
        ).fetchall()
    finally:
        db.close()
    offers: list[Offer] = []
    # A chip/model number must not silently match a longer one (M6 vs M60).
    number_tokens = [token for token in tokens if re.search(r'\d', token)]
    for name, supplier, price, updated_at in rows:
        if not price or price <= 0 or not updated_at:
            continue
        if any(not re.search(rf'(?<![\w]){re.escape(token)}(?![\w])', name, re.I)
               for token in number_tokens):
            continue
        try:
            updated = datetime.fromisoformat(updated_at)
            if updated.tzinfo is None:
                updated = updated.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if updated.astimezone(MOSCOW).date() == now.astimezone(MOSCOW).date():
            offers.append(Offer(name, supplier or '', int(price), updated))
    return offers


def stats_footer(offers: list[Offer], now: datetime | None = None) -> str:
    now = now or datetime.now(MOSCOW)
    today = now.astimezone(MOSCOW).strftime('%d.%m')
    variants = len({offer.name for offer in offers})
    suppliers = len({offer.supplier for offer in offers if offer.supplier})
    if not offers:
        return f'📊 Наличие в свежих прайсах ({today}): 0 вариантов · 0 поставщиков\nЗакупочная цена: —'
    prices = [offer.price for offer in offers]
    low, high = min(prices), max(prices)
    price_text = f'{low:,}'.replace(',', ' ')
    if high != low:
        price_text += '–' + f'{high:,}'.replace(',', ' ')
    updated = max(offer.updated for offer in offers).astimezone(MOSCOW).strftime('%H:%M')
    return (f'📊 Наличие в свежих прайсах ({today}): {variants} вариантов · {suppliers} поставщиков\n'
            f'Закупочные цены: {price_text} ₽ · обновлено {updated} МСК')

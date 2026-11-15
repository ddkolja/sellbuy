"""Conservative retail-price reference for anomaly guards.

An isolated high quote today must not make a supplier's return to yesterday's
stable price look like an impossible price drop.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo


def reference_prices(db, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(ZoneInfo('Europe/Moscow'))
    yesterday = (now.date() - timedelta(days=1)).isoformat()
    cutoff = (now.date() - timedelta(days=30)).isoformat()
    latest = {}
    prior = defaultdict(list)
    for key, price, at in db.execute(
            "SELECT variant_key, price, at FROM price_log "
            "WHERE at >= ? ORDER BY at DESC", (cutoff,)):
        if not key or not price:
            continue
        latest.setdefault(key, int(price))
        if at[:10] == yesterday:
            prior[key].append(int(price))
    for key, values in prior.items():
        if len(values) < 3:
            continue
        middle = median(values)
        # Use yesterday only when repeated observations agreed. Otherwise the
        # most recent price remains the conservative reference.
        if middle > 0 and max(values) <= middle * 1.05 and min(values) >= middle * 0.95:
            latest[key] = int(middle)
    return latest

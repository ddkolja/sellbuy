"""Read-only aggregate view of the Veranda BY price bot's usage events."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


DB_PATH = Path("/root/pricebot/usage.sqlite3")
MOSCOW = ZoneInfo("Europe/Moscow")


def read_bot_usage(days: int = 30, db_path: Path = DB_PATH,
                   now: datetime | None = None) -> dict:
    days = max(1, min(int(days), 90))
    today = (now or datetime.now(MOSCOW)).astimezone(MOSCOW).date()
    first_day = (today - timedelta(days=days - 1)).isoformat()
    empty = {
        "since": None, "days": days, "today_users": 0, "active_users": 0,
        "events": {}, "categories": [], "brands": [], "models": [],
    }
    if not db_path.is_file():
        return empty
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)) as conn:
        since = conn.execute("SELECT MIN(day) FROM usage_events").fetchone()[0]
        event_rows = conn.execute("""
            SELECT event, COUNT(*), COUNT(DISTINCT user_hash)
            FROM usage_events WHERE day >= ? GROUP BY event
        """, (first_day,)).fetchall()
        today_users = conn.execute("""
            SELECT COUNT(DISTINCT user_hash) FROM usage_events
            WHERE day = ? AND event = 'activity'
        """, (today.isoformat(),)).fetchone()[0]
        active_users = conn.execute("""
            SELECT COUNT(DISTINCT user_hash) FROM usage_events
            WHERE day >= ? AND event = 'activity'
        """, (first_day,)).fetchone()[0]
        categories = conn.execute("""
            SELECT category, COUNT(*), COUNT(DISTINCT user_hash)
            FROM usage_events WHERE day >= ? AND event = 'category' AND category != ''
            GROUP BY category ORDER BY COUNT(*) DESC, category LIMIT 20
        """, (first_day,)).fetchall()
        brands = conn.execute("""
            SELECT category, brand, COUNT(*), COUNT(DISTINCT user_hash)
            FROM usage_events WHERE day >= ? AND event = 'brand' AND brand != ''
            GROUP BY category, brand ORDER BY COUNT(*) DESC, brand LIMIT 20
        """, (first_day,)).fetchall()
        models = conn.execute("""
            SELECT category, brand, model, COUNT(*), COUNT(DISTINCT user_hash)
            FROM usage_events WHERE day >= ? AND event = 'model' AND model != ''
            GROUP BY category, brand, model ORDER BY COUNT(*) DESC, model LIMIT 20
        """, (first_day,)).fetchall()
    return {
        "since": since, "days": days, "today_users": today_users,
        "active_users": active_users,
        "events": {name: {"count": count, "users": users}
                   for name, count, users in event_rows},
        "categories": [{"name": name, "views": views, "users": users}
                       for name, views, users in categories],
        "brands": [{"category": cat, "name": name, "views": views, "users": users}
                   for cat, name, views, users in brands],
        "models": [{"category": cat, "brand": brand, "name": name,
                    "views": views, "users": users}
                   for cat, brand, name, views, users in models],
    }

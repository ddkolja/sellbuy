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


def read_customer_registry(days: int = 30, db_path: Path = DB_PATH) -> dict:
    """Restricted panel view; never expose via public catalog API."""
    days = max(1, min(int(days), 90))
    first_day = (datetime.now(MOSCOW).date() - timedelta(days=days - 1)).isoformat()
    if not db_path.is_file():
        return {"customers": [], "requests": []}
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "user_profiles" not in tables:
            return {"customers": [], "requests": []}
        total_customers = conn.execute("SELECT COUNT(*) FROM user_profiles").fetchone()[0]
        total_requests = conn.execute("""
            SELECT COUNT(*) FROM usage_events
            WHERE day>=? AND event IN ('price_request','price_confirmation','search')
        """, (first_day,)).fetchone()[0]
        customers = conn.execute("""
            SELECT p.telegram_id, p.username, p.display_name, p.first_seen, p.last_seen,
                   p.message_count, p.callback_count, p.marketing_opt_in,
                   COUNT(CASE WHEN e.event IN ('price_request','price_confirmation') THEN 1 END)
            FROM user_profiles p LEFT JOIN usage_events e
              ON e.user_hash=p.user_hash AND e.day>=?
            GROUP BY p.telegram_id ORDER BY p.last_seen DESC LIMIT 500
        """, (first_day,)).fetchall()
        columns = {r[1] for r in conn.execute("PRAGMA table_info(usage_events)")}
        detail = "e.detail" if "detail" in columns else "''"
        requests = conn.execute(f"""
            SELECT p.telegram_id, e.happened_at, e.event, e.category, e.brand,
                   e.model, {detail}
            FROM usage_events e JOIN user_profiles p ON p.user_hash=e.user_hash
            WHERE e.day>=? AND e.event IN ('price_request','price_confirmation','search')
            ORDER BY e.id DESC LIMIT 500
        """, (first_day,)).fetchall()
    return {
        "total_customers": total_customers, "total_requests": total_requests,
        "customers": [dict(zip(("telegram_id","username","display_name","first_seen",
                                "last_seen","messages","callbacks","marketing_opt_in",
                                "requests"), row)) for row in customers],
        "requests": [dict(zip(("telegram_id","at","event","category","brand",
                               "model","detail"), row)) for row in requests],
    }

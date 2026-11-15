"""Usage counters and restricted customer registry for the Telegram price bot."""

from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


MOSCOW = ZoneInfo("Europe/Moscow")
EVENTS = {
    "activity", "outside_hours", "start", "category", "brand", "model",
    "variant", "price_request", "price_confirmation", "faq", "contact", "search",
}


class UsageAnalytics:
    def __init__(self, db_path: str | Path, secret: str, admin_id: int,
                 excluded_ids: set[int] | None = None):
        self.db_path = Path(db_path)
        self.secret = secret.encode("utf-8")
        self.admin_id = admin_id
        self.excluded_ids = {admin_id} | (excluded_ids or set())
        self._initialized = False

    def _connect(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path, timeout=5)
        if not self._initialized:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS usage_events (
                    id INTEGER PRIMARY KEY,
                    happened_at TEXT NOT NULL,
                    day TEXT NOT NULL,
                    user_hash TEXT NOT NULL,
                    event TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT '',
                    brand TEXT NOT NULL DEFAULT '',
                    model TEXT NOT NULL DEFAULT ''
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS usage_day_event ON usage_events(day, event)")
            columns = {row[1] for row in connection.execute("PRAGMA table_info(usage_events)")}
            if "detail" not in columns:
                connection.execute("ALTER TABLE usage_events ADD COLUMN detail TEXT NOT NULL DEFAULT ''")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS user_profiles (
                    telegram_id INTEGER PRIMARY KEY,
                    user_hash TEXT NOT NULL UNIQUE,
                    username TEXT NOT NULL DEFAULT '',
                    display_name TEXT NOT NULL DEFAULT '',
                    first_seen TEXT NOT NULL,
                    last_seen TEXT NOT NULL,
                    message_count INTEGER NOT NULL DEFAULT 0,
                    callback_count INTEGER NOT NULL DEFAULT 0,
                    marketing_opt_in INTEGER NOT NULL DEFAULT 0
                )
            """)
            connection.commit()
            os.chmod(self.db_path, 0o600)
            self._initialized = True
        return connection

    def _hash(self, user_id: int) -> str:
        return hmac.new(self.secret, str(user_id).encode(), hashlib.sha256).hexdigest()

    def record_user(self, user, *, is_message: bool = False, now: datetime | None = None):
        if not user or not getattr(user, "id", None) or user.id in self.excluded_ids:
            return
        now = (now or datetime.now(MOSCOW)).astimezone(MOSCOW).isoformat(timespec="seconds")
        with closing(self._connect()) as conn:
            with conn:
                conn.execute("""
                    INSERT INTO user_profiles
                    (telegram_id, user_hash, username, display_name, first_seen, last_seen,
                     message_count, callback_count)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(telegram_id) DO UPDATE SET
                      username=excluded.username, display_name=excluded.display_name,
                      last_seen=excluded.last_seen,
                      message_count=user_profiles.message_count + excluded.message_count,
                      callback_count=user_profiles.callback_count + excluded.callback_count
                """, (user.id, self._hash(user.id), (getattr(user, "username", None) or "")[:128],
                      (getattr(user, "full_name", None) or "")[:256], now, now,
                      int(is_message), int(not is_message)))

    def record(self, user_id: int, event: str, *, category: str = "",
               brand: str = "", model: str = "", detail: str = "",
               now: datetime | None = None):
        if not user_id or user_id in self.excluded_ids:
            return
        if event not in EVENTS:
            raise ValueError(f"Unknown analytics event: {event}")
        now = (now or datetime.now(MOSCOW)).astimezone(MOSCOW)
        user_hash = self._hash(user_id)
        with closing(self._connect()) as conn:
            with conn:
                conn.execute("""
                    INSERT INTO usage_events
                    (happened_at, day, user_hash, event, category, brand, model, detail)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (now.isoformat(timespec="seconds"), now.date().isoformat(),
                      user_hash, event, category[:128], brand[:128], model[:256], detail[:512]))

    def summary(self, days: int = 30, now: datetime | None = None) -> dict:
        if days < 1:
            raise ValueError("days must be positive")
        today = (now or datetime.now(MOSCOW)).astimezone(MOSCOW).date()
        first_day = (today - timedelta(days=days - 1)).isoformat()
        with closing(self._connect()) as conn:
            first_event = conn.execute("SELECT MIN(day) FROM usage_events").fetchone()[0]
            rows = conn.execute("""
                SELECT event, COUNT(*), COUNT(DISTINCT user_hash)
                FROM usage_events WHERE day >= ? GROUP BY event
            """, (first_day,)).fetchall()
            daily = conn.execute("""
                SELECT COUNT(DISTINCT user_hash) FROM usage_events
                WHERE day = ? AND event = 'activity'
            """, (today.isoformat(),)).fetchone()[0]
            active = conn.execute("""
                SELECT COUNT(DISTINCT user_hash) FROM usage_events
                WHERE day >= ? AND event = 'activity'
            """, (first_day,)).fetchone()[0]
            top_categories = conn.execute("""
                SELECT category, COUNT(*), COUNT(DISTINCT user_hash)
                FROM usage_events WHERE day >= ? AND event = 'category' AND category != ''
                GROUP BY category ORDER BY COUNT(*) DESC, category LIMIT 10
            """, (first_day,)).fetchall()
            top_brands = conn.execute("""
                SELECT category, brand, COUNT(*)
                FROM usage_events WHERE day >= ? AND event = 'brand' AND brand != ''
                GROUP BY category, brand ORDER BY COUNT(*) DESC, brand LIMIT 10
            """, (first_day,)).fetchall()
            top_models = conn.execute("""
                SELECT model, COUNT(*) FROM usage_events
                WHERE day >= ? AND event = 'model' AND model != ''
                GROUP BY category, brand, model ORDER BY COUNT(*) DESC, model LIMIT 10
            """, (first_day,)).fetchall()
        events = {name: {"count": count, "users": users} for name, count, users in rows}
        return {
            "since": first_event, "days": days, "today_users": daily,
            "active_users": active, "events": events,
            "categories": top_categories, "brands": top_brands, "models": top_models,
        }

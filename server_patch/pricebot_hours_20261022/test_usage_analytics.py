from datetime import datetime
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from usage_analytics import UsageAnalytics


def test_usage_counts_survive_restart_without_storing_identifiers():
    msk = ZoneInfo("Europe/Moscow")
    now = datetime(2026, 10, 22, 12, 0, tzinfo=msk)
    yesterday = datetime(2026, 10, 21, 18, 0, tzinfo=msk)
    with TemporaryDirectory() as folder:
        path = Path(folder) / "usage.sqlite3"
        stats = UsageAnalytics(path, "test-secret", admin_id=1, excluded_ids={2})
        stats.record(10, "activity", now=now)
        stats.record(10, "category", category="Телефоны", now=now)
        stats.record(10, "category", category="Телефоны", now=now)
        stats.record(11, "activity", now=yesterday)
        stats.record(11, "category", category="Телефоны", now=yesterday)
        stats.record(11, "price_request", now=yesterday)
        stats.record(1, "activity", now=now)
        stats.record(2, "activity", now=now)
        restarted = UsageAnalytics(path, "test-secret", admin_id=1, excluded_ids={2})
        today = restarted.summary(1, now=now)
        week = restarted.summary(7, now=now)
        assert today["active_users"] == 1
        assert week["active_users"] == 2
        assert week["categories"] == [("Телефоны", 3, 2)]
        assert week["events"]["price_request"]["count"] == 1
        with sqlite3.connect(path) as conn:
            columns = {row[1] for row in conn.execute("PRAGMA table_info(usage_events)")}
            hashes = [row[0] for row in conn.execute("SELECT DISTINCT user_hash FROM usage_events")]
        assert not {"user_id", "username", "message_text", "first_name"} & columns
        assert len(hashes) == 2 and all(len(value) == 64 for value in hashes)


def test_outside_hours_not_counted_as_active_customer():
    now = datetime(2026, 10, 22, 9, 0, tzinfo=ZoneInfo("Europe/Moscow"))
    with TemporaryDirectory() as folder:
        stats = UsageAnalytics(Path(folder) / "usage.sqlite3", "test-secret", admin_id=1)
        stats.record(10, "outside_hours", now=now)
        report = stats.summary(1, now=now)
        assert report["active_users"] == 0
        assert report["events"]["outside_hours"]["count"] == 1

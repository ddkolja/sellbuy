from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from bot_usage_reader import read_bot_usage
from usage_analytics import UsageAnalytics


def test_panel_reads_bot_data_with_moscow_periods():
    now = datetime(2026, 10, 22, 16, tzinfo=ZoneInfo("Europe/Moscow"))
    old = datetime(2026, 10, 14, 16, tzinfo=ZoneInfo("Europe/Moscow"))
    with TemporaryDirectory() as folder:
        db_path = Path(folder) / "usage.sqlite3"
        writer = UsageAnalytics(db_path, "test-secret", admin_id=1)
        writer.record(101, "activity", now=now)
        writer.record(101, "category", category="Телефоны", now=now)
        writer.record(102, "activity", now=now)
        writer.record(102, "category", category="Телефоны", now=now)
        writer.record(102, "price_request", now=now)
        writer.record(103, "activity", now=old)
        week = read_bot_usage(7, db_path, now)
        month = read_bot_usage(30, db_path, now)
        assert week["active_users"] == 2
        assert month["active_users"] == 3
        assert week["today_users"] == 2
        assert week["categories"] == [{"name": "Телефоны", "views": 2, "users": 2}]
        assert week["events"]["price_request"]["count"] == 1


def test_panel_handles_no_data_without_creating_database():
    with TemporaryDirectory() as folder:
        db_path = Path(folder) / "missing.sqlite3"
        report = read_bot_usage(30, db_path)
        assert report["active_users"] == 0
        assert report["since"] is None
        assert not db_path.exists()

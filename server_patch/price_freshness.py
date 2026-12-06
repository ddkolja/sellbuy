"""Supplier confirmation timestamps, independent of server timezone."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def message_timestamp(message):
    value = getattr(message, 'edit_date', None) or getattr(message, 'date', None)
    if not isinstance(value, datetime):
        return None
    # Pyrogram uses local naive datetimes; Telethon uses aware datetimes.
    if value.tzinfo is None:
        value = value.astimezone()
    return value.astimezone(timezone.utc).isoformat()


def is_fresh(value, now=None, shop_timezone='Europe/Moscow'):
    try:
        stamp = datetime.fromisoformat(str(value))
        # Legacy processing timestamps cannot prove supplier confirmation.
        if stamp.tzinfo is None:
            return False
        tz = ZoneInfo(shop_timezone)
        now = now or datetime.now(tz)
        if now.tzinfo is None:
            now = now.replace(tzinfo=tz)
        return stamp <= now and stamp.astimezone(tz).date() == now.astimezone(tz).date()
    except (ValueError, TypeError):
        return False


def is_older(incoming, existing):
    try:
        old = datetime.fromisoformat(str(existing))
        new = datetime.fromisoformat(str(incoming))
        return old.tzinfo is not None and new.tzinfo is not None and new < old
    except (ValueError, TypeError):
        return False

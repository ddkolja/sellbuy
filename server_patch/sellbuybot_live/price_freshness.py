"""Supplier confirmation timestamps, independent of server timezone.

A price is usable only while the shop is open, only when the supplier message
was sent during the same working window, and only for a limited number of
hours. This prevents an overnight or morning repost from remaining sellable
until the end of the day.
"""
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


def is_fresh(value, now=None, shop_timezone='Europe/Moscow',
             work_start=10, work_end=20, max_age_hours=4):
    try:
        stamp = datetime.fromisoformat(str(value))
        # Legacy processing timestamps cannot prove supplier confirmation.
        if stamp.tzinfo is None:
            return False
        tz = ZoneInfo(shop_timezone)
        now = now or datetime.now(tz)
        if now.tzinfo is None:
            now = now.replace(tzinfo=tz)
        local_now = now.astimezone(tz)
        local_stamp = stamp.astimezone(tz)
        if not (work_start <= local_now.hour < work_end):
            return False
        if local_stamp.date() != local_now.date():
            return False
        if not (work_start <= local_stamp.hour < work_end):
            return False
        age_seconds = (local_now - local_stamp).total_seconds()
        return 0 <= age_seconds <= max_age_hours * 3600
    except (ValueError, TypeError):
        return False


def is_older(incoming, existing):
    try:
        old = datetime.fromisoformat(str(existing))
        new = datetime.fromisoformat(str(incoming))
        return old.tzinfo is not None and new.tzinfo is not None and new < old
    except (ValueError, TypeError):
        return False

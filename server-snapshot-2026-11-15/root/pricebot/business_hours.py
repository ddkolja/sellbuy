"""Strict customer-facing pricebot hours in Moscow time."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

MOSCOW = ZoneInfo("Europe/Moscow")
OPEN = time(10, 30)
CLOSE = time(19, 30)


def customer_window_open(now: datetime | None = None) -> bool:
    now = now or datetime.now(MOSCOW)
    if now.tzinfo is None:
        raise ValueError("Timezone-aware datetime required")
    local = now.astimezone(MOSCOW)
    return OPEN <= local.time().replace(tzinfo=None) < CLOSE


def closed_message(now: datetime | None = None) -> str:
    now = now or datetime.now(MOSCOW)
    if now.tzinfo is None:
        raise ValueError("Timezone-aware datetime required")
    local_time = now.astimezone(MOSCOW).time().replace(tzinfo=None)
    # Клиенту не называем ни часов, ни того, как устроена работа.
    if local_time < OPEN:
        return "Вернитесь позже."
    return "Возвращайтесь утром."

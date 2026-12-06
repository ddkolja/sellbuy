import asyncio
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import bot
import sheets
from business_hours import customer_window_open, closed_message

MSK = ZoneInfo("Europe/Moscow")


def fresh_test_rows(rows, now):
    # Isolate business-hour behaviour from live supplier approval and price history.
    positions = {('Телефоны', 'Apple', 'iPhone 18 Pro Max'),
                 ('Наушники', 'Apple', 'AirPods Max 2'),
                 ('Наушники', 'Apple', 'AirPods 5')}
    with patch.object(sheets, '_approved_positions', return_value=positions), \
         patch.object(sheets, '_authorized_price_sources', return_value=({'test'}, set())), \
         patch.object(sheets, '_recent_retail_prices', return_value={}):
        return sheets._fresh_price_rows(rows, now)


def test_boundaries():
    for hour, minute, expected in ((10, 29, False), (10, 30, True), (19, 29, True), (19, 30, False)):
        assert customer_window_open(datetime(2026, 10, 22, hour, minute, tzinfo=MSK)) is expected
    morning = closed_message(datetime(2026, 10, 22, 9, 0, tzinfo=MSK))
    evening = closed_message(datetime(2026, 10, 22, 21, 0, tzinfo=MSK))
    assert "Вернитесь позже" in morning
    assert "Возвращайтесь утром" in evening
    for value in (morning, evening):
        assert "10:30" not in value and "19:30" not in value


def test_price_rows():
    headers = ["Раздел", "Бренд", "Позиция", "Товар", "Входная цена", "Наша цена", "Дата цены", "Поставщик"]
    base = ["Телефоны", "Apple", "iPhone 18 Pro Max", "iPhone 18 Pro Max 256GB Black SIM + eSIM", "100000", "106000"]
    morning = [headers, base + ["2026-10-22T10:15:00+03:00", "test"]]
    evening = [headers, base + ["2026-10-22T18:58:00+03:00", "test"]]
    assert not fresh_test_rows(morning, datetime(2026, 10, 22, 10, 29, tzinfo=MSK))
    assert len(fresh_test_rows(morning, datetime(2026, 10, 22, 10, 30, tzinfo=MSK))) == 2
    assert len(fresh_test_rows(evening, datetime(2026, 10, 22, 18, 59, tzinfo=MSK))) == 2
    assert len(fresh_test_rows(morning, datetime(2026, 10, 22, 19, 29, tzinfo=MSK))) == 2
    assert not fresh_test_rows(evening, datetime(2026, 10, 22, 19, 30, tzinfo=MSK))
    assert not fresh_test_rows(morning, datetime(2026, 10, 23, 10, 30, tzinfo=MSK))


def test_incomplete_prices_are_hidden():
    headers = ["Раздел", "Бренд", "Позиция", "Товар", "Входная цена", "Наша цена", "Дата цены", "Поставщик"]
    stamp = "2026-10-22T11:00:00+03:00"
    rows = [headers,
            ["Телефоны", "Apple", "iPhone 18 Pro Max", "iPhone 18 Pro Max 256GB Black", "100000", "106000", stamp, "test"],
            ["Телефоны", "Apple", "iPhone 18 Pro Max", "iPhone 18 Pro Max 256GB Black eSIM", "100000", "106000", stamp, "test"],
            ["Наушники", "Apple", "AirPods Max 2", "AirPods Max 2", "20000", "23000", stamp, "test"],
            ["Наушники", "Apple", "AirPods 5", "AirPods 5", "10000", "12000", stamp, "test"],
            ["Наушники", "Apple", "AirPods 5", "AirPods 5 Wireless Charging Case", "11000", "13000", stamp, "test"]]
    visible = fresh_test_rows(rows, datetime(2026, 10, 22, 11, 10, tzinfo=MSK))
    names = [row[3] for row in visible[1:]]
    assert names == ["iPhone 18 Pro Max 256GB Black eSIM", "AirPods 5 Wireless Charging Case"]


async def test_customer_message_gate():
    class Event:
        def __init__(self, uid):
            self.from_user = type('User', (), {'id': uid})()
            self.sent = []

        async def answer(self, text, **kwargs):
            self.sent.append(text)

    original_window = bot.customer_window_open
    original_maintenance = bot.maintenance_on
    bot.customer_window_open = lambda: False
    bot.maintenance_on = lambda: False
    calls = []

    async def handler(event, data):
        calls.append(1)

    try:
        event = Event(7847372355)
        await bot.MaintenanceMiddleware()(handler, event, {})
        assert not calls
        assert event.sent and "10:30" not in event.sent[0] and "19:00" not in event.sent[0]
        admin = Event(bot.ADMIN_ID)
        await bot.MaintenanceMiddleware()(handler, admin, {})
        assert calls == [1] and not admin.sent
    finally:
        bot.customer_window_open = original_window
        bot.maintenance_on = original_maintenance


if __name__ == "__main__":
    test_boundaries()
    test_price_rows()
    test_incomplete_prices_are_hidden()
    asyncio.run(test_customer_message_gate())
    print("business-hours integration tests passed")

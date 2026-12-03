"""Smoke test for the short catalog and private price-request reply flow."""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, "/root/pricebot")

import bot as pricebot
import sheets


class FakeMessage:
    def __init__(self, text=""):
        self.text = text
        self.sent = []

    async def answer(self, text, **kwargs):
        self.sent.append((text, kwargs))


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append((chat_id, text, kwargs))


class FakeCallback:
    def __init__(self, data, user_id, username):
        self.data = data
        self.from_user = SimpleNamespace(id=user_id, username=username, full_name=username)
        self.message = FakeMessage()
        self.answers = []

    async def answer(self, text="", **kwargs):
        self.answers.append((text, kwargs))


async def main():
    catalog = sheets.get_catalog_positions()
    assert len(catalog) == 30
    assert sheets.find_position("DJI Mic 3") == ("Фототехника", "DJI", "DJI Mic 3")

    original_price_data = sheets.get_price_data
    sheets.get_price_data = lambda: []
    try:
        _, card = sheets.build_position_card("Фототехника", "DJI", "DJI Mic 3")
        assert "Цена сейчас не подтверждена" in card
    finally:
        sheets.get_price_data = original_price_data

    real_bot = pricebot.bot
    fake_bot = FakeBot()
    pricebot.bot = fake_bot
    try:
        index = catalog.index(("Фототехника", "DJI", "DJI Mic 3"))
        customer = FakeCallback(f"ask:{index}", 123456789, "test_customer")
        await pricebot.cb_price_request(customer)
        assert fake_bot.sent[0][0] == pricebot.MANAGER_ID
        assert "DJI Mic 3" in fake_bot.sent[0][1]
        assert "Запрос передан" in customer.message.sent[0][0]

        reply_data = fake_bot.sent[0][2]["reply_markup"].inline_keyboard[0][0].callback_data
        manager = FakeCallback(reply_data, pricebot.MANAGER_ID, "veranda_by39")
        await pricebot.cb_reply(manager)
        answer = FakeMessage("Цена 25 000 ₽, есть в наличии")
        answer.from_user = SimpleNamespace(id=pricebot.MANAGER_ID)
        await pricebot.handle_text(answer)
        assert fake_bot.sent[1][0] == 123456789
        assert "DJI Mic 3" in fake_bot.sent[1][1]
        assert "25 000" in fake_bot.sent[1][1]
    finally:
        pricebot.bot = real_bot
        await real_bot.session.close()


asyncio.run(main())
print("catalog/request/reply: OK")

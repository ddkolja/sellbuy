import asyncio
import tempfile
from types import SimpleNamespace

import bot
from variant_catalog import variant_key
from shared_requests import SharedRequests


class FakeSender:
    def __init__(self):
        self.sent = []
        self.edited = []

    async def send_message(self, recipient, note, **kwargs):
        self.sent.append((recipient, note, kwargs))
        return SimpleNamespace(message_id=len(self.sent))

    async def edit_message_reply_markup(self, **kwargs):
        self.edited.append(kwargs)


class FakeCallback:
    def __init__(self, data):
        self.data = data
        self.from_user = SimpleNamespace(id=7847372355, username='buyer', full_name='Buyer')
        self.message = SimpleNamespace(answer=self.message_answer, text='', message_id=99)
        self.answers = []
        self.messages = []

    async def answer(self, text=None, **kwargs):
        self.answers.append(text)

    async def message_answer(self, text, **kwargs):
        self.messages.append(text)


async def run():
    original = bot.bot, bot.get_variant_price, bot.recipients_for, bot.customer_window_open, bot.track, bot.shared_requests
    sender = FakeSender()
    bot.bot = sender
    bot.get_variant_price = lambda *args: None
    bot.recipients_for = lambda *args: [bot.ADMIN_ID, bot.MANAGER_ID]
    bot.customer_window_open = lambda: True
    bot.track = lambda *args, **kwargs: None
    temp = tempfile.TemporaryDirectory()
    bot.shared_requests = SharedRequests(f'{temp.name}/requests.sqlite3')
    try:
        index = bot.get_catalog_positions().index(('Телефоны', 'Apple', 'iPhone 18 Pro Max'))
        old = FakeCallback(f'ask:{index}')
        await bot.cb_price_request(old)
        assert not sender.sent and 'конкретный вариант' in old.answers[0]

        variant = 'iPhone 18 Pro Max 256GB Black SIM + eSIM'
        current = FakeCallback(f'askv:{index}:{variant_key(variant)}')
        await bot.cb_price_request(current)
        assert len(sender.sent) == 2
        assert [row[0] for row in sender.sent] == [bot.ADMIN_ID, bot.MANAGER_ID]
        assert sender.sent[0][1] == sender.sent[1][1]
        assert 'Заявка: <code>' in sender.sent[0][1]
        assert variant in sender.sent[0][1]
        reply_id = sender.sent[0][2]['reply_markup'].inline_keyboard[0][0].callback_data
        assert reply_id.startswith('replyid:')
        assert sender.sent[1][2]['reply_markup'].inline_keyboard[0][0].callback_data == reply_id
        assert 'Запрос передан' in current.messages[0]

        async def answer_message(text):
            answers.append(text)

        answers = []
        manager_callback = FakeCallback(reply_id)
        manager_callback.from_user.id = bot.ADMIN_ID
        await bot.cb_reply(manager_callback)
        manager_text = SimpleNamespace(
            from_user=SimpleNamespace(id=bot.ADMIN_ID, full_name='Администратор'),
            text='Цена 100 000 ₽, наличие подтверждено', answer=answer_message,
        )
        await bot.handle_text(manager_text)
        request_id = reply_id.split(':', 1)[1]
        assert bot.shared_requests.get(request_id)['status'] == 'answered'
        assert len([row for row in sender.sent if row[0] == 7847372355]) == 1
        assert len([row for row in sender.sent if row[0] == bot.ADMIN_ID and 'Ответ покупателю:' in row[1]]) == 1
        assert len([row for row in sender.sent if row[0] == bot.MANAGER_ID and 'Ответ покупателю:' in row[1]]) == 1
        assert len(sender.edited) == 2

        other_callback = FakeCallback(reply_id)
        other_callback.from_user.id = bot.MANAGER_ID
        await bot.cb_reply(other_callback)
        assert 'Администратор' in other_callback.messages[0]
        assert len([row for row in sender.sent if row[0] == 7847372355]) == 1

        legacy = FakeCallback(f'reply_7847372355_{index}_{variant_key(variant)}')
        legacy.from_user.id = bot.ADMIN_ID
        legacy.message.text = '🛎 Узнать цену\n\nЗаявка: 1234ABCD\nТовар: iPhone'
        await bot.cb_reply(legacy)
        assert bot.shared_reply_to[bot.ADMIN_ID] == '1234ABCD'
        await bot.handle_text(manager_text)
        assert bot.shared_requests.get('1234ABCD')['status'] == 'answered'
        assert len([row for row in sender.sent if row[0] == bot.MANAGER_ID and 'Заявка 1234ABCD закрыта' in row[1]]) == 1

        samsung_index = bot.get_catalog_positions().index(('Телефоны', 'Samsung', 'Galaxy S26'))
        samsung_variant = bot.get_variants('Телефоны', 'Samsung', 'Galaxy S26')[0]
        samsung = FakeCallback(f'askv:{samsung_index}:{variant_key(samsung_variant)}')
        await bot.cb_price_request(samsung)
        assert samsung_variant in sender.sent[8][1]
        assert 'Поддержка SIM: nano-SIM и eSIM' in sender.sent[8][1]
    finally:
        bot.bot, bot.get_variant_price, bot.recipients_for, bot.customer_window_open, bot.track, bot.shared_requests = original
        temp.cleanup()


if __name__ == '__main__':
    asyncio.run(run())
    print('exact request routing tests passed')

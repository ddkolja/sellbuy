import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from parser_readers import select_readers, MainReader


class ReaderTests(unittest.IsolatedAsyncioTestCase):
    async def test_veranda_first_then_admin_and_no_other_accounts(self):
        veranda = SimpleNamespace(get_me=AsyncMock(return_value=SimpleNamespace(id=10)))
        admin = SimpleNamespace(get_me=AsyncMock(return_value=SimpleNamespace(id=20)))
        other = SimpleNamespace(get_me=AsyncMock(return_value=SimpleNamespace(id=30)))
        primary = SimpleNamespace(me=SimpleNamespace(id=40))
        result = await select_readers({10:other, 77:admin, 88:veranda}, primary, 10, {20,40})
        self.assertEqual(list(result), [10,20,40])
        self.assertIs(result[10], veranda)
        self.assertIsInstance(result[40], MainReader)

    async def test_missing_veranda_still_uses_primary_admin(self):
        dead = SimpleNamespace(get_me=AsyncMock(side_effect=ValueError()))
        result = await select_readers({10:dead}, SimpleNamespace(me=SimpleNamespace(id=20)), 10, {20})
        self.assertEqual(list(result), [20])

    async def test_non_admin_primary_is_excluded(self):
        result = await select_readers({}, SimpleNamespace(me=SimpleNamespace(id=99)), 10, {20})
        self.assertEqual(result, {})

    async def test_primary_adapter_keeps_original_timestamp_and_text(self):
        message = SimpleNamespace(id=1,date='original-date',edit_date='edited-date',text='price',caption=None,document=None)
        async def history(*args,**kwargs): yield message
        reader = MainReader(SimpleNamespace(get_chat_history=history))
        rows = [row async for row in reader.iter_messages(1,10)]
        self.assertEqual(rows[0].message,'price')
        self.assertEqual(rows[0].edit_date,'edited-date')


if __name__ == '__main__': unittest.main()

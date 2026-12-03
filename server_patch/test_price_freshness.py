import ast
import asyncio
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import aiosqlite
from price_freshness import is_fresh, message_timestamp


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.fromisoformat('2026-09-09T10:30:00+03:00')

    def test_morning_before_shop_open_counts_today(self):
        self.assertTrue(is_fresh('2026-09-09T05:00:00+00:00', self.now))

    def test_utc_date_boundary(self):
        self.assertTrue(is_fresh('2026-09-08T22:00:00+00:00', self.now))
        self.assertFalse(is_fresh('2026-09-08T20:59:59+00:00', self.now))

    def test_unknown_future_and_legacy_are_not_confirmations(self):
        for value in (None, '', 'broken', '2026-09-09T07:23:00', '2026-09-09T08:00:00+00:00'):
            self.assertFalse(is_fresh(value, self.now), value)

    def test_re_reading_old_message_does_not_refresh_it(self):
        m = SimpleNamespace(date=datetime.fromisoformat('2026-09-08T10:00:00+00:00'), edit_date=None)
        self.assertFalse(is_fresh(message_timestamp(m), self.now))

    def test_supplier_edit_confirms_same_text_today(self):
        m = SimpleNamespace(date=datetime.fromisoformat('2026-09-08T10:00:00+00:00'),
                            edit_date=datetime.fromisoformat('2026-09-09T05:00:00+00:00'))
        self.assertTrue(is_fresh(message_timestamp(m), self.now))


class PriceWriteTests(unittest.IsolatedAsyncioTestCase):
    async def test_price_increase_preserved_when_history_arrives_backwards(self):
        with tempfile.TemporaryDirectory() as temp:
            db = str(Path(temp)/'prices.db')
            connection = sqlite3.connect(db)
            connection.execute('CREATE TABLE parser_items (id INTEGER PRIMARY KEY, sku TEXT, sku_display TEXT, brand TEXT, product TEXT, full_name TEXT, category TEXT, flags TEXT, supplier_price INTEGER, our_price INTEGER, supplier TEXT, updated_at TEXT)')
            connection.close()
            # Load the actual patched function without importing unrelated production services.
            tree = ast.parse(Path(__file__).with_name('database.py').read_text())
            fn = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'upsert_parser_item')
            scope = {'DB': db, 'aiosqlite': aiosqlite, 'datetime': datetime}
            exec(compile(ast.Module(body=[fn], type_ignores=[]), 'database.py', 'exec'), scope)
            write = scope['upsert_parser_item']
            base = dict(sku='same-phone', brand='Apple', product='iPhone', full_name='iPhone test', category='Телефоны', flags='', our_price=60000, supplier='supplier')
            self.assertTrue(await write(**base, supplier_price=50000, confirmed_at='2026-09-09T06:00:00+00:00'))
            self.assertTrue(await write(**base, supplier_price=55000, confirmed_at='2026-09-09T07:00:00+00:00'))
            self.assertFalse(await write(**base, supplier_price=40000, confirmed_at='2026-09-09T05:00:00+00:00'))
            connection = sqlite3.connect(db)
            self.assertEqual(connection.execute('SELECT supplier_price,updated_at FROM parser_items').fetchone(), (55000,'2026-09-09T07:00:00+00:00'))
            connection.close()


class ReauthTests(unittest.IsolatedAsyncioTestCase):
    async def test_old_background_client_released_before_login(self):
        import sys
        from unittest.mock import patch
        tree = ast.parse(Path(__file__).with_name('sessions.py').read_text())
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_exclusive_auth_start')
        scope = {'_auth_starting': set()}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'sessions.py', 'exec'), scope)
        events = []
        class Client:
            async def disconnect(self):
                events.append('disconnected')
        module = SimpleNamespace(_helper_lock=asyncio.Lock(), _helper_clients={7: Client()}, _helper_warm={7})
        async def login(uid):
            self.assertIn(uid, scope['_auth_starting'])
            self.assertNotIn(uid, module._helper_clients)
            self.assertNotIn(uid, module._helper_warm)
            events.append('login')
            return {'ok': True}
        with patch.dict(sys.modules, {'main': module}):
            self.assertEqual(await scope['_exclusive_auth_start'](login)(7), {'ok': True})
        self.assertEqual(events, ['disconnected', 'login'])
        self.assertEqual(scope['_auth_starting'], set())


if __name__ == '__main__': unittest.main()

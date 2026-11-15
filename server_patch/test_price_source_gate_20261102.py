"""Regression checks for the 2026-11-02 false AirPods price incident.

Run on the Veranda server with /root/sellbuybot/venv/bin/python.
"""

import asyncio
import os
import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

COMPONENT = os.environ.get('VERANDA_TEST_COMPONENT', '')
if COMPONENT == 'parser':
    sys.path.insert(0, '/root/sellbuybot')
    sys.path.append('/root/pricebot')
    import database
    import parser_module
    from variant_catalog import normalize_variant, variant_key
elif COMPONENT == 'pricebot':
    sys.path.insert(0, '/root/pricebot')
    import sheets
    from variant_catalog import variant_key
else:
    raise RuntimeError('Set VERANDA_TEST_COMPONENT=parser or pricebot')


class PriceSourceGateTests(unittest.TestCase):
    @unittest.skipUnless(COMPONENT == 'parser', 'parser test')
    def test_only_enabled_price_source_can_export(self):
        sources = [
            {'chat_title': 'CX', 'is_active': 1, 'source_type': 'updated'},
            {'chat_title': 'Общий чат', 'is_active': 0, 'source_type': 'radar'},
            {'chat_title': 'Радар', 'is_active': 1, 'source_type': 'radar'},
        ]
        rows = [{'supplier': name} for name in ('CX', 'Общий чат', 'Радар', 'Чужой чат')]
        with patch.object(database, 'get_parser_sources', new=AsyncMock(return_value=sources)):
            accepted = asyncio.run(parser_module._authorized_price_items(rows))
        self.assertEqual(accepted, [rows[0]])

    @unittest.skipUnless(COMPONENT == 'parser', 'parser test')
    def test_unconfirmed_large_drop_is_quarantined(self):
        name = 'AirPods Pro 3'
        normalized = normalize_variant('Наушники', 'Apple', name, name)
        history = {variant_key(normalized): 17900}
        row = {'category': 'Наушники', 'brand': 'Apple', 'full_name': name,
               'supplier_price': 8500, 'supplier': 'CX',
               'updated_at': datetime.now(timezone.utc).isoformat()}
        clean, suspicious = asyncio.run(parser_module._prepare_markup_items(
            [row.copy()], collect_suspicious=True, history_prices=history))
        self.assertFalse(clean)
        self.assertTrue(any('15%' in item['reason'] for item in suspicious))

        row['supplier_price'] = 16900
        clean, _ = asyncio.run(parser_module._prepare_markup_items(
            [row.copy()], collect_suspicious=True, history_prices=history))
        self.assertEqual(len(clean), 1)

    @unittest.skipUnless(COMPONENT == 'pricebot', 'pricebot test')
    def test_customer_price_reader_rejects_disabled_source(self):
        now = datetime.now(ZoneInfo('Europe/Moscow'))
        header = ['Раздел', 'Бренд', 'Позиция', 'Товар', 'Входная цена',
                  'Наша цена', 'Дата цены', 'Поставщик']
        row = ['Наушники', 'Apple', 'AirPods Pro 3', 'AirPods Pro 3',
               '16900', '17900', now.isoformat(), 'CX']
        approved = {('Наушники', 'Apple', 'AirPods Pro 3')}
        history = {variant_key('AirPods Pro 3 полный комплект'): 17900}
        with patch.object(sheets, '_approved_positions', return_value=approved), \
             patch.object(sheets, '_authorized_price_sources',
                          return_value=({'CX'}, set())), \
             patch.object(sheets, '_recent_retail_prices', return_value=history):
            self.assertEqual(len(sheets._fresh_price_rows(
                [header, row], now=now, require_customer_window=False)), 2)
            bad = row.copy()
            bad[4], bad[5], bad[7] = '8500', '9500', 'Общий чат'
            self.assertFalse(sheets._fresh_price_rows(
                [header, bad], now=now, require_customer_window=False))
            bad[7] = 'CX'
            self.assertFalse(sheets._fresh_price_rows(
                [header, bad], now=now, require_customer_window=False))

        with patch.object(sheets, '_approved_positions', return_value=approved), \
             patch.object(sheets, '_authorized_price_sources', return_value=(set(), set())), \
             patch.object(sheets, '_recent_retail_prices', return_value=history):
            self.assertFalse(sheets._fresh_price_rows(
                [header, row], now=now, require_customer_window=False))


if __name__ == '__main__':
    unittest.main()

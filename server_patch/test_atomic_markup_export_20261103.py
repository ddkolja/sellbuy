import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, '/root/sellbuybot')
from parser_module import _sync_write_sheets


class AtomicMarkupExportTests(unittest.TestCase):
    def test_markup_replaces_rows_without_clearing_first(self):
        service = MagicMock()
        values = service.spreadsheets.return_value.values.return_value
        values.get.return_value.execute.return_value = {
            'values': [['old'] for _ in range(4)]
        }
        service.spreadsheets.return_value.get.return_value.execute.return_value = {
            'sheets': [{'properties': {'sheetId': 1}}]
        }
        item = {
            'category': 'Телефоны', 'brand': 'Apple',
            'full_name': 'iPhone 17 256GB Black eSIM',
            'supplier_price': 70000, 'our_price': 75000,
            'updated_at': '2026-11-03T10:30:00+03:00', 'supplier': 'Test',
        }
        with patch('googleapiclient.discovery.build', return_value=service):
            success, _ = _sync_write_sheets([item], 'test-sheet', 'markup', object())
        self.assertTrue(success)
        values.clear.assert_not_called()
        values.update.assert_called_once()
        body = values.update.call_args.kwargs['body']['values']
        self.assertEqual(len(body), 4)
        self.assertEqual(body[1][3], 'iPhone 17 256GB Black eSIM')
        self.assertEqual(body[2:], [[''] * 8, [''] * 8])


if __name__ == '__main__':
    unittest.main()

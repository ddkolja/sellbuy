from datetime import datetime
from unittest import TestCase, main
from unittest.mock import patch
from zoneinfo import ZoneInfo

import sheets


class SamsungOneTerabyteReaderTests(TestCase):
    def test_exact_ultra_variant_reaches_customer(self):
        header = ['Раздел', 'Бренд', 'Позиция', 'Товар', 'Входная цена',
                  'Наша цена', 'Дата цены', 'Поставщик']
        row = ['Телефоны', 'Samsung', 'Galaxy S26 Ultra',
               'Galaxy S26 Ultra 16/1TB Cobalt Violet', '115000', '119000',
               '2026-11-02T13:29:09+03:00', 'Big Sale Apple']
        approved = {('Телефоны', 'Samsung', 'Galaxy S26 Ultra')}
        now = datetime(2026, 11, 2, 18, 30, tzinfo=ZoneInfo('Europe/Moscow'))
        with patch.object(sheets, '_approved_positions', return_value=approved), \
             patch.object(sheets, '_authorized_price_sources', return_value=({'Big Sale Apple'}, set())), \
             patch.object(sheets, '_recent_retail_prices', return_value={}):
            self.assertEqual(sheets._fresh_price_rows([header, row], now), [header, row])

    def test_wrong_ram_or_colour_stays_blocked(self):
        self.assertIsNone(sheets._samsung_s26_key('Galaxy S26 Ultra',
                          'Galaxy S26 Ultra 12/1TB Cobalt Violet'))
        self.assertIsNone(sheets._samsung_s26_key('Galaxy S26 Ultra',
                          'Galaxy S26 Ultra 16/1TB Titanium Black'))


if __name__ == '__main__':
    main()

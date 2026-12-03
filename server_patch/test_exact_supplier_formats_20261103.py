import sys
import unittest

sys.path.insert(0, '/root/pricebot')
from variant_catalog import get_variants, normalize_variant


class ExactSupplierFormatsTests(unittest.TestCase):
    def test_complete_variants_already_registered(self):
        for category, brand, model, raw, expected in (
            ('Пылесосы', 'Dyson', 'Dyson V15 Detect Absolute SV47',
             'Dyson V15 Detect Absolute SV47 (Yellow/Nickel)',
             'Dyson V15 Detect Absolute SV47 Yellow/Nickel'),
            ('Умные колонки', 'Яндекс', 'Яндекс Станция Стрит',
             'Яндекс Станция Стрит Серый', 'Яндекс Станция Стрит Gray'),
            ('Планшеты', 'Apple', 'iPad mini 7',
             'iPad Mini 7 Wi-Fi 128GB Blue Wi fi',
             'iPad mini 7 128GB Blue Wi-Fi'),
        ):
            with self.subTest(raw=raw):
                actual = normalize_variant(category, brand, model, raw)
                self.assertEqual(actual, expected)
                self.assertIn(actual, get_variants(category, brand, model))

    def test_missing_configuration_stays_blocked(self):
        self.assertIsNone(normalize_variant('Пылесосы', 'Dyson',
                          'Dyson V15 Detect Absolute SV47',
                          'Dyson V15 Detect Absolute SV47'))
        self.assertIsNone(normalize_variant('Планшеты', 'Apple', 'iPad mini 7',
                          'iPad mini 7 Wi-Fi 128GB Blue LTE'))
        self.assertIsNone(normalize_variant('Умные колонки', 'Яндекс',
                          'Яндекс Станция Стрит', 'Яндекс Станция Стрит'))


if __name__ == '__main__':
    unittest.main()

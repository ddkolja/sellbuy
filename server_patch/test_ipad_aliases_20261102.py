import sys
import unittest

sys.path.insert(0, '/root/pricebot')
from variant_catalog import get_variants, normalize_variant


class IpadAliasTests(unittest.TestCase):
    def match(self, model, raw):
        return normalize_variant('Планшеты', 'Apple', model, raw)

    def test_ipad_11_year_before_specs(self):
        name = self.match('iPad 11', 'iPad 11 2025 128GB Blue LTE')
        self.assertEqual(name, 'iPad 11 128GB Blue Cellular')
        self.assertIn(name, get_variants('Планшеты', 'Apple', 'iPad 11'))

    def test_ipad_11_year_in_parentheses(self):
        self.assertEqual(self.match('iPad 11', 'iPad 11 (2025) 128GB Pink Wi-Fi'),
                         'iPad 11 128GB Pink Wi-Fi')

    def test_ipad_mini_connection_before_colour(self):
        self.assertEqual(self.match('iPad mini 7', 'iPad Mini 7 256GB LTE Gray'),
                         'iPad mini 7 256GB Gray Cellular')

    def test_incomplete_or_other_variants_stay_blocked(self):
        self.assertIsNone(self.match('iPad 11', 'iPad 11 2025 128GB Blue'))
        self.assertIsNone(self.match('iPad 11', 'iPad 11 2025 128GB Blue LTE (распакован)'))
        self.assertNotIn(self.match('iPad 11', 'iPad 11 (2025) 2TB Blue Wi-Fi'),
                         get_variants('Планшеты', 'Apple', 'iPad 11'))


if __name__ == '__main__':
    unittest.main()

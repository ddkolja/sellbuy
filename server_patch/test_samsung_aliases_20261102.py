import sys
import unittest

sys.path.insert(0, '/root/pricebot')
from variant_catalog import get_variants, normalize_variant


class SamsungAliasesTests(unittest.TestCase):
    def match(self, model, raw):
        return normalize_variant('Телефоны', 'Samsung', model, raw)

    def test_plus_abbreviation_and_violet(self):
        name = self.match('Galaxy S26 Plus', 'S26+ 12/256GB Violet')
        self.assertEqual(name, 'Galaxy S26 Plus 12/256GB Cobalt Violet')
        self.assertIn(name, get_variants('Телефоны', 'Samsung', 'Galaxy S26 Plus'))

    def test_silver_and_blue(self):
        self.assertEqual(self.match('Galaxy S26 Ultra', 'S26 Ultra 12/512GB Silver'),
                         'Galaxy S26 Ultra 12/512GB Silver Shadow')
        self.assertEqual(self.match('Galaxy S26 Plus', 'S26+ 12/512GB Blue'),
                         'Galaxy S26 Plus 12/512GB Sky Blue')

    def test_exact_one_terabyte(self):
        self.assertEqual(self.match('Galaxy S26 Ultra', 'S26 Ultra 16/1024 Black'),
                         'Galaxy S26 Ultra 16/1TB Black')

    def test_unapproved_variants_stay_blocked(self):
        self.assertIsNone(self.match('Galaxy S26', 'S26 12/128GB Black'))
        self.assertIsNone(self.match('Galaxy S26 Ultra', 'S26 Ultra 16/1024 Titanium Black'))
        self.assertIsNone(self.match('Galaxy S26 Ultra', 'S26 Ultra 16/1024 Black (used)'))


if __name__ == '__main__':
    unittest.main()

"""Exact iPhone supplier-name aliases; run with the pricebot virtualenv."""

import sys
import unittest

sys.path.insert(0, '/root/pricebot')
from variant_catalog import normalize_variant


class IPhoneAliasesTests(unittest.TestCase):
    def match(self, model, raw):
        return normalize_variant('Телефоны', 'Apple', model, raw)

    def test_decorative_apple_symbol(self):
        self.assertEqual(
            self.match('iPhone 17 Pro Max', '\uf8ff iPhone\uf8ff 17 Pro Max 256GB Blue SIM + eSIM'),
            'iPhone 17 Pro Max 256GB Deep Blue SIM + eSIM')

    def test_air_supplier_alias(self):
        self.assertEqual(self.match('iPhone Air', 'iPhone 17 Air 256GB Blue eSIM'),
                         'iPhone Air 256GB Sky Blue eSIM')

    def test_duo_colour_before_storage(self):
        self.assertEqual(self.match('iPhone Duo', 'iPhone Duo Night Sky 512GB eSIM'),
                         'iPhone Duo 512GB Night Sky eSIM')

    def test_empty_parentheses(self):
        self.assertEqual(self.match('iPhone 18 Pro', 'iPhone 18 Pro 256GB Burgundy () eSIM'),
                         'iPhone 18 Pro 256GB Burgundy eSIM')

    def test_unknown_colour_and_missing_sim_stay_blocked(self):
        self.assertIsNone(self.match('iPhone 18 Pro Max',
                                     'iPhone 18 Pro Max 256GB Blue eSIM'))
        self.assertIsNone(self.match('iPhone 18 Pro Max',
                                     'iPhone 18 Pro Max 256GB Burgundy'))


if __name__ == '__main__':
    unittest.main()

import unittest
from decimal import Decimal
from pricing import calculate


class PricingTests(unittest.TestCase):
    def test_agreed_example(self):
        result = calculate(50000, 53000, 2000)
        self.assertEqual(result['site_price'], 59200)
        self.assertEqual(result['remaining'], 5056)

    def test_preserves_target_after_fees(self):
        for buy in (1, 7000, 50000, 399999):
            for extra in (0, 1000, 3000):
                result = calculate(buy, buy+777, extra)
                self.assertGreaterEqual(result['remaining'], 777+extra)
                self.assertLess(result['remaining']-(777+extra), 93)
                self.assertEqual(result['site_price'] % 100, 0)

    def test_rejects_unsafe_inputs(self):
        for args in [(0,100,1), (100,90,1), (100,110,-1), ('NaN',110,1), ('Infinity',110,1)]:
            with self.assertRaises(ValueError): calculate(*args)
        with self.assertRaises(ValueError): calculate(100,110,1,tax='.99',bank='.01')
        with self.assertRaises(ValueError): calculate(100,110,1,rounding=0)


if __name__ == '__main__': unittest.main()

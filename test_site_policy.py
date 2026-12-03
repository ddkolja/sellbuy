import json
import unittest
from datetime import datetime
from pathlib import Path
from pricing import calculate_site
from site_policy import publication


class SitePolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = json.loads(Path('site_policy.json').read_text())
        self.policy['selected_model_ids'] = ['iphone-test']
        self.now = datetime.fromisoformat('2026-09-09T10:00:00+03:00')

    def call(self, timestamp, **kwargs):
        return publication('iphone-test', 'iPhone', 50000, timestamp, self.policy, now=self.now, **kwargs)

    def test_catalog_without_price(self):
        self.assertEqual(self.call(None)['price'], None)
        self.assertFalse(self.call(None)['purchasable'])

    def test_today_price_and_absolute_markup(self):
        self.policy['mode'] = 'sales'
        result = self.call('2026-09-09T09:00:00+03:00')
        self.assertEqual(result['price'], 60300)
        self.assertEqual(result['calculation']['remaining'], 6079)

    def test_hide_expired_missing_future_and_naive(self):
        self.policy['mode'] = 'sales'
        for stamp in (None, 'bad', '2026-09-08T23:59:59+03:00', '2026-09-10T10:00:00+03:00', '2026-09-09T09:00:00'):
            self.assertFalse(self.call(stamp)['visible'])

    def test_timezone_boundary(self):
        self.policy['mode'] = 'sales'
        self.assertTrue(self.call('2026-09-08T22:30:00+00:00')['visible'])

    def test_unselected_hidden_even_without_prices(self):
        self.policy['selected_model_ids'] = []
        self.assertFalse(self.call(None)['visible'])


if __name__ == '__main__': unittest.main()

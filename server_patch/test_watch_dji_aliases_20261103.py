import sys
import unittest

sys.path.insert(0, '/root/pricebot')
from variant_catalog import get_variants, normalize_variant


class WatchDjiAliasesTests(unittest.TestCase):
    def test_ultra3_exact_band(self):
        model = 'Apple Watch Ultra 3'
        for raw, expected in (
            ('Watch Ultra 3 Black Ti Black Alpine Loop (L)',
             'Apple Watch Ultra 3 49mm Black Alpine Loop L'),
            ('Watch Ultra 3 Black Ti Black Ocean Band',
             'Apple Watch Ultra 3 49mm Black Ocean Band'),
            ('Watch Ultra 3 Natural Natural Milanese Loop (M)',
             'Apple Watch Ultra 3 49mm Natural Milanese Loop M'),
        ):
            with self.subTest(raw=raw):
                actual = normalize_variant('Часы', 'Apple', model, raw)
                self.assertEqual(actual, expected)
                self.assertIn(actual, get_variants('Часы', 'Apple', model))

    def test_dji_microphone_descriptor(self):
        self.assertEqual(normalize_variant('Фототехника', 'DJI', 'DJI Mic 3',
                         'DJI Mic 3 Microphone (2TX + 1RX)'), 'DJI Mic 3 2TX+1RX')
        self.assertEqual(normalize_variant('Фототехника', 'DJI', 'DJI Mic Mini',
                         'DJI MIC Mini Microphone 1TX + 1RX'), 'DJI Mic Mini 1TX+1RX')

    def test_distinct_or_incomplete_kits_stay_blocked(self):
        self.assertIsNone(normalize_variant('Часы', 'Apple', 'Apple Watch Ultra 3',
                          'Watch Ultra 3 Black Ti Black Trail Loop (L/M)'))
        self.assertIsNone(normalize_variant('Часы', 'Apple', 'Apple Watch Ultra 3',
                          'Watch Ultra 3 Natural Blue Blue Trail Loop (L/M)'))
        self.assertIsNone(normalize_variant('Часы', 'Apple', 'Apple Watch Ultra 4',
                          'Watch Ultra 4 49 black ocean black'))
        self.assertIsNone(normalize_variant('Фототехника', 'DJI', 'DJI Mic Mini',
                          'DJI Mic Mini Transmitter Infinity Black'))
        self.assertIsNone(normalize_variant('Фототехника', 'DJI', 'DJI Mic Mini',
                          'DJI Mic Mini (2TX + 1RX + Charging Case)'))
        self.assertIsNone(normalize_variant('Фототехника', 'DJI', 'DJI Mic Mini 2S',
                          'DJI Mic Mini 2S (2TX + 1RX)'))


if __name__ == '__main__':
    unittest.main()

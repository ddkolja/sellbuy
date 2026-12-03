import asyncio
import importlib.util
import sys

sys.path.insert(0, '/root/sellbuybot')
from database import get_parser_items
import database


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


parser = load('/tmp/parser_module_new_candidate.py', 'candidate_parser')
variants = load('/tmp/variant_catalog_new_candidate.py', 'candidate_variants')
parser.price_is_valid = lambda updated_at: True
async def poisoned_cache(names):
    return {name: {'product': 'Wrong model', 'variant': '', 'category': 'Аксессуары',
                   'brand': 'Other', 'is_valid': True} for name in names}
database.get_norm_cache = poisoned_cache
cases = (
    ('Watch Ultra 4 49mm Natural Sand Trail Loop S/M',
     'Apple Watch Ultra 4 49mm Natural Titanium Sand Trail Loop S/M'),
    ('Watch Ultra 4 49mm Black Titanium Ocean Band Translucent Black',
     'Apple Watch Ultra 4 49mm Black Titanium Translucent Black Ocean Band'),
)


async def main():
    items = await get_parser_items()
    for raw, expected in cases:
        subset = [dict(item) for item in items if item.get('full_name') == raw]
        assert subset, raw
        clean, bad = await parser._prepare_markup_items(subset, collect_suspicious=True)
        assert not bad, (raw, bad)
        assert clean and all(item['category'] == 'Часы' and item['brand'] == 'Apple'
                             and item['full_name'] == expected for item in clean), (raw, clean)
        assert parser._product_base(expected, 'Apple') == 'Apple Watch Ultra 4'
        assert variants.normalize_variant('Часы', 'Apple', 'Apple Watch Ultra 4', expected) == expected
        print('PASS', expected)


asyncio.run(main())

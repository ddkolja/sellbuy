import asyncio
import importlib.util
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, '/root/sellbuybot')
from database import get_parser_items
import database


def candidate(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


parser = candidate('/tmp/parser_module_new_candidate.py', 'candidate_parser')
variants = candidate('/tmp/variant_catalog_new_candidate.py', 'candidate_variants')
parser.price_is_valid = lambda updated_at: True  # isolate canonicalization from opening-hour gate
async def poisoned_cache(names):
    return {name: {'product': 'Wrong model', 'variant': '', 'category': 'Аксессуары',
                   'brand': 'Other', 'is_valid': True} for name in names}
database.get_norm_cache = poisoned_cache
cases = (
    ('Dyson Airwrap i.d. Multi-Styler and Dryer HS08 Straight+Wavy Ceramic Patina/Topaz',
     'Красота', 'Dyson Airwrap i.d. HS08 Straight+Wavy',
     'Dyson Airwrap i.d. HS08 Straight+Wavy Ceramic Patina/Topaz'),
    ('Dyson Supersonic Hair Dryer HD08 Origin Black/Nickel',
     'Красота', 'Dyson Supersonic HD08 Origin',
     'Dyson Supersonic HD08 Origin Black/Nickel'),
    ('Dyson Supersonic Hair Dryer HD15 Black/Nickel',
     'Красота', 'Dyson Supersonic HD15', 'Dyson Supersonic HD15 Black/Nickel'),
    ('Dyson Supersonic Hair Dryer HD15 Iron/Fuchsia',
     'Красота', 'Dyson Supersonic HD15', 'Dyson Supersonic HD15 Iron/Fuchsia'),
    ('Dyson Supersonic Hair Dryer HD15 Ceramic Pink/Rose Gold with Presentation Case',
     'Красота', 'Dyson Supersonic HD15',
     'Dyson Supersonic HD15 Ceramic Pink/Rose Gold with Presentation Case'),
    ('Dyson V15 Detect Absolute SV47 (Yellow/Nickel)',
     'Пылесосы', 'Dyson V15 Detect Absolute SV47',
     'Dyson V15 Detect Absolute SV47 Yellow/Nickel'),
)


async def main():
    items = await get_parser_items()
    for raw, category, model, canonical in cases:
        subset = [dict(item) for item in items if item.get('full_name') == raw]
        assert subset, raw
        # Prove name mapping independently of quote freshness.
        for item in subset:
            item['updated_at'] = datetime.now(ZoneInfo('UTC')).isoformat()
        clean, bad = await parser._prepare_markup_items(subset, collect_suspicious=True)
        assert not bad, (raw, bad)
        assert clean, raw
        assert parser._product_base(canonical, 'Dyson') == model, raw
        assert variants.normalize_variant(category, 'Dyson', model, canonical) == canonical, raw
        assert all(item['category'] == category and item['full_name'] == canonical for item in clean), clean
        print('PASS', canonical)


asyncio.run(main())

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parser_engine import parse_pricelist
from parser_module import _build_full_name

msg = "📱iPhone📱\n15 1TB 🇨🇳 - 67000\n🎮Джойстики🎮\nWhite - 1700\nGrey 🇪🇺 - 5600"
res = parse_pricelist(msg)
for item in res:
    b = item.get('brand')
    p = item.get('product')
    m = item.get('model')
    full = _build_full_name(b, p, m, item.get('storage'), item.get('color'), '', item.get('size'), item.get('specs'))
    print(f"RAW: {item['normalized']} -> BRAND: {b}, PROD: {p}, MODEL: {m} --> FULL: {full}")

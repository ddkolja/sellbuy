import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parser_engine import parse_pricelist
from parser_module import _build_full_name

msg = """
S25 FE 256GB Black 39600
Galaxy Buds 3 Pro Silver 🇪🇺 10600
Galaxy Watch Ultra Grey 🇷🇺 21000
Poco F7 Pro 512GB Black 🇪🇺 39500
Redmi Note 15 Pro 512GB Black 🇷🇺 24000
Pura 80 Ultra 512GB Black 🇬🇧 80700
Nothing Phone 3a 256GB Black 🇪🇺 30000
Major V Black 🇪🇺 5800
"""
res = parse_pricelist(msg)
for item in res:
    b = item.get('brand')
    p = item.get('product')
    m = item.get('model')
    full = _build_full_name(b, p, m, item.get('storage'), item.get('color'), '', item.get('size'), item.get('specs'))
    print(f"RAW: {item['normalized']} -> BRAND: {b}, PROD: {p}, MODEL: {m} --> FULL: {full}")

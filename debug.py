import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parser_engine import parse_pricelist

msg = "🎮Sony PlayStation Pro Digital Edition (7000B) - 80000🇯🇵"
res = parse_pricelist(msg)
if not res:
    print("NOTHING PARSED")
for r in res:
    print("Parsed:", r.get('brand'), r.get('product'), r.get('model'))

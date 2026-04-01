import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from parser_engine import _find_price_in_line, _find_brand_product_model, _has_cyrillic

raw_line = "🎮Дисковод Disc Drive For PS5 Pro/Slim - 10000"
line_lower = raw_line.lower()

line_price = _find_price_in_line(raw_line)
print(f"price: {line_price}")

bpm = _find_brand_product_model(line_lower)
print(f"bpm: {bpm}")

if not bpm["brand"]:
    print("No brand")
else:
    print("Found brand!")
    
    clean_name = raw_line.split('-', 1)[0].replace('🎮', '').strip()
    print(f"clean_name: {clean_name}")
    
    if len(clean_name) < 2:
        print("Too short")
    elif len(clean_name) < 4 and _has_cyrillic(clean_name):
        print("Cyryllic too short")
    elif len(clean_name) > 100:
        print("Too long")
    else:
        print("Valid!")

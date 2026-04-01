import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parser_engine import parse_pricelist
msg = """🎮 Игровая приставка
🎮 Sony Playstation 5 Slim (2000A) - 49000🇯🇵
🎮 Sony Playstation 5 Slim (2102A) - 49500🇦🇺(2-ревизия) 
🎮 Sony Playstation 5 Slim Digital Edition(2102B) -40000🇦🇺 (825Gb)
🎮Sony PlayStation Pro Digital Edition (7000B) - 80000🇯🇵
🎮Sony PlayStation Pro Digital Edition (7121B) - 82000🇪🇺 (2-ревизия)"""

items = parse_pricelist(msg)
for item in items:
    print(item.get("price"), item.get("brand"), item.get("product"), item.get("model"))

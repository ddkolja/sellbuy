#!/usr/bin/env python3
"""Тест парсера → вывод в формате Мастер-таблицы через ПРОДАКШН пайплайн."""
import sys, os, re
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parser_engine import parse_pricelist
from parser_module import (
    _build_full_name, extract_flags, _iso_to_flag, 
    _detect_sim_type, _translate_color
)

MSG = """🎮Игровая приставка 

🎮 Sony Playstation 5 Slim (2000A) - 49000🇯🇵 
🎮 Sony Playstation 5 Slim (2000A) - 🇷🇺
🎮 Sony PlayStation 5 Slim (2102A) - 49500🇦🇺(2-ревизия) 
🎮 Sony Playstation 5 Slim Digital Edition(2102B) -40000🇦🇺 (825Gb)
🎮Sony PlayStation Pro Digital Edition (7000B) - 80000🇯🇵
🎮Sony PlayStation Pro Digital Edition (7121B) - 82000🇪🇺 (2-ревизия)

🎮Дисковод Disc Drive For PS5 Pro/Slim - 10000

🎮Джойстики🎮

🎮Белый - 5200
🎮Черный - 5200
🎮Красный -
🎮Синий - 5500
🎮Розовый -
🎮Фиолетовый - 5500
🎮Вулкан. красный - 5500
🎮Кобальт. синий - 5500
🎮Камуфляж - 5500
🎮Sterling silver - 5700
🎮Chrome Teal - 5500
🎮Chrome Indigo - 5500
🎮Chrome Pearl -

🎧Наушники Sony Pulse Elite 

🎧Белый -
🎧Черный -
🎧Камуфляж - 

🔌 Док Станция Original -

👓Sony Vr2 - 31000🇪🇺
👓Sony Vr2+Horizon - 31500🇪🇺

PlayStation 5 Portal White -
PlayStation 5 Portal Black - 20000

🎮Игры на Ps5

💽PS5 FC26 - 
💽PS5 GTA V -
💽PS5 God of War Ragnarok 
- 3500
💽PS5 MARVEL'S SPIDER-MAN 
MILES MORALES - 2500
💽PS5 Sackboy: A big Adventure - 2500
💽PS5 The Last of us Part 1 Remake - 3500
💽PS5 THE Last of us part 2 REMASTERED - 3500
💽PS5 Space Marine 2 - 3000

➕Подписка Playstation

🎮Playstation Plus DELUXЕ - 12500

     🎮XBOX

Xbox X 1Tb Disk- 52000🇦🇪
Xbox X 1Tb Digital - 48500
Хbox S - 🇪🇺

      🎮Джойстики Xboх 🎮

🎮Белый -
🎮Черный -

   🥽Oculus MetaQuest 3

Oculus Quest 3S 128Gb -
Oculus Quest 3S 256Gb -
Oculus Quest 3 512Gb - 

   🎮SteamDeck

SteamDeck 512Gb - 🇬🇧
SteamDeck 1Tb - 🇬🇧
"""

SUPPLIER = "Telegram Прайс"
NOW = datetime.now().strftime("%d.%m.%Y %H:%M")

items = parse_pricelist(MSG)

# === Эмулируем ПРОДАКШН pipeline из process_parser_message ===
print(f"{'#':>3} | {'Артикул':<8} | {'Бренд':<10} | {'Товар':<58} | {'Регион':<6} | {'Категория':<12} | {'Вх.цена':>8} | {'Поставщик'}")
print("=" * 145)

row_num = 0
for item in items:
    brand = item.get('brand', '') or ''
    product = item.get('product', '') or ''
    model = item.get('model', '') or ''
    storage = item.get('storage', '') or ''
    color = item.get('color', '') or ''
    size = item.get('size', '') or ''
    specs = item.get('specs', '') or ''
    connectivity = item.get('connectivity', '') or ''
    price = int(item.get('price') or 0)
    category = item.get('category', '') or ''
    clean_name = item.get('clean_name', '') or ''
    
    if not brand or price <= 0:
        continue
    
    # Флаги из строки
    item_line = item.get('normalized', '') or ''
    all_flags = extract_flags(item_line)
    flag_list = [f for f in all_flags.split('+') if f] if all_flags else ['']
    
    for flag_code in flag_list:
        flag_emoji = _iso_to_flag(flag_code) if flag_code else ''
        # Восстанавливаем отображение "🇪🇺 EU" для столбца Регион как было раньше
        region_display = f"{flag_emoji} {flag_code}" if flag_emoji and flag_code else ""
        
        # SIM type (как в продакшне)
        sim_type = connectivity if connectivity else _detect_sim_type(brand, product, model, flag_code)
        
        # === СТРОИМ full_name ПО ПРОДАКШН ЛОГИКЕ ===
        full_name = _build_full_name(brand, product, model, storage, color, sim_type, size, specs)
        
        row_num += 1
        print(f"{row_num:>3} | {'':8} | {brand:<10} | {full_name:<58} | {region_display:<6} | {category:<12} | {price:>8} | {SUPPLIER}")

print("=" * 145)
print(f"\nИтого строк: {row_num}")

from collections import Counter
products = Counter(f"{i.get('product','')}" for i in items)
print("\nПо продуктам:")
for p, cnt in products.most_common():
    print(f"  {p or '?'}: {cnt}")

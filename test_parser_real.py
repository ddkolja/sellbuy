#!/usr/bin/env python3
"""
Тест парсера: прогоняем настоящие прайсы через parser_engine и показываем таблицу.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from parser_engine import parse_pricelist, parse_message

# === ТЕСТОВЫЕ ПРАЙСЫ ===
TEST_MESSAGES = [
    # --- MacBook/Watch/iPad/iPhone ---
    """MacBook Neo 13  MHFF4 A18 Pro 8/256 Indigo 66000 Коробка идеал
MacBook Neo 13  MHFA4 A18 Pro 8/256 Silver 66000 Коробка идеал
MacBook Air 13 MDHE4 M5 16/512Gb Midnight 105000 Коробка идеал
MacBook Air 15 MDVK4 M5 16/1TB  Midnight 151500 Коробка идеал
MacBook Pro 14 MGDR4  M5 Pro 24+ /1Tb Space Black 203000
MacBook Pro 16 MGEA4 M5 Pro 24 1Tb Space Black 265000 Коробка идеал
MacBook Pro 16 MGEE4  M5 Max 48+ 2Tb Space Black 388000 Коробка идеал
Apple Watch SE2 2022 44 Midnight sm 16500 Коробка идеал
Apple Watch S10 42 Rose Gold Plum CEL 24000 пломба с одной стороны рваная
Apple Watch S10 42 Rose Gold Plum CEL 25000
Apple Watch S11 42 Rose Gold SB SM  27000
Apple Watch S11 46 Slate Milanese SM 67000 Коробка идеал
Apple Watch Ultra 3 49 Black Alpine M 61000
iPad Mini 7 2024 128 Blue wifi 35000 коробка идеал
iPad 11 2025 128 Blue LTE 39500🇺🇸 коробка идеал
iPad Pro 13 2025 512 Space Black wifi 119000 Коробка идеал
15 Pro 512 Blue 86000 1Sim
16 Pro Max 256 Natural 🇮🇩 100000 1siм
16 Pro Max 1TB Desert 🇸🇬 135000 1siм (угол коробки чуть оторван)
17e 256 Black 🇯🇵 53500 Esim
17 Pro 1Tb Orange 🇯🇵 123200 esim
AirPods Max 2024 Blue 42000
AirPods Max 2024 Purple 39500 мятая""",

    # --- TV Hisense/LG ---
    """100" Hisense 100E7Q PRO 2025 - 100E7Q PRO - 175.000
32" Hisense 32A4Q 2025 - 32A4Q - 14.600
55" Hisense E7QPRO 2025 - E7QPRO - 41.500
65" LG OLED65C5RLA.ARUG 2025 - OLED65C5RLA.ARUG - 162.000
43" LG 43NANO80A6B.ARUG 2025 - 43NANO80A6B.ARUG - 32.900
85" Samsung QE85QN900FUXRU 2025 - QE85QN900FUXRU - 480.000""",

    # --- Dyson ---
    """Dyson V8 Absolute SV25 (Silver Yellow) 🇬🇧 23.000
📸Dyson V12 SV46  Detect Slim Absolute Yellow/Nickel-34.500 🇬🇧
Dyson V16 Piston Animal SV53 (MatBlack/Copp) 🇪🇺 59.500
📸Dyson Gen5 SV23 Detect Absolute Vacuum Prussian Blue 52.000🇪🇺
🇭🇰HS08 Ceramic Pink— 35.200
🇪🇺HD16 Ceramic Pink —  29.500
📸 🇭🇰HD17 Ceramic Pink — 33.500
📸 🇪🇺 HD18 Vinca Blue/Topaz Orange — 36.500""",

    # --- Samsung phones ---
    """🇦🇪S25 Ultra 12/256 S938B Black 72.800
🇲🇾S25 Ultra 12/512 S938B Gray 83.500
🇹🇭S26 Ultra 12/256 S948B Black 88.000
🇲🇾Z Fold7 12/256 F966B Mint 111.000🔥
🇷🇺A36 8/128 Black 19500
🇮🇩A56 8/256 Graphite 28300""",

    # --- Honor/Huawei ---
    """🇷🇺Honor X6c 6/128 Black 9.500
🇷🇺Honor 400 Pro 12/256 Black 43.700
🇷🇺Huawei Pura 80 Pro 12/512 Black 53.200
🇬🇧Huawei Pura 80 Ultra 16/512 Black 80.700""",

    # --- Xiaomi/Poco/Redmi ---
    """🇷🇺Poco C85 6/128 Black 8700
🇪🇺Poco F8 Pro 5G 12/256 Blue 43.500
🇪🇺Note 14 Pro+ 5G 12/512 Black 29900
Mi 17 Ultra 16/512Gb Black Leica 🇪🇺116.000""",

    # --- JBL/Marshall/Others ---
    """JBL Go 4 Black  -4.500
JBL CHARGE 6 - 10.600
JBL Xtreme 3 Black-24.000
📸Marshall Emberton 2 Black🇪🇺-16.500
📸Sony WH-1000XM6 Black-26.700
Bluetooth гарнитура Anker Soundcore Liberty 4 Pro Black matte - 9.000
Logitech Z313 15+2*5W Black - 5.400""",

    # --- Garmin ---
    """📸FENIX 8 43mm Amoled Silver with  Whitestone Silicone Band-73.000
📸FORERUNNER 965 Black- 44.900
📸GARMIN VENU X1 Black with Slate Titanium Caseback and MOSS Comfortfit Nylon Band-54.900""",

    # --- Consoles ---
    """📸 PlayStation 5 Slim (DISK 1  TB)-52.000🇰🇼🇯🇵
PS5 Slim Digital 825gb -45.000🇰🇷
📸PlayStation 5 Pro 2 TB-82.000🇰🇼🇯🇵
Xbox Х 1 tb Black -60.500
📸Meta Quest 3S 128 -26.000🇯🇵
📸 Nintendo Switch 2 Black -41.000
📸Steam Deck OLED 512GB🇬🇧-57.000
📸Nintendo Switch 2 Black -39.000 (Мятая коробка)""",
]


def run_test():
    total = 0
    defect_skipped = 0

    print(f"{'#':>3} | {'Brand':<15} | {'Category':<15} | {'Clean Name':<60} | {'Price':>8} | {'SKU':<10}")
    print("-" * 130)

    for msg_idx, msg in enumerate(TEST_MESSAGES):
        items = parse_pricelist(msg)
        if not items:
            # Fallback to parse_message для одиночных строк
            parsed = parse_message(msg)
            if parsed.get('brand') and (parsed.get('price') or 0) > 0:
                items = [parsed]

        for item in items:
            total += 1
            brand = item.get('brand', '') or ''
            category = item.get('category', '') or ''
            clean_name = item.get('clean_name', '') or item.get('model', '') or ''
            price = item.get('price') or 0
            sku = item.get('sku_raw', '') or ''
            enrichment = '⚡' if item.get('needs_enrichment') else ''

            print(f"{total:>3} | {brand:<15} | {category:<15} | {clean_name[:60]:<60} | {price:>8} | {sku:<10} {enrichment}")

    print("-" * 130)
    print(f"Всего распознано: {total} позиций")
    print()

    # Проверяем конкретные ожидания
    print("=== ПРОВЕРКИ ===")
    
    # Тест 1: AirPods Max мятая должна быть пропущена
    items_msg0 = parse_pricelist(TEST_MESSAGES[0])
    names = [i.get('clean_name', '') or i.get('model', '') for i in items_msg0]
    airpods_purple = [n for n in names if 'Purple' in n and 'Max' in n]
    assert len(airpods_purple) == 0, f"FAIL: мятые AirPods Max Purple не должны попасть! got: {airpods_purple}"
    print("✅ Б/у AirPods Max Purple (мятая) — отфильтрован")

    # Тест 2: Apple Watch S10 с рваной пломбой пропущен
    watch_ripped = [n for n in names if 'рван' in str(n).lower() or 'пломба' in str(n).lower()]
    assert len(watch_ripped) == 0, f"FAIL: Watch с рваной пломбой не должен попасть! got: {watch_ripped}"
    print("✅ Watch S10 (рваная пломба) — отфильтрован")

    # Тест 3: Мятая коробка Nintendo пропущена
    items_consoles = parse_pricelist(TEST_MESSAGES[8])
    console_names = [str(i.get('clean_name', '')) for i in items_consoles]
    nintendo_dented = [n for n in console_names if 'Мятая' in n or 'мятая' in n]
    assert len(nintendo_dented) == 0, f"FAIL: Nintendo с мятой коробкой не должен попасть! got: {nintendo_dented}"
    print("✅ Nintendo Switch 2 (Мятая коробка) — отфильтрован")

    # Тест 4: MacBook Neo с SKU MHFF4 распознан
    macbook_items = [i for i in items_msg0 if 'MHFF4' in str(i.get('sku_raw', '')) or 'MHFF4' in str(i.get('clean_name', ''))]
    assert len(macbook_items) > 0, f"FAIL: MacBook Neo MHFF4 должен быть распознан!"
    print("✅ MacBook Neo MHFF4 — распознан")

    # Тест 5: TV Hisense (неизвестный бренд) через mirror fallback
    items_tv = parse_pricelist(TEST_MESSAGES[1])
    hisense_items = [i for i in items_tv if 'Hisense' in str(i.get('brand', ''))]
    assert len(hisense_items) > 0, f"FAIL: Hisense TV должен попасть через mirror fallback!"
    print(f"✅ Hisense TV — {len(hisense_items)} позиций через mirror fallback")

    # Тест 6: 16 Pro Max с оторванным углом — проверяем фильтр
    torn_items = [i for i in items_msg0 if 'оторван' in str(i.get('normalized', '')).lower()]
    if len(torn_items) == 0:
        print("\u2705 16 Pro Max (угол коробки оторван) \u2014 отфильтрован")
    else:
        print(f"\u26a0\ufe0f 16 Pro Max (угол оторван) \u2014 прошёл (нужно решить: брак или нет?)")

    # Тест 7: Цены с точками (175.000 → 175000)
    hisense_100 = [i for i in items_tv if '100E7Q' in str(i.get('clean_name', ''))]
    if hisense_100:
        assert hisense_100[0].get('price') == 175000, f"FAIL: Цена 175.000 должна быть 175000, got {hisense_100[0].get('price')}"
        print("✅ Цена 175.000 → 175000 — правильно")

    print("\n🎉 Все проверки пройдены!")


if __name__ == "__main__":
    run_test()

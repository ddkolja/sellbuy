#!/usr/bin/env python3
"""Professional integration test — size/specs and strict validation."""
import sys
from parser_engine import parse_pricelist
from parser_module import _build_full_name, _validate_item, _detect_sim_type, extract_flags

def process_items(items):
    results = []
    for it in items:
        brand = it.get('brand', '')
        product = it.get('product', '')
        model = it.get('model', '')
        storage = it.get('storage', '')
        color = it.get('color', '')
        size = it.get('size', '')
        specs = it.get('specs', '')
        price = it.get('price', '?')
        category = it.get('category', '')
        sku = it.get('sku_raw') or ''
        normalized = it.get('normalized', '')
        flags = extract_flags(normalized)
        flag_list = [f for f in flags.split('+') if f] if flags else ['']
        valid = _validate_item(brand, product, model, storage, category, size=size, specs=specs)
        for flag in flag_list:
            sim = _detect_sim_type(brand, product, model, flag)
            name = _build_full_name(brand, product, model, storage, color, sim, size=size, specs=specs)
            results.append((valid, name, price, sku, category, flag))
    return results

def test_section(title, text):
    print(f'\n{"="*90}')
    print(f'  {title}')
    print(f'{"="*90}')
    items = parse_pricelist(text)
    if not items:
        print('  ⚠️  NO ITEMS PARSED')
        return
    results = process_items(items)
    for valid, name, price, sku, cat, flag in results:
        s = '✅' if valid else '❌'
        sku_s = f' SKU={sku}' if sku else ''
        print(f'  {s} {name:<65} {str(price):>7}{sku_s}')

# ===== 1. iPHONE (Professional details: Desert color) =====
test_section('📱 iPHONE', """
16 Pro Max 256 Desert-94.900🇰🇼
16 Pro Max 256 Black-96.500🇺🇸
""")

# ===== 2. SAMSUNG (Pro details: S25 Ultra support) =====
test_section('📱 SAMSUNG', """
Samsung S25 Ultra 12/256 Titanium Black -85.000🇮🇳
Samsung S25 Edge 12/256 -68000🇮🇳
""")

# ===== 3. MACBOOK (Pro details: M5/M4 Specs) =====
test_section('💻 MacBook', """
[MDHF4] Air 13 (M5 16/1Tb) MidnightHK — 140.000
[MWV43] iMac M4 (10/10/16/256) Pink — 158.500
""")

# ===== 4. APPLE WATCH (Pro details: SIZE MANDATORY) =====
test_section('⌚ Apple Watch', """
Apple Watch S11 46mm Slate Milanese -67.000
Apple Watch Ultra 3 49mm Black Titanium -63.000
Apple Watch S11 Gold-27.000 (должно быть Rejected - нет размера)
""")

# ===== 5. DYSON =====
test_section('🧹 DYSON', """
Dyson HD17 Nickel/Copper -32.000
Dyson V15 Detect Absolute SV47 -38.500
""")

# ===== 6. GARBAGE REJECTION (Huawei/JBL junk) =====
test_section('❌ GARBAGE REJECTION (Huawei/Honor/JBL)', """
Huawei Black -30.000
Honor 128GB -20.000
JBL White -15.000
iPhone -50.000
""")

print('\nDONE!')

"""Concrete customer-facing SKUs. Model names are navigation nodes, never SKUs.

Historic parser names only provide evidence for a configuration; current prices are
looked up separately. Ambiguous or incomplete names fail closed.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
import time
from pathlib import Path
from case_catalog import case_variants

DB_PATH = Path('/root/sellbuybot/database.db')
_cache: dict[tuple[str, str, str], tuple[float, list[str]]] = {}
_ttl = 600

APPLE_COLORS = {
    'iPhone 16': {'Black', 'White', 'Pink', 'Teal', 'Ultramarine'},
    'iPhone 17': {'Black', 'White', 'Mist Blue', 'Lavender', 'Sage'},
    'iPhone 17 Pro': {'Deep Blue', 'Cosmic Orange', 'Silver'},
    'iPhone 17 Pro Max': {'Deep Blue', 'Cosmic Orange', 'Silver'},
    'iPhone 17e': {'Black', 'White', 'Soft Pink'},
    'iPhone 18 Pro': {'Black', 'Silver', 'Glacier', 'Burgundy'},
    'iPhone 18 Pro Max': {'Black', 'Silver', 'Glacier', 'Burgundy'},
    'iPhone Air': {'Space Black', 'Sky Blue', 'Light Gold', 'Cloud White'},
    'iPhone Duo': {'Star White', 'Night Sky'},
}
APPLE_STORAGE = {
    'iPhone 16': {'128GB', '256GB', '512GB'},
    'iPhone 17': {'256GB', '512GB'},
    'iPhone 17 Pro': {'256GB', '512GB', '1TB'},
    'iPhone 17 Pro Max': {'256GB', '512GB', '1TB', '2TB'},
    'iPhone 17e': {'256GB', '512GB'},
    'iPhone Air': {'256GB', '512GB', '1TB'},
    'iPhone 18 Pro': {'256GB', '512GB', '1TB', '2TB'},
    'iPhone 18 Pro Max': {'256GB', '512GB', '1TB', '2TB'},
    'iPhone Duo': {'256GB', '512GB', '1TB', '2TB'},
}
APPLE_COLOR_ALIASES = {
    'iPhone 17': {'Blue': 'Mist Blue'},
    'iPhone 17 Pro': {'Blue': 'Deep Blue', 'Orange': 'Cosmic Orange'},
    'iPhone 17 Pro Max': {'Blue': 'Deep Blue', 'Orange': 'Cosmic Orange'},
    'iPhone 17e': {'Pink': 'Soft Pink'},
    'iPhone Air': {'Black': 'Space Black', 'Blue': 'Sky Blue',
                   'Gold': 'Light Gold', 'White': 'Cloud White'},
    'iPhone Duo': {'White': 'Star White'},
}
PHONE_CONFIGS = {
    'Galaxy S26': {'12/256GB', '12/512GB'},
    'Galaxy S26 Plus': {'12/256GB', '12/512GB'},
    'Galaxy S26 Ultra': {'12/256GB', '12/512GB', '16/1TB'},
    'Galaxy S26 FE': {'8/128GB', '8/256GB', '8/512GB'},
    'Z Fold 8': {'12/256GB', '12/512GB', '16/1TB'},
    'Z Flip 8': {'12/256GB', '12/512GB'},
    'Google Pixel 10a': {'8/128GB', '8/256GB'},
    'Google Pixel 11': {'12/256GB', '12/512GB'},
    'Google Pixel 11 Pro': {'12/256GB', '16/512GB', '16/1TB'},
    'Google Pixel 11 Pro XL': {'12/256GB', '16/512GB', '16/1TB'},
    'Google Pixel 11 Pro Fold': {'16/256GB', '16/512GB', '16/1TB'},
}
PHONE_COLORS = {
    'Galaxy S26': {'Black', 'White', 'Sky Blue', 'Cobalt Violet', 'Pink Gold', 'Silver Shadow'},
    'Galaxy S26 Plus': {'Black', 'White', 'Sky Blue', 'Cobalt Violet', 'Pink Gold', 'Silver Shadow'},
    'Galaxy S26 Ultra': {'Black', 'White', 'Sky Blue', 'Cobalt Violet', 'Pink Gold', 'Silver Shadow'},
    'Galaxy S26 FE': {'Blueberry', 'Graphite', 'Pistachio'},
    'Z Fold 8': {'Graphite', 'Cream', 'Lavender', 'Pistachio'},
    'Z Flip 8': {'Graphite', 'Cream', 'Pink', 'Mint'},
    'Google Pixel 10a': {'Lavender', 'Berry', 'Fog', 'Obsidian'},
    'Google Pixel 11': {'Frost', 'Hibiscus', 'Pistachio', 'Obsidian'},
    'Google Pixel 11 Pro': {'Canyon', 'Fog', 'Olive', 'Obsidian'},
    'Google Pixel 11 Pro XL': {'Canyon', 'Fog', 'Olive', 'Obsidian'},
    'Google Pixel 11 Pro Fold': {'Olive', 'Obsidian'},
}
STORAGES = ('128GB', '256GB', '512GB', '1TB', '2TB')
COLORS = {
    'Black', 'White', 'Blue', 'Lavender', 'Sage', 'Orange', 'Silver',
    'Pink', 'Glacier', 'Burgundy', 'Gold', 'Sky Blue', 'Cobalt Violet',
    'Silver Shadow', 'Blueberry', 'Graphite', 'Pistachio', 'Cream',
    'Mint', 'Berry', 'Fog', 'Obsidian', 'Purple', 'Starlight', 'Gray',
    'Midnight', 'Space Gray', 'Space Black', 'Green', 'Violet',
    'Mist Blue', 'Deep Blue', 'Cosmic Orange', 'Soft Pink', 'Star White', 'Night Sky',
    'Light Gold', 'Cloud White', 'Pink Gold', 'Teal', 'Ultramarine',
    'Frost', 'Hibiscus', 'Pistachio', 'Canyon', 'Olive',
}
COLOR_ALIASES = {
    'черный': 'Black', 'чёрный': 'Black', 'белый': 'White',
    'серебристый': 'Silver', 'голубой': 'Blue', 'лавандовый': 'Lavender',
    'графит': 'Graphite', 'кремовый': 'Cream', 'зелёный': 'Green',
    'зеленый': 'Green', 'оранжевый': 'Orange', 'фиолетовый': 'Purple',
}


def variant_key(name: str) -> str:
    return hashlib.sha256(name.casefold().encode('utf-8')).hexdigest()[:16]


def _color(raw: str) -> str | None:
    raw = re.sub(r'\s+', ' ', raw.strip())
    if raw.casefold() in COLOR_ALIASES:
        return COLOR_ALIASES[raw.casefold()]
    for color in COLORS:
        if color.casefold() == raw.casefold():
            return color
    return None


def normalize_variant(category: str, brand: str, model: str, raw: str) -> str | None:
    """Accept only complete, unambiguous configurations for a known model."""
    raw = re.sub(r'\s+', ' ', raw.strip())
    if category == 'Чехлы':
        return raw if raw in case_variants(brand, model) else None
    if model == 'DJI Osmo Pocket 4P' and raw.casefold().startswith('osmo pocket 4p '):
        raw = 'DJI ' + raw
    if model == 'Galaxy S26 Plus' and raw.casefold().startswith('galaxy s26+ '):
        raw = model + raw[len('Galaxy S26+'):]
    if not (raw.casefold() == model.casefold() or raw.casefold().startswith(model.casefold() + ' ')):
        return None
    rest = raw[len(model):].strip()
    if re.search(r'(?i)неактив|б/у|вскрыт|распакован|чехол|ремешок|кабель|от\s+\d|\d+\s*(?:руб|\$)', rest):
        return None

    if category == 'Телефоны' and brand == 'Apple':
        match = re.fullmatch(r'(128GB|256GB|512GB|1TB|2TB) (.+?) (SIM\s*\+\s*eSIM|eSIM|Dual SIM)', rest, re.I)
        if not match:
            return None
        storage, raw_color, raw_sim = match.groups()
        if storage.upper() not in APPLE_STORAGE.get(model, ()):
            return None
        color = _color(raw_color)
        color = APPLE_COLOR_ALIASES.get(model, {}).get(color, color)
        if not color or color not in APPLE_COLORS.get(model, ()):
            return None
        if model in ('iPhone Air', 'iPhone Duo') and raw_sim.casefold() != 'esim':
            return None
        if model in ('iPhone 17e', 'iPhone 18 Pro', 'iPhone 18 Pro Max') and raw_sim.casefold() == 'dual sim':
            return None
        sim = re.sub(r'\s+', ' ', raw_sim).replace('sim', 'SIM').replace('eSIM', 'eSIM')
        if raw_sim.casefold() == 'esim':
            sim = 'eSIM'
        elif raw_sim.casefold() == 'dual sim':
            sim = 'Dual SIM'
        else:
            sim = 'SIM + eSIM'
        return f'{model} {storage.upper()} {color} {sim}'

    if category == 'Телефоны':
        match = re.fullmatch(r'(\d{1,2}/(?:128|256|512)GB|\d{1,2}/1TB) (.+?)(?:\s*->\s*(SIM\s*\+\s*eSIM|eSIM|Dual SIM))?', rest, re.I)
        if not match:
            return None
        ram_storage, raw_color, raw_sim = match.groups()
        if ram_storage.upper() not in PHONE_CONFIGS.get(model, ()):
            return None
        color = _color(raw_color)
        if color == 'Blue' and model in ('Galaxy S26', 'Galaxy S26 Plus', 'Galaxy S26 Ultra'):
            color = 'Sky Blue'
        if not color or color not in PHONE_COLORS.get(model, ()):
            return None
        sim = (' SIM + eSIM' if raw_sim and '+' in raw_sim else ' eSIM' if raw_sim and raw_sim.casefold() == 'esim' else ' Dual SIM' if raw_sim else '')
        return f'{model} {ram_storage.upper()} {color}{sim}'

    if category == 'Планшеты':
        match = re.fullmatch(r'(?:2026 )?(128GB|256GB|512GB|1TB|2TB) (.+?) (Wi-Fi|LTE|Cellular)(?: Nano)?', rest, re.I)
        if not match or not (color := _color(match[2])):
            return None
        if model.startswith('iPad Air'):
            if match[1].upper() not in ('128GB', '256GB', '512GB', '1TB'):
                return None
            if color == 'Gray':
                color = 'Space Gray'
            if color not in ('Blue', 'Purple', 'Starlight', 'Space Gray'):
                return None
        elif model.startswith('iPad Pro'):
            if match[1].upper() not in ('256GB', '512GB', '1TB', '2TB'):
                return None
            if color == 'Black':
                color = 'Space Black'
            if color not in ('Silver', 'Space Black'):
                return None
        connection = 'Wi-Fi' if match[3].casefold() == 'wi-fi' else 'Cellular'
        return f'{model} {match[1].upper()} {color} {connection}'

    if category == 'Ноутбуки':
        detailed = re.fullmatch(
            r'(?:(Pro|Max) )?(\d{1,2}/\d{1,2})(?: 70W)? '
            r'(\d{1,3}GB|\d{1,3})\s*/?\s*(256GB|512GB|1TB|2TB|4TB) (.+)', rest, re.I,
        )
        if detailed and (color := _color(detailed[5])):
            chip = f' {detailed[1]}' if detailed[1] else ''
            ram = detailed[3].upper() if detailed[3].upper().endswith('GB') else detailed[3] + 'GB'
            return f'{model}{chip} {detailed[2]} {ram} RAM / {detailed[4].upper()} {color}'
        return None

    if model == 'Apple Watch Ultra 4':
        configurations = {
            '49mm Natural Titanium Sand Trail Loop S/M',
            '49mm Black Titanium Translucent Black Ocean Band',
        }
        return f'{model} {rest}' if rest in configurations else None
    if category == 'Часы':
        match = re.fullmatch(r'(\d{2}mm) (.+?) (GPS|Cellular)(?: .+)?', rest, re.I)
        if not match or not (color := _color(match[2])):
            return None
        return f'{model} {match[1]} {color} {match[3].upper()}'

    if model == 'AirPods Max 2':
        match = re.fullmatch(r'(Blue|Midnight|Orange|Purple|Starlight)(?: USB-C(?: \(2026\))?)?', rest, re.I)
        return f'{model} {_color(match[1])}' if match else None
    if model == 'AirPods 5':
        if re.fullmatch(r'(?:\(2026\)\s*)?(?:ANC\s+Wireless(?: Charging(?: Case)?)?|\(с шумодавом\)\s+Wireless Charging Case|Wireless Charging Case\s+\(с шумодавом\))', rest, re.I):
            return f'{model} ANC Wireless'
        if re.fullmatch(r'(?:\(2026\)\s*)?(?:Wireless(?: Charging(?: Case)?)?|с футляром для беспроводной зарядки|с беспроводной зарядкой)', rest, re.I):
            return f'{model} Wireless'
        if re.fullmatch(r'(?:\(2026\)\s*)?(?:Charging Case|с зарядным футляром)', rest, re.I):
            return f'{model} Charging Case'
        return None
    if model == 'AirPods Pro 3':
        return f'{model} полный комплект' if not rest else None
    if model == 'Яндекс Станция Стрит':
        color = _color(re.sub(r'\s*\([^)]*\)$', '', rest))
        return f'{model} {color}' if color in ('Black', 'Green', 'Orange', 'Purple', 'Gray') else None
    if model in ('DJI Mic 3', 'DJI Mic Mini', 'DJI Mic Mini 2S'):
        match = re.fullmatch(r'\((1TX\s*\+\s*1RX|2TX\s*\+\s*1RX)(?:\s*\+\s*ChCase)?\)', rest, re.I)
        if match:
            if model == 'DJI Mic Mini 2S' and '2TX' in match[1].upper() and 'ChCase' not in rest:
                return None
            kit = re.sub(r'\s+', '', match[1].upper())
            case = ' + зарядный кейс' if 'ChCase' in rest else ''
            return f'{model} {kit}{case}'
    if model == 'DJI Osmo 360 II':
        return f'{model} Standard Combo' if rest.casefold() == 'standard combo' else None
    if model == 'DJI Osmo Pocket 4P':
        if rest.casefold() in ('standard combo', 'vlog combo'):
            return f'{model} {rest.title()}'
        return None
    if category == 'Красота' and brand == 'Dyson' and model == 'Dyson Corrale CoolShine':
        finishes = {
            'ceramic pink': 'Ceramic Pink',
            'jasper plum': 'Jasper Plum',
            'steel violet professional': 'Steel Violet Professional',
        }
        finish = finishes.get(rest.casefold())
        return f'{model} {finish}' if finish else None
    if model == 'JBL PartyBox 330':
        color = rest.strip('() ').title()
        return f'{model} {color}' if color in ('Black', 'White') else None
    if model == 'Marshall Emberton III':
        color = re.sub(r'\s+EU$', '', rest, flags=re.I).casefold()
        aliases = {'sage': 'Sage', 'cream': 'Cream',
                   'black': 'Black and Brass', 'black and brass': 'Black and Brass'}
        return f'{model} {aliases[color]}' if color in aliases else None
    if model == 'DJI Mic Mini 2':
        kit = re.fullmatch(r'(?:USB-C\s*)?\(?\s*(1|2)\s*TX\s*\+\s*1\s*RX'
                           r'(?:\s*\+\s*(Charging\s+Case))?\s*\)?', rest, re.I)
        if kit and (kit[1] == '1' and not kit[2] or kit[1] == '2' and kit[2]):
            suffix = ' + Charging Case' if kit[2] else ''
            return f'{model} {kit[1]}TX+1RX{suffix}'
        return None
    if model == 'Nintendo Switch 2':
        if rest.casefold() == 'black':
            return f'{model} Black'
        if rest.casefold() == 'choose your game bundle':
            return f'{model} Choose Your Game Bundle'
        return None
    if model == 'Dyson Airwrap i.d. HS08 Straight+Wavy':
        return f'{model} Ceramic Patina/Topaz' if rest.casefold() == 'ceramic patina/topaz' else None
    if model == 'Dyson Supersonic HD08 Origin':
        return f'{model} Black/Nickel' if rest.casefold() == 'black/nickel' else None
    if model == 'Dyson Supersonic HD15':
        finishes = {
            'black/nickel': 'Black/Nickel',
            'iron/fuchsia': 'Iron/Fuchsia',
            'ceramic pink/rose gold with presentation case': 'Ceramic Pink/Rose Gold with Presentation Case',
        }
        finish = finishes.get(rest.casefold())
        return f'{model} {finish}' if finish else None
    if model == 'Dyson V15 Detect Absolute SV47':
        return f'{model} Yellow/Nickel' if rest.casefold() == 'yellow/nickel' else None
    if model == 'Benks Knight Air C1':
        exact = 'Black Knight for iPhone 17 Pro / 18 Pro (C.K.FL.AP.GD.X072)'
        return f'{model} {exact}' if rest == exact else None
    return None


def _historic_variants(category: str, brand: str, model: str) -> set[str]:
    if not DB_PATH.exists():
        return set()
    con = sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True, timeout=3)
    try:
        pattern = 'Galaxy S26+ %' if model == 'Galaxy S26 Plus' else model + ' %'
        patterns = (pattern, 'Osmo Pocket 4P %') if model == 'DJI Osmo Pocket 4P' else (pattern,)
        rows = con.execute(
            'SELECT full_name FROM parser_items WHERE brand=? AND '
            '(' + ' OR '.join('lower(full_name) LIKE lower(?)' for _ in patterns) + ')',
            (brand, *patterns),
        )
        return {v for (raw,) in rows if (v := normalize_variant(category, brand, model, raw))}
    finally:
        con.close()


def get_variants(category: str, brand: str, model: str) -> list[str]:
    if category == 'Чехлы':
        return case_variants(brand, model)
    cache_key = (category, brand, model)
    now = time.monotonic()
    entry = _cache.get(cache_key)
    if entry and now - entry[0] < _ttl:
        return entry[1]
    variants = _historic_variants(category, brand, model)
    if model == 'iPhone Duo':
        variants.update(
            f'{model} {storage} {color} eSIM'
            for storage in ('256GB', '512GB', '1TB', '2TB')
            for color in ('Star White', 'Night Sky')
        )
    elif model == 'iPhone 18 Pro Max':
        variants.update(
            f'{model} {storage} {color} {sim}'
            for storage in ('256GB', '512GB', '1TB', '2TB')
            for color in ('Black', 'Silver', 'Glacier', 'Burgundy')
            for sim in ('eSIM', 'SIM + eSIM')
        )
    elif model == 'AirPods 5':
        variants.update((f'{model} Charging Case',
                         f'{model} Wireless',
                         f'{model} ANC Wireless'))
    elif model == 'AirPods Pro 3':
        variants.add(f'{model} полный комплект')
    elif model == 'AirPods Max 2':
        variants.update(f'{model} {color}' for color in ('Blue', 'Midnight', 'Orange', 'Purple', 'Starlight'))
    elif model == 'Apple Watch Series 12':
        # Complete case/connectivity/band combination listed by Apple.
        variants.add(f'{model} 42mm Light Gold Aluminum GPS + Cellular Sand Sport Band M/L')
    elif model == 'Apple Watch Ultra 4':
        variants.update((
            f'{model} 49mm Natural Titanium Sand Trail Loop S/M',
            f'{model} 49mm Black Titanium Translucent Black Ocean Band',
        ))
    elif model == 'HERO13 Black':
        variants.update(('HERO13 Black камера', 'HERO13 Black Creator Edition'))
    elif model == 'MAX2':
        variants.add('MAX2 камера')
    elif model == 'Яндекс Станция Стрит':
        variants.update(f'{model} {color}' for color in ('Black', 'Green', 'Orange', 'Purple', 'Gray'))
    elif model == 'Dyson Corrale CoolShine':
        variants.update(f'{model} {finish}' for finish in
                        ('Ceramic Pink', 'Jasper Plum', 'Steel Violet Professional'))
    elif model == 'JBL PartyBox 330':
        variants.update(f'{model} {color}' for color in ('Black', 'White'))
    elif model == 'Marshall Emberton III':
        variants.update(f'{model} {color}' for color in ('Sage', 'Cream', 'Black and Brass'))
    elif model == 'DJI Mic Mini 2':
        variants.update((f'{model} 1TX+1RX', f'{model} 2TX+1RX + Charging Case'))
    elif model == 'Nintendo Switch 2':
        variants.update((f'{model} Black', f'{model} Choose Your Game Bundle'))
    elif model == 'Dyson Airwrap i.d. HS08 Straight+Wavy':
        variants.add(f'{model} Ceramic Patina/Topaz')
    elif model == 'Dyson Supersonic HD08 Origin':
        variants.add(f'{model} Black/Nickel')
    elif model == 'Dyson Supersonic HD15':
        variants.update(f'{model} {finish}' for finish in
                        ('Black/Nickel', 'Iron/Fuchsia',
                         'Ceramic Pink/Rose Gold with Presentation Case'))
    elif model == 'Dyson V15 Detect Absolute SV47':
        variants.add(f'{model} Yellow/Nickel')
    elif model == 'Benks Knight Air C1':
        variants.add(f'{model} Black Knight for iPhone 17 Pro / 18 Pro (C.K.FL.AP.GD.X072)')
    def sort_key(name: str):
        memory = re.search(r'\b(\d+)(GB|TB)\b', name, re.I)
        amount = int(memory[1]) * (1024 if memory and memory[2].upper() == 'TB' else 1) if memory else 0
        return amount, name.casefold()

    result = sorted(variants, key=sort_key)
    _cache[cache_key] = (now, result)
    return result


def find_variant(category: str, brand: str, model: str, key: str) -> str | None:
    variants = get_variants(category, brand, model)
    found = next((v for v in variants if variant_key(v) == key), None)
    if found:
        return found
    # Buttons already shown to customers before the wording change remain valid.
    if model == 'AirPods 5':
        previous_labels = {
            'AirPods 5 с зарядным футляром': 'AirPods 5 Charging Case',
            'AirPods 5 с футляром для беспроводной зарядки': 'AirPods 5 Wireless',
        }
        for old, new in previous_labels.items():
            if variant_key(old) == key and new in variants:
                return new
    return None

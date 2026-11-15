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
    'iPhone 14': {'Blue'},
    'iPhone 15': {'Black', 'Blue', 'Green', 'Yellow', 'Pink'},
    'iPhone 15 Plus': {'Black', 'Blue', 'Green', 'Yellow', 'Pink'},
    'iPhone 16 Plus': {'Black', 'White', 'Pink', 'Teal', 'Ultramarine'},
    'iPhone 16e': {'Black', 'White'},
    'iPhone 16 Pro': {'Black', 'White', 'Natural', 'Desert'},
    'iPhone 16 Pro Max': {'Black', 'White', 'Natural', 'Desert'},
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
    'iPhone 14': {'128GB', '256GB', '512GB'},
    'iPhone 15': {'128GB', '256GB', '512GB'},
    'iPhone 15 Plus': {'128GB', '256GB', '512GB'},
    'iPhone 16 Plus': {'128GB', '256GB', '512GB'},
    'iPhone 16e': {'128GB', '256GB', '512GB'},
    'iPhone 16 Pro': {'128GB', '256GB', '512GB', '1TB'},
    'iPhone 16 Pro Max': {'256GB', '512GB', '1TB'},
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
    # Only configurations confirmed by Xiaomi's official specifications.
    'Poco F8 Pro': {'12/256GB', '12/512GB'},
    'Poco F8 Ultra': {'12/256GB', '16/512GB'},
    'Poco F9 Ultra': {'12/256GB', '16/512GB', '16/1TB'},
    'Xiaomi 17 Ultra': {'16/512GB', '16/1TB'},
    'Redmi Note 17 Pro Max': {'8/256GB', '8/512GB'},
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
    'Poco F8 Pro': {'Black', 'Titanium Silver', 'Blue'},
    'Poco F8 Ultra': {'Black', 'Denim Blue'},
    'Poco F9 Ultra': {'Black', 'Dark Cherry'},
    'Xiaomi 17 Ultra': {'Black', 'White', 'Starlit Green'},
    'Redmi Note 17 Pro Max': {'Black', 'Green', 'Cloud Blush', 'Purple'},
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
    'Titanium Silver', 'Denim Blue', 'Dark Cherry', 'Starlit Green', 'Cloud Blush',
    'Black', 'White', 'Blue', 'Lavender', 'Sage', 'Orange', 'Silver', 'Yellow', 'Natural', 'Desert',
    'Pink', 'Glacier', 'Burgundy', 'Gold', 'Sky Blue', 'Cobalt Violet',
    'Silver Shadow', 'Blueberry', 'Graphite', 'Pistachio', 'Cream',
    'Mint', 'Berry', 'Fog', 'Obsidian', 'Purple', 'Starlight', 'Gray',
    'Midnight', 'Space Gray', 'Space Black', 'Green', 'Violet',
    'Mist Blue', 'Deep Blue', 'Cosmic Orange', 'Soft Pink', 'Star White', 'Night Sky',
    'Light Gold', 'Cloud White', 'Pink Gold', 'Teal', 'Ultramarine',
    'Frost', 'Hibiscus', 'Pistachio', 'Canyon', 'Olive',
    'Антрацит', 'Медный', 'Кобальт', 'Песочный', 'Рубин', 'Чёрный',
    'Бежевый', 'Зелёный', 'Бордо', 'Фиолетовый', 'Синий', 'Розовый',
    'Коралловый', 'Серый', 'Графит', 'Изумруд', 'Оранжевый',
    'Малиновый', 'Лиловый', 'Бирюзовый',
}
COLOR_ALIASES = {
    'grey': 'Gray', 'space grey': 'Space Gray',
    'черный': 'Black', 'чёрный': 'Black', 'белый': 'White',
    'серебристый': 'Silver', 'голубой': 'Blue', 'лавандовый': 'Lavender',
    'графит': 'Graphite', 'кремовый': 'Cream', 'зелёный': 'Green',
    'зеленый': 'Green', 'оранжевый': 'Orange', 'фиолетовый': 'Purple',
}

# Только конкретные исполнения Станций. Цвета сверены с ассортиментом
# производителя и с точными строками подключённых поставщиков.
YANDEX_STATIONS = {
    'Яндекс Станция 2': ('Антрацит', 'Медный', 'Кобальт', 'Песочный', 'Рубин'),
    'Яндекс Станция 3': ('Чёрный', 'Серый', 'Фиолетовый'),
    'Яндекс Станция Дуо Макс': ('Чёрный', 'Бежевый', 'Зелёный', 'Бордо'),
    'Яндекс Станция Лайт 2 с часами': ('Фиолетовый', 'Синий', 'Розовый', 'Зелёный', 'Коралловый', 'Серый'),
    'Яндекс Станция Лайт 2 без часов': ('Фиолетовый', 'Синий', 'Розовый', 'Зелёный'),
    'Яндекс Станция Макс с Zigbee': ('Графит', 'Бежевый', 'Зелёный'),
    'Яндекс Станция Миди': ('Чёрный', 'Изумруд', 'Серый', 'Оранжевый', 'Малиновый'),
    'Яндекс Станция Мини 3': ('Чёрный', 'Серый', 'Лиловый', 'Бирюзовый'),
    'Яндекс Станция Мини 3 Про': ('Чёрный', 'Серый', 'Синий'),
}

YANDEX_COLOR_ALIASES = {
    'черный': 'Чёрный', 'чёрный': 'Чёрный', 'черная': 'Чёрный', 'чёрная': 'Чёрный',
    'зеленый': 'Зелёный', 'зелёный': 'Зелёный', 'зеленая': 'Зелёный',
    'зелёная': 'Зелёный', 'фиолетовая': 'Фиолетовый',
    'серая': 'Серый', 'синий': 'Синий', 'розовый': 'Розовый',
    'оранжевый': 'Оранжевый', 'коралловый': 'Коралловый',
    'coral': 'Коралловый', 'raspberry': 'Малиновый',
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


# Ремешки Apple Watch и сокращения, которыми их пишут поставщики.
WATCH_BANDS = (
    ('braided solo loop', 'Braided Solo Loop'),
    ('milanese loop', 'Milanese Loop'),
    ('magnetic link', 'Magnetic Link'),
    ('magneticlink', 'Magnetic Link'),
    ('modern buckle', 'Modern Buckle'),
    ('link bracelet', 'Link Bracelet'),
    ('nike sport band', 'Nike Sport Band'),
    ('nike sport loop', 'Nike Sport Loop'),
    ('alpine loop', 'Alpine Loop'),
    ('ocean band', 'Ocean Band'),
    ('trail loop', 'Trail Loop'),
    ('sport band', 'Sport Band'),
    ('sport loop', 'Sport Loop'),
    ('solo loop', 'Solo Loop'),
    ('alp lp', 'Alpine Loop'),
    ('alpine', 'Alpine Loop'),
    ('milanese', 'Milanese Loop'),
    ('ocean', 'Ocean Band'),
    ('trail', 'Trail Loop'),
)

# Исполнения корпуса: титан у Ultra, алюминий и титан у остальных.
WATCH_CASES = (
    'natural titanium', 'black titanium', 'slate titanium', 'gold titanium',
    'jet black', 'rose gold', 'space gray', 'space grey', 'silver', 'starlight',
    'midnight', 'natural', 'black', 'gold', 'slate', 'grey', 'gray', 'white',
)


def _watch_parts(rest: str) -> tuple[str, str, str, str, str] | None:
    """Разложить «49mm Natural Blue Alpine Loop L» на части."""
    head = re.match(r'(\d{2})\s*mm\s+(.{2,70})$', rest, re.I)
    if not head:
        return None
    size, body = head[1], head[2]
    # Размер ремешка встречается один раз, даже если перечислено несколько.
    sizes = re.findall(r'(?i)\b(S/M|M/L)\b', body)
    band_size = sizes[0].upper() if sizes else ''
    body = re.sub(r'(?i)\b(?:S/M|M/L)\b', ' ', body)
    if not band_size:
        tail = re.search(r'(?i)\s(S|M|L)$', body)
        if tail:
            band_size = tail[1].upper()
            body = body[:tail.start()]
    body = re.sub(r'(?i)\s*\([^)]*\)', ' ', body)
    body = re.sub(r'(?i)\s+(?:20\d\d|GPS|Cellular|LTE|Al|Ti|EAC|EU)\b', ' ', body)
    body = re.sub(r'[/,;]', ' ', body)
    body = re.sub(r'(?<=\s)-|-(?=\s)', ' ', body)
    body = re.sub(r'(?<=[a-zA-Zа-яА-Я])-(?=[a-zA-Zа-яА-Я])', ' ', body)
    body = re.sub(r'\s+', ' ', body).strip()
    if not body or re.search(r'\d{3,}|[₽$]', body):
        return None

    lowered = body.casefold()
    band_type = ''
    for needle, canonical in WATCH_BANDS:
        position = lowered.find(needle)
        if position >= 0:
            band_type = canonical
            body = (body[:position] + ' ' + body[position + len(needle):]).strip()
            lowered = body.casefold()
            break

    case = ''
    for candidate in WATCH_CASES:
        if lowered.startswith(candidate):
            case = candidate.title()
            body = body[len(candidate):].strip()
            break
    if not case:
        return None

    words = [w.capitalize() for w in body.split()]
    # «Black Black» — корпус и ремешок одного цвета, второе слово лишнее.
    deduped = [w for i, w in enumerate(words) if i == 0 or w != words[i - 1]]
    band_colour = ' '.join(deduped)
    if band_colour.casefold() == case.casefold():
        band_colour = ''
    return size, case, band_colour, band_type, band_size


def normalize_variant(category: str, brand: str, model: str, raw: str) -> str | None:
    """Accept only complete, unambiguous configurations for a known model."""
    raw = re.sub(r'\s+', ' ', raw.strip())
    if category == 'Чехлы':
        return raw if raw in case_variants(brand, model) else None
    # Поставщик присылает «iPad Air 11 M4 · 128GB · Blue · Cellular» — это те же
    # слова через точку-разделитель. Форматирование не должно решать,
    # попадёт товар в каталог или нет.
    raw = re.sub(r'\s*[·•|]\s*', ' ', raw).strip()
    # Декоративный символ Apple бывает и внутри названия: « iPhone 17».
    raw = re.sub(r'\s+', ' ', raw.replace('\uf8ff', ' ')).strip()
    raw = re.sub(r'^[\u200d\s]+', '', raw)
    raw = re.sub(r'^\[[^\]]{0,6}\]\s*', '', raw).strip()
    # Пустые скобки в прайсе не несут сведений о варианте.
    raw = re.sub(r'\s+\(\)(?=\s|$)', '', raw)
    # Поставщики также называют iPhone Air «iPhone 17 Air». Это одна модель;
    # память, цвет и тип SIM по-прежнему проверяются ниже без догадок.
    if model == 'iPhone Air':
        raw = re.sub(r'(?i)^iPhone\s+17\s+Air\b', model, raw)
    # У некоторых прайсов порядок цвета и памяти для Duo обратный.
    if model == 'iPhone Duo':
        duo = re.fullmatch(r'iPhone Duo (Night Sky|Star White) (256GB|512GB|1TB|2TB) eSIM', raw, re.I)
        if duo:
            raw = f'{model} {duo[2].upper()} {duo[1].title()} eSIM'
    # iPad 11 suppliers put the release year after the model; it is not a
    # configuration attribute. Storage, colour and connectivity stay required.
    if category == 'Планшеты' and brand == 'Apple' and model == 'iPad 11':
        raw = re.sub(r'(?i)^iPad 11(?: \(2025\)| 2025)(?=\s)', model, raw)
        raw = re.sub(r'(?i)\s+Wi-Fi\s+\(2025\)$', ' Wi-Fi', raw)
    if category == 'Планшеты' and brand == 'Apple' and model == 'iPad mini 7':
        # This source repeats Wi-Fi on both sides of an otherwise complete SKU.
        if re.fullmatch(r'iPad mini 7 Wi-Fi 128GB Blue Wi[ -]?fi', raw, re.I):
            raw = 'iPad mini 7 128GB Blue Wi-Fi'
        mini = re.fullmatch(r'iPad mini 7 (128GB|256GB|512GB) (LTE|Wi-Fi) (Blue|Gray|Purple|Starlight)', raw, re.I)
        if mini:
            raw = f'{model} {mini[1].upper()} {mini[3].title()} {mini[2]}'
    # Дюймы, скобки вокруг чипа и длинное тире — украшения поставщика,
    # на комплектацию они не влияют: «MacBook Air 13" (M5) – 16/512GB» = «MacBook Air 13 M5 16/512GB».
    if category in ('Ноутбуки', 'Компьютеры'):
        raw = raw.replace('”', '"').replace('“', '"')
        raw = re.sub(r'(\d)\s*"', r'\1', raw)
        raw = re.sub(r'\((M\d(?:\s+(?:Pro|Max|Ultra))?)\)', r'\1', raw, flags=re.I)
        raw = re.sub(r'\s*[–—-]\s+', ' ', raw)
        raw = re.sub(r'\s+', ' ', raw).strip()
    if category == 'Часы' and brand == 'Apple' and model.startswith('Apple Watch '):
        short = model[len('Apple '):]
        if raw.casefold().startswith(short.casefold() + ' '):
            raw = 'Apple ' + raw
        if model == 'Apple Watch Ultra 3':
            # All registered Ultra 3 variants here have the explicit 49mm case.
            # A supplier sometimes omits it and puts the band size in brackets.
            # Unknown bracketed band sizes must not be silently discarded below.
            if re.search(r'\([^)]*\)\s*$', raw) and not re.search(
                    r'(?i)\((S/M|M/L|S|M|L)\)\s*$', raw):
                return None
            raw = re.sub(r'(?i)^Apple Watch Ultra 3 (?=(?:Black|Natural)\b)',
                         'Apple Watch Ultra 3 49mm ', raw)
            raw = re.sub(r'(?i)\((S/M|M/L|S|M|L)\)$', r'\1', raw)
        raw = re.sub(r'(?i)\b(\d{2})\s*mm\s+mm\b', r'\1mm', raw)
        raw = re.sub(r'(?i)\b(\d{2})\s+(?=[A-ZА-Я])', r'\1mm ', raw)
    if category == 'Аксессуары' and brand == 'PLAUD' and model == 'Plaud NotePin S':
        raw = re.sub(r'(?i)^Plaud Note\s+Pin S(?=\s|$)', model, raw)
    # «S26 Ultra» и «Galaxy S26 Ultra» — одно и то же: слово Galaxy часто опускают.
    if brand == 'Samsung' and model.startswith('Galaxy '):
        short = model[len('Galaxy '):]
        if (raw.casefold() == short.casefold()
                or raw.casefold().startswith(short.casefold() + ' ')):
            raw = 'Galaxy ' + raw
    # «Z Fold8» и «Z Fold 8 5G» — та же модель, что «Z Fold 8».
    if brand == 'Samsung':
        if model.startswith(('Z Fold', 'Z Flip')):
            compact = re.sub(r'(\D)\s+(\d)', r'\1\2', model)
            if raw.casefold().startswith(compact.casefold()):
                raw = model + raw[len(compact):]
        # «5G» и «Snapdragon» поставщик пишет как пометку, конфигурацию они не меняют.
        raw = re.sub(rf'(?i)^({re.escape(model)})\s+5G\b', r'\1', raw)
        raw = re.sub(r'(?i)\s+Snapdragon\b', '', raw)
    if category == 'Телефоны' and brand == 'Xiaomi' and model in PHONE_CONFIGS:
        # Seller names include a network label and sometimes 1024 instead of 1TB.
        raw = re.sub(rf'(?i)^({re.escape(model)})\s+5G\b', r'\1', raw)
        if model == 'Poco F9 Ultra':
            raw = re.sub(r'(?i)^(Poco F9 Ultra)\s+16/1024(?:GB)?\b',
                         r'\1 16/1TB', raw)
        if model == 'Xiaomi 17 Ultra':
            raw = re.sub(r'(?i)^(Xiaomi 17 Ultra)\s+16/1024(?:GB)?\b',
                         r'\1 16/1TB', raw)
    if brand == 'Яндекс' and model in YANDEX_STATIONS:
        if model == 'Яндекс Станция Дуо Макс':
            raw = re.sub(r'(?i)^Яндекс Станция Дуо\s*(?:\(с экраном\)|с экраном)\s+',
                         model + ' ', raw)
        elif model == 'Яндекс Станция Мини 3 Про':
            raw = re.sub(r'(?i)^Яндекс Станция Мини 3 Pro\s+', model + ' ', raw)
        elif model == 'Яндекс Станция Мини 3':
            raw = re.sub(r'(?i)^Яндекс Станция Мини 3\s*(?:\(с часами\)|с часами)\s+',
                         model + ' ', raw)
        elif model == 'Яндекс Станция Лайт 2 с часами':
            raw = re.sub(r'(?i)^Яндекс Станция Лайт 2\s*\(с часами\)\s+', model + ' ', raw)
        elif model == 'Яндекс Станция Лайт 2 без часов':
            raw = re.sub(r'(?i)^Яндекс Станция Лайт 2\s*\(без часов\)\s+', model + ' ', raw)
    if model == 'DJI Osmo Pocket 4P' and raw.casefold().startswith('osmo pocket 4p '):
        raw = 'DJI ' + raw
    if model == 'Galaxy S26 Plus' and raw.casefold().startswith('galaxy s26+ '):
        raw = model + raw[len('Galaxy S26+'):]
    if model == 'Galaxy S26 Plus' and raw.casefold().startswith('s26+ '):
        raw = model + raw[len('S26+'):]
    if category == 'Аксессуары' and brand == 'Apple' and model == '40W Dynamic Power Adapter with 60W Max':
        # Veranda BY confirmed this exact Big Sale Apple title is the EU unit.
        if raw.strip() in ('Adapter Dynamic Power 40–60W (2026)', 'Зарядка Dynamic Power 40–60W 2026'):
            return model + ' EU Plug'
        # The plug type is part of this SKU. An unqualified supplier title is
        # insufficient evidence for a customer-facing variant or price.
        if re.fullmatch(r'(?:Apple )?40W Dynamic Power Adapter with 60W Max (?:EU(?: Plug)?|MGTU4ZM/A)', raw, re.I):
            return model + ' EU Plug'
        return None
    if not (raw.casefold() == model.casefold() or raw.casefold().startswith(model.casefold() + ' ')):
        return None
    rest = raw[len(model):].strip()
    if re.search(r'(?i)неактив|б/у|вскрыт|распакован|чехол|ремешок|кабель|от\s+\d|\d+\s*(?:руб|\$)', rest):
        return None

    if category == 'Телефоны' and brand == 'Apple':
        match = re.fullmatch(r'(128GB|256GB|512GB|1TB|2TB) (.+?) (SIM\s*\+\s*eSIM|eSIM|Dual SIM|2 SIM)', rest, re.I)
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
        elif raw_sim.casefold() in ('dual sim', '2 sim'):
            sim = 'Dual SIM'
        else:
            sim = 'SIM + eSIM'
        return f'{model} {storage.upper()} {color} {sim}'

    if category == 'Телефоны':
        rest = re.sub(r'(?i)\s+без\s+eSIM\b', '', rest)
        if model == 'Galaxy S26 Ultra':
            rest = re.sub(r'(?i)^16/1024(?:GB)?\b', '16/1TB', rest)
        match = re.fullmatch(r'(\d{1,2}/(?:128|256|512)GB|\d{1,2}/1TB) (.+?)(?:\s*->\s*(SIM\s*\+\s*eSIM|eSIM|Dual SIM))?', rest, re.I)
        if not match:
            return None
        ram_storage, raw_color, raw_sim = match.groups()
        if ram_storage.upper() not in PHONE_CONFIGS.get(model, ()):
            return None
        color = _color(raw_color)
        if model == 'Poco F8 Pro' and color == 'Silver':
            color = 'Titanium Silver'
        if model == 'Poco F8 Ultra' and color == 'Blue':
            color = 'Denim Blue'
        if model == 'Xiaomi 17 Ultra' and color == 'Green':
            color = 'Starlit Green'
        if color == 'Blue' and model in ('Galaxy S26', 'Galaxy S26 Plus', 'Galaxy S26 Ultra'):
            color = 'Sky Blue'
        if model in ('Galaxy S26', 'Galaxy S26 Plus', 'Galaxy S26 Ultra'):
            color = {'Violet': 'Cobalt Violet', 'Silver': 'Silver Shadow'}.get(color, color)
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

    if category == 'Аксессуары':
        if brand == 'PLAUD' and model == 'Plaud NotePin S':
            return f'{model} {rest.title()}' if rest.casefold() in ('black', 'silver') else None
        # Пометки о разъёме и годе выпуска товар не меняют.
        rest = re.sub(r'(?i)\s*\b(USB-?C|Type-?C|20\d\d\s*г?\.?|оригинал|EAC|EU)\b', ' ', rest)
        rest = re.sub(r'(?i)\s*\([^)]*\)', ' ', rest)
        rest = re.sub(r'(?i)\s+от\s*$', ' ', rest)
        rest = re.sub(r'\s+', ' ', rest).strip(' ,.-')
        if not rest:
            return model
        if re.search(r'(?i)замена|\bсц\b|ремонт|\d{3,}|[₽$]|->|@', rest):
            return None
        colour = _color(rest)
        if colour:
            return f'{model} {colour}'
        # Короткое уточнение комплекта — например «Tips 4Pack».
        if len(rest) <= 24 and re.fullmatch(r'[\w \-/+]+', rest):
            return f'{model} {rest}'
        return None

    if category == 'Компьютеры':
        # Русская раскладка клавиатуры товар не меняет — это пометка поставщика.
        rest = re.sub(r'(?i)\s+(?:рус|ru|eng|англ)\b', '', rest).strip()
        if model.startswith('iMac'):
            match = re.fullmatch(r'(256GB|512GB|1TB|2TB) (.+)', rest, re.I)
            if not match or not (color := _color(match[2])):
                return None
            if color not in ('Blue', 'Green', 'Pink', 'Silver', 'Orange', 'Purple', 'Yellow'):
                return None
            return f'{model} {match[1].upper()} {color}'
        if model.startswith('Mac mini'):
            match = re.fullmatch(r'\(?(\d{2})\s*/\s*(256GB|512GB|1TB|2TB|4TB|8TB)\)?', rest, re.I)
            if not match:
                return None
            return f'{model} {match[1]}GB RAM / {match[2].upper()}'
        return None

    if category == 'Ноутбуки':
        detailed = re.fullmatch(
            r'(?:(Pro|Max) )?(\d{1,2}/\d{1,2})(?: 70W)? '
            r'(\d{1,3}GB|\d{1,3})\s*/?\s*(256GB|512GB|1TB|2TB|4TB) (.+)', rest, re.I,
        )
        if detailed and (color := _color(detailed[5])):
            chip = f' {detailed[1]}' if detailed[1] else ''
            ram = detailed[3].upper() if detailed[3].upper().endswith('GB') else detailed[3] + 'GB'
            return f'{model}{chip} {detailed[2]} {ram} RAM / {detailed[4].upper()} {color}'
        # Короткая форма: «16/512GB Midnight» — оперативная память и накопитель.
        short = re.fullmatch(
            r'(\d{2})\s*/\s*(256GB|512GB|1TB|2TB|4TB|8TB) (.+)', rest, re.I)
        if short and (color := _color(short[3])):
            return f'{model} {short[1]}GB RAM / {short[2].upper()} {color}'
        return None

    if model == 'Apple Watch Ultra 4':
        configurations = {
            '49mm Natural Titanium Sand Trail Loop S/M',
            '49mm Black Titanium Translucent Black Ocean Band',
        }
        return f'{model} {rest}' if rest in configurations else None
    if model == 'Google Fitbit Edge':
        configurations = {
            'Matte Black Aluminum / Obsidian Active Band',
            'Satin Silver Aluminum / Fog Active Band',
            'Satin Pyrite Aluminum / Olive Active Band',
            'Champagne Gold / Canyon Active Band',
            'Satin Pyrite Aluminum / Stephen Curry Special Edition Band',
        }
        return f'{model} {rest}' if rest in configurations else None
    if category == 'Часы':
        match = re.fullmatch(r'(\d{2}mm) (.+?) (GPS|Cellular)(?: .+)?', rest, re.I)
        if match and (color := _color(match[2])):
            return f'{model} {match[1]} {color} {match[3].upper()}'
        # «49mm Natural Blue Alpine Loop L» — корпус, ремешок и его размер.
        if '->' in rest:
            return None
        parts = _watch_parts(rest)
        if not parts:
            return None
        size, case, band_colour, band_type, band_size = parts
        # Ремешок указывают не всегда: «42mm Black M/L» — тоже комплектация.
        suffix = f' {band_size}' if band_size else ''
        colour = f'{band_colour} ' if band_colour else ''
        band = f'{colour}{band_type}'.strip()
        tail = f' {band}' if band else ''
        return f'{model} {size}mm {case}{tail}{suffix}'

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
        if rest.casefold() == 'серый':
            rest = 'Gray'
        color = _color(re.sub(r'\s*\([^)]*\)$', '', rest))
        return f'{model} {color}' if color in ('Black', 'Green', 'Orange', 'Purple', 'Gray') else None
    if model == 'Google Home Speaker':
        return f'{model} {rest.title()}' if rest.casefold() in ('berry', 'porcelain', 'hazel', 'jade') else None
    if brand == 'Яндекс' and model in YANDEX_STATIONS:
        color = YANDEX_COLOR_ALIASES.get(rest.casefold(), rest)
        return f'{model} {color}' if color in YANDEX_STATIONS[model] else None
    if model in ('DJI Mic 3', 'DJI Mic Mini', 'DJI Mic Mini 2S'):
        if model in ('DJI Mic 3', 'DJI Mic Mini'):
            microphone = re.fullmatch(r'Microphone\s*\(?\s*([12])\s*TX\s*\+\s*1\s*RX\s*\)?', rest, re.I)
            if microphone:
                rest = f'({microphone[1]}TX + 1RX)'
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
        if rest.casefold() == '(yellow/nickel)':
            rest = 'Yellow/Nickel'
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
        patterns = ['%Galaxy S26+ %' if model == 'Galaxy S26 Plus' else '%' + model + ' %']
        # Короткая форма: «Watch Ultra 3 …», «S26 Ultra …» — то же самое изделие.
        for prefix in ('Apple ', 'Galaxy '):
            if model.startswith(prefix):
                patterns.append('%' + model[len(prefix):] + ' %')
        if model == 'DJI Osmo Pocket 4P':
            patterns.append('%Osmo Pocket 4P %')
        # Аксессуар нередко назван ровно так же, как позиция, без уточнений.
        if category == 'Аксессуары':
            patterns.append('%' + model)
        patterns = tuple(patterns)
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
    if model == '40W Dynamic Power Adapter with 60W Max':
        variants.add(f'{model} EU Plug')
    elif model == 'iPhone Duo':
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
    elif brand == 'Яндекс' and model in YANDEX_STATIONS:
        variants.update(f'{model} {color}' for color in YANDEX_STATIONS[model])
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
    elif brand == 'PLAUD' and model == 'Plaud NotePin S':
        variants.update((f'{model} Black', f'{model} Silver'))
    elif brand == 'Google' and model == 'Google Home Speaker':
        variants.update(f'{model} {color}' for color in ('Berry', 'Porcelain', 'Hazel', 'Jade'))
    elif brand == 'Google' and model == 'Google Fitbit Edge':
        variants.update(f'{model} {configuration}' for configuration in (
            'Matte Black Aluminum / Obsidian Active Band',
            'Satin Silver Aluminum / Fog Active Band',
            'Satin Pyrite Aluminum / Olive Active Band',
            'Champagne Gold / Canyon Active Band',
            'Satin Pyrite Aluminum / Stephen Curry Special Edition Band',
        ))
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

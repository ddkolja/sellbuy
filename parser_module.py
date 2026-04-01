# parser_module.py
import re
import logging
from datetime import datetime
from dictionaries import (REQUIRED_FIELDS_BY_CATEGORY,
                           get_iphone_sim_type, get_samsung_sim_type)

logger = logging.getLogger(__name__)

# Flag emoji → ISO code
FLAG_MAP = {
    '🇭🇰': 'HK', '🇺🇸': 'US', '🇷🇺': 'RU', '🇨🇳': 'CN',
    '🇪🇺': 'EU', '🇬🇧': 'GB', '🇯🇵': 'JP', '🇰🇷': 'KR',
    '🇩🇪': 'DE', '🇫🇷': 'FR', '🇮🇹': 'IT', '🇦🇪': 'AE',
    '🇸🇬': 'SG', '🇹🇼': 'TW', '🇨🇦': 'CA', '🇦🇺': 'AU',
    '🇪🇸': 'ES', '🇵🇱': 'PL', '🇳🇱': 'NL', '🇸🇪': 'SE',
    '🇮🇳': 'IN', '🇮🇩': 'ID', '🇲🇾': 'MY', '🇹🇭': 'TH',
    '🇰🇿': 'KZ', '🇻🇳': 'VN', '🇳🇿': 'NZ', '🇵🇾': 'PY',
    '🇦🇷': 'AR', '🇨🇱': 'CL', '🇿🇦': 'ZA', '🇧🇷': 'BR',
    '🇲🇽': 'MX', '🇲🇴': 'MO', '🇧🇭': 'BH', '🇰🇼': 'KW',
    '🇶🇦': 'QA', '🇴🇲': 'OM', '🇸🇦': 'SA', '🇬🇺': 'GU',
    '🇵🇷': 'PR', '🇻🇮': 'VI', '🇬🇪': 'GE', '🇮🇴': 'IO',
    '🌍': 'WW', '🌎': 'WW', '🌏': 'WW',
}
# ISO code → flag emoji (reverse lookup)
_ISO_TO_FLAG = {v: k for k, v in FLAG_MAP.items() if len(k) > 1}  # skip WW duplicates
_ISO_TO_FLAG['WW'] = '🌍'


def _iso_to_flag(code: str) -> str:
    """Convert 2-letter ISO country code to flag emoji."""
    code = code.strip().upper()
    if len(code) == 2 and code.isalpha():
        return chr(0x1F1E6 + ord(code[0]) - ord('A')) + chr(0x1F1E6 + ord(code[1]) - ord('A'))
    return _ISO_TO_FLAG.get(code, code)


def flags_to_emoji(flags_str: str) -> str:
    """Convert ISO flag codes 'HK+AE' → '🇭🇰🇦🇪' for display."""
    if not flags_str:
        return ''
    parts = [p.strip() for p in flags_str.replace(',', '+').split('+') if p.strip()]
    return ''.join(_iso_to_flag(p) for p in parts)


def _fmt_region(flag_code: str) -> str:
    """Format flag code for display: 'EU' → '🇪🇺 (EU)', empty → ''"""
    if not flag_code:
        return ''
    emoji = _iso_to_flag(flag_code)
    return f"{emoji} ({flag_code})"


def extract_flags(text):
    flags = []
    for flag, code in FLAG_MAP.items():
        if flag in text:
            if code not in flags:
                flags.append(code)
    return '+'.join(sorted(flags)) if flags else ''


def generate_sku(brand, product, model, storage='', flags='', **kwargs):
    """Generate a stable unique SKU using a hash of all fields to prevent duplicates."""
    import hashlib
    raw_str = f"{brand or ''}|{product or ''}|{model or ''}|{storage or ''}|{flags or ''}"
    for k, v in kwargs.items():
        if v: raw_str += f"|{v}"
    
    clean_str = re.sub(r'[^a-zA-Z0-9|]', '', raw_str).lower()
    m_hash = hashlib.md5(clean_str.encode()).hexdigest()[:6].upper()
    
    b_part = re.sub(r'[^A-Z]', '', (brand or 'UNKN').upper())[:3]
    p_part = re.sub(r'[^A-Z]', '', (product or 'UN').upper())[:2]
    
    return f"{b_part}{p_part}-{m_hash}"


def apply_markup(price, full_name, category, rules):
    """Apply markup rules with priority: product > category > price_range"""
    if not price or price <= 0:
        return price

    name_lower = (full_name or '').lower()
    cat_lower = (category or '').lower()

    # 1. Product-specific (highest priority)
    for rule in rules:
        if rule['rule_type'] == 'product' and rule['key_name'].lower() in name_lower:
            return price + rule['markup']

    # 2. Category
    for rule in rules:
        if rule['rule_type'] == 'category' and rule['key_name'].lower() in cat_lower:
            return price + rule['markup']

    # 3. Price range
    for rule in rules:
        if rule['rule_type'] == 'price_range':
            if rule['price_min'] <= price <= rule['price_max']:
                return price + rule['markup']

    return price


def apply_rounding(price: int, rounding_rules: list) -> int:
    """Apply margin + rounding rules. First matching range wins."""
    import math
    for rule in rounding_rules:
        if rule['price_min'] <= price <= rule['price_max']:
            price += rule.get('margin', 0)
            rt = rule.get('round_to', 0)
            if rt > 0:
                price = math.ceil(price / rt) * rt
            return price
    return price


# Отключаем все фильтры категорий: бот должен забирать ВСЁ.
_SKIP_CATEGORIES = set()
_SKIP_MSG_TYPES = {'service', 'spam'}
_ALLOWED_CATEGORIES = set() # Пустое множество означает "разрешено всё"


_RU_COLORS = [
    # Compound first (longer match wins)
    ('полночный черный',   'Midnight Black'),
    ('полночный чёрный',   'Midnight Black'),
    ('вельветовый черный', 'Velvet Black'),
    ('вельветовый чёрный', 'Velvet Black'),
    ('вельветовый голубой','Velvet Blue'),
    ('вельветовый серый',  'Velvet Gray'),
    ('космический серый',  'Space Gray'),
    ('небесный голубой',   'Sky Blue'),
    ('ледяной голубой',    'Ice Blue'),
    ('мятный зеленый',    'Mint Green'),
    ('мятный зелёный',    'Mint Green'),
    # Single
    ('голубой',    'Blue'),
    ('синий',      'Blue'),
    ('черный',     'Black'),
    ('чёрный',     'Black'),
    ('белый',      'White'),
    ('серый',      'Gray'),
    ('зеленый',    'Green'),
    ('зелёный',    'Green'),
    ('фиолетовый', 'Purple'),
    ('розовый',    'Pink'),
    ('золотой',    'Gold'),
    ('серебристый','Silver'),
    ('красный',    'Red'),
    ('оранжевый',  'Orange'),
    ('мятный',     'Mint'),
    ('бежевый',    'Beige'),
]


def _translate_color(color: str) -> str:
    """Translate Russian color name to English canonical form."""
    if not color:
        return color
    s = color
    for ru, en in _RU_COLORS:
        s = re.sub(re.escape(ru), en, s, flags=re.IGNORECASE)
    return re.sub(r' +', ' ', s).strip()


def _build_full_name(brand: str, product: str, model: str, storage: str,
                     color: str = '', sim_type: str = '', 
                     size: str = '', specs: str = '') -> str:
    """Builds clean product name: Brand + Product + Model + Size + Specs + Storage + Color + SIM.
    Brand is ALWAYS included at the beginning."""
    # Skip product if it duplicates the brand name (e.g. brand=Honor, product=Honor)
    if product and brand and product.strip().lower() == brand.strip().lower():
        product = ''
    # Skip product if it starts with brand name already (e.g. brand=Dyson, product=Dyson Hair Dryer)
    if product and brand and product.strip().lower().startswith(brand.strip().lower()):
        product = product[len(brand):].strip()
    color = _translate_color(color)
    # Skip color if model already contains it (e.g. "Hero 13 Black" + color="Black")
    if color and model and color.lower() in model.lower():
        color = ''
    
    parts = [p for p in [product, model, size, specs, storage, color, sim_type] if p]
    return ' '.join(parts)


def _validate_item(brand: str, product: str, model: str, storage: str,
                   category: str, size: str = '', specs: str = '') -> bool:
    """Returns True for any item that has a brand (minimal requirement).
    We stop filtering to ensure 100% data capture from raw pricelists."""
    return bool(brand)


def _detect_sim_type(brand: str, product: str, model: str, region: str) -> str:
    """Auto-detect SIM type for iPhone and Samsung based on region.
    Returns SIM type string or '' if not applicable."""
    if not region:
        return ''

    product_lower = (product or '').lower()
    brand_lower = (brand or '').lower()

    # iPhone
    if brand_lower == 'apple' and 'iphone' in product_lower:
        return get_iphone_sim_type(model or '', region)

    # Samsung Galaxy S/Z
    if brand_lower == 'samsung' and any(x in product_lower for x in ['galaxy s', 'galaxy z']):
        return get_samsung_sim_type(model or '', region)

    return ''


def _clean_cell(value: str) -> str:
    """Remove all emoji and flag characters from a string for clean spreadsheet export."""
    import unicodedata
    result = []
    i = 0
    while i < len(value):
        c = value[i]
        cp = ord(c)
        # Regional indicator symbols (flags): U+1F1E6–U+1F1FF
        if 0x1F1E6 <= cp <= 0x1F1FF:
            i += 1
            # Skip second half of flag pair
            if i < len(value) and 0x1F1E6 <= ord(value[i]) <= 0x1F1FF:
                i += 1
            continue
        # General emoji ranges (including Miscellaneous Technical: ⌚⌛⏰ etc.)
        if (0x1F300 <= cp <= 0x1FAFF) or (0x2300 <= cp <= 0x27BF) or (0xFE00 <= cp <= 0xFE0F):
            i += 1
            continue
        result.append(c)
        i += 1
    return re.sub(r'\s+', ' ', ''.join(result)).strip()


async def process_parser_message(text, chat_title, chat_id_int,
                                  filter_brands=None, filter_categories=None):
    """Parse a message from a supplier source and update DB"""
    # === DEBUG DUMP ===
    try:
        with open("/root/sellbuybot/debug_raw_msg.txt", "w", encoding="utf-8") as f:
            f.write(f"--- SOURCE: {chat_title} ({chat_id_int}) ---\n")
            f.write(text)
    except Exception:
        pass

    from parser_engine import parse_pricelist, parse_message
    from database import upsert_parser_item, get_parser_markup_rules, get_parser_rounding_rules

    rules = await get_parser_markup_rules()
    rounding_rules = await get_parser_rounding_rules()

    items = parse_pricelist(text)
    if not items:
        parsed = parse_message(text)
        if parsed.get('brand') and (parsed.get('price') or 0) > 0:
            items = [parsed]

    if not items:
        return 0

    fb = [b.lower() for b in (filter_brands or [])]
    fc = [c.lower() for c in (filter_categories or [])]

    updated = 0
    for item in items:
        brand = item.get('brand', '') or ''
        product = item.get('product', '') or ''
        price = int(item.get('price') or 0)
        category = item.get('category', '') or ''
        storage = item.get('storage', '') or ''
        color = item.get('color', '') or ''
        connectivity = item.get('connectivity', '') or ''

        # Базовые проверки
        if not brand or price <= 0:
            continue
        if category in _SKIP_CATEGORIES:
            continue
        if not product or len(product) < 3:
            continue

        # Применяем фильтр по брендам/категориям (если задан)
        if fb and brand.lower() not in fb:
            continue
        if fc and category.lower() not in fc:
            continue

        # Флаг из engine (определён для конкретной строки)
        flag_code = item.get('flags', '') or ''

        # Название товара = product (уже очищенное название из строки)
        full_name = product

        sku = generate_sku(brand, product, "", storage, flag_code)
        our_price = apply_markup(price, full_name, category, rules)
        our_price = apply_rounding(our_price, rounding_rules)

        did_update = await upsert_parser_item(
            sku=sku,
            sku_display='',
            brand=brand,
            product=product,
            full_name=full_name,
            category=category,
            flags=flag_code,
            supplier_price=price,
            our_price=our_price,
            supplier=chat_title or str(chat_id_int),
        )
        if did_update:
            updated += 1

    return updated


def strip_flags_from_name(full_name: str) -> str:
    """Remove country flags and region codes from item name"""
    import re
    for flag_emoji in FLAG_MAP.keys():
        full_name = full_name.replace(flag_emoji, '')
    codes = '|'.join(set(FLAG_MAP.values()))
    full_name = re.sub(r'\s*[\(\[]?(' + codes + r')[\)\]]?', '', full_name)
    full_name = re.sub(r'\s+', ' ', full_name).strip()
    return full_name


async def export_to_sheets(export_type, items, sheet_id, creds_file='service_account.json'):
    """Write items to Google Sheets. Returns (success, message)"""
    import os
    if not os.path.exists(creds_file):
        return False, f"Файл учётных данных '{creds_file}' не найден"

    try:
        from googleapiclient.discovery import build
        from google.oauth2.service_account import Credentials

        creds = Credentials.from_service_account_file(
            creds_file,
            scopes=['https://www.googleapis.com/auth/spreadsheets']
        )

        # Run in executor since google client is sync
        import asyncio
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, _sync_write_sheets, items, sheet_id, export_type, creds)
        return result
    except Exception as e:
        logger.error(f"[PARSER] export_to_sheets error: {e}")
        return False, str(e)


def _sync_write_sheets(items, sheet_id, export_type, creds):
    try:
        from googleapiclient.discovery import build
        service = build('sheets', 'v4', credentials=creds)

        now_str = datetime.now().strftime('%d.%m.%Y %H:%M')

        def _fmt_date(s):
            try:
                return datetime.fromisoformat(str(s)[:19]).strftime('%d.%m.%Y %H:%M')
            except Exception:
                return str(s) if s else ''

        def c(v):
            """Clean cell: strip emoji, extra whitespace."""
            return _clean_cell(str(v)) if isinstance(v, str) else v

        # Clear and write headers
        if export_type == 'master':
            headers = [['Артикул', 'Бренд', 'Товар', 'Регион', 'Категория', 'Входная цена', 'Поставщик', 'Дата изменения']]
            rows = [[
                c(item.get('sku_display', '') or ''),  # только реальный артикул из сообщения
                c(item.get('brand', '')),
                c(item.get('full_name', '')),
                _fmt_region(item.get('flags', '')),  # 🇪🇺 (EU) или пусто
                c(item.get('category', '')),
                item.get('supplier_price', 0),
                c(item.get('supplier', '')),
                _fmt_date(item.get('updated_at', now_str)),
            ] for item in items]
        elif export_type == 'markup':
            headers = [['Раздел', 'Бренд', 'Товар', 'Входная цена', 'Наша цена']]
            rows = [[
                c(item.get('category', '')),
                c(item.get('brand', '')),
                c(item.get('full_name', '')),
                item.get('supplier_price', 0),
                item.get('our_price', 0),
            ] for item in items]
        else:
            # tilda / avito: Артикул, Бренд, Товар, Категория, Наша цена
            headers = [['Артикул', 'Бренд', 'Товар', 'Категория', 'Наша цена']]
            rows = [[
                c(item.get('sku', '')),
                c(item.get('brand', '')),
                c(item.get('full_name', '')),
                c(item.get('category', '')),
                item.get('our_price', 0),
            ] for item in items]

        range_name = 'A1'
        service.spreadsheets().values().clear(
            spreadsheetId=sheet_id,
            range='A:Z',
        ).execute()

        # Сбрасываем форматирование ячеек — иначе числа могут отображаться как даты
        # если кто-то ранее форматировал столбцы как "Дата"
        try:
            meta = service.spreadsheets().get(spreadsheetId=sheet_id).execute()
            gid = meta['sheets'][0]['properties']['sheetId']
            service.spreadsheets().batchUpdate(
                spreadsheetId=sheet_id,
                body={
                    'requests': [{
                        'repeatCell': {
                            'range': {'sheetId': gid},
                            'cell': {'userEnteredFormat': {}},
                            'fields': 'userEnteredFormat'
                        }
                    }]
                }
            ).execute()
        except Exception as fmt_err:
            logger.warning(f"[PARSER] Could not reset sheet formatting: {fmt_err}")

        all_rows = headers + rows
        service.spreadsheets().values().update(
            spreadsheetId=sheet_id,
            range=range_name,
            valueInputOption='RAW',
            body={'values': all_rows}
        ).execute()

        logger.info(f"[PARSER] Exported {len(rows)} items to {sheet_id}")
        return True, f"✅ Экспортировано {len(rows)} позиций"
    except Exception as e:
        logger.error(f"[PARSER] _sync_write_sheets error: {e}")
        return False, str(e)


_FLAG_RE_PAIR_PM = re.compile(r'[\U0001F1E6-\U0001F1FF]{2}')


def _pm_detect_col_map(header: list) -> dict:
    mapping = {}
    rules = {
        "sku":            ["sku", "артикул", "код", "article", "id"],
        "brand":          ["бренд", "brand", "марка", "производитель"],
        "full_name":      ["товар", "наименование", "название", "name", "product", "модель", "model", "full_name", "fullname"],
        "category":       ["категория", "category", "тип", "раздел"],
        "flags":          ["флаги", "flags", "комплект", "конфиг", "config", "вариант"],
        "supplier_price": ["закупка", "себест", "cost", "supplier_price", "закупочная", "цена закупки", "вход"],
        "our_price":      ["цена", "price", "our_price", "розница", "продажа", "стоимость", "прайс"],
        "supplier":       ["поставщик", "supplier", "источник", "vendor"],
    }
    for col_idx, col_name in enumerate(header):
        col_lower = str(col_name).lower().strip()
        for field, keywords in rules.items():
            if field not in mapping and any(kw in col_lower for kw in keywords):
                mapping[field] = col_idx
                break
    return mapping


def _pm_extract_flags(name: str) -> str:
    flags = []
    for m in _FLAG_RE_PAIR_PM.finditer(name):
        emoji = m.group()
        code = chr(ord(emoji[0]) - 0x1F1E6 + ord('A')) + chr(ord(emoji[1]) - 0x1F1E6 + ord('A'))
        if code not in flags:
            flags.append(code)
    return '+'.join(sorted(flags)) if flags else ""


def _pm_clean_name(name: str) -> str:
    cleaned = _FLAG_RE_PAIR_PM.sub('', name)
    return re.sub(r'\s+', ' ', cleaned).strip()


def _pm_parse_price(s: str) -> int:
    from datetime import datetime as _dt, date as _date
    # Если это datetime/date объект — это не цена
    if isinstance(s, (_dt, _date)):
        return 0
    s = str(s).strip()
    # Отклоняем строки похожие на даты: "2024-01-15", "15.01.2024", "01/15/24"
    if re.search(r'\d{4}[-/]\d{1,2}[-/]\d{1,2}', s):
        return 0
    if re.search(r'\d{1,2}[./]\d{1,2}[./]\d{2,4}', s):
        return 0
    cleaned = re.sub(r"[^\d.]", "", s)
    try:
        val = int(float(cleaned))
        # Отклоняем нереалистичные цены (> 10 млн или похожие на серийные номера дат Excel)
        if val > 10_000_000 or val == 0:
            return 0
        # Отклоняем годы — 4-значное число в диапазоне 1990–2030 почти всегда год, не цена
        if 1990 <= val <= 2030 and re.fullmatch(r'\d{4}', cleaned):
            return 0
        return val
    except Exception:
        return 0


def parse_excel_bytes(buf, supplier: str = "") -> list:
    """Parse an xlsx BytesIO buffer into a list of raw item dicts."""
    try:
        import openpyxl
    except ImportError:
        logger.error("[PARSER] openpyxl not installed, cannot parse Excel")
        return []
    try:
        wb = openpyxl.load_workbook(buf, read_only=True, data_only=True)
        ws = wb.active
        from datetime import datetime as _dt, date as _date
        def _cell_str(v):
            if isinstance(v, (_dt, _date)):
                return ''  # пропускаем даты — не цены
            return str(v or '').strip()
        rows = [[_cell_str(cell.value) for cell in row] for row in ws.iter_rows()]
    except Exception as e:
        logger.error(f"[PARSER] parse_excel_bytes read error: {e}")
        return []

    if not rows:
        return []

    col_map = _pm_detect_col_map(rows[0])
    data_start = 1 if col_map else 0
    if not col_map:
        ncols = len(rows[0])
        if ncols == 2:
            col_map = {"full_name": 0, "our_price": 1}
        elif ncols == 3:
            col_map = {"brand": 0, "full_name": 1, "our_price": 2}
        elif ncols >= 4:
            col_map = {"sku": 0, "full_name": 1, "our_price": 2, "supplier_price": 3}
        else:
            col_map = {"full_name": 0}

    items = []
    for row in rows[data_start:]:
        if not any(row):
            continue

        def get(field, _row=row):
            idx = col_map.get(field)
            return _row[idx] if idx is not None and idx < len(_row) else ""

        raw_name = get("full_name") or get("brand") or (row[0] if row else "")
        if not raw_name:
            continue
        flags = get("flags") or _pm_extract_flags(raw_name)
        full_name = _pm_clean_name(raw_name)
        if not full_name:
            continue
        sku = get("sku") or ''
        items.append({
            "sku": sku,
            "brand": _pm_clean_name(get("brand")),
            "full_name": full_name,
            "category": get("category"),
            "flags": flags,
            "supplier_price": _pm_parse_price(get("supplier_price")),
            "our_price": _pm_parse_price(get("our_price")),
            "supplier": get("supplier") or supplier,
        })
    return items


async def process_parser_excel_items(items: list, chat_title: str, chat_id_int: int,
                                      filter_brands=None, filter_categories=None) -> int:
    """Save Excel-parsed items to parser_items table. Returns count of updated items."""
    from parser_engine import parse_message
    from database import upsert_parser_item, get_parser_markup_rules, get_parser_rounding_rules

    rules = await get_parser_markup_rules()
    rounding_rules = await get_parser_rounding_rules()
    updated = 0

    fb = [b.lower() for b in (filter_brands or [])]
    fc = [c.lower() for c in (filter_categories or [])]

    for item in items:
        brand = item.get('brand', '') or ''
        full_name = item.get('full_name', '') or ''
        category = item.get('category', '') or ''
        flags = item.get('flags', '') or ''
        supplier_price = int(item.get('supplier_price') or item.get('our_price') or 0)

        if not full_name:
            continue

        product = ''
        model = ''
        # Try to enrich via parse_message if brand/category missing
        if not brand or not category:
            try:
                parsed = parse_message(full_name)
                if parsed.get('brand'):
                    brand = brand or parsed['brand']
                    product = parsed.get('product', '')
                    model = parsed.get('model', '')
                    storage = parsed.get('storage', '')
                    color = parsed.get('color', '')
                    category = category or parsed.get('category', '')
                    enriched = _build_full_name(brand, product, model, storage, color)
                    if enriched:
                        full_name = enriched
            except Exception:
                pass

        if supplier_price <= 0:
            continue
        if category in _SKIP_CATEGORIES:
            continue

        # Применяем фильтр по брендам/категориям (если задан)
        if fb and brand.lower() not in fb:
            continue
        if fc and category.lower() not in fc:
            continue

        # Каждый флаг = отдельная позиция
        # Сначала чистим full_name от флагов (чтобы добавить один корректный)
        base_name = strip_flags_from_name(full_name)
        flag_list = [f for f in flags.split('+') if f] if flags else ['']

        for flag_code in flag_list:
            flag_emoji = _iso_to_flag(flag_code) if flag_code else ''
            flag_full_name = (base_name + ' ' + flag_emoji).strip() if flag_emoji else base_name
            item_sku_raw = item.get('sku', '') or ''
            # Internal DB key: real sku if present, else generated hash
            if len(flag_list) > 1 or not item_sku_raw:
                item_sku = generate_sku(brand, product, model, '', flag_code)
            else:
                item_sku = item_sku_raw
            our_price = apply_markup(supplier_price, flag_full_name, category, rules)
            our_price = apply_rounding(our_price, rounding_rules)

            did_update = await upsert_parser_item(
                sku=item_sku,
                sku_display=item_sku_raw,  # only real article from file, empty if none
                brand=brand,
                product=product,
                full_name=flag_full_name,
                category=category,
                flags=flag_code,
                supplier_price=supplier_price,
                our_price=our_price,
                supplier=chat_title or str(chat_id_int),
            )
            if did_update:
                updated += 1

    return updated


async def clear_sheet(export_type: str, creds_file: str = 'service_account.json'):
    """Clear content from a Google Sheet based on its export type (master/tilda/etc)."""
    import os
    from database import get_export_settings
    from config import PARSER_MASTER_SHEET_ID, PARSER_TILDA_SHEET_ID, PARSER_AVITO_SHEET_ID, PARSER_MARKUP_SHEET_ID, GSHEETS_CREDS_FILE
    
    sheet_id_map = {
        'master': PARSER_MASTER_SHEET_ID,
        'tilda': PARSER_TILDA_SHEET_ID,
        'avito': PARSER_AVITO_SHEET_ID,
        'markup': PARSER_MARKUP_SHEET_ID,
    }

    settings = await get_export_settings(export_type)
    sheet_id = settings.get('sheet_id') or sheet_id_map.get(export_type, '')

    if not sheet_id:
        return False, "Sheet ID не настроен"

    if not os.path.exists(creds_file):
        creds_file = GSHEETS_CREDS_FILE  # fallback to config
    
    if not os.path.exists(creds_file):
        return False, f"Файл учётных данных '{creds_file}' не найден"

    try:
        from google.oauth2.service_account import Credentials
        import asyncio
        creds = Credentials.from_service_account_file(
            creds_file,
            scopes=['https://www.googleapis.com/auth/spreadsheets']
        )
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, _sync_clear_sheet, sheet_id, creds)
        return result
    except Exception as e:
        logger.error(f"[PARSER] clear_sheet error: {e}")
        return False, str(e)


def _sync_clear_sheet(sheet_id: str, creds):
    try:
        from googleapiclient.discovery import build
        service = build('sheets', 'v4', credentials=creds)
        service.spreadsheets().values().clear(
            spreadsheetId=sheet_id,
            range='A:Z',
        ).execute()
        return True, '✅ Таблица очищена'
    except Exception as e:
        logger.error(f"[PARSER] _sync_clear_sheet error: {e}")
        return False, str(e)


async def run_export(export_type):
    """Run export for a specific type (our_prices/tilda/avito/master/markup)"""
    from database import get_parser_items, get_export_settings, update_export_last_run
    from config import PARSER_MASTER_SHEET_ID, PARSER_TILDA_SHEET_ID, PARSER_AVITO_SHEET_ID, PARSER_MARKUP_SHEET_ID, GSHEETS_CREDS_FILE

    sheet_id_map = {
        'master': PARSER_MASTER_SHEET_ID,
        'tilda': PARSER_TILDA_SHEET_ID,
        'avito': PARSER_AVITO_SHEET_ID,
        'markup': PARSER_MARKUP_SHEET_ID,
    }

    settings = await get_export_settings(export_type)
    sheet_id = settings.get('sheet_id') or sheet_id_map.get(export_type, '')

    if not sheet_id:
        return False, "Sheet ID не настроен"

    # Get items with optional filters
    cat_filter = settings.get('categories', [])
    brand_filter = settings.get('brands', [])

    items = await get_parser_items()

    # Master table = все позиции без фильтров (вручную загруженные тоже попадают)
    if export_type != 'master':
        if cat_filter:
            items = [i for i in items if i.get('category', '') in cat_filter]
        if brand_filter:
            items = [i for i in items if i.get('brand', '') in brand_filter]

    if export_type == 'markup':
        items = await _prepare_markup_items(items)

    success, msg = await export_to_sheets(export_type, items, sheet_id, GSHEETS_CREDS_FILE)
    if success:
        await update_export_last_run(export_type)
    return success, msg


async def _prepare_markup_items(items):
    """Group items by product name, take lowest supplier_price, apply markup."""
    from database import get_parser_markup_rules
    from collections import defaultdict

    rules = await get_parser_markup_rules()
    groups = defaultdict(list)

    for item in items:
        full_name = item.get('full_name', '')
        key = (item.get('brand', ''), item.get('category', ''), full_name)
        groups[key].append(item)

    result = []
    for (brand, category, full_name), group_items in groups.items():
        lowest = min(group_items, key=lambda x: x.get('supplier_price') or 999999999)
        supplier_price = lowest.get('supplier_price') or 0
        our_price = apply_markup(supplier_price, full_name, category, rules)
        result.append({
            'category': category,
            'brand': brand,
            'full_name': full_name,
            'supplier_price': supplier_price,
            'our_price': our_price,
        })

    result.sort(key=lambda x: (x['category'], x['brand'], x['full_name']))
    return result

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
    
    # Хэшируем весь raw_str включая кириллицу (не стрипаем буквы!)
    m_hash = hashlib.md5(raw_str.lower().encode('utf-8')).hexdigest()[:8].upper()
    
    b_part = re.sub(r'[^A-Z]', '', (brand or 'UNKN').upper())[:3]
    p_part = re.sub(r'[^A-Z]', '', re.sub(r'[а-яёА-ЯЁ]', '', (product or 'UN')).upper())[:2]
    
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
# ГРАНИЦА ТОВАРНОСТИ прайс-конвейера. Словарь — инструмент РАСПОЗНАВАНИЯ,
# он знает и крипту (радару/мониторингу это нужно: в чатах обсуждают всё).
# Но знать ≠ продавать: распознанное с этими категориями НЕ становится
# товаром магазина — не пишется в мастер-таблицу вообще.
NON_MERCHANDISE_CATEGORIES = {'Крипта'}
_SKIP_CATEGORIES = set(NON_MERCHANDISE_CATEGORIES)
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
                                  filter_brands=None, filter_categories=None, confirmed_at=None, message_id=0):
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

    # Shadow feed is best-effort and reads only explicitly active price sources.
    from go_shadow_feed import emit_approved_message
    await emit_approved_message(chat_id_int, message_id, text, confirmed_at, items)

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

        # Название товара = product (уже очищенное название из строки, SKU уже вшит внутри)
        full_name = product

        sku = generate_sku(brand, product, "", storage, flag_code)
        our_price = apply_markup(price, full_name, category, rules)
        our_price = apply_rounding(our_price, rounding_rules)

        did_update = await upsert_parser_item(
            sku=sku,
            sku_display=item.get('sku_display', ''),
            brand=brand,
            product=product,
            full_name=full_name,
            category=category,
            flags=flag_code,
            supplier_price=price,
            our_price=our_price,
            supplier=chat_title or str(chat_id_int),
            confirmed_at=confirmed_at,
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
            # «Позиция» = карточка товара (модель), «Товар» = конкретный вариант
            # (цвет/память/размер). Бот строит меню по «Позиции», а варианты
            # показывает внутри неё — иначе каждый цвет становится позицией.
            headers = [['Раздел', 'Бренд', 'Позиция', 'Товар', 'Входная цена', 'Наша цена', 'Дата цены', 'Поставщик']]
            rows = [[
                c(item.get('category', '')),
                c(item.get('brand', '')),
                c(_product_base(item.get('full_name', ''), item.get('brand', ''))),
                c(item.get('full_name', '')),
                item.get('supplier_price', 0),
                item.get('our_price', 0),
                item.get('updated_at', ''),
                c(item.get('supplier', '')),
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
        if export_type == 'markup':
            # Keep the previous customer price sheet readable until the full
            # replacement is ready. Clearing first creates a window in which
            # the bot may cache an empty price list for CACHE_TTL seconds.
            previous = service.spreadsheets().values().get(
                spreadsheetId=sheet_id, range='A:H').execute().get('values', [])
            old_height = len(previous)
        else:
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
        if export_type == 'markup' and old_height > len(all_rows):
            # One values.update writes fresh rows and blanks the old tail in
            # one request; a shorter export cannot leave stale SKUs behind.
            all_rows += [[''] * len(headers[0])
                         for _ in range(old_height - len(all_rows))]
        service.spreadsheets().values().update(
            spreadsheetId=sheet_id,
            range=range_name,
            valueInputOption='RAW',
            body={'values': all_rows}
        ).execute()

        logger.info(f"[PARSER] Exported {len(rows)} items to {sheet_id}")

        # Для master: раскидать товары по вкладкам поставщиков (если вкладка существует)
        if export_type == 'master':
            try:
                meta = service.spreadsheets().get(spreadsheetId=sheet_id).execute()
                existing_tabs = {s['properties']['title']: s['properties']['sheetId']
                                 for s in meta.get('sheets', [])}

                # Группируем товары по поставщику
                supplier_groups = {}
                for item in items:
                    sup = c(item.get('supplier', ''))
                    if sup and sup in existing_tabs:
                        if sup not in supplier_groups:
                            supplier_groups[sup] = []
                        supplier_groups[sup].append([
                            c(item.get('sku_display', '') or ''),
                            c(item.get('brand', '')),
                            c(item.get('full_name', '')),
                            _fmt_region(item.get('flags', '')),
                            c(item.get('category', '')),
                            item.get('supplier_price', 0),
                            sup,
                            _fmt_date(item.get('updated_at', now_str)),
                        ])

                # Очищаем и пишем в каждую вкладку поставщика
                if supplier_groups:
                    clear_ranges = [f"'{sup}'!A:Z" for sup in supplier_groups]
                    service.spreadsheets().values().batchClear(
                        spreadsheetId=sheet_id, body={'ranges': clear_ranges}
                    ).execute()

                    data_updates = []
                    for sup, sup_rows in supplier_groups.items():
                        data_updates.append({
                            'range': f"'{sup}'!A1",
                            'values': headers + sup_rows
                        })
                    service.spreadsheets().values().batchUpdate(
                        spreadsheetId=sheet_id,
                        body={'valueInputOption': 'RAW', 'data': data_updates}
                    ).execute()

                    tab_names = ', '.join(supplier_groups.keys())
                    logger.info(f"[PARSER] Also exported to supplier tabs: {tab_names}")
            except Exception as tab_err:
                logger.warning(f"[PARSER] Supplier tabs export error: {tab_err}")

        return True, f"✅ Экспортировано {len(rows)} позиций"
    except Exception as e:
        logger.error(f"[PARSER] _sync_write_sheets error: {e}")
        return False, str(e)


_FLAG_RE_PAIR_PM = re.compile(r'[\U0001F1E6-\U0001F1FF]{2}')


def _pm_detect_col_map(header: list) -> dict:
    mapping = {}
    rules = {
        "sku":            ["sku", "артикул", "код", "article", "id", "series"],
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
    """Read priced product rows from every sheet, locating each sheet's header."""
    try:
        import openpyxl
    except ImportError:
        logger.error("[PARSER] openpyxl not installed, cannot parse Excel")
        return []
    try:
        wb = openpyxl.load_workbook(buf, read_only=True, data_only=True)
        from datetime import datetime as _dt, date as _date
        def _cell_str(v):
            if isinstance(v, (_dt, _date)):
                return ''  # пропускаем даты — не цены
            return str(v or '').strip()
    except Exception as e:
        logger.error(f"[PARSER] parse_excel_bytes read error: {e}")
        return []
    items = []
    for ws in wb.worksheets:
        col_map = None
        for row_idx, cells in enumerate(ws.iter_rows(values_only=True)):
            row = [_cell_str(v) for v in cells]
            if col_map is None:
                candidate = _pm_detect_col_map(row) if row_idx < 20 else {}
                if ("full_name" in candidate and
                        ("supplier_price" in candidate or "our_price" in candidate)):
                    col_map = candidate
                    continue
                # Headerless compact lists are accepted only when the price column
                # actually contains a number; a banner/contact row is never data.
                if row_idx == 0 and 2 <= len(row) <= 4:
                    price_idx = len(row) - 1
                    if _pm_parse_price(row[price_idx]) > 0:
                        if len(row) == 2:
                            col_map = {"full_name": 0, "our_price": 1}
                        elif len(row) == 3:
                            col_map = {"brand": 0, "full_name": 1, "our_price": 2}
                        else:
                            col_map = {"sku": 0, "full_name": 1, "our_price": 3}
                if col_map is None:
                    continue

            def get(field):
                idx = col_map.get(field)
                return row[idx] if idx is not None and idx < len(row) else ""

            raw_name = get("full_name")
            price = _pm_parse_price(get("supplier_price") or get("our_price"))
            if not raw_name or price <= 0:
                continue
            full_name = _pm_clean_name(raw_name)
            if len(full_name) < 5 or full_name.lower() in {"итого", "total", "товар"}:
                continue
            items.append({
                "sku": get("sku"),
                "brand": _pm_clean_name(get("brand")),
                "full_name": full_name,
                "category": get("category"),
                "flags": get("flags") or _pm_extract_flags(raw_name),
                "supplier_price": _pm_parse_price(get("supplier_price")),
                "our_price": _pm_parse_price(get("our_price")),
                "supplier": get("supplier") or supplier,
            })
    wb.close()
    return items


async def process_parser_excel_items(items: list, chat_title: str, chat_id_int: int,
                                      filter_brands=None, filter_categories=None, confirmed_at=None) -> int:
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
                confirmed_at=confirmed_at,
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

        # Получаем список всех вкладок (листов) в таблице
        meta = service.spreadsheets().get(spreadsheetId=sheet_id).execute()
        sheets = meta.get('sheets', [])

        if not sheets:
            return False, 'Нет листов в таблице'

        # Очищаем каждую вкладку
        requests_body = []
        for sheet in sheets:
            props = sheet.get('properties', {})
            title = props.get('title', '')
            if title:
                requests_body.append({
                    'range': f"'{title}'!A:Z",
                    'majorDimension': 'ROWS',
                    'values': []
                })

        # batchClear — единым запросом чистим все листы
        ranges = [f"{s.get('properties', {}).get('title', '')}!A:Z" for s in sheets if s.get('properties', {}).get('title')]
        service.spreadsheets().values().batchClear(
            spreadsheetId=sheet_id,
            body={'ranges': ranges}
        ).execute()

        sheet_names = [s.get('properties', {}).get('title', '') for s in sheets]
        return True, f'✅ Очищено {len(sheets)} вкладок: {", ".join(sheet_names)}'
    except Exception as e:
        logger.error(f"[PARSER] _sync_clear_sheet error: {e}")
        return False, str(e)


async def _authorized_price_items(items):
    """Only enabled supplier feeds can contribute to a price export.

    Radar and disabled chats stay in raw storage for monitoring. If the
    source registry cannot be read, fail closed instead of exporting raw data.
    """
    from database import get_parser_sources
    sources = await get_parser_sources()
    allowed = {str(source.get('chat_title') or '').strip()
               for source in sources
               if source.get('is_active') and source.get('source_type') in ('new', 'updated')}
    if not allowed:
        raise RuntimeError('Нет активных разрешённых источников цен; экспорт остановлен')
    accepted = [item for item in items if str(item.get('supplier') or '').strip() in allowed]
    rejected = len(items) - len(accepted)
    if rejected:
        logger.warning('[PARSER] blocked %d price rows from disabled/unapproved sources', rejected)
    return accepted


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

    items = await _authorized_price_items(await get_parser_items())

    # Master table = все позиции без фильтров (вручную загруженные тоже попадают)
    if export_type != 'master':
        if cat_filter:
            items = [i for i in items if i.get('category', '') in cat_filter]
        if brand_filter:
            items = [i for i in items if i.get('brand', '') in brand_filter]

    if export_type == 'markup':
        # Только чистые позиции в прайс клиентам; спорные — в подозрительные.
        # В таблицу уходят ВСЕ категории: клиентам бот показывает только витрину
        # (client_categories.json, управляется из панели), админ в боте видит всё.
        items, suspicious = await _prepare_markup_items(items, collect_suspicious=True)
        logger.info(f"[PARSER] markup: экспорт {len(items)} чистых позиций "
                    f"(витрину клиента фильтрует pricebot)")
        try:
            from database import replace_suspicious_items
            await replace_suspicious_items(suspicious)
        except Exception as e:
            logger.error(f"[PARSER] save suspicious error: {e}")

    success, msg = await export_to_sheets(export_type, items, sheet_id, GSHEETS_CREDS_FILE)
    if success:
        await update_export_last_run(export_type)
        if export_type == 'markup':
            msg = f"{msg} (в подозрительных: {len(suspicious)})"
    return success, msg


_PRODUCT_STRIP_COLORS = (
    r'black|white|blue|blu|red|green|pink|gold|silver|gray|grey|space\s*gray|'
    r'purple|orange|yellow|titanium|natural|desert|teal|midnight|starlight|'
    r'ultramarine|lavender|lavemder|sage|sag|graphite|jet|deep\s*\w+|sky\s*blue|'
    r'cloud\s*grey|forest\s*green|glacier|anthracite|dove\s*white|canvas\s*white|'
    r'royal\s*burgundy|tan|dark\s*forest|'
    r'чёрн\w*|черн\w*|бел\w*|син\w*|голуб\w*|красн\w*|зелён\w*|зелен\w*|'
    r'розов\w*|золот\w*|серебр\w*|сер\w*|фиолетов\w*|титан\w*|оранжев\w*|'
    r'жёлт\w*|желт\w*|лаванд\w*'
)


# Модификаторы модели (не цвет/не память) — их в базе оставляем
_MODEL_MODIFIERS = {
    'pro', 'max', 'ultra', 'plus', 'mini', 'air', 'duo', 'se', 'lite', 'neo', 'note',
    'fe', 'gt', 'edge', 'fold', 'flip', 'tab', 'watch', 'book', 'pad', 'phone',
    'active', 'classic', 'series', 'slim', 'disc', 'digital', 'wifi', 'cellular',
    'nano', 'studio', 'imac', 'macbook', 'ipad', 'iphone', 'airpods', 'galaxy',
    'redmi', 'poco', 'pixel', 'fenix', 'forerunner', 'instinct', 'venu', 'vivo',
    'reno', 'nord', 'magic', 'find', 'razr', 'blade', 'spark', 'camon',
    'mate', 'pura', 'nova', 'matepad',
    # линейки часов Garmin (иначе токен-фильтр выкидывает и остаётся «Garmin 8»)
    'tactix', 'marq', 'lily', 'enduro', 'epix', 'quatix', 'descent',
    'vivoactive', 'vivomove', 'approach', 'swim',
    'fit', 'classic', 'gt',   # линейки часов Huawei/Samsung (FIT 4, Watch Classic, GT 6)
    'buds', 'soundcore', 'pulse', 'inzone', 'major', 'minor', 'emberton',  # линейки наушников/акустики
    'studio', 'liberty', 'motion', 'monitor', 'motif', 'momentum', 'middleton',
    'woburn', 'stanmore', 'acton', 'kilburn', 'willen', 'tufton', 'stockwell',  # Marshall
    'airwrap', 'supersonic', 'airstrait', 'corrale', 'coolshine',  # линейки Dyson-красоты
    # комплектации пылесосов — это РАЗНЫЕ товары (разный набор насадок)
    'absolute', 'advanced', 'cyclone', 'animal', 'motorhead', 'complete',
    'origin', 'detect', 'submarine', 'fluffy', 'allergy', 'total', 'extra',
    'gen5detect', 'outsize', 'slim', 'plus',
    'станция', 'лайт', 'мини', 'макс', 'миди', 'дуо', 'стрит', 'про', 'хаб',  # Яндекс.Станции
    'boombo', 'encore', 'partybo', 'датчик', 'движения', 'открытия', 'протечки',
    'климата', 'выключатель', 'лампа', 'эмби', 'камера', 'ip',  # Яндекс умный дом
    'partybox', 'boombox', 'charge', 'xtreme', 'clip', 'pulse', 'wind', 'go',
    'bar', 'encore', 'otg',  # линейки колонок JBL
    'phantom', 'astra', 'onyx', 'aura',  # Devialet / Harman Kardon
    'tour',  # JBL Tour One
    # консоли: без этих слов база схлопывалась («Steam Deck»→«Steam»)
    'playstation', 'xbox', 'nintendo', 'switch', 'deck', 'steam', 'rog',
    'ally', 'quest', 'series', 'oled', 'anniversary', 'digital', 'slim',
    'legion', 'go', 'portal', 'elite',
    'osmo', 'action', 'pocket', 'mobile', 'combo', 'gimbal', 'mic',  # линейки DJI
    'quietcomfort', 'soundlink', 'sport',  # линейки Bose
    'papermatte', 'клавиатура', 'truclean', 'flexreach', 'airstyle',  # комплектации
    'choice', 'earbuds',  # Honor Choice Earbuds
    'solo', 'flex', 'pill', 'powerbeats',  # линейки Beats (иначе «Beats Solo 4»→«Beats 4»)
    'freebuds', 'freeclip', 'freelace',    # линейки Huawei (иначе «FreeBuds Pro 5»→«Pro 5»)
    'ear',      # Nothing Ear (иначе «Nothing Ear 3»→«Nothing 3»)
    'beoplay',  # Bang & Olufsen
    # тип-слова аксессуаров: без них база теряла суть («Чехол iPhone»→«iPhone»)
    'case', 'cover', 'чехол', 'кейс', 'стекло', 'glass', 'зарядка', 'кабель',
    'стилус', 'подставка', 'sleeve', 'charger', 'cable', 'pencil', 'airtag',
    'magsafe', 'plaud', 'адаптер', 'adapter', 'джойстик', 'джойстики', 'геймпад',
    'dualsense', 'powerbank', 'strap', 'loop', 'wallet', 'keyring', 'crossbody',
    'pack', 'kickstand', 'rugged', 'camera', 'control', 'switch', 'nintendo',
    'tv',  # Apple TV
    'thunderbolt',  # кабели Thunderbolt (иначе «Thunderbolt 4 Pro»→«4 Pro»)
    's', 't', 'r', 'c', 'g', 'e', 'a', 'z', 'm', 'x',   # буквы-серии (S25, A16, M4)
}
# Спека/материал/финиш/размер — это ВАРИАНТ, а не отдельная модель, поэтому
# в базе НЕ держим ничего лишнего: Titanium/4G/5G/Solar/Sapphire/Amoled/mm/GPS
# срезаются, чтобы один продукт («Fenix 8», «Watch Series 11») не плодил дубли.
_MODEL_KEEP = set()


def _product_base(full_name: str, brand: str = '') -> str:
    """Линейка продукта без вариантов (цвет/память/SIM/страна отброшены):
    «iPhone 17 Pro Max 256GB Cosmic Orange eSIM» → «iPhone 17 Pro Max».
    Общий принцип: держим бренд + токены с цифрами + известные модификаторы,
    всё прочее (цвета/маркетинг) выкидываем — работает для любых брендов."""
    if brand.casefold() == 'apple' and (full_name or '').strip() in ('Adapter Dynamic Power 40–60W (2026)', 'Зарядка Dynamic Power 40–60W 2026'):
        # Veranda BY confirmed this exact Big Sale Apple title is the EU unit.
        return '40W Dynamic Power Adapter with 60W Max'
    # NotePin S is its own device; the generic token reducer drops "Pin" and
    # incorrectly labels supplier quotes as the different model "Note S".
    if brand.casefold() == 'plaud' and re.match(
            r'(?i)^plaud\s+note\s*pin\s+s\s+(?:black|silver)$',
            (full_name or '').strip()):
        return 'Plaud NotePin S'
    # Умные очки: база = семейство+модель (всё после «·» — цвет/линзы = вариант)
    if '·' in (full_name or '') and _GLASSES_RE.search(full_name or ''):
        head = full_name.split('·')[0].strip()
        if head:
            return head
    if brand.casefold() == 'marshall' and re.search(r'\bemberton\s+iii\b', full_name or '', re.I):
        return 'Marshall Emberton III'
    if brand.casefold() == 'apple' and re.search(r'\bwatch\s+ultra\s+4\b', full_name or '', re.I):
        return 'Apple Watch Ultra 4'
    if brand.casefold() == 'dyson':
        if re.search(r'\bairwrap\s+i\.d\.\b|\bairwrap\s+i\.d\.', full_name or '', re.I) and re.search(r'\bHS08\b', full_name or '', re.I):
            return 'Dyson Airwrap i.d. HS08 Straight+Wavy'
        if re.search(r'\bsupersonic\b', full_name or '', re.I):
            if re.search(r'\bHD08\b.*\borigin\b|\borigin\b.*\bHD08\b', full_name or '', re.I):
                return 'Dyson Supersonic HD08 Origin'
            if re.search(r'\bHD15\b', full_name or '', re.I):
                return 'Dyson Supersonic HD15'
        if re.search(r'\bV15\s+Detect\s+Absolute\s+SV47\b', full_name or '', re.I):
            return 'Dyson V15 Detect Absolute SV47'

    # LEGO: база = «LEGO <номер> <официальное имя>» из каталога Rebrickable
    # (обычный конвейер убил бы номер в скобках и слова названия)
    if brand and brand.lower() == 'lego':
        m = re.search(r'\b(\d{4,7})\b', full_name or '')
        if m and m.group(1) in _lego_sets():
            s = _lego_sets()[m.group(1)]
            return f"LEGO {m.group(1)} {s['name']}"

    # Кириллические двойники латиницы (М5→M5, DYSON СY23) — только смешанные токены
    n = f" {_fix_homoglyphs(full_name or '')} "
    n = re.sub(r'\([^)]*\)', ' ', n)                                 # (ПОД ЗАКАЗ)/(USB-C)
    n = re.sub(r'[\U0001F000-\U0001FAFF]', ' ', n)                   # любые эмодзи/флаги
    n = re.sub(r'\bcustom\b|\bкастом\b', ' ', n, flags=re.I)         # «CUSTOM MacBook»
    n = re.sub(r'\bс\s+рус\w*\s+язык\w*', ' ', n, flags=re.I)        # «с русским языком»
    n = re.sub(r'\bбез\s+маркиров\w*', ' ', n, flags=re.I)
    n = re.sub(r'/\s*eac\b', ' ', n, flags=re.I)
    n = re.sub(r'\b\d{1,4}\s*/\s*\d{1,4}\s*(?:gb|tb|гб|тб)?\b', ' ', n, flags=re.I)  # 8/256
    n = re.sub(r'\b\d{1,4}\s*(?:gb|tb|гб|тб)\b', ' ', n, flags=re.I)  # 256GB/1TB/2TB
    n = re.sub(r'\b(?:64|128|256|512|1024)\b', ' ', n)               # голая память (без ГБ)
    n = re.sub(r'\b\d{5,}\b', ' ', n)                                # цены/штрихкоды (5+ цифр)
    n = re.sub(r'\b\d{2,3}\s*w\b', ' ', n, flags=re.I)               # 70W (зарядка в комплекте)
    n = re.sub(r'\b\d+\s*/\s*', ' ', n)                              # хвост «8/»
    n = re.sub(r'\b\d{1,2}\s*c\s*/\s*\d{1,2}\s*c\b', ' ', n, flags=re.I)  # 18C/20C ядра (только пара — иначе съест Redmi 14C)
    n = re.sub(r'\b\d{1,2}\s*-?\s*core\b', ' ', n, flags=re.I)           # «16-Core»/«40 Core»
    n = re.sub(r'\b\d{1,2}\s*c\s+\d{1,2}\s*c\b', ' ', n, flags=re.I)     # «12C 16C» (пара CPU/GPU)
    n = re.sub(r'\b[eе]?sim\b|\bdual\b|\bphys\w*\b|1\s*sim|2\s*sim', ' ', n, flags=re.I)
    n = re.sub(r'\busb[\s-]*c?\b|\btype[\s-]*c\b|\blightning\b', ' ', n, flags=re.I)
    n = re.sub(r'(airpods?\s+max)\s+2026\b', r'\1 2', n, flags=re.I)  # «Max 2026» = Max 2 (до среза года!)
    n = re.sub(r'\b(20\d\d)\b', ' ', n)                              # год
    n = re.sub(r'\b[45]\s*g\b|\blte\b|\btitanium\b|\bтитан\w*\b|\bonyx\b', ' ', n, flags=re.I)  # band/материал/цвет — спека
    n = re.sub(r'\bwi-?fi\b|\bcellular\b|\bnano\b|\bgps\b|сотов\w*|\bbluetooth\b', ' ', n, flags=re.I)  # связь/стекло — вариант
    n = re.sub(r'\bгарнитур\w*|\bнаушник\w*|\bheadset\b|\bearphones?\b|'
               r'\bпроектор\w*|\bтелевизор\w*|\bдиктофон\w*|\bцифров\w*|'
               r'\bбеспроводн\w*|\bbluetooth\b', ' ', n, flags=re.I)  # тип-слово, не модель
    n = re.sub(r'\bto\b', ' ', n, flags=re.I)                        # огрызок «USB-C to MagSafe»
    n = re.sub(r'клип-?кейс', 'Кейс', n, flags=re.I)                 # «Клип-кейс» → «Кейс» (дефис ломал токен)
    n = re.sub(r'\bhomepod\b', 'HomePod', n, flags=re.I)
    n = re.sub(r'\b(?:sm-?)?x\d{3}\w*\b', ' ', n, flags=re.I)         # SKU-код Samsung (X135A/SM-X936b)
    n = re.sub(r'\b[45]?\s*gsm\b', ' ', n, flags=re.I)               # хвост «5GSM»
    n = re.sub(r'\bphone\s+tab\b', 'Galaxy Tab', n, flags=re.I)      # мусорное «Phone Tab» = Galaxy Tab
    n = re.sub(r'пл[аa][hн][шs][еe]?[tт]\w*', 'MatePad', n, flags=re.I)  # homoglyph «Плahшet» = MatePad
    n = re.sub(r'\b\d{2}\s*m{2,}\b|\bмм\b', ' ', n, flags=re.I)       # размер корпуса «40mm»/«40mmmm» — вариант
    n = re.sub(r'\bm{2,}\b', ' ', n, flags=re.I)                     # хвосты «mm»/«mmmm»
    n = re.sub(r'\br\d{3}\b', ' ', n, flags=re.I)                    # region-код Samsung Watch (R930/R950)
    n = re.sub(r'\bактив\w*|распакован\w*|акция\b|новинка\b|new\b', ' ', n, flags=re.I)
    n = re.sub(r'\bslim\b', ' ', n, flags=re.I)                     # маркетинг «Slim» — не модель
    n = re.sub(r'\b\d{3,}\s*mah\b', ' ', n, flags=re.I)             # ёмкость батареи — спека, не модель
    n = re.sub(r'(\d)\+', r'\1 Plus', n)                            # «S24+»→«S24 Plus» (иначе сливался с S24!)
    n = re.sub(r'\+', ' ', n)                                       # одиночный «+»
    n = re.sub(r'(?<!\d)/\s*\d[\d.,/]*', ' ', n)                    # хвост «/2.700/3.000» (цены), «/2»
    n = re.sub(r'\bef-[a-z0-9]{4,}\b', ' ', n, flags=re.I)          # SKU чехлов Samsung (EF-XS928CT)
    n = re.sub(r'\bnp\d{3}[a-z]{2,}-?[a-z0-9]*\b', ' ', n, flags=re.I)  # артикул ноутбуков Samsung
    n = re.sub(r'\bep-t[a-z]?\d{3,}\w*\b', ' ', n, flags=re.I)     # артикул зарядок Samsung
    n = re.sub(r'\be5\d{2}a\b', ' ', n, flags=re.I)                 # SKU наушников OnePlus (E513A)
    n = re.sub(r'\bmn\d{3}\b', ' ', n, flags=re.I)                  # SKU Apple TV (MN893)
    n = re.sub(r'[^\w\s+.-]', ' ', n)   # слэш тоже мусор («/Кабель» ломал дедуп)
    # склейка «Flip7»→«Flip 7», «Magic8»→«Magic 8», «Mate80»→«Mate 80» (иначе дубль)
    n = re.sub(r'\b(flip|fold|magic|mate|pura|reno|nord|spark|camon|note|book|pad)(\d)',
               r'\1 \2', n, flags=re.I)
    n = re.sub(r'\s+', ' ', n).strip()

    # Токен-фильтр: держим бренд(первый), цифросодержащие токены и модификаторы,
    # выкидываем чистые слова-цвета/маркетинг.
    toks = n.split()
    kept = []
    for j, t in enumerate(toks):
        tl = t.lower().strip('.-+/')
        has_digit = any(ch.isdigit() for ch in t)
        is_size = bool(re.fullmatch(r'\d{2}\s*mm', tl)) or tl == 'mm'
        if j == 0:  # бренд/линейка — всегда
            kept.append(t); continue
        if has_digit or tl in _MODEL_MODIFIERS or tl in _MODEL_KEEP:
            kept.append(t); continue
        # иначе — вероятный цвет/маркетинг → выкидываем
    n = ' '.join(kept).strip(' -+/.,')

    # Схлопываем удвоенные имена: «Galaxy Watch 8 40mm Galaxy Watch 8 40mm»
    parts = n.split()
    if len(parts) >= 2 and len(parts) % 2 == 0 and parts[:len(parts)//2] == parts[len(parts)//2:]:
        n = ' '.join(parts[:len(parts)//2])
    else:
        # …и вариант с одним префиксом бренда: «Garmin X Y X Y» → «Garmin X Y»
        parts = n.split()
        rest = parts[1:]
        if len(rest) >= 2 and len(rest) % 2 == 0 and rest[:len(rest)//2] == rest[len(rest)//2:]:
            n = parts[0] + ' ' + ' '.join(rest[:len(rest)//2])

    # Схлопываем подряд идущие одинаковые токены: «Galaxy Galaxy» → «Galaxy»
    out = []
    for t in n.split():
        if not out or out[-1].lower() != t.lower():
            out.append(t)
    n = ' '.join(out)

    # Apple Watch: «Watch S11»/«Watch s9» = «Watch Series 11» (Apple пишет обоими)
    if brand and brand.lower() == 'apple' and 'watch' in n.lower():
        n = re.sub(r'\bwatch\s+s(\d{1,2})\b', r'Watch Series \1', n, flags=re.I)

    # Часы: голый размер корпуса и буква ремешка S/M/L — это вариант.
    # У Apple/Samsung/Huawei модель задаётся словом (Series/SE/Ultra/N) → размер режем
    # всегда; у Garmin модель — это число (55/165/965) → бережём первое число.
    if re.search(r'\bwatch\b|fenix|instinct|forerunner|venu', n.lower()):
        n = re.sub(r'\b(loop|band|bracelet|milanese|alpine|trail|ocean|sport|link|'
                   r'braided|solo|modern|buckle|leather|nylon|woven)\b', ' ', n, flags=re.I)
        n = re.sub(r'\s+', ' ', n).strip()
    _CASE_SIZES = {'38', '40', '41', '42', '43', '44', '45', '46', '47', '49', '50', '51'}
    if re.search(r'\bwatch\b|fenix|instinct|forerunner|venu|tactix|vivoactive|amazfit', n.lower()):
        strip_all = (brand or '').lower() in ('apple', 'samsung', 'huawei')
        res, seen_num = [], False
        for t in n.split():
            if t.lower() in {'xs', 's', 'm', 'l', 'xl'}:   # размер ремешка
                continue
            if re.fullmatch(r'\d{2}', t) and t in _CASE_SIZES and (strip_all or seen_num):
                continue                                    # размер корпуса
            if any(ch.isdigit() for ch in t):
                seen_num = True
            res.append(t)
        n = ' '.join(res)

    # Garmin: единый регистр (GARMIN/FENIX/ForeRunner/265s → Garmin/Fenix/Forerunner/265S)
    # и единый префикс бренда, чтобы «Fenix 8» слилось с «Garmin Fenix 8»
    if brand and brand.lower() == 'garmin':
        n = n.title()
        if n and not n.lower().startswith('garmin'):
            n = 'Garmin ' + n

    # Xiaomi переименовал линейку Mi→Xiaomi (2021); поставщики пишут вперемешку.
    # Голый «Note N» — это Redmi Note (потерян суб-бренд в источнике).
    if brand and brand.lower() == 'xiaomi':
        n = re.sub(r'^mi\s+(?=\d)', 'Xiaomi ', n, flags=re.I)
        n = re.sub(r'^note\s+(?=\d)', 'Redmi Note ', n, flags=re.I)
        n = re.sub(r'^xiaomi\s+(?=(?:redmi|poco)\b)', '', n, flags=re.I)  # «Xiaomi Redmi Buds» = «Redmi Buds»

    # Apple-чехлы: «MagSafe Case 17 Pro» без слова iPhone — восстанавливаем (дедуп)
    if brand and brand.lower() == 'apple' and re.search(r'\bcase\b', n, re.I) \
            and 'iphone' not in n.lower() and re.search(r'\b1[3-8]\b', n):
        n = re.sub(r'\b(1[3-8]\b)', r'iPhone \1', n, count=1)

    # Bowers & Wilkins: поставщики пишут «B/BEATS/Bowers Px7» — единый префикс (дедуп x4)
    if brand and brand.lower().startswith('bowers'):
        n = re.sub(r'^(?:b|beats|bowers)\b', 'Bowers & Wilkins', n, flags=re.I)
        n = re.sub(r'\bearbuds\b', ' ', n, flags=re.I)   # тип-слово плодило дубль Pi6
        n = re.sub(r'\s+', ' ', n).strip()
        n = re.sub(r'\bp([xi])(\d)', lambda m: f'P{m.group(1).lower()}{m.group(2)}', n, flags=re.I)
        n = re.sub(r'\bs(\d)e?\b', lambda m: f'S{m.group(1)}' + ('e' if m.group(0).lower().endswith('e') else ''), n, flags=re.I)

    # Sony Pulse (PS5-гарнитуры): единый префикс
    if brand and brand.lower() == 'sony' and n.lower().startswith('pulse'):
        n = 'Sony ' + n

    # B&O пишут и «Bang & Olufsen Beoplay H95», и «Beoplay H95» — один товар
    if brand and brand.lower().startswith('bang'):
        n = re.sub(r'^bang\s*&?\s*olufsen\s+', '', n, flags=re.I)

    # Bang & Olufsen: «Bang H95» = «Beoplay H95» (огрызок бренда как префикс)
    if brand and brand.lower().startswith('bang'):
        n = re.sub(r'^bang\b', 'Beoplay', n, flags=re.I)
        n = re.sub(r'\bbeo\s*play\b', 'Beoplay', n, flags=re.I)
        n = re.sub(r'^(Beoplay)(\s+Beoplay)+\b', r'\1', n)   # схлопнуть «Beoplay Beoplay»

    # Beats: единый префикс/регистр Powerbeats (дубли «Beats Powerbeats Pro»)
    if brand and brand.lower() == 'beats':
        n = re.sub(r'^beats\s+(?=powerbeats\b)', '', n, flags=re.I)
        n = re.sub(r'\bpowerbeats\b', 'Powerbeats', n, flags=re.I)

    # JBL: единый префикс линеек Tune/Live; голые «NNN BT» — это Tune
    if brand and brand.lower() == 'jbl':
        n = re.sub(r'^(tune|live)\b', r'JBL \1', n, flags=re.I)
        n = re.sub(r'^jbl\s+(\d{3}\s*bt)\b', r'JBL Tune \1', n, flags=re.I)
        n = re.sub(r'\btune\b', 'Tune', n, flags=re.I)
        n = re.sub(r'\blive\b', 'Live', n, flags=re.I)

    # Anker: единый префикс («Soundcore Liberty 5» = «Anker Soundcore Liberty 5»)
    if brand and brand.lower() == 'anker' and not n.lower().startswith('anker'):
        n = 'Anker ' + n

    # Nothing: внутренние SKU (B171) — не модель
    if brand and brand.lower() == 'nothing':
        n = re.sub(r'\bb\d{3}\b', ' ', n, flags=re.I)
        n = re.sub(r'\bear\s+a\b', 'Ear (a)', n, flags=re.I)   # офиц. Nothing Ear (a)
        n = re.sub(r'\s+', ' ', n).strip()

    # Dyson: внутренние коды SV/DS — не модель («V8 SV25» = «V8»)
    if brand and brand.lower() == 'dyson' and re.match(r'^(?:v|gen)\d', n, re.I):
        n = 'Dyson ' + n
    if brand and brand.lower() == 'dyson':
        n = re.sub(r'\b(?:sv|ds)\d{2,3}\b', ' ', n, flags=re.I)
        n = re.sub(r'\s+', ' ', n).strip()

    # Единый префикс Samsung: «Samsung Galaxy A17»/«Samsung A17» → «Galaxy A17»
    if brand and brand.lower() == 'samsung':
        n = re.sub(r'^samsung\s+galaxy\b', 'Galaxy', n, flags=re.I)
        n = re.sub(r'^samsung\s+(?=(?:s|a|m|z|note|fold|flip|tab|watch|buds)\s*\d)',
                   'Galaxy ', n, flags=re.I)
        n = re.sub(r'\blite\b', ' ', n, flags=re.I)   # у Samsung нет «Lite» — это цвет «lite blue»
        n = re.sub(r'\s+(?:19|2[0-7])\b\s*$', '', n)   # хвост-год «A56 25»
        n = re.sub(r'\s+', ' ', n).strip()

    if brand and brand.lower() == 'samsung':
        n = re.sub(r'\bA\s+(?=A\d)', '', n)            # «Galaxy A A07» → «Galaxy A07»
        n = re.sub(r'\b\d{1,2}\.\d\b', ' ', n)         # диагональ планшета «10.9» — спека
        n = re.sub(r'\b(A\d{2}(?:\s+Plus)?)\s+[CcСс]\b', r'\1', n)  # хвост «A11 Plus C»
        n = re.sub(r'\s+[CcСс]$', '', n)                            # хвост «EP-T6530 C»

    # Nothing: голый «Phone 3a Pro» = «Nothing Phone …» (потерян бренд в источнике)
    if brand and brand.lower() == 'nothing':
        n = re.sub(r'^phone\b', 'Nothing Phone', n, flags=re.I)

    # Honor: единый регистр бренда (HONOR Magic 7 == Honor Magic 7)
    if brand and brand.lower() == 'honor':
        n = re.sub(r'^honor\b', 'Honor', n, flags=re.I)

    # Google Pixel: единый регистр суффикса (10A==10a) + восстановление префикса
    if brand and brand.lower() == 'google':
        n = re.sub(r'\b(\d+)A\b', r'\1a', n)           # Pixel 10A → 10a (офиц. строчная)
        n = re.sub(r'^pixel\b', 'Google Pixel', n, flags=re.I)

    # Xiaomi/Poco: единый регистр модели (Poco m8 → M8), фейк «Ultra Pro» → «Ultra»
    if brand and brand.lower() == 'xiaomi':
        n = re.sub(r'\b(poco)\s+([a-z])(\d)', lambda m: f"{m.group(1)} {m.group(2).upper()}{m.group(3)}",
                   n, flags=re.I)
        n = re.sub(r'\bUltra\s+Pro\b', 'Ultra', n, flags=re.I)  # нет модели «Ultra Pro»
        n = re.sub(r'\b\d{1,2}\.\d\b', ' ', n)         # диагональ планшета «9.7» — спека

    # Восстанавливаем бренд, если база начинается с голого номера модели
    base_low = n.lower()
    if brand and brand.lower() not in base_low:
        if brand.lower() == 'samsung' and re.match(r'(s|a|m|z|tab|note|fold|flip)\s*\d', base_low):
            n = 'Galaxy ' + n
        elif re.match(r'[a-z]{0,2}\d', base_low):   # начинается с модели-номера
            n = brand + ' ' + n

    if brand and brand.lower() == 'huawei' and n.lower().startswith('matepad'):
        n = 'Huawei ' + n

    # Единый регистр суффиксов-модификаторов (LITE/Lite, ULTRA/Ultra → дубли схлопываются)
    for w, canon in (('lite', 'Lite'), ('ultra', 'Ultra'), ('plus', 'Plus'), ('pro', 'Pro'),
                     ('max', 'Max'), ('mini', 'mini'), ('classic', 'Classic'), ('fe', 'FE'),
                     ('кабель', 'Кабель'), ('зарядка', 'Зарядка'), ('чехол', 'Чехол'),
                     ('кейс', 'Кейс'), ('подставка', 'Подставка'), ('case', 'Case')):
        n = re.sub(r'\b' + w + r'\b', canon, n, flags=re.I)
    n = re.sub(r'\bsony(?=dualsense)', 'Sony ', n, flags=re.I)
    n = re.sub(r'\binsta\s*360\b', 'Insta360', n, flags=re.I)
    n = re.sub(r'\bg7\s*x\b', 'G7X', n, flags=re.I)
    for _canon in ('DualSense', 'DualShock', 'AirPods', 'AirTag', 'EarPods', 'MagSafe',
                   'PlayStation', 'MacBook', 'iPhone', 'iPad', 'HomePod', 'SoundCore',
                   'FineWoven', 'TechWoven', 'SmartThings'):
        n = re.sub(r'\b' + _canon + r'\b', _canon, n, flags=re.I)
    n = re.sub(r'\b(P[xi])(\d)\s*S\s*(\d)\b', r'\1\2 S\3', n, flags=re.I)   # «Px8s2» = «Px8 S2»
    n = re.sub(r'\s+[eеm]$', '', n)      # мусорный хвост-буква «Nord 5 e», «Кабель m»
    n = re.sub(r'\s+', ' ', n).strip()   # финальная нормализация пробелов (иначе «Redmi Pad 2  » ≠ «Redmi Pad 2»)
    if brand.casefold() == 'dji' and re.fullmatch(r'dji mic mini 2s?', n, re.I):
        return 'DJI Mic Mini 2S' if n.casefold().endswith('2s') else 'DJI Mic Mini 2'
    if brand.casefold() == 'jbl' and re.fullmatch(r'jbl partybox 330', n, re.I):
        return 'JBL PartyBox 330'
    if brand.casefold() == 'dyson' and re.fullmatch(r'dyson corrale coolshine', n, re.I):
        return 'Dyson Corrale CoolShine'
    return n or (full_name or '').strip()


# ── Эталонная база устройств Apple/Beats (AppleDB, appledb.dev) ──────────────
# Генерируется tools/import_appledb.py → appledb_ref.json (343 модели с
# официальными цветами и A-кодами). Позиция Apple/Beats, не совпавшая ни с
# одной реальной моделью, уходит в карантин.
_ref_cache = {}


def _ref_load(fname):
    """Грузит эталонный файл (appledb_ref.json / ru_smart_ref.json) →
    [(токены модели, токены официальных цветов)]. Нет файла → [] (не караем)."""
    if fname not in _ref_cache:
        import os
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), fname)
        try:
            import json as _json
            with open(path) as f:
                data = _json.load(f)
            _ref_cache[fname] = [
                (frozenset(d['norm'].split()),
                 frozenset(w for c in d.get('colors', []) for w in c.lower().split()))
                for d in data['devices']
            ]
        except Exception:
            _ref_cache[fname] = []
    return _ref_cache[fname]


def _appledb():
    return _ref_load('appledb_ref.json')


# Продукты Apple, которых нет в device-базе AppleDB (аксессуарные типы)
_APPLEDB_SKIP = {'earpods'}


def _appledb_known(base: str) -> bool:
    """True, если база позиции соответствует реальной модели Apple/Beats.
    Сопоставление: токены базы (минус память/служебные) ⊆ токенов модели;
    лишние токены допустимы, если это официальный ЦВЕТ этой модели (Spark…)."""
    ref = _appledb()
    if not ref:
        return True   # без базы не караем
    low = re.sub(r'\b\d\s*pack\b', ' ', base.lower())   # «4 pack» — количество
    # AppleDB может отставать от свежего поколения в дни старта продаж.
    # Разрешаем только строго канонические модели iPhone 18.
    if re.fullmatch(r'iphone 18(?: pro(?: max)?| plus| mini| air)?', low.strip()):
        return True
    if re.fullmatch(r'iphone duo|airpods 5(?: wireless)?|(?:apple )?watch (?:series 12|ultra 4)', low.strip()):
        return True
    toks = set()
    for t in low.split():
        if re.fullmatch(r'\d+(?:gb|tb|гб|тб)', t):
            continue                       # память — вариант
        if t in ('apple', 'beats', 'с', 'and', 'with', 'wireless', 'anc'):
            continue                       # бренд/связки
        toks.add(t)
    if not toks:
        return False
    if toks & _APPLEDB_SKIP:
        return True
    return any(toks - colors <= dev for dev, colors in ref)


_lego_cache = None


def _lego_sets() -> dict:
    """{номер: {name, year}} из lego_ref.json (Rebrickable, 10k наборов с 2015)."""
    global _lego_cache
    if _lego_cache is None:
        import os
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lego_ref.json')
        try:
            import json as _json
            with open(path) as f:
                _lego_cache = _json.load(f)['sets']
        except Exception:
            _lego_cache = {}
    return _lego_cache


def _lego_verdict(full_name: str):
    """('clean'|'suspicious', reason) для LEGO-позиции: номер набора должен
    существовать в каталоге Rebrickable; без номера — не идентифицировать."""
    sets = _lego_sets()
    if not sets:
        return "clean", ""
    nums = re.findall(r'\b(\d{4,7})\b', full_name)
    for n in nums:
        if n in sets:
            return "clean", ""
    if nums:
        return "suspicious", f"LEGO: набор {nums[0]} не найден в каталоге Rebrickable"
    return "suspicious", "LEGO без номера набора — не идентифицировать"


def _rusmart_known(base: str) -> bool:
    """True, если позиция Яндекс/Sber/VK соответствует реальной модели
    (эталон ru_smart_ref.json: официальные линейки Станций/SberBoom/Капсул)."""
    ref = _ref_load('ru_smart_ref.json')
    if not ref:
        return True
    toks = set()
    for t in base.lower().split():
        if t in ('с', 'часами', 'без', 'часов', 'умная', 'умный', 'колонка',
                 'смарт', 'smart', 'акустика', 'портативная', 'алисой',
                 'алиса', 'yndx', 'марусей', 'маруся', 'салют'):
            continue                       # вариант/тип/ассистент, не модель
        if re.fullmatch(r'[3-8]\d', t):
            continue                       # диагональ ТВ (43–85), не номер модели
        toks.add(t)
    if not toks:
        return False
    return any(toks - colors <= dev for dev, colors in ref)


_catalog_cache = {"ts": 0, "data": None}


async def get_price_catalog(force: bool = False) -> dict:
    """Финальный прайс (что уходит клиентам) для контроля в панели:
    категории и бренды со счётчиками + сами позиции. Кэш 60 сек."""
    import time as _t
    from database import get_parser_items
    if not force and _catalog_cache["data"] and _t.time() - _catalog_cache["ts"] < 60:
        return _catalog_cache["data"]

    items = await _authorized_price_items(await get_parser_items())
    clean, suspicious = await _prepare_markup_items(items, collect_suspicious=True)

    from collections import Counter, defaultdict
    cats = Counter(c["category"] or "—" for c in clean)
    brands = Counter(c["brand"] or "—" for c in clean)

    # Иерархия каталога: Категория → Бренд → Продукт → варианты (цвет/память/регион+цена)
    prod_groups = defaultdict(list)
    for c in clean:
        base = _product_base(c["full_name"], c["brand"])
        prod_groups[(c["category"] or "—", c["brand"] or "—", base)].append(c)

    products = []
    for (category, brand, base), variants in prod_groups.items():
        prices = [v["our_price"] for v in variants if v["our_price"]]
        variants_sorted = sorted(variants, key=lambda v: v["our_price"] or 0)
        products.append({
            "category": category, "brand": brand, "product": base,
            "variant_count": len(variants),
            "price_min": min(prices) if prices else 0,
            "price_max": max(prices) if prices else 0,
            "variants": [
                {"full_name": v["full_name"], "our_price": v["our_price"],
                 "supplier_price": v["supplier_price"],
                 # кто дал лучшую цену, её свежесть и все предложения по товару
                 "supplier": v.get("supplier", ""), "price_age": v.get("price_age", 0),
                 "price_time": v.get("price_time", ""), "markup": v.get("markup", 0),
                 "manual": v.get("manual", ""), "offers": v.get("offers", [])}
                for v in variants_sorted
            ],
        })
    products.sort(key=lambda p: (p["category"], p["brand"], p["product"]))

    data = {
        "total": len(clean),
        "products": len(products),
        "suspicious": len(suspicious),
        "categories": [{"name": k, "count": v} for k, v in sorted(cats.items(), key=lambda x: -x[1])],
        "brands": [{"name": k, "count": v} for k, v in sorted(brands.items(), key=lambda x: -x[1])],
        "catalog": products,
    }
    _catalog_cache["ts"] = _t.time()
    _catalog_cache["data"] = data
    return data


# ═══════════════════════════════════════════════════════════════
# ФИЛЬТР КАЧЕСТВА — только «железобетонные» позиции в прайс клиентам.
# Всё спорное → в подозрительные (ручная проверка), не в таблицу бота.
# ═══════════════════════════════════════════════════════════════

# Разумные ценовые диапазоны (₽) по категориям. Цена вне диапазона —
# признак, что спарсилась не та цена (напр. зарядка вместо ноутбука).
_PRICE_RANGES = {
    "Наушники":              (1500, 120_000),
    "Телефоны":              (7000, 400_000),
    "Часы":                  (4000, 950_000),
    "Планшеты":              (10_000, 450_000),
    "Компьютеры":            (20_000, 900_000),
    "Ноутбуки":              (20_000, 900_000),
    "Консоли":               (12_000, 200_000),
    "Телевизоры":            (12_000, 900_000),
    "Видеокарты":            (12_000, 600_000),
    "Процессоры":            (5000, 300_000),
    "Мониторы":              (7000, 500_000),
    "Акустика":              (1500, 600_000),
    "Саундбары":             (5000, 400_000),
    "Аксессуары":            (300, 40_000),
    "Фототехника":           (8000, 900_000),
    "Камеры":                (8000, 900_000),
    "Дроны":                 (12_000, 700_000),
    "Пылесосы":              (3000, 200_000),
    "Роботы-пылесосы":       (10_000, 300_000),
    "Климатическая техника": (3000, 400_000),
    "Бытовая техника":       (2000, 400_000),
    "Умный дом":             (500, 150_000),
    "Умные колонки":         (2000, 120_000),
    "Умные очки":            (8000, 300_000),
    "Игрушки":               (500, 100_000),
    "LEGO":                  (500, 150_000),
    "Красота":               (1500, 120_000),
    "Фены":                  (2000, 100_000),
    "Стайлеры":              (3000, 120_000),
}
_PRICE_DEFAULT = (500, 1_500_000)

# Взаимоисключающие ключи — если оба в названии, парсер спутал товары.
_CONFLICT_PAIRS = [
    ("airpods", "iphone"), ("airpods", "ipad"), ("airpods", "macbook"),
    ("watch", "iphone"), ("наушник", "телефон"),
]


# ── Канонизация: зоопарк написаний одного товара → одно эталонное имя ──
# «Airpods Max 2 Starlight» = «Air Pods Max 2 Starlight» =
# «AirPods Max 2026 Starlight» = «AirPods Max 2 (USB-C) 2026 Starlight»

_CANON_COLORS = {
    'midnight': 'Midnight', 'starlight': 'Starlight', 'blue': 'Blue',
    'orange': 'Orange', 'purple': 'Purple', 'pink': 'Pink', 'white': 'White',
    'black': 'Black', 'silver': 'Silver', 'green': 'Green', 'red': 'Red',
    'gold': 'Gold', 'graphite': 'Graphite', 'lavender': 'Lavender',
    'yellow': 'Yellow', 'teal': 'Teal', 'ultramarine': 'Ultramarine',
    'desert': 'Desert', 'natural': 'Natural', 'jet': 'Jet',
    'синий': 'Blue', 'чёрный': 'Black', 'черный': 'Black', 'белый': 'White',
    'фиолетовый': 'Purple', 'оранжевый': 'Orange', 'розовый': 'Pink',
    'зелёный': 'Green', 'зеленый': 'Green', 'красный': 'Red',
}
# Довески чехлов/брендов-паразитов: позиция НЕ чёткая → в спорные
_NOISE_TOKENS = {'deppo', 'whoop', 'age-r', 'ager', 'booster', 'neo', 'peak',
                 'case', 'чехол', 'кейс', 'light', 'frost', 'tan'}
_SKIP_TOKENS = {'usb', 'usb-c', 'usbc', 'type-c', 'anc', 'lightning', 'wireless',
                'charging', 'case', 'беспроводная', 'беспроводной', 'магсейф',
                '2024', '2025', '2026', 'gen', 'new', 'оригинал', 'original'}


# Слова-цвета iPhone (включая двухсловные: Cosmic Orange, Sky Blue, Deep Blue…)
_IPHONE_COLOR_WORDS = {
    'black', 'white', 'blue', 'green', 'pink', 'yellow', 'purple', 'red',
    'orange', 'silver', 'gold', 'gray', 'grey', 'graphite', 'midnight',
    'starlight', 'titanium', 'natural', 'desert', 'teal', 'ultramarine',
    'sage', 'lavender', 'mist', 'cloud', 'sky', 'light', 'deep', 'space',
    'cosmic', 'coral', 'sierra', 'alpine', 'burgundy', 'glacier',
}
# Частые опечатки поставщиков → правильный цвет
_COLOR_TYPOS = {'lavemder': 'lavender', 'lavander': 'lavender', 'blak': 'black',
                'wite': 'white', 'siver': 'silver'}


def _canon_iphone(low: str):
    """Канон iPhone: «iPhone 17 Pro Max 256GB Cosmic Orange eSIM».
    Возвращает (canon, None) или (None, причина-в-спорные)."""
    # CPO / refurbished / восстановленный — Б/У, не в прайс
    if re.search(r'\bcpo\b|refurb|восстановл|реф\b', low):
        return None, "CPO/восстановленный — не новый товар"
    # Первый складной iPhone: только официальные памяти/цвета, eSIM worldwide.
    if re.search(r'\biphone\s*duo\b', low):
        st = re.search(r'\b(256|512)\s*(?:gb|гб)?\b', low) or re.search(r'\b([12])\s*(?:tb|тб)\b', low)
        if not st:
            return None, "iPhone Duo без объёма памяти"
        storage = st.group(1) + ('TB' if re.search(r'tb|тб', st.group(0)) else 'GB')
        color = 'Night Sky' if re.search(r'\bnight\s+sky\b', low) else ('Star White' if re.search(r'\b(?:star\s+white|white)\b|бел', low) else '')
        if not color:
            return None, "iPhone Duo без цвета"
        return ' '.join(p for p in ('iPhone Duo', storage, color, 'eSIM') if p), None
    # Частые русские цвета и хвост валюты приводим к канону до разбора токенов.
    low = re.sub(r'^\s*\d+\s+(?=iphone\b)', '', low)
    for pat, repl in (
        (r'\bч[её]рн\w*', 'black'), (r'\bбел\w*', 'white'),
        (r'\bголуб\w*|\bсин\w*', 'blue'),
        (r'\bбургунд\w*|\bбордов\w*', 'burgundy'),
        (r'\bсеребр\w*', 'silver'),
    ):
        low = re.sub(pat, repl, low)
    low = re.sub(r'\bруб(?:лей|ля|ль|\.)?\b', ' ', low)
    # Служебные обозначения поставщиков не являются частью модели:
    # «неактив» = аппарат не активирован, «выдача 14:30» = время отгрузки.
    low = re.sub(r'\b(?:неактив\w*|no\s+active|not\s+active)\b', ' ', low)
    low = re.sub(r'\bвыдача\s+\d{1,2}:\d{2}\b', ' ', low)
    low = re.sub(r'\b(?:usa|продам|за)\b', ' ', low)
    # Частые опечатки именно в новых прайсах iPhone 18.
    low = re.sub(r'\b(?:glaicer|gracier|glaces)\b', 'glacier', low)
    low = re.sub(r'\bblurgundy\b', 'burgundy', low)
    low = re.sub(r'\b([12])\s*(?:tbgb|tn|tt|t)\b', r'\1tb', low)
    # Смешанная кириллица/латиница в пометках SIM: «сим+есим», «1cим+eCим».
    low = re.sub(r'\b(?:1)?[сc]им\s*\+\s*[еe][сc]им\b', 'sim + esim', low)
    low = re.sub(r'\b[еe][сc]им\b', 'esim', low)
    low = re.sub(r'\b2[сc]им\b', '2sim', low)
    low = re.sub(r'\b(?:1)?[сc]им\b', 'sim', low)
    low = re.sub(r'[():]', ' ', low)
    low = re.sub(r'\s+', ' ', low).strip()
    # «17/17E/Air 17e» — заголовок-раздел приклеился к товару: берём часть
    # после последнего «пакета вариантов бренда» (эвристика: срез по '/')
    low = re.sub(r'\biphone\s*(1[1-8])', r'iphone \1', low)
    low = re.sub(r'\b(1[1-8])\s*pro\s*max\b', r'\1 pro max', low)
    low = re.sub(r'\b(1[1-8])\s*pro\b', r'\1 pro', low)
    low = re.sub(r'\b1[1-8](?:e)?(?:/\s*(?:1[1-8]e?|air|pro|max))+\b', ' ', low)
    # склейка составных пометок SIM, иначе «2 sim» распадается на токены
    low = re.sub(r'\b([12])\s*sim\b', r'\1sim', low)
    low = re.sub(r'\bdual\s*sim\b', 'dualsim', low)
    low = re.sub(r'\bnano\s*[- ]?\s*sim\b', 'sim', low)
    toks = [_COLOR_TYPOS.get(t, t) for t in low.split()]
    gen = ''
    mods = []      # pro / max / plus / mini
    storage = ''
    colors = []
    sim = ''
    for t in toks:
        if t in ('apple', 'iphone', 'new', 'оригинал', 'original', 'active'):
            continue
        m = re.fullmatch(r'(1[1-8])(e)?', t)
        if m and not gen:
            num = m.group(1)
            if num in ('11', '12'):
                return None, f"устаревшая модель iPhone {num} — не продаём"
            gen = num + (m.group(2) or '')
            continue
        if t in ('air', 'se') and not gen:
            gen = t.upper() if t == 'se' else 'Air'
            continue
        if t in ('pro', 'max', 'plus', 'mini', 'air') and t not in mods:
            mods.append(t)
            continue
        m = re.fullmatch(r'(\d{2,4})\s*(gb|гб)?', t)
        if m and not storage and m.group(1) in ('64', '128', '256', '512'):
            storage = m.group(1) + 'GB'
            continue
        if re.fullmatch(r'([12])\s*(tb|тб)', t) and not storage:
            storage = t[0] + 'TB'
            continue
        if t in _IPHONE_COLOR_WORDS:
            colors.append(t.capitalize())
            continue
        # «SIM + eSIM» = физическая + электронная (это РАЗНЫЙ товар с eSIM-only,
        # раньше вторая пометка затирала первую и физическая SIM пропадала)
        if t in ('esim', 'еsim'):
            sim = 'SIM + eSIM' if sim in ('SIM', 'SIM + eSIM') else 'eSIM'
            continue
        if t in ('sim', '1sim', 'nano', 'физ', 'physical'):
            sim = 'SIM + eSIM' if sim in ('eSIM', 'SIM + eSIM') else (sim or 'SIM')
            continue
        if t in ('2sim', 'dual', 'dualsim'):
            sim = '2 SIM'
            continue
        if t == '+':
            continue
        # неизвестный токен — позиция нечёткая
        return None, f"iPhone: неизвестное слово «{t}»"

    if not gen:
        return None, "iPhone без модели (какой именно?)"
    if not storage and gen not in ('SE',):
        return None, "iPhone без объёма памяти"
    if not colors:
        return None, "iPhone без цвета"
    if not sim:
        return None, "iPhone без типа SIM"

    # Apple называет модель просто «iPhone Air»; поставщики пишут «17 Air» —
    # сводим к единому «iPhone Air», чтобы не плодить дубль товара.
    if 'air' in mods or gen == 'Air':
        base = "iPhone Air"
    else:
        base = f"iPhone {gen}"
        if 'pro' in mods:
            base += ' Pro'
        if 'max' in mods:
            base += ' Max'
        if 'plus' in mods:
            base += ' Plus'
        if 'mini' in mods:
            base += ' mini'
    parts = [base, storage, ' '.join(colors), sim]
    return ' '.join(p for p in parts if p), None


# ── Apple Watch: словарь атрибутов для чистых вариантов ──
# Довески/чужие бренды/состояние → позиция НЕ чёткая, в спорные
_WATCH_CONTAM = re.compile(
    r'\bmac\b|studio|\btab\b|deerma|\bqc\b|\bgo\b|whoop|age-?r|booster|'
    r'мят\w*|\bбез\s+зарядк|wi-?fi|\d+\s*/\s*\d+\s*(?:gb|tb)|\b5g\b', re.I)
# Тип ремешка: сокращения поставщиков → канон (порядок важен: длинные первыми)
_WATCH_BANDS = [
    (r'alp\s*lp|alpine\s*loop|alpine', 'Alpine Loop'),
    (r'trail\s*loop|trail', 'Trail Loop'),
    (r'ocean\s*band|ocean', 'Ocean Band'),
    (r'mila?[en]\w*\s*loop|mila?[en]ese', 'Milanese Loop'),
    (r'braided\s*solo|braided', 'Braided Solo Loop'),
    (r'solo\s*loop', 'Solo Loop'),
    (r'link\s*bracelet', 'Link Bracelet'),
    (r'sport\s*loop|\bsl\b', 'Sport Loop'),
    (r'sport\s*band|\bsb\b', 'Sport Band'),
    (r'\blb\b', 'Link Bracelet'),
    (r'\bloop\b', 'Loop'),
]
_WATCH_CASE_COLORS = [
    ('jet black', 'Jet Black'), ('space gray', 'Space Gray'), ('space grey', 'Space Gray'),
    ('space black', 'Space Black'), ('rose gold', 'Rose Gold'),
    ('midnight', 'Midnight'), ('starlight', 'Starlight'), ('slate', 'Slate'),
    ('silver', 'Silver'), ('black', 'Black'), ('grey', 'Gray'), ('gray', 'Gray'),
    ('gold', 'Gold'), ('plum', 'Plum'), ('natural', 'Natural'), ('blue', 'Blue'),
]


def _canon_apple_watch(low: str):
    """Канон Apple Watch: «Watch Series 11 46mm Jet Black · Sport Band M/L · GPS».
    Возвращает (canon, None) или (None, причина-в-спорные)."""
    if _WATCH_CONTAM.search(low):
        return None, "не Apple Watch (контаминация/довесок/состояние)"

    # модель
    if 'ultra' in low:
        g = re.search(r'ultra\s*([1-9])', low)
        model = f"Ultra {g.group(1)}" if g else 'Ultra'
    elif re.search(r'\bse\b|\bse\s*\d', low):
        # поколение — одиночная цифра, НЕ размер корпуса: «SE 3», но «SE 44mm»=SE
        g = re.search(r'se\s*(\d)(?![\dmм])', low)
        model = f"SE {g.group(1)}" if g else 'SE'
    else:
        g = re.search(r'\bs(?:eries)?\s*(\d{1,2})\b', low)
        if not g:
            return None, "Apple Watch без модели (Series/SE/Ultra?)"
        model = f"Series {g.group(1)}"

    size = ''
    m = re.search(r'\b(38|40|41|42|44|45|46|49)\s*mm\b', low) or re.search(r'\b(38|40|41|42|44|45|46|49)\b', low)
    if m:
        size = m.group(1) + 'mm'

    material = ''
    if re.search(r'\btitan\w*|\bti\b', low):
        material = 'Titanium'
    elif re.search(r'\balum\w*|\bal\b', low):
        material = 'Aluminum'
    elif re.search(r'\bsteel\b|сталь', low):
        material = 'Steel'

    band = ''
    for pat, name in _WATCH_BANDS:
        if re.search(pat, low):
            band = name
            break

    bsize = ''
    if re.search(r'\bs\s*/\s*m\b|\bsm\b', low):
        bsize = 'S/M'
    elif re.search(r'\bm\s*/\s*l\b|\bml\b', low):
        bsize = 'M/L'
    elif re.search(r'\bs\b', low):
        bsize = 'S'
    elif re.search(r'\bm\b', low):
        bsize = 'M'
    elif re.search(r'\bl\b', low):
        bsize = 'L'

    conn = ''
    if re.search(r'cellular|\blte\b|\besim\b|сотов', low):
        conn = 'Cellular'
    elif re.search(r'\bgps\b', low):
        conn = 'GPS'

    color = ''
    for pat, name in _WATCH_CASE_COLORS:
        if pat in low:
            color = name
            break

    head = f"Watch {model} {size}".strip()
    caseinfo = ' '.join(p for p in [color, material] if p)
    bandinfo = ' '.join(p for p in [band, bsize] if p)
    parts = [head, caseinfo, bandinfo, conn]
    return ' · '.join(p for p in parts if p), None


_WATCH_SIZE_RE = r'(38|40|41|42|43|44|45|46|47|49|50|51)'
# Русские названия цветов → англ. канон (для часов Samsung/Huawei)
_RU_WATCH_COLORS = [
    ('серебр', 'Silver'), ('графит', 'Graphite'), ('чёрн', 'Black'), ('черн', 'Black'),
    ('бел', 'White'), ('син', 'Blue'), ('голуб', 'Blue'), ('зелён', 'Green'),
    ('зелен', 'Green'), ('золот', 'Gold'), ('крем', 'Cream'), ('фиолет', 'Purple'),
    ('корич', 'Brown'),
]
# многословные — первыми, чтобы «Starry Black» не распадался на «Black»
_EN_WATCH_COLORS = ['starry black', 'graphite', 'silver', 'black', 'white', 'cream',
                    'green', 'blue', 'grey', 'gray', 'gold', 'orange', 'purple', 'brown']


def _watch_size(low):
    m = re.search(_WATCH_SIZE_RE + r'\s*mm', low, re.I) or re.search(r'\b' + _WATCH_SIZE_RE + r'\b', low)
    return (m.group(1) + 'mm') if m else ''


def _watch_colors(low):
    found = []

    def add(name):
        if any(name in f or f in name for f in found):
            return
        found.append(name)

    for pat, name in _RU_WATCH_COLORS:
        if re.search(pat, low):
            add(name)
    for c in _EN_WATCH_COLORS:
        if re.search(r'\b' + c + r'\b', low):
            add('Gray' if c in ('grey', 'gray') else c.title())
    return found[:2]


def _canon_galaxy_watch(low: str):
    """Канон Samsung Galaxy Watch: «Galaxy Watch 8 44mm · Graphite · LTE»."""
    if 'ultra' in low:
        model = 'Watch Ultra'
    else:
        g = re.search(r'watch\s*(\d)', low)
        if not g:
            return None, 'Galaxy Watch без номера модели'
        model = f'Watch {g.group(1)}' + (' Classic' if 'classic' in low else '')
    size = _watch_size(low)
    conn = 'LTE' if re.search(r'\blte\b|cellular|\besim\b', low) else ''
    material = 'Titanium' if re.search(r'titan', low) else ''
    colors = _watch_colors(low)
    caseinfo = ' '.join([p for p in [material] if p] + colors)
    parts = [f'Galaxy {model} {size}'.strip(), caseinfo, conn]
    return ' · '.join(p for p in parts if p), None


def _canon_huawei_watch(low: str):
    """Канон Huawei Watch: «Huawei Watch GT 6 Pro · Brown Woven»."""
    pro = ' Pro' if re.search(r'\bpro\b', low) else ''
    if re.search(r'\bgt\s*(\d)', low):
        g = re.search(r'\bgt\s*(\d)', low)
        model = f'Watch GT {g.group(1)}{pro}'
    elif 'fit' in low:
        g = re.search(r'fit\s*(\d)', low)
        model = 'Watch FIT ' + (f'{g.group(1)}{pro}' if g else 'SE')
    elif re.search(r'\bd(\d)\b', low):
        g = re.search(r'\bd(\d)\b', low)
        model = f'Watch D{g.group(1)}'
    else:
        g = re.search(r'watch\s*(\d)', low)
        model = (f'Watch {g.group(1)}{pro}' if g else ('Watch SE' if re.search(r'\bse\b', low) else 'Watch'))
    band = ''
    for pat, name in [(r'nylon', 'Nylon'), (r'woven', 'Woven'), (r'composite', 'Composite'),
                      (r'elas', 'Elastic'), (r'\btitanium\b', 'Titanium'), (r'leather|кож', 'Leather')]:
        if re.search(pat, low):
            band = name
            break
    colors = _watch_colors(low)
    tail = ' '.join(colors + ([band] if band else []))
    return ' · '.join(p for p in [f'Huawei {model}', tail] if p), None


# Garmin: линейки часов (алиас → канон), порядок важен (длинные/специфичные первыми)
_GARMIN_LINES = [
    (r'forerunner|fore\s*runner', 'Forerunner'),
    (r'vivoactive', 'Vivoactive'), (r'vivomove', 'Vivomove'), (r'vivosmart', 'Vivosmart'),
    (r'instinct', 'Instinct'), (r'tactix|tacti\b', 'Tactix'),
    (r'fenix|feni\b', 'Fenix'), (r'\bvenu\b', 'Venu'), (r'enduro', 'Enduro'),
    (r'epix', 'Epix'), (r'\bmarq\b', 'MARQ'), (r'lily', 'Lily'),
    (r'approach', 'Approach'), (r'quatix', 'Quatix'), (r'descent', 'Descent'),
]
_GARMIN_ACC = re.compile(r'\bhrm\b|\bindex\b|пульсомет|нагрудн|\bвесы\b|трекер\s+сна|'
                         r'sleep\s+monit|\brtl\d|\brct\d|\but\d|\bedge\b|varia', re.I)
_GARMIN_COLORS = ['carbon gray', 'powder gray', 'french gray', 'amp yellow', 'tidal blue',
                  'electric lime', 'coyote tan', 'lunar gold', 'cream gold', 'soft gold',
                  'graphite', 'whitestone', 'black', 'white', 'silver', 'aqua', 'orchid',
                  'moss', 'ivory', 'pink', 'yellow', 'gray', 'grey', 'blue']


def _canon_garmin_watch(low: str):
    """Канон Garmin-часов: «Garmin Fenix 8 · 51mm · Sapphire Solar Titanium».
    Линейка не распознана / не часы (пульсометр/весы/велотехника) → в спорные."""
    if _GARMIN_ACC.search(low):
        return None, "Garmin: не часы (датчик/пульсометр/велотехника)"
    s = ' ' + low + ' '
    s = re.sub(r'\b0?10\s*-\s*\d+\b', ' ', s)              # артикул «010 -00»
    s = re.sub(r'\b010-\d{4,5}-\d+\b', ' ', s)             # «010-03198-01»
    s = re.sub(r'\bарт\w*\b|\bart\b|артикул', ' ', s, flags=re.I)
    s = re.sub(r'—[^—]*$', ' ', s)                         # маркетинг после тире
    s = re.sub(r'\([^)]*\)', ' ', s)                       # (маркетинг)
    s = re.sub(r'\bлинейк\w*|\bmil[\s-]?std\b|\bedition\b|\bstandard\b|\bчасы\b|\bбезель\b',
               ' ', s, flags=re.I)
    s = re.sub(r'garmin\s*/', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()

    line, pos = '', -1
    for pat, name in _GARMIN_LINES:
        mm = re.search(pat, s)
        if mm:
            line, pos = name, mm.end()
            break
    if not line:
        return None, "Garmin: линейка не распознана"

    after = s[pos:]
    # модель-номер: с границей слова (чтобы «51mm»/«s12»/артикулы не попали).
    # Размер корпуса (42/43/47/51…) — это НЕ номер модели у Garmin-часов.
    _CASE = {'38', '40', '41', '42', '43', '44', '45', '46', '47', '49', '50', '51'}
    g = re.search(r'\b(\d{1,3})(x|s)?\b', after)
    num = ''
    if g and g.group(1) not in _CASE:
        num = g.group(1) + (g.group(2).upper() if g.group(2) else '')
    # Approach — гольф-часы с буквенно-цифровой моделью (S12/S62/S70)
    if line == 'Approach':
        gs = re.search(r's\s*(\d{2})', after)
        num = 'S' + gs.group(1) if gs else num
    pro = ' Pro' if re.search(r'\bpro\b', after) else ''
    gen = ' Gen 2' if re.search(r'gen\s*2', s) else ''

    eds = [e for e in ['Sapphire', 'Solar', 'Amoled', 'Titanium'] if re.search(e.lower(), s)]
    size = _watch_size(s)
    colors = []
    for c in _GARMIN_COLORS:
        if re.search(r'\b' + c + r'\b', s) and not any(c in x.lower() or x.lower() in c for x in colors):
            colors.append(c.title())
        if len(colors) >= 2:
            break

    conn = 'LTE' if re.search(r'\blte\b', s) else ''   # версия со связью — дороже
    core = re.sub(r'\s+', ' ', f"Garmin {line} {num}{pro}{gen if line in ('MARQ','Epix') else ''}").strip()
    tail = ' '.join(p for p in [size, ' '.join(eds), ' '.join(colors), conn] if p)
    return (f"{core} · {tail}" if tail else core), None


_IPAD_COLORS = [
    ('space black', 'Space Black'), ('space gray', 'Space Gray'), ('space grey', 'Space Gray'),
    ('starlight', 'Starlight'), ('silver', 'Silver'), ('grey', 'Grey'), ('gray', 'Grey'),
    ('black', 'Black'), ('blue', 'Blue'), ('pink', 'Pink'), ('purple', 'Purple'),
    ('yellow', 'Yellow'), ('white', 'White'),
]


# ── Умные очки Meta (реальные линейки, июль 2026) ───────────────────────────
# Meta Glasses — собственная линейка Meta (июнь 2026): Adventurer, Fury,
# Starfire (Kylie Edition). Oakley Meta: HSTN, Vanguard. Ray-Ban Meta Gen 2:
# Wayfarer, Skyler, Headliner, Blayzer, Scriber. Плюс Ray-Ban Meta Display.
_GLASSES_MODELS = {
    'hstn': ('Oakley Meta', 'HSTN'),
    'vanguard': ('Oakley Meta', 'Vanguard'),
    'wayfarer': ('Ray-Ban Meta', 'Wayfarer'),
    'skyler': ('Ray-Ban Meta', 'Skyler'),
    'headliner': ('Ray-Ban Meta', 'Headliner'),
    'blayzer': ('Ray-Ban Meta', 'Blayzer'),
    'scriber': ('Ray-Ban Meta', 'Scriber'),
    'adventurer': ('Meta Glasses', 'Adventurer'),
    'adventure': ('Meta Glasses', 'Adventurer'),
    'fury': ('Meta Glasses', 'Fury'),
    'starfire': ('Meta Glasses', 'Starfire Kylie'),
    'kylie': ('Meta Glasses', 'Starfire Kylie'),
    'display': ('Ray-Ban Meta', 'Display'),
}
_GLASSES_RE = re.compile(r'\b(' + '|'.join(_GLASSES_MODELS) + r')\b', re.I)


def _canon_meta_glasses(low: str):
    """Канон умных очков: «Oakley Meta HSTN · Warm Grey / Prizm Ruby».
    Семейство+модель — карточка, цвет/линзы после «·» — вариант.
    Артикулы (W8002/RW4012) и пометки состояния срезаются."""
    if re.search(r'\bcase\b|чехол|кейс|футляр|шнурок|линз[аы]\s+смен', low):
        return None, None                      # → Аксессуары
    # «paзмep»/«Чepный» — смесь латиницы и кириллицы, чиним до разбора
    s = _fix_homoglyphs(low).lower()
    s = re.sub(r'\(([^)]*)\)', r' \1 ', s)     # раскрываем скобки
    s = re.sub(r'\b0*[a-z]{0,2}w?\d{4}\b', ' ', s, flags=re.I)   # артикул W8002/RW4012/0W8001
    s = re.sub(r'вскрыт\w*|распакован\w*|витрин\w*|б/?у\b', ' ', s, flags=re.I)
    s = re.sub(r'\s+', ' ', s).strip()

    m = _GLASSES_RE.search(s)
    if not m:
        return None, "Meta-очки без модели (Adventurer/Fury/HSTN/Wayfarer?) — уточнить"
    family, model = _GLASSES_MODELS[m.group(1).lower()]
    if re.search(r'\bgen\s*2\b|\bgen2\b', s):
        model += ' Gen 2'

    # хвост после модели — цвет оправы / линзы / размер (ВАРИАНТ товара).
    # У поставщиков разнобой: «размер S50 (M)», «155 53 Size», «(размер L)»,
    # «M/L». Приводим к одному виду: «Оправа / Линзы · NN мм».
    tail = s[m.end():] + ' ' + s[:m.start()]      # артикул/размер бывает и до модели
    tail = re.sub(r'\bgen\s*[12]\b|\bgen[12]\b|\bmeta\b|\boakley\b|\bray-?ban\b|'
                  r'\bglasses\b|\bочк\w*\b|\bkylie\b|\bedition\b', ' ', tail, flags=re.I)
    tail = re.sub(r'\b\d{3}\s*/\s*\d{3,4}\b|\b\d{3}\s*/', ' ', tail)   # коды «601/7150»
    tail = re.sub(r'\bautofocus\b|автозатемнени\w*|smart\s+glasses', ' ', tail, flags=re.I)

    # ── размер оправы → миллиметры (единый вид) ──
    mm = ''
    m_mm = re.search(r'\b(4[4-9]|5[0-6])\b', tail)          # 44–56 мм = ширина линзы
    if m_mm:
        mm = m_mm.group(1)
    else:                                                    # только буква → мм
        m_l = re.search(r'\b(?:размер\s*)?([SMLsml]|[МмЛл])\b(?!\s*/\s*[SMLsml])', tail)
        if m_l:
            mm = {'S': '50', 'M': '50', 'L': '53', 'М': '50', 'Л': '53'}.get(m_l.group(1).upper(), '')
    tail = re.sub(r'\b1[2-6]\d\b', ' ', tail)               # длина дужки 150/155 — спека
    tail = re.sub(r'\b[SMLsml]?\s*(4[4-9]|5[0-6])\b', ' ', tail)   # мм уже забрали (S50/53)
    tail = re.sub(r'\b(?:size|размер[а-я]*|[pр][aа][зz3][mм][eе][pр]\w*)\b', ' ', tail, flags=re.I)
    tail = re.sub(r'\b[SMLsml]\s*/\s*[SMLsml]\b|\b[SMLsml]\b|\b[МмЛл]\b(?!\w)', ' ', tail)
    tail = re.sub(r'\bsmart\b|\bray\b|\bban\b|\bgen\b|\bпод\s+заказ\b', ' ', tail, flags=re.I)

    # ── цвет: оправа / линзы, единые написания ──
    tail = re.sub(r'[^\w\s/]', ' ', tail)
    tail = re.sub(r'\bsanstone\b', 'sandstone', tail, flags=re.I)   # опечатка поставщика
    tail = re.sub(r'\btransition\b', 'transitions', tail, flags=re.I)
    tail = re.sub(r'\bgraph\b', 'graphite', tail, flags=re.I)
    tail = re.sub(r'\bgray\b', 'grey', tail, flags=re.I)
    tail = re.sub(r'\s*/\s*', ' / ', tail)
    tail = re.sub(r'\s+', ' ', tail).strip(' /')
    # поставщик мог не поставить «/» («Shiny Black Clear») — режем по слову-линзе
    if '/' not in tail:
        m_lens = re.search(r'\b(clear|transitions|polar|polarized|gradient|prizm|'
                           r'g15|photochromic)\b', tail, re.I)
        if m_lens and m_lens.start() > 0:
            tail = tail[:m_lens.start()].strip() + ' / ' + tail[m_lens.start():].strip()
    parts = [p.strip() for p in tail.split('/') if p.strip()]

    # Полнота: всегда нужны цвет оправы и линз; размер — там, где линейка
    # выпускается в разных размерах (Ray-Ban/Oakley). У Meta Glasses размер один.
    needs_mm = family == 'Ray-Ban Meta' or model.startswith('HSTN')
    if len(parts) < 2:
        return None, "очки: не указаны цвет оправы и линз"
    if needs_mm and not mm:
        return None, "очки: не указан размер оправы (мм)"

    frame, lens = parts[0], ' '.join(parts[1:])
    # порядок слов в линзах у поставщиков разный («Graphite Green Transitions»
    # = «Transitions Graphite Green») — модификаторы всегда вперёд, иначе дубли
    _LENS_MOD = ['polarized', 'polar', 'transitions', 'gradient', 'photochromic']
    lw = lens.lower().split()
    mods = [m for m in _LENS_MOD if m in lw]
    rest = [w for w in lw if w not in mods]
    if mods:
        lens = ' '.join(mods + rest)
    cap = lambda t: ' '.join(w.capitalize() if w.islower() else w for w in t.split())
    variant = f"{cap(frame)} / {cap(lens)}"
    if mm:
        variant += f" · {mm} мм"
    return f"{family} {model} · {variant}", None



# ── Игровые консоли (реальные модели, проверено июль 2026) ──────────────────
# PS5 Slim: CFI-2016 (1TB) / CFI-2116 (825GB), суффикс A = с дисководом, B = Digital.
# PS5 Pro: CFI-7000 (JP) / 7019 (US) / 7021 / 7119 / 7121 (EU), 2TB.
# Геймпады (DualSense, Xbox Controller/Elite) и гарнитуры Pulse — НЕ консоли.
def _canon_lego(low: str):
    """«LEGO Technic Mitsubishi Eclipse (42229)» → «LEGO 42229 Mitsubishi Eclipse»
    (имя берём из каталога Rebrickable — оно официальное и одинаковое у всех)."""
    m = re.search(r'\b(\d{4,7})\b', low)
    if not m:
        return None, "LEGO без номера набора — не идентифицировать"
    num = m.group(1)
    sets = _lego_sets()
    if sets and num not in sets:
        return None, f"LEGO: набор {num} не найден в каталоге Rebrickable"
    name = sets.get(num, {}).get('name', '') if sets else ''
    return (f"LEGO {num} {name}".strip(), None)


def _canon_console(low: str, brand: str = ''):
    """Канон консолей: «PlayStation 5 Pro CFI-7121», «Xbox Series X 1TB»."""
    s = re.sub(r'[«»"\u2019]', ' ', low)
    s = re.sub(r'\s+', ' ', s).strip()

    # Игровой диск: «PS5 <название игры>». Признаки САМОЙ консоли — код CFI,
    # объём, слова Pro/Slim/Digital/Portal/Anniversary; если их нет, а после
    # «PS5» идёт произвольное название — это игра.
    _console_marks = re.search(r'cfi-?\d|\b(?:825\s*gb|1\s*tb|2\s*tb)\b|'
                               r'\b(?:pro|slim|digital|portal|anniversary|30th)\b', s)
    if re.match(r'^\s*(?:ps\s*[45]|ps[45]\s*/\s*ps[45]|playstation\s*[45])\s+\S', s) \
            and not _console_marks:
        return None, "игра (диск), а не консоль"
    if re.search(r'\(суб\)|\bсубтитр|\bedition\b.*\bгод\b', s):
        return None, "игра (диск), а не консоль"

    # ── PlayStation ──
    if re.search(r'playstation|\bps\s*5\b|\bps5\b|dualsense|\bpulse\b|cfi-?\d|\bps\s*portal\b', s):
        if re.search(r'pulse\s*(explore|elite|3d)?', s):
            return None, None                     # гарнитура → Наушники
        if re.search(r'\b(?:arctic|forest|urban|midnight|cosmic|volcanic|nova|sterling|'
                     r'starlight|camo|camouflage)\b', s) and not _console_marks:
            return None, None                     # расцветка геймпада → Аксессуары
        if re.search(r'коробка\s+передач|\bруль\b|\bпедал', s):
            return None, None                     # симрейсинг-аксессуар
        if re.search(r'\bedge\b', s):
            # «Edge» в мире PlayStation бывает только у геймпада DualSense Edge
            if re.search(r'\bps\s*5\b|playstation|\bpro\b|\bdigital\b|\d{4}', s):
                return None, "консоль и геймпад Edge в одной строке — разделить"
            return None, None
        if 'dualsense' in s or re.search(r'\bdual\s*sense\b|\bedge\b', s):
            return None, None                     # геймпад → Аксессуары
        if 'portal' in s:
            name = 'PlayStation Portal'
            if re.search(r'30th|anniversary|юбилейн', s):
                name += ' 30th Anniversary'
            return name, None
        code = re.search(r'cfi-?(\d{4})\s*([ab])?', s)
        num = code.group(1) if code else ''
        suffix = (code.group(2) or '').upper() if code else ''
        if not num:                                # код бывает без префикса CFI
            m_bare = re.search(r'\b(1[12]\d{2}|20\d{2}|21\d{2}|70\d{2}|71\d{2})\s*([ab])?\b', s)
            if m_bare:
                num, suffix = m_bare.group(1), (m_bare.group(2) or '').upper()
        digital = bool(re.search(r'digital|цифров', s)) or suffix == 'B'
        if num.startswith('7'):
            line = 'PlayStation 5 Pro'
        elif num.startswith('2'):
            line = 'PlayStation 5 Slim'
        elif num.startswith('1'):
            line = 'PlayStation 5'
        else:
            line = ('PlayStation 5 Pro' if re.search(r'\bpro\b', s) else
                    'PlayStation 5 Slim' if re.search(r'\bslim\b', s) else 'PlayStation 5')
        if digital and 'Pro' not in line:
            line += ' Digital'
        if re.search(r'30th|30\s*лет|anniversary|юбилейн', s):
            line += ' 30th Anniversary'
        st = re.search(r'\b(825\s*gb|1\s*tb|2\s*tb)\b', s)
        if st:
            line += ' ' + st.group(1).upper().replace(' ', '')
        if num:
            line += f" CFI-{num}{suffix}"
        elif not re.search(r'anniversary|slim|pro|digital', line.lower()):
            return None, "PlayStation без модели/кода CFI — уточнить"
        if re.fullmatch(r'ps\s*\d{0,2}(?:\s+30th)?', s.strip()):
            return None, "огрызок имени PlayStation — уточнить"
        return line, None

    # ── Lenovo Legion Go (портативная консоль) ──
    if re.search(r'legion\s*go|legios\s*go|\blegion\b', s):
        sub = ' S' if re.search(r'\bgo\s*s\b|\bs\s*\d', s) else ''
        st = re.search(r'\b(512\s*gb)\b|\b(1|2)\s*tb\b', s)
        name = 'Lenovo Legion Go' + sub
        if st:
            name += ' ' + st.group(0).upper().replace(' ', '')
        return name, None

    # ── Nintendo Switch ──
    if 'nintendo' in s or re.search(r'\bswitch\b', s):
        if re.search(r'\bjoy-?con\b|\bpro\s+controller\b|чехол|адаптер', s):
            return None, None                     # аксессуар
        gen = '2' if re.search(r'\bswitch\s*2\b|\b2\b(?!\s*tb)', s) else ''
        variant = ('OLED' if 'oled' in s else ('Lite' if 'lite' in s else ''))
        st = re.search(r'\b(64|256|512)\s*gb\b|\b1\s*tb\b', s)
        name = 'Nintendo Switch' + (f' {gen}' if gen else '') + (f' {variant}' if variant else '')
        if st:
            name += ' ' + st.group(0).upper().replace(' ', '')
        return name, None

    # ── Steam Deck ──
    if re.search(r'steam\s*deck|steamdeck', s):
        variant = 'OLED' if 'oled' in s else ''
        st = re.search(r'\b(256|512)\s*gb\b|\b(1|2)\s*tb\b', s)
        name = 'Steam Deck' + (f' {variant}' if variant else '')
        if st:
            name += ' ' + st.group(0).upper().replace(' ', '')
        return name, None

    # ── Xbox ──
    if 'xbox' in s:
        if re.search(r'elite\s*(series)?\s*2|controller|геймпад|джойстик|'
                     r'carbon|robot white|deep pink|lunar|nocturnal|mineral|'
                     r'ice breaker|heart breaker|astral|velocity|pulse red|shock blue', s):
            return None, None                     # геймпад → Аксессуары
        if 'ally' in s:                            # ROG Ally — портативка ASUS
            st = re.search(r'\b(512\s*gb|1\s*tb|2\s*tb)\b', s)
            col = 'White' if 'white' in s else ('Black' if 'black' in s else '')
            return ' '.join(p for p in ['ASUS ROG Xbox Ally',
                                        (st.group(1).upper().replace(' ', '') if st else ''), col] if p), None
        ser = re.search(r'series\s*([xs])', s)
        st = re.search(r'\b(512\s*gb|1\s*tb|2\s*tb)\b', s)
        if ser:
            name = f"Xbox Series {ser.group(1).upper()}"
            if 'digital' in s:
                name += ' Digital'
            if st:
                name += ' ' + st.group(1).upper().replace(' ', '')
            return name, None
        return None, "Xbox без модели (Series X/S?) — уточнить"
    if re.search(r'портативн\w*\s+go\b|\bgo\s+s\s*\d', s):
        return None, "портативная консоль без модели — уточнить"

    return None, None


def _canon_ipad(low: str):
    """Канон iPad: «iPad Pro 13 M5 · 1TB · Silver · Wi-Fi · Nano».
    Аксессуары (клавиатура/чехол/перо) и невнятное → в спорные."""
    low = low.translate(_CYR2LAT).lower()                     # М5→M5
    if re.search(r'magic|keyboard|клавиатур|чехол|\bcase\b|folio|pencil|\bперо\b|стилус', low):
        return None, "iPad: аксессуар (клавиатура/чехол/перо)"
    low = re.sub(r'\(?20\d\d\)?', ' ', low)                   # год

    if re.search(r'\bpro\b', low) or 'ipro' in low:
        line = 'Pro'
    elif 'air' in low:
        line = 'Air'
    elif 'mini' in low:
        line = 'mini'
    else:
        line = ''

    chip = ''
    mc = re.search(r'\bm\s*([2-5])\b', low)
    if mc:
        chip = 'M' + mc.group(1)

    size = ''
    if line in ('Pro', 'Air'):
        sm = re.search(r'(1[13])\s*\(?\s*m[2-5]', low) or re.search(r'(?:pro|air|ipro).*?\b(1[13])\b', low)
        if sm:
            size = sm.group(1)

    gen = ''
    if line in ('mini', ''):
        gm = re.search(r'mini\s*(\d)', low) if line == 'mini' else re.search(r'ipad\s+(\d{1,2})\b', low)
        if gm:
            gen = gm.group(1)

    # storage
    storage = ''
    st = re.search(r'\b(64|128|256|512)\s*gb\b', low) or re.search(r'\b([12])\s*tb\b', low)
    if st:
        storage = st.group(1) + ('TB' if 'tb' in st.group(0) else 'GB')

    color = ''
    for pat, name in _IPAD_COLORS:
        if pat in low:
            color = name
            break
    conn = 'Cellular' if re.search(r'\blte\b|cellular|\besim\b|\bsim\b', low) else (
        'Wi-Fi' if re.search(r'wi-?fi|wifi', low) else '')
    nano = 'Nano' if re.search(r'nano', low) else ''

    if line == 'Pro':
        core = f"iPad Pro {size} {chip}".strip()
    elif line == 'Air':
        core = f"iPad Air {size} {chip}".strip()
    elif line == 'mini':
        if not gen:
            return None, "iPad mini без поколения"
        core = f"iPad mini {gen}"
    else:
        if not gen:
            return None, "iPad без модели/поколения"
        core = f"iPad {gen}"
    core = re.sub(r'\s+', ' ', core).strip()

    tail = ' · '.join(p for p in [storage, color, conn, nano] if p)
    return (f"{core} · {tail}" if tail else core), None


# Яндекс: линейки Станции (алиас→канон) и цвета вариантов
_YANDEX_LINES = [
    (r'\bдуо\b', 'Дуо'), (r'\bлайт\b', 'Лайт'), (r'\bмини\b', 'Мини'),
    (r'\bмакс\b', 'Макс'), (r'\bмиди\b', 'Миди'), (r'\bстрит\b', 'Стрит'),
]
_YANDEX_COLORS = {
    'чёрный', 'черный', 'черная', 'чёрная', 'синий', 'синяя', 'зелёный', 'зеленый',
    'зеленая', 'зелёная', 'серый', 'серая', 'красный', 'розовый', 'фиолетовый',
    'фиолет', 'бежевый', 'бирюзовый', 'лиловый', 'оранжевый', 'белый', 'мятный',
    'coral', 'silver', 'raspberry', 'cooper', 'copper', 'rubin', 'black',
}


def _canon_yandex(low: str):
    """Канон Яндекс: «Яндекс Станция Мини 3 Про Чёрный», «Яндекс Хаб».
    Чужаки под брендом (Laurastar/копия) → в спорные / реклассификацию."""
    if 'гладильн' in low or 'laurastar' in low:
        return None, None                       # не Яндекс → reclassify (Бытовая)
    if 'копия' in low:
        return None, "копия/реплика — не оригинал"
    if 'зарядн' in low:
        return None, None                       # зарядная станция → reclassify (Аксессуары)
    # у Яндекса НЕТ Boombox/Partybox/Encore — это JBL-колонки под чужим заголовком
    if re.search(r'boombo|partybo|encore', low):
        return None, "не Яндекс — JBL-колонка (чужой заголовок поставщика)"
    # Яндекс ТВ (телевизор с Алисой), не умная колонка
    if re.search(r'\bтв\b|qled|oled|\bсмарт[\s-]?тв', low):
        return None, None                       # → reclassify (Телевизоры)

    def _color(rest):
        toks = re.sub(r'[^a-zа-яё\s]', ' ', rest.lower()).split()
        return ' '.join(t.capitalize() for t in toks if t in _YANDEX_COLORS)[:30].strip()

    # устройства умного дома — ДО «станции» (в именах бывает лишнее слово «станция»)
    if 'хаб' in low:
        return 'Яндекс Хаб', None
    if 'эмби' in low or 'лампа' in low:
        return 'Яндекс Лампа Эмби', None
    if 'выключател' in low:
        return 'Яндекс Выключатель', None
    if re.search(r'ip\s*камер|камера', low):
        return 'Яндекс IP камера', None
    if re.search(r'датчик|движени|открыт|протечк|климат|температур', low):
        if 'движени' in low:
            return 'Яндекс Датчик движения', None
        if 'открыт' in low:
            return 'Яндекс Датчик открытия', None
        if 'протечк' in low:
            return 'Яндекс Датчик протечки', None
        if 'климат' in low or 'температур' in low:
            return 'Яндекс Датчик климата', None
        return 'Яндекс Датчик', None

    if 'станц' in low:
        line = ''
        for pat, name in _YANDEX_LINES:
            if re.search(pat, low):
                line = name
                break
        # поколение — целое число, НЕ версия «3.75» (иначе фейковый «Макс 3»)
        g = re.search(r'\b(\d)\b(?!\s*[.,]\d)', low)
        gen = g.group(1) if g else ''
        pro = ' Про' if re.search(r'\bпро\b', low) else ''
        clock = ' без часов' if re.search(r'без\s+час', low) else ''
        # нет ни линейки, ни поколения — модель неясна (Лайт/Мини/2?) → в карантин
        if not line and not gen:
            return None, "Яндекс Станция без модели — уточнить (Лайт/Мини/Макс/2/3?)"
        head = ' '.join(p for p in ['Яндекс Станция', line, gen] if p) + pro + clock
        return f"{head} {_color(low)}".strip(), None

    return None, None


_DYSON_COLORS = {
    'prussian', 'blue', 'ceramic', 'pink', 'patina', 'amber', 'silk', 'nickel',
    'copper', 'vinca', 'topaz', 'orange', 'apricot', 'jasper', 'plum', 'rose',
    'gold', 'dark', 'black', 'red', 'fuchsia', 'bright', 'iron', 'sky', 'blush',
    'strawberry', 'teal', 'purple', 'lavender', 'sea', 'mist', 'cinnamon',
    'white', 'silver', 'navy', 'peach', 'coral', 'aluminium', 'fibre', 'kanzan',
}


def _canon_dyson_beauty(low: str):
    """Канон Dyson-красоты: «Dyson Airwrap HS08» (стайлеры HS0x),
    «Dyson Supersonic HD16» (фены HD0x/HD1x, +Pro/R Pro). Иначе (None,None) —
    пусть аксессуары (расчёска/кейс/сумка) уедут в Аксессуары реклассификацией."""
    # явный аксессуар (кейс/pouch/сумка/подставка/набор насадок) — НЕ прибор.
    # ВНИМАНИЕ: «case» без уточнения не берём — «(Case)» у Dyson часто значит
    # «в комплекте с кейсом» у самого прибора (Airstrait ~38k), а не отдельный кейс.
    if re.search(r'\bкейс\b|travel\s+pouch|\bpouch\b|дорожн\w*\s+сумк|сумк\w*|'
                 r'\bbag\b|\bstand\b|подставк\w*|набор\s+насадок|\bbrush\b|'
                 r'расчес\w*|насадк\w*|фильтр\w*|\bfilter\b', low):
        return None, None

    def _color(rest):
        toks = re.sub(r'[^a-z\s]', ' ', rest.lower()).split()
        return ' '.join(t.capitalize() for t in toks if t in _DYSON_COLORS)[:40].strip()

    m = re.search(r'\bhs\s*0*(\d{2})', low)
    if m:
        gen = ' 2x' if re.search(r'\b2\s*x\b', low) else ''
        return f"Dyson Airwrap HS{m.group(1)}{gen} {_color(low)}".strip(), None
    m = re.search(r'\bhd\s*(\d{2})', low)
    if m:
        tier = ' R Pro' if re.search(r'\br\s*pro\b', low) else (' Pro' if re.search(r'\bpro\b', low) else '')
        return f"Dyson Supersonic HD{m.group(1)}{tier} {_color(low)}".strip(), None
    m = re.search(r'\bht\s*0*(\d{2})', low)
    if m:
        return f"Dyson Airstrait HT{m.group(1)} {_color(low)}".strip(), None
    return None, None


_JBL_LINES = [
    (r'partybox|partybo\b', 'Partybox'), (r'boombox|boombo\b', 'Boombox'),
    (r'\bxtreme\b', 'Xtreme'), (r'\bcharge\b', 'Charge'), (r'\bflip\b', 'Flip'),
    (r'\bpulse\b', 'Pulse'), (r'\bclip\b', 'Clip'), (r'\bwind\b', 'Wind'),
    (r'\bgo\b', 'Go'),
]
_JBL_COLORS = {'black', 'blue', 'red', 'green', 'white', 'grey', 'gray', 'pink',
               'khaki', 'camo', 'squad', 'purple', 'teal', 'orange', 'sand',
               'forest', 'beige', 'lavender', 'gold', 'silver'}


def _jbl_color(low):
    toks = re.sub(r'[^a-z\s]', ' ', low).split()
    return ' '.join(t.capitalize() for t in toks if t in _JBL_COLORS)[:20].strip()


def _canon_jbl(low: str):
    """Канон JBL-колонок: «JBL Charge 6 Black», «JBL Partybox 710», «JBL Boombox 4».
    Наушники/микрофоны/чужой мусор → в спорные или на реклассификацию."""
    if re.search(r'\bdimm\b|ddr\d|\bssd\b|charger|\bean\b|hot\s+wheels|magnetic|'
                 r'ep-p\d|штрих|доп\s+батаре|hypercharge|\bmdy-|\bcombo\b', low):
        return None, "не колонка JBL (RAM/зарядка/игра/аккумулятор)"
    if 'микрофон' in low:
        return None, None                          # → Периферия
    if re.search(r'\btune\b|\blive\b|\bwave\b|\bvibe\b|freeclip|endurance|'
                 r'детск|\d{3}\s*(nc|bt)\b', low):
        return None, None                          # JBL-наушники → Наушники
    if 'soundbar' in low or re.search(r'jbl\s+bar\b', low):
        m = re.search(r'bar\s*(mk\d|(?!20\d\d)\d{3,4})', low)
        return (f"JBL Bar {m.group(1).upper() if m.group(1).startswith('mk') else m.group(1)}"
                if m else "JBL Bar"), None

    line = ''
    for pat, name in _JBL_LINES:
        if re.search(pat, low):
            line = name
            break
    color = _jbl_color(low)
    if line == 'Partybox':
        if re.search(r'on[\s-]*the[\s-]*go|\bon\b.*\bgo\b', low):
            g = re.search(r'go\s*(\d)', low)
            return (f"JBL Partybox OTG {g.group(1)}" if g else "JBL Partybox OTG"), None
        if 'encore' in low:
            return "JBL Partybox Encore", None
        m = re.search(r'\b(?!20\d\d)(\d{3,4})\b', low)
        return (f"JBL Partybox {m.group(1)}" if m else "JBL Partybox"), None
    if line:
        m = re.search(r'\b(\d)\b', low)
        return f"JBL {line} {m.group(1) if m else ''} {color}".strip(), None
    # линейка не распознана — «JBL N» оставляем как есть
    return None, None


_MAC_COLORS = ('space black', 'space gray', 'space grey', 'starlight', 'midnight',
               'silver', 'blush', 'citrus', 'indigo', 'sky blue', 'gray', 'grey', 'black')


def _canon_macbook(low: str):
    """Канон MacBook: «MacBook Air 13 M5 512GB Starlight», «MacBook Pro 14 M5 Pro».
    Чип часто в скобках «(M5, 16GB, 512GB)» — ловим до среза скобок.
    Neo/A18 — не настоящий MacBook (клон) → в спорные; чехлы → в Аксессуары."""
    if re.search(r'\bneo\b|\ba18\b', low):
        return None, "MacBook Neo/A18 — не настоящий MacBook (клон), проверить"
    if re.search(r'sleeve|чехол|\bcase\b|сумк|наклейк', low):
        return None, None                          # → Аксессуары
    low = re.sub(r'custom|кастом', ' ', low)
    low = re.sub(r'\bai9(1[35])\b', r'air \1', low)   # «Ai915» → «Air 15»

    # тир чипа — ТОЛЬКО рядом с чипом («M5 Pro»/«M5Pro»); линейка Pro — любое «pro»
    chip_pro = bool(re.search(r'm\s*[1-5]\s*pro', low))
    chip_max = bool(re.search(r'm\s*[1-5]\s*max', low))
    line = 'Air' if re.search(r'\bair\b', low) else (
        'Pro' if (re.search(r'\bpro\b', low) or chip_pro or chip_max) else '')
    sm = re.search(r'\b(13|14|15|16)\b', low)
    size = sm.group(1) if sm else ''
    m = re.search(r'\bm\s*([1-5])', low)
    chip = f" M{m.group(1)}" if m else ''
    tier = ' Max' if chip_max else (' Pro' if chip_pro else '')
    # ОЗУ и накопитель — разные вещи и обе влияют на цену. RAM у Mac: 8–128 ГБ,
    # накопитель: от 256 ГБ до 8 ТБ. Раньше бралось одно число и RAM пропадала.
    ram = ''
    ssd = ''
    m_pair = re.search(r'\b(\d{1,3})\s*/\s*(\d{3,4})\s*(?:gb|гб)\b', low)   # «16/256GB»
    if m_pair and int(m_pair.group(1)) <= 128:
        ram, ssd = f"{m_pair.group(1)}GB", f"{m_pair.group(2)}GB"
    for m_v in re.finditer(r'\b(\d{1,4})\s*(tb|тб|gb|гб)\b', low):
        val, unit = int(m_v.group(1)), m_v.group(2)
        if unit in ('tb', 'тб'):
            ssd = f"{val}TB"
        elif val >= 256:
            if not ssd:
                ssd = f"{val}GB"
        elif val in (8, 16, 18, 24, 32, 36, 48, 64, 96, 128):
            if not ram:
                ram = f"{val}GB"
    storage = ' / '.join(x for x in (ram, ssd) if x)
    m_w = re.search(r'\b(\d{2,3})\s*w\b', low)     # блок питания в комплекте (35W/70W/96W)
    power = f"{m_w.group(1)}W" if m_w else ''
    color = ''
    for c in _MAC_COLORS:
        if c in low:
            color = c.title()
            break
    # неполная позиция: у любого настоящего MacBook есть и размер, и чип → иначе в карантин
    if not size or not chip:
        return None, "MacBook неполный (нужны размер экрана и чип M-серии)"
    head = f"MacBook {line} {size}{chip}{tier}".replace('  ', ' ').strip()
    return ' '.join(p for p in [head, storage, power, color] if p), None


def _canon_mac(low: str):
    """Канон Apple-десктопов: «iMac M4 512GB Silver», «Mac mini M4 Pro», «Mac Studio M4 Max».
    Контаминация (Whoop/AGE-R/Watch) и iPhone под ярлыком «Mac mini» → в спорные."""
    low = low.replace('[ ]', ' ').replace('[]', ' ')
    if re.search(r'whoop|age-?r|booster|watch\s+ultra', low):
        return None, "Mac: контаминация (Whoop/AGE-R/Watch)"
    if 'mac mini' in low and re.search(r'\besim\b|pro\s+max|\b1[1-8]\s+pro\b', low):
        return None, "похоже на iPhone под ярлыком «Mac mini»"

    if 'imac' in low:
        line = 'iMac'
    elif re.search(r'mac\s+studio', low):
        line = 'Mac Studio'
    elif re.search(r'mac\s+pro', low):
        line = 'Mac Pro'
    elif re.search(r'mac\s+mini', low):
        line = 'Mac mini'
    else:
        return None, None

    m = re.search(r'\bm\s*([2-5])\b', low)
    chip = f" M{m.group(1)}" if m else ''
    tier = (' Ultra' if 'ultra' in low else (' Max' if 'max' in low else
            (' Pro' if re.search(r'\bpro\b', low) else '')))
    st = re.search(r'\b([1-8])\s*tb\b', low) or re.search(r'\b(\d{3,4})\s*gb\b', low)
    storage = (st.group(1) + ('TB' if 'tb' in st.group(0) else 'GB')) if st else ''
    color = ''
    for c in ('space gray', 'silver', 'blue', 'pink', 'green', 'yellow',
              'purple', 'orange', 'black', 'starlight', 'midnight'):
        if c in low:
            color = c.title()
            break
    parts = [f"{line}{chip}{tier}", storage, color]
    return ' '.join(p for p in parts if p), None


def _canon_harman(low: str):
    """Harman Kardon: «Harman Kardon Onyx Studio 9», «Harman Kardon Aura Studio 5»."""
    m = re.search(r'onyx\s+studio\s*(\d)?', low)
    if m:
        return f"Harman Kardon Onyx Studio {m.group(1) or ''}".strip(), None
    m = re.search(r'aura\s+studio\s*(\d)?', low)
    if m:
        return f"Harman Kardon Aura Studio {m.group(1) or ''}".strip(), None
    if 'go+play' in low or re.search(r'go\s*\+?\s*play', low):
        return "Harman Kardon Go+Play", None
    return None, None


def _canon_devialet(low: str):
    """Devialet: «Devialet Phantom I», «Phantom II», «Phantom Ultimate», «Astra».
    dB (108/98/95) — это громкость (спека), не модель."""
    col = ''
    for c in ('light pearl', 'light bronze', 'matte black', 'opera de paris',
              'deep black', 'gold', 'silver', 'black', 'white'):
        if c in low:
            col = c.title()
            break
    if 'astra' in low:
        return f"Devialet Astra {col}".strip(), None
    if 'phantom' in low:
        tier = ('Ultimate' if 'ultimate' in low else
                ('II' if re.search(r'phantom\s*(ii|2)\b', low) else
                 ('I' if re.search(r'phantom\s*(i|1)\b', low) else '')))
        return f"Devialet Phantom {tier} {col}".strip(), None
    return None, None


def _canon_sony_audio(low: str):
    """Канон Sony-аудио: «Sony WH-1000XM5» / «Sony WF-1000XM5» / «Sony Pulse 3D».
    WH — накладные, WF — вкладыши. Без WH/WF голый XM → WH (флагман-накладные)."""
    if 'pulse' in low:
        return ('Sony Pulse Elite' if 'elite' in low else 'Sony Pulse 3D'), None
    if 'inzone' in low:
        m = re.search(r'inzone\s*([hm]\d+)', low)
        return (f"Sony INZONE {m.group(1).upper()}" if m else "Sony INZONE"), None
    m = re.search(r'xm\s*([4-6])', low)
    if m:
        typ = 'WF' if re.search(r'\bwf\b|wf-', low) else 'WH'
        return f"Sony {typ}-1000XM{m.group(1)}", None
    # «Sony WH-» / «WF-» без номера модели — позиция неполная, в карантин
    if re.search(r'\bw[hf]-', low) and not re.search(r'w[hf]-?\s*\d', low):
        return None, "Sony WH/WF без номера модели — уточнить"
    return None, None


def _canonicalize_name(full_name: str, brand: str = ''):
    """(canon|None, noise). Семейства: Apple/Galaxy/Huawei/Garmin Watch, iPad, Sony-аудио, AirPods, iPhone."""
    low = re.sub(r'\bair\s*pods\b', 'airpods', (full_name or '').lower())
    low = re.sub(r'[()\[\],!?]', ' ', low)
    low = re.sub(r'(\d)-(usb|type)', r'\1 \2', low)  # «Pro 2-USB» → «pro 2 usb»
    # все эмодзи/пиктограммы — вон из названий
    low = re.sub(r'[\U0001F000-\U0001FAFF←-➿️⬀-⯿]', ' ', low)
    low = re.sub(r'\s+', ' ', low).strip()
    if 'под заказ' in low or 'предзаказ' in low:
        return None, "под заказ — не в наличии"
    _COLW = (r'black|white|blue|silver|gold|grey|gray|green|red|pink|purple|orange|'
             r'navy|chestnut|midnight|starlight|graphite|natural|desert|teal|tan|burgundy|forest|olive|cream|sand|violet|beige')
    if len(re.findall(r'\b(?:' + _COLW + r')\b', low)) >= 3:
        return None, "перечисление нескольких цветов в одной строке"
    if re.search(r'[дd]?ефект\w*\s+коробк|повреждена?\s+упаковка|мятая\s+упаковка|вскрыт\w*\s+упаковк|'
                 r'наша\s+вилка|уценк\w*|витринн\w*\s+образец', low):
        return None, "уценка/нестандартная комплектация — на ручную проверку"
    # Поставщик слил несколько товаров в одну строку — конкретный товар не собрать
    if re.search(r'\d+\s*и\s*\d+\s*(?:мм|mm)|все\s+цвета|все\s+размеры', low):
        return None, "в одной строке несколько товаров — разделить"
    # «Black / Chestnut / Gold Tone / Navy» — перечисление цветов в одной строке
    if len(re.findall(r'/', low)) >= 3 and not re.search(r'\d\s*/\s*\d', low):
        return None, "перечисление нескольких цветов в одной строке" 
    # «увлажнитель V15 Detect» — в одной строке климат и пылесос
    if re.search(r'увлажнител\w*|очистител\w*\s+воздуха', low) and re.search(r'\bv\d{1,2}\b', low):
        return None, "контаминация: климат-техника и пылесос в одном имени"
    # Часы с объёмом памяти — контаминация (в имя затесалась флешка/кабель)
    if re.search(r'\bwatch\b', low) and re.search(r'\b\d{2,4}\s*(?:gb|гб)\b', low):
        return None, "часы с объёмом памяти — контаминация"
    # LEGO — до всех: в названиях наборов встречаются Apple/Lily/Hero и т.п.
    if re.search(r'\blego\b|\bлего\b', low):
        return _canon_lego(low)

    # Garmin — по бренду (имя часто без слова «garmin»: «TACTI …», «Весы …»)
    if (brand or '').lower() == 'garmin':
        return _canon_garmin_watch(low)
    # Meta Quest (VR): «Question»/«Виртуальные» — искажения имени у поставщиков
    if re.search(r'\bquest\b|\bquestion\b|oculus', low):
        _q = re.search(r'\b(?:quest|question)\s*(3s|3|2|pro)?\b', low)
        _st = re.search(r'\b(128|256|512)\s*gb\b', low)
        if _q and _q.group(1):
            _n = 'Meta Quest ' + _q.group(1).upper().replace('3S', '3S')
            return (_n + (f" {_st.group(1)}GB" if _st else ''), None)
        return None, "Meta Quest без модели (2/3/3S/Pro?) — уточнить"

    # Игровые консоли: PlayStation / Xbox / ROG Ally
    if (re.search(r'playstation|\bps\s*5\b|\bps5\b|\bxbox\b|dualsense|cfi-?\d|'
                  r'nintendo|steam\s*deck|steamdeck', low)
            or ((brand or '').lower() == 'nintendo' and re.search(r'\bswitch\b', low))
            or re.search(r'\bswitch\b.*\b(lite|oled)\b|\b(lite|oled)\b.*\bswitch\b', low)
            or re.search(r'legion\s*go|legios\s*go|\bps\s*portal\b|playstation\s+portal', low)):
        r = _canon_console(low, brand)
        if r[0] or r[1]:
            return r

    # Умные очки Meta (Meta Glasses / Oakley Meta / Ray-Ban Meta)
    if (brand or '').lower() in ('meta', 'oakley', 'ray-ban') or re.search(
            r'\bmeta\s+glasses\b|\boakley\s+meta\b|\bmeta\s+oakley\b|\bray-?ban\s+meta\b', low):
        r = _canon_meta_glasses(low)
        if r[0] or r[1]:
            return r
    # Dyson-красота — до case-гарда: у Dyson «(Case)» = комплектный кейс прибора,
    # а не отдельный аксессуар (сам _canon_dyson_beauty решает device/accessory).
    if (brand or '').lower() == 'dyson' and re.search(r'\bh[sdt]\s*\d{2}', low):
        r = _canon_dyson_beauty(low)
        if r[0]:
            return r
    if (brand or '').lower() == 'яндекс':
        r = _canon_yandex(low)
        if r[0] or r[1]:
            return r
    if (brand or '').lower() == 'jbl':
        r = _canon_jbl(low)
        if r[0] or r[1]:
            return r
    if (brand or '').lower() == 'harman kardon':
        r = _canon_harman(low)
        if r[0]:
            return r
    if (brand or '').lower() == 'devialet':
        r = _canon_devialet(low)
        if r[0]:
            return r
    if 'case' not in low and 'чехол' not in low and 'ремешок' not in low and 'ремешк' not in low:
        if 'galaxy watch' in low or re.search(r'samsung\s+watch', low):
            return _canon_galaxy_watch(low)
        if 'huawei watch' in low:
            return _canon_huawei_watch(low)
        if 'garmin' in low:
            return _canon_garmin_watch(low)
        if 'ipad' in low or 'ipro' in low:
            return _canon_ipad(low)
        if 'macbook' in low:
            r = _canon_macbook(low)
            if r[0] or r[1]:
                return r
        if 'macbook' in low:
            r = _canon_macbook(low)
            if r[0] or r[1]:
                return r
        if re.search(r'imac|mac\s+mini|mac\s+studio|mac\s+pro', low):
            r = _canon_mac(low)
            if r[0] or r[1]:
                return r
        if (re.search(r'xm\s*[4-6]|inzone|\bw[hf]-', low) or ('pulse' in low and 'sony' in low)) \
                and 'iphone' not in low and 'jbl' not in low:
            r = _canon_sony_audio(low)
            if r[0] or r[1]:
                return r
        if re.match(r'(apple\s+)?watch\b', low):
            return _canon_apple_watch(low)
    # «Mac Studio … Watch Ultra», «Tab S11 Watch Ultra», «Deerma … Watch ultra» —
    # слово watch приклеилось к чужому товару → контаминация, в спорные
    if re.search(r'\bwatch\s+(ultra|s\d|series)', low) and _WATCH_CONTAM.search(low):
        return None, "контаминация: не Apple Watch"
    if 'iphone' in low and 'case' not in low and 'чехол' not in low:
        return _canon_iphone(low)
    if 'airpods' not in low and 'earpods' not in low:
        return None, None

    toks = low.split()
    color = ''
    rest = []
    for t in toks:
        if t in _CANON_COLORS and not color:
            color = _CANON_COLORS[t]
        else:
            rest.append(t)
    tokset = set(rest)

    noise = tokset & _NOISE_TOKENS
    if noise:
        return None, f"нечёткое название (довесок: {', '.join(sorted(noise))})"

    def _left():
        known = {'airpods', 'earpods', 'apple', 'max', 'pro', '2', '3', '4', '5'} | _SKIP_TOKENS
        extra = tokset - known
        return extra

    if 'earpods' in tokset:
        if 'lightning' in tokset:
            canon = 'EarPods Lightning'
        elif tokset & {'usb', 'usb-c', 'usbc', 'type-c'}:
            canon = 'EarPods USB-C'
        elif '3.5' in low or 'jack' in low:
            canon = 'EarPods 3.5mm'
        else:
            return None, 'EarPods без разъёма (Lightning/USB-C?)'
    elif 'max' in tokset:
        if '2' in tokset or '2026' in tokset:
            canon = 'AirPods Max 2'
        elif '2024' in tokset or tokset & {'usb', 'usb-c', 'usbc', 'type-c'}:
            canon = 'AirPods Max 2024 USB-C'
        else:
            canon = 'AirPods Max Lightning'
    elif 'pro' in tokset:
        if '3' in tokset:
            canon = 'AirPods Pro 3'
        elif '2' in tokset:
            canon = ('AirPods Pro 2 USB-C' if tokset & {'usb', 'usb-c', 'usbc', 'type-c', '2024'}
                     else 'AirPods Pro 2')
        else:
            return None, 'AirPods Pro без поколения (2/3?)'
    elif '5' in tokset:
        wireless = bool(re.search(r'wireless|беспровод', low))
        canon = 'AirPods 5 Wireless' if wireless else 'AirPods 5'
    elif '4' in tokset:
        canon = 'AirPods 4 ANC' if 'anc' in tokset else 'AirPods 4'
    elif '3' in tokset:
        canon = 'AirPods 3'
    elif '2' in tokset:
        canon = 'AirPods 2'
    else:
        return None, 'AirPods без поколения'

    extra = _left()
    if extra:
        return None, f"неизвестные слова в названии: {', '.join(sorted(extra))}"

    return (f"{canon} {color}".strip() if color else canon), None


def _clean_display(name: str) -> str:
    """Финальная чистка имени для клиента: эмодзи, скобки-заметки, хвосты-мусор,
    склейка латиница/кириллица (Goldбез→Gold без), дубли «Кабель Кабель», запятые."""
    s = name or ''
    s = re.sub(r'\bobisdian\b', 'Obsidian', s, flags=re.I)
    # все эмодзи/пиктограммы
    s = re.sub(r'[\U0001F000-\U0001FAFF\U00002190-\U000027BF\U00002B00-\U00002BFF'
               r'\U0000FE00-\U0000FE0F\U00002600-\U000026FF✅☑️➡]', ' ', s)
    # внутренние коды Dyson (SV25/DS60) — не для клиента, из-за них дубли карточек
    if not re.match(r'^Dyson V15 Detect Absolute SV47 Yellow/Nickel$', s, re.I):
        s = re.sub(r'\b(?:sv|ds)\d{2,3}\b', ' ', s, flags=re.I)
    s = re.sub(r'\bnp\d{3}[a-z]{2,}-?[a-z0-9]*\b', ' ', s, flags=re.I)   # артикул ноутбуков
    s = re.sub(r'\bef-[a-z0-9]{4,}\b|\bep-t[a-z]?\d{3,}\w*\b', ' ', s, flags=re.I)
    # родовые тип-слова внутри имени («Bluetooth гарнитура Anker …»)
    s = re.sub(r'\bbluetooth\s+гарнитур\w*|\bгарнитур\w*\s+bluetooth|'
               r'\bбеспроводн\w*\s+наушник\w*|\bumn\w*\s+колонк\w*|'
               r'\bwireless\s+noise\s+cancelling\b|\bnoise\s+cancelling\b|'
               r'\bwireless\b(?=\s|$)', ' ', s, flags=re.I)
    # Samsung пишут и «Samsung Galaxy …», и «Galaxy …» — приводим к одному виду
    s = re.sub(r'^\s*samsung\s+(?=galaxy)', '', s, flags=re.I)
    s = re.sub(r'\s*\bс?\s*рус\w*\s+язык\w*', ' ', s, flags=re.I)   # приписка поставщика
    s = re.sub(r'\b([SA]\d{2})\+', r'\1 Plus', s)          # «S26+» = «S26 Plus»
    s = re.sub(r'^\s*(?=[SA]\d{2}\b)', 'Galaxy ', s)        # «S26 Plus …» → «Galaxy S26 Plus …»
    s = re.sub(r'^\s*(?=soundcore\b)', 'Anker ', s, flags=re.I)   # «Soundcore …» → «Anker Soundcore …»
    # у Dyson часть прайсов без имени бренда: «V8 Absolute» → «Dyson V8 Absolute»
    if re.match(r'^\s*lego\b', s, re.I):
        return re.sub(r'\s+', ' ', s).strip()      # имя набора уже канонично
    s = re.sub(r'^\s*(?=(?:V|Gen)\d)', 'Dyson ', s)
    # русский перевод цвета рядом с английским («White Белый») — дубль, убираем
    _RU_DUP = (('white', 'бел'), ('black', 'чёрн|черн'), ('blue', 'син|голуб'),
               ('green', 'зелён|зелен'), ('red', 'красн'), ('pink', 'розов'),
               ('gold', 'золот'), ('silver', 'серебр'), ('grey|gray', 'сер'),
               ('purple', 'фиолет'), ('yellow', 'жёлт|желт'), ('orange', 'оранж'))
    for _en, _ru in _RU_DUP:
        if re.search(r'\b(?:' + _en + r')\b', s, re.I):
            s = re.sub(r'\s*\b(?:' + _ru + r')\w*\b', ' ', s, flags=re.I)
    # поставщик задваивает имя («X White Белый X White») — оставляем одну копию
    _w = s.split()
    for _n in range(len(_w) // 2, 2, -1):
        if [x.lower() for x in _w[:_n]] == [x.lower() for x in _w[-_n:]]:
            s = ' '.join(_w[:len(_w) - _n])
            break
    # дублирующий префикс бренда: «Bang & Olufsen Beoplay H95» = «Beoplay H95»
    s = re.sub(r'^\s*bang\s*&?\s*olufsen\s+(?=beoplay)', '', s, flags=re.I)
    # цвет/исполнение в скобках — то же, что без скобок: «H95 (Navy)» = «H95 Navy»
    s = re.sub(r'\(([^()]{2,40})\)', r' \1 ', s)
    # родовое тип-слово в начале («Планшет Huawei MatePad …») — не часть имени
    s = re.sub(r'^\s*(планшет|смартфон|телефон|ноутбук|моноблок|наушники|гарнитура|'
               r'колонка|пылесос|робот-?пылесос|часы|очки|конструктор|'
               r'насадки?|расческа|расчёска|щетка|щётка|кейс|чехол)\s+(?=\S)',
               '', s, flags=re.I)
    s = re.sub(r'^\s*для\s+(?=[A-ZА-Я])', '', s)         # «для Dyson Жесткая…» → «Dyson …»
    # склейка латиница↔кириллица без пробела (Goldбез, Blackбeз)
    s = re.sub(r'([A-Za-z])([А-Яа-яЁё])', r'\1 \2', s)
    s = re.sub(r'([А-Яа-яЁё])([A-Za-z])', r'\1 \2', s)
    # скобки с заметкой (год/состояние/оригинал/копия/комплект) — вырезаем целиком
    s = re.sub(r'\([^)]*(?:20\d\d|ориг\w*|копи[яйи]|раскрыт\w*|акб|сзу|'
               r'мят\w*|уценк\w*|плет[её]н\w*|нов\w*|рус\w*|\beu\b|\bru\b|'
               r'глобал\w*|подмят\w*)[^)]*\)', ' ', s, flags=re.I)
    # скобки с рус-цветом-дублем «(Белый)» / «(Чёрный)» — избыточно
    s = re.sub(r'\(\s*(?:бел\w*|чёрн\w*|черн\w*|син\w*|голуб\w*|зел[её]н\w*|красн\w*|'
               r'розов\w*|сер\w*|серебр\w*|золот\w*|фиолет\w*|оранж\w*|жёлт\w*)\s*\)',
               ' ', s, flags=re.I)
    s = re.sub(r'\b(без\s+блока|eac|\brus\b|/eac)\b', ' ', s, flags=re.I)  # спец-хвосты
    # утёкшая цена с пробелами-разрядами в конце («… 28 400», «… 153 500»)
    s = re.sub(r'\s\d{1,3}(?:\s\d{3})+\s*$', ' ', s)
    # склеенная цена к слову («Obsidian36500», «NICKEL56000») — но не ёмкость mAh
    s = re.sub(r'\d{5,}(?!\s*(?:mah|мач|мах))', ' ', s, flags=re.I)
    s = re.sub(r'\b0{2,}\b', ' ', s)                                 # хвост «00» из «R20.00»
    s = re.sub(r'\b[A-Z]{3,}\d[A-Z0-9]{2,}\b', ' ', s)              # SKU-код (BGC05AAA2/BWD421PET)
    # схлопываем задвоенное имя «X Y … X Y» (первая половина == второй)
    w = s.split()
    if len(w) >= 4 and len(w) % 2 == 0 and w[:len(w) // 2] == w[len(w) // 2:]:
        s = ' '.join(w[:len(w) // 2])
    # хвосты-мусор словами
    s = re.sub(r'\b(без\s+зарядки|распакован\w*|уценк\w*|мят\w*|гравиров\w*|'
               r'копи[яйю]|реплика|фейк|ориг\w*|новинка|распродажа|акция)\b', ' ', s, flags=re.I)
    s = re.sub(r'\s+от\s*$', ' ', s, flags=re.I)                     # хвост «… от»
    # дубли подряд одинаковых слов (Кабель … Кабель / Зарядка Зарядка)
    s = re.sub(r'\b(\w{3,})\b(?:\s+\1\b)+', r'\1', s, flags=re.I)
    s = re.sub(r'[«»„“”]', '', s)
    s = re.sub(r'\(\s*[\)/,]*\s*\)', ' ', s)                         # пустые скобки «( )»
    s = re.sub(r'\s*,\s*', ' ', s)                                   # запятые → пробел
    s = re.sub(r'\s+', ' ', s).strip(' -,/.‍')
    return s or (name or '').strip()


def _ru_accessory(name: str) -> str:
    """Русифицирует англ. названия аксессуаров: зарядки/батареи/кабели →
    единообразно по-русски (устраняет дубли англ/рус и требование клиента)."""
    if not name:
        return name
    s = name
    s = re.sub(r'\bpower\s*bank\b|\bpowerbank\b|external\s+battery', 'Внешний аккумулятор', s, flags=re.I)
    s = re.sub(r'\bbattery\b|аккумулятор\w*', 'Аккумулятор', s, flags=re.I)
    s = re.sub(r'charging\s+cable|\bdata\s+cable\b|\bcable\b', 'Кабель', s, flags=re.I)
    s = re.sub(r'power\s+adapter|wall\s+charger|\bcharger\b|\bcharging\b|'
               r'\badapter\b|\bадаптер\b|\bблок\b|заряд\w*\s+устройств\w*', 'Зарядка', s, flags=re.I)
    s = re.sub(r'\s+', ' ', s).strip()
    return s or name


def _normalize_group_key(full_name: str) -> str:
    """Ключ для схлопывания дублей: 'Air Pods 4' = 'AirPods 4' = 'airpods 4'."""
    s = (full_name or "").lower()
    s = re.sub(r'\bair\s*pods\b', 'airpods', s)
    s = re.sub(r'\bair\s*tag\b', 'airtag', s)
    s = re.sub(r'[()\[\]]', ' ', s)          # скобки → пробел: "4 (2024)" ~ "4 2024"
    s = re.sub(r'[^\w\s]', ' ', s)            # пунктуация → пробел, а не склейка
    s = re.sub(r'\badvance\b', 'advanced', s)  # опечатка поставщика
    s = re.sub(r'\b(uk|eu|us|ru|cn|hk|global)\b', ' ', s)   # регион — не часть имени
    s = re.sub(r'\s+', ' ', s).strip()
    return s


# Универсальная реклассификация по ключевым словам названия — работает для
# ВСЕХ брендов/категорий разом (одно правило вместо ручной правки позиций).
_CATEGORY_KEYWORDS = [
    # 1) Аксессуары — приоритет: чехол для iPhone = аксессуар, не телефон
    ("Аксессуары", r'\b(case|чехол|чехл\w*|cover|бампер|накладк\w*|'
                   r'стекло|glass|защитн\w*|protector|плёнк\w*|пленк\w*|'
                   r'кабель|cable|переходник|adapter|адаптер|зарядк\w*|charger|'
                   r'holder|подставк\w*|креплени\w*|док[\s-]?станц\w*|'
                   r'ремешок|ремешк\w*|\bstrap\b|брелок|keychain|'
                   r'стилус|stylus|pencil\s+case|airtag|аirtag|powerbank|'
                   r'power\s?bank|внешн\w*\s+аккум|карта\s+памяти|micro\s?sd|'
                   r'\bкейс\b|расчес\w*|round\s+brush|paddle\s+brush|travel\s+pouch|'
                   r'\bpouch\b|travel\s+bag|дорожн\w*\s+сумк|набор\s+насадок|'
                   r'насадк\w*|\bbrush\b|зарядн\w*\s+станц\w*|sleeve|чехол-?конверт|'
                   r'kickstand|camera\s+control|finewoven|crossbody|keyring|'
                   r'rugged\s+\w*\s*case|пульт\w*|\bremote\b)\b'),
    # 2) Бытовая/крупная техника (чтобы не улетала в ТВ/Прочее)
    ("Бытовая техника", r'\b(стиральн\w*|ctиpaль\w*|сушильн\w*|cушиль\w*|'
                        r'холодильник\w*|морозильн\w*|посудомоеч\w*|'
                        r'микроволнов\w*|духов\w*\s+шкаф|варочн\w*|плита\b|'
                        r'чайник\w*|утюг\w*|мультиварк\w*|блендер\w*|'
                        r'миксер\w*|мясорубк\w*|весы\b|becы\b|тостер\w*|'
                        r'гладильн\w*|laurastar|парогенератор\w*|'
                        r'hand\s*dryer|airblade|сушилк\w*\s+для\s+рук|\bhu0\d)\b'),
    ("Красота",    r'\b(airwrap|supersonic|corrale|фен\b|фены\b|стайлер\w*|'
                   r'выпрямител\w*|плойк\w*|триммер\w*|эпилятор\w*|'
                   r'машинк\w*\s+для\s+стрижк|бритв\w*|hair\s?dryer)\b'),
    ("Остальное",  r'\bubiquiti\b|\busw-\d|\bpoe\b|коммутатор'),
    ("Пылесосы",   r'^\s*v\d{1,2}\b|\bdyson\s+v\d{1,2}\b|\btineco\s+switch\b|'
                   r'\b(пылесос\w*|vacuum|roborock|roidmi|dreame|deerma|'
                   r'dyson\s+v\d|dyson\s+wash|dyson\s+cy\d|pencil\s*vac|'
                   r'dyson\s+pencil|автопылесос\w*)\b'),
    ("Климатическая техника", r'\bdyson\s+(?:ph|hp|tp|am|bp|hj|hu|sp)\d\w*|'
                             r'\b(увлажнител\w*|'
                             r'очистител\w*\s+воздух|обогреват\w*|конвектор\w*|'
                             r'\bсплит[\s-]?систем|кондиционер\w*|вентилятор\w*|'
                             r'standing\s+fan|tower\s+fan|air\s+purifier|'
                             r'\bar\d{2}[a-z]{3,})\b'),
    ("Красота",    r'\b(dyson\s+(airwrap|supersonic|corrale|hs|hd|ht))\b'),
    ("Дроны",      r'\b(dji\s+(mavic|air\s*\d|mini|neo|avata|fpv|flip|matrice|'
                   r'\d|o\d|tb\d|wb\d|duo)|mavic|autel|'
                   r'\bквадрокоптер\w*|\bдрон\w*)\b'),
    ("Периферия",  r'\bмфу\b|\bпринтер\w*|\bсканер\w*|\bcanon\s+g\d{4}\b|\bpixma\b|'
                   r'\bдвусторонн\w*\s+печат|\ba4\b\s*c?$'),
    ("Фототехника", r'\b(canon|nikon|fujifilm|sony\s+alpha|lumix|panasonic\s+dc|'
                   r'gopro|insta360|dji\s+osmo|osmo\s+(pocket|action)|объектив\w*|'
                   r'\blens\b|фотоаппарат\w*|зеркальн\w*\s+камер|беззеркальн\w*)\b'),
    # Гармин-велотехника (не часы): велокомпьютеры Edge, радары/фары Varia
    ("Остальное",  r'\b(garmin\s+edge|edge\s+\d{3,4}|\bvaria\b|rtl\d{3}|rct\d{3}|ut\d{3})\b'),
    ("Часы",       r'\b(apple\s+watch|galaxy\s+watch|watch\s+series|watch\s+ultra|watch\s+se|'
                   r'watch\s+gt|huawei\s+watch|honor\s+watch|xiaomi\s+watch|'
                   r'\bwatch\s+\d|garmin|fenix|feni\b|forerunner|instinct|venu|'
                   r'vivoactive|vivomove|quatix|amazfit|mi\s+band|смарт[\s-]?час\w*|'
                   r'smartwatch|умные\s+час\w*|наручн\w*\s+час\w*)\b'),
    # Микрофоны — раньше колонок (иначе «Микрофоны JBL Partybox» → Акустика)
    ("Периферия",  r'\bмикрофон\w*|\bmicrophone\b|\bfifine\b'),
    # SSD/флешки и игровые хэндхелды — не колонки
    ("Остальное",  r'\bssd\b|extreme\s+portable|\bmsi\s+claw|-\dt00-'),
    # JBL-колонки (не наушники) — раньше «jbl» в Наушниках
    ("Акустика",   r'\bjbl\s+(flip|charge|xtreme|go|clip|pulse|wind|boombox|'
                   r'partybox|tuner|horizon|bar\b)|\bsoundbar\b|партибокс|'
                   r'onyx\s+studio|aura\s+studio|\bharman\b|go\s*\+?\s*play|soundsticks|'
                   r'marshall\s+(woburn|stanmore|acton|kilburn|middleton|willen|tufton|'
                   r'emberton|stockwell)'),
    ("Наушники",   r'\b(airpods|earpods|наушник\w*|headphone|earbud\w*|freeclip|'
                   r'freebuds|\bbuds\b|nothing\s+ear|\bcmf\s+buds|marshall|\bjbl\b|\bbose\b|'
                   r'sony\s+w[hf]|bowers|\bpx[578]\b|\bpi[5678]\b|beats)\b'),
    ("Акустика",   r'\b(колонк\w*|speaker|партибокс|partybox|soundbar|саундбар|'
                   r'boombox|порт\w*\s+акустик)\b'),
    ("Видеокарты", r'\b(zotac|geforce|palit|gigabyte|msi\s+(rtx|gtx)|'
                   r'\brtx\s*\d{3,4}|\bgtx\s*\d{3,4}|radeon\s+rx|\brx\s*[5-9]\d{3}|'
                   r'\bgt\s*1030\b|видеокарт\w*)\b'),
    # Диктофоны PLAUD — отдельный бренд, не Xiaomi и не телефон
    ("Аксессуары", r'\b(plaud|диктофон\w*|voice\s+recorder)\b'),
    # Мониторы: Xiaomi A27i/G34WQi, время отклика 1ms, Hisense игровые 24-34" G-серии
    ("Мониторы",   r'\bмонитор\w*|\bmonitor\b|\b\d+\s*ms\b|\b[ag]\d{2}[a-z]{0,3}i\b|\bwqhd\b|'
                   r'\b(?:2[4-9]|3[0-4])\s*g[0-9]\w*'),
    # DJI Osmo (камера/стаб) — не телевизор
    ("Фототехника", r'\b(dji\s+osmo|\bosmo\b)\b'),
    # Бытовая: appliance-SKU Xiaomi (BHR…), объём в литрах (очистители/фритюр)
    ("Бытовая техника", r'\bbhr\d{2,}\w*|\b\d+(?:[.,]\d+)?\s*l\b'),
    ("Ноутбуки",   r'\b(macbook|ноутбук|laptop|thinkpad|zenbook|vivobook|'
                   r'ideapad|matebook|galaxy\s+book\d*|megabook|мегабук|'
                   r'win\s*1[01]\b|fullhd|wuxga|ноут\b)\b'),
    ("Планшеты",   r'\b(ipad|планшет|galaxy\s+tab|phone\s+tab|tab\s+active|matepad|mi\s*pad\d*|'
                   r'redmi\s*pad\d*|xiaomi\s*pad\d*|poco\s*pad\d*|honor\s*pad\d*|'
                   r'oneplus\s*pad\d*|tab\s+s\d)\b'),
    # Геймпады и гарнитуры — аксессуары/наушники, а не консоли
    ("Аксессуары", r'\bplaystation\b\s+(?:arctic|forest|urban|midnight|cosmic|volcanic|'
                   r'nova|sterling|starlight|camo|camouflage)|коробка\s+передач|'
                   r'\bdualsense\b|\bdualshock\b|\bgamepad\b|геймпад|джойстик|'
                   r'xbox\s+(?:wireless\s+)?controller|elite\s*(?:series)?\s*2|'
                   r'xbox\s+(?:carbon|robot\s+white|deep\s+pink|lunar|nocturnal|'
                   r'mineral|ice\s+breaker|heart\s+breaker|astral|velocity)'),
    ("Наушники",   r'\bpulse\s*(?:explore|elite|3d)\b'),
    # Игровые диски — раздел «Игры»
    ("Игры",       r'^\s*(?:ps\s*[45]|ps[45]\s*/\s*ps[45])\s+(?!.*(?:cfi|825\s*gb|1\s*tb|2\s*tb|'
                   r'\bpro\b|\bslim\b|\bdigital\b|\bportal\b|30th))|'
                   r'\b(?:игра|диск)\b.*\b(?:ps5|xbox)\b|\(суб\)'),
    ("VR",         r'\bmeta\s+quest\b|\boculus\b|\bvision\s+pro\b|\bpico\s*[45]\b'),
    ("Консоли",    r'\b(playstation|\bps\s*[45]\b|\bps5\b|xbox|nintendo|'
                   r'nintendo\s+switch|steam\s*deck|rog\s+ally|игров\w*\s+пристав)\b'),
    # Умные очки Meta: Meta Glasses (Adventurer/Fury/Starfire), Oakley Meta
    # (HSTN/Vanguard), Ray-Ban Meta (Wayfarer/Skyler/Headliner/Display) —
    # ходовой товар, отдельный раздел (не «Остальное» и не VR)
    ("Умные очки", r'\bmeta\s+glasses\b|\boakley\s+meta\b|\bmeta\s+oakley\b|'
                   r'\bray-?ban\s+meta\b|\bmeta\s+ray-?ban\b|'
                   r'\bmeta\s+(?:hstn|vanguard|wayfarer|skyler|headliner|blayzer|'
                   r'scriber|adventurer|fury|starfire|kylie)\b|'
                   r'\b(?:oakley|ray-?ban)\s+(?:hstn|vanguard|wayfarer|skyler)\b|'
                   r'\bумн\w*\s+очк\w*|\bsmart\s+glasses\b'),
    # LEGO — игрушки (админская категория, не витрина): поставщики Горбушки
    # торгуют и конструкторами; раньше фаззи-алиасы уносили их в «Крипту»
    ("LEGO",       r'\blego\b|\bлего\b'),
    # Яндекс Станции (колонки) — отдельная категория «Умные колонки».
    # «ТВ Станция» (телевизор) и «зарядная станция» (аксессуар, ловится раньше) не сюда.
    ("Умные колонки", r'яндекс\s+станция\b|(?<!тв\s)\bстанция\s+(?:лайт|мини|миди|макс|дуо|стрит|\d)'),
    # Apple TV/HomePod — умный дом, а не телевизор (иначе \btv\b уводит в Телевизоры)
    ("Умный дом",  r'\bapple\s+tv\b|\bhome\s*pod\b'),
    ("Телевизоры", r'\b(телевизор\w*|\btv\b|hisense|\btcl\b|smart\s?tv|'
                   r'\bqled\b|\boled\b\s+tv)\b'),
    ("Телефоны",   r'\b(iphone|galaxy\s+[szaf]\d|galaxy\s+(fold|flip|note)|'
                   r'\bz\s+(fold|flip)|pixel\s+\d|redmi(?!\s*pad)|\bpoco\b|'
                   r'смартфон\w*|honor\s+\d|honor\s+magic|huawei\s+(p|pura|mate|nova)|'
                   r'\bmi\s+\d|oneplus\s+\d|\bnord\b|reno\d|realme|vivo\s+[xy]\d|infinix|tecno)\b'),
]
# Первое совпадение выигрывает: аксессуар и бытовая техника проверяются раньше устройств


_CYR2LAT = str.maketrans('МСАЕОРТНКВХмсаеортнквх', 'MCAEOPTHKBXmcaeopthkbx')


def _fix_homoglyphs(s: str) -> str:
    """Чинит латинско-кириллические двойники в СМЕШАННЫХ токенах: латиница+кириллица
    (DYSON СY23→CY23) ИЛИ кириллица+цифра (М5→M5, А18→A18). Чисто русские слова
    («микрофон», «Зарядка») не трогает."""
    out = []
    for tok in (s or '').split():
        low = tok.lower()
        has_lat = any('a' <= c <= 'z' for c in low)
        has_cyr = any('а' <= c <= 'я' or c == 'ё' for c in low)
        # цифра-триггер (М5/А18) не применяем к единицам памяти («1тб»/«512гб»)
        has_dig = any(c.isdigit() for c in low) and not re.search(r'[гтgt]б', low)
        out.append(tok.translate(_CYR2LAT) if (has_cyr and (has_lat or has_dig)) else tok)
    return ' '.join(out)


# ВИТРИНА МАГАЗИНА: только эти категории уходят в бота с ценами (@verandaby_bot).
# Всё остальное (Крипта, Часы, ТВ, Красота, Климат, Консоли, Акустика, Мониторы,
# Фото, Игры и т.д.) парсится и видно АДМИНУ (панель + мастер-таблица), но клиенту нет.
# ТОРГОВОЕ ОКНО ЦЕН. Цена действительна только если получена СЕГОДНЯ и не
# раньше открытия. В 20:00 все цены «сгорают»: до 10:00 следующего дня прайс
# пуст и наполняется заново по мере поступления прайс-листов. Вчерашняя цена
# не используется никогда — у поставщиков она меняется по нескольку раз в день.
PRICE_DAY_START = 10        # час, с которого цены считаются действительными
PRICE_DAY_END = 20          # час, после которого цены сгорают
PRICE_TODAY_ONLY = True
PRICE_MAX_AGE_DAYS = 0
PRICE_MAX_AGE_HOURS = PRICE_DAY_END - PRICE_DAY_START  # цена живёт торговый день
                            # и сгорает к утру: в 10:00 день начинается заново


def price_window_state(now=None):
    """(активно_ли_окно, сообщение) — состояние торгового окна цен."""
    from datetime import datetime as _dt
    try:
        from zoneinfo import ZoneInfo
        from config import PARSER_TZ
        now = now or _dt.now(ZoneInfo(PARSER_TZ))
    except Exception:
        now = now or _dt.now()
    if now.hour < PRICE_DAY_START:
        return False, f"цены появятся после {PRICE_DAY_START}:00 по мере обновления"
    if now.hour >= PRICE_DAY_END:
        return False, f"цены за сегодня закрыты в {PRICE_DAY_END}:00"
    return True, ""


PRICE_WIPE_HOUR = 9         # в этот час цены стираются и день начинается заново


def price_kept_for_admin(updated_at, now=None) -> bool:
    """Показывать ли цену в таблице, даже если она уже не годится для продажи.

    Пустые ячейки смотреть незачем: последняя известная цена остаётся до
    утренней очистки. Покупателю она не достанется — для него работает
    отдельная, строгая проверка свежести.
    """
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from config import PARSER_TZ
    try:
        stamp = datetime.fromisoformat(str(updated_at))
        if stamp.tzinfo is None:
            return False
        tz = ZoneInfo(PARSER_TZ)
        now = (now or datetime.now(tz)).astimezone(tz)
        stamp = stamp.astimezone(tz)
        wipe = now.replace(hour=PRICE_WIPE_HOUR, minute=0, second=0, microsecond=0)
        if now < wipe:
            wipe -= timedelta(days=1)
        return stamp >= wipe
    except (ValueError, TypeError):
        return False


def price_is_valid(updated_at, now=None) -> bool:
    from price_freshness import is_fresh
    from config import PARSER_TZ
    return is_fresh(
        updated_at,
        now=now,
        shop_timezone=PARSER_TZ,
        work_start=PRICE_DAY_START,
        work_end=PRICE_DAY_END,
        max_age_hours=PRICE_MAX_AGE_HOURS,
    )


CLIENT_CATEGORIES = {
    'Телефоны', 'Наушники', 'Умный дом', 'Умные колонки', 'Умные очки',
    'Планшеты', 'Ноутбуки', 'Аксессуары', 'Пылесосы', 'Компьютеры', 'LEGO',
}

# Консолидация таксономии: мелкие/дублирующие разделы → единый набор
_CATEGORY_CANON = {
    "Камеры": "Фототехника",
    "Саундбары": "Акустика",
    "Кофемашины": "Бытовая техника",
    "Роботы-пылесосы": "Пылесосы",
    "Фены": "Красота",
    "Стайлеры": "Красота",
    "Сушилки для рук": "Бытовая техника",
    "Очистители воздуха": "Климатическая техника",
    "Компьютеры": "Компьютеры",  # десктопы остаются; ноутбуки уводит _reclassify
}


def _canon_category(cat: str) -> str:
    return _CATEGORY_CANON.get(cat, cat)


def _reclassify(category: str, full_name: str) -> str:
    """Возвращает правильную категорию по ключевым словам названия.
    Аксессуары имеют приоритет (первыми в списке)."""
    # кириллические двойники латиницы ломают совпадения (DYSON СY23) — чиним;
    # эмодзи внутри имени тоже рвут \s-границы (Phone🔙Tab) — вычищаем
    low = f" {_fix_homoglyphs(full_name or '').lower()} "
    low = re.sub(r'[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002190-\U000021FF️]', ' ', low)
    for cat, pattern in _CATEGORY_KEYWORDS:
        if re.search(pattern, low):
            return _canon_category(cat)
    return _canon_category(category)


def _quality_verdict(brand, category, full_name, price):
    """('clean'|'suspicious', reason). Только clean уходит в прайс клиентам."""
    name = (full_name or "").strip()
    low = name.lower()

    # iPhone Duo официально поступает в продажу 23.10.2026. До этой даты
    # поддерживаем модель в каталоге, но не публикуем цены предзаказов.
    if 'iphone duo' in low:
        from datetime import date as _date
        if _date.today() < _date(2026, 10, 23):
            return "suspicious", "iPhone Duo: продажи начинаются 23.10.2026"

    # Крипта — данные мониторинга (курсы/обмен), НЕ товар магазина электроники.
    # В прайс (панель «Финальный прайс», таблицу, бот) не попадает никогда;
    # в мониторинге парсера остаётся как раньше.
    if category == 'Крипта' or (brand or '') == 'Крипта':
        return "suspicious", "Крипта — мониторинг, не товар прайса"

    if not brand:
        return "suspicious", "нет бренда"
    if len(name) < 4:
        return "suspicious", "слишком короткое название"
    if not price or price <= 0:
        return "suspicious", "нет цены"

    # Модель/семейство — только навигационный узел. В продаваемую позицию
    # обязаны входить характеристики, отличающие конкретный вариант.
    if category in ('Телефоны', 'Наушники', 'Умные колонки', 'Планшеты',
                    'Ноутбуки', 'Компьютеры', 'Часы') or (
                    (brand or '').lower() == 'яндекс' and 'станци' in low):
        base = _product_base(name, brand)
        single_package = (category == 'Наушники' and (brand or '').lower() == 'apple'
                          and re.fullmatch(r'airpods\s*pro\s*3', low) is not None)
        if not single_package and re.sub(r'\s+', ' ', name).casefold() == re.sub(r'\s+', ' ', base).casefold():
            return "suspicious", "название модели без конкретного варианта"
    if (brand or '').lower() == 'apple' and category == 'Телефоны' and re.match(r'^iphone\b', low):
        if not re.search(r'\b(?:64|128|256|512)\s*(?:gb|гб)|\b[12]\s*(?:tb|тб)', low):
            return "suspicious", "iPhone без объёма памяти"
        if not re.search(r'\b(?:esim|sim|сим|есим)\b', low):
            return "suspicious", "iPhone без типа SIM"
        if not re.search(r'\b(?:night\s+sky|star\s+white|black|white|blue|lavender|sage|orange|silver|pink|glacier|burgundy|gold|green|purple|gray|grey|desert|natural|titanium|midnight|starlight|teal|ultramarine|coral|red|yellow|черн\w*|бел\w*|син\w*|голуб\w*|розов\w*|серебр\w*|фиолет\w*|золот\w*|сер\w*|красн\w*|ж[её]лт\w*)\b', low):
            return "suspicious", "iPhone без цвета"
        if re.match(r'^iphone\s*air\b', low) and re.search(r'\b(?:nano.?sim|sim\s*\+\s*esim|dual\s*sim)\b', low):
            return "suspicious", "iPhone Air не поддерживает физическую SIM"
        if re.match(r'^iphone\s*17e\b', low) and re.search(r'\bdual\s*sim\b', low):
            return "suspicious", "тип SIM iPhone 17e не подтверждён"
        if re.match(r'^iphone\s*17(?:\s*pro(?:\s*max)?)?\b', low) and re.search(r'\b128\s*(?:gb|гб)\b', low):
            return "suspicious", "iPhone 17: 128 ГБ не существует"
    if category == 'Телефоны' and (brand or '').lower() != 'apple':
        if not re.search(r'\b(?:\d{1,2}/)?(?:64|128|256|512)\s*(?:gb|гб)|\b\d\s*(?:tb|тб)', low):
            return "suspicious", "телефон без объёма памяти"
        if (brand or '').lower() in ('samsung', 'google') and not re.search(
                r'\b(?:black|jetblack|white|blue|navy|berry|fog|lavender|lavander|obsidian|graphite|cream|mint|pink|violet|pistachio|blueberry|silver|green|gold|purple|gray|grey|coral|jade|amber|yellow|red|titanium|onyx|черн\w*|бел\w*|син\w*|голуб\w*|фиолет\w*|графит\w*|кремов\w*|лаванд\w*|ж[её]лт\w*|красн\w*)\b', low):
            return "suspicious", "телефон без цвета"
        if (brand or '').lower() == 'google' and re.match(r'^(?:google\s*)?pixel\s*10a\b', low):
            if re.search(r'\b12\s*/\s*(?:128|256)\s*(?:gb|гб)\b', low):
                return "suspicious", "Pixel 10a имеет 8 ГБ RAM, не 12 ГБ"
        if (brand or '').lower() == 'samsung' and re.match(r'^(?:galaxy\s*)?s26(?:\s*\+|\s*plus)?\b(?!\s*fe\b)', low):
            if re.search(r'\b(?:12\s*/\s*)?128\s*(?:gb|гб)\b', low):
                return "suspicious", "Galaxy S26: 128 ГБ не существует"
    if category == 'Планшеты' and (brand or '').lower() == 'apple':
        if not re.search(r'\b(?:64|128|256|512)\s*(?:gb|гб)|\b[12]\s*(?:tb|тб)', low):
            return "suspicious", "iPad без объёма памяти"
        if not re.search(r'\b(?:wi.?fi|lte|cellular|5g)\b', low):
            return "suspicious", "iPad без типа связи"
        if not re.search(r'\b(?:black|white|blue|purple|silver|gray|grey|starlight|pink|yellow|space|gold|черн\w*|бел\w*|син\w*|голуб\w*|фиолет\w*|серебр\w*|сер\w*|розов\w*)\b', low):
            return "suspicious", "iPad без цвета"
    if category == 'Ноутбуки' and 'macbook' in low:
        if not re.search(r'\b\d{1,3}\s*(?:gb|гб)\s*(?:ram)?\b', low) or not re.search(r'\b(?:256|512)\s*(?:gb|гб)|\b[124]\s*(?:tb|тб)', low):
            return "suspicious", "MacBook без RAM или накопителя"
        if not re.search(r'\b(?:black|silver|space|midnight|starlight|sky|blue|gray|grey|gold|черн\w*|серебр\w*|сер\w*|голуб\w*|син\w*)\b', low):
            return "suspicious", "MacBook без цвета"
        if re.search(r'\bm5\b', low) and not re.search(r'\b\d{1,2}\s*/\s*\d{1,2}\b', low):
            return "suspicious", "MacBook M5 без конфигурации CPU/GPU"
    if category == 'Часы' and (brand or '').lower() == 'apple' and re.search(r'\b(?:apple\s*)?watch\s*series\s*12\b', low):
        if not (re.search(r'\b(?:42|46)\s*mm\b', low)
                and re.search(r'\b(?:black|bronze|gold|gray|grey|titanium|white|blue|черн\w*|бронз\w*|золот\w*|сер\w*|син\w*|бел\w*)\b', low)
                and re.search(r'\b(?:gps|cellular)\b', low)
                and re.search(r'\b(?:band|loop|strap|ремеш\w*|браслет\w*)\b', low)):
            return "suspicious", "Apple Watch Series 12 без полного комплекта"
    if category == 'Наушники' and re.search(r'\bairpods\s*max\b', low):
        if not re.search(r'\b(?:blue|midnight|orange|purple|starlight|green|pink|silver|space|gray|grey|голуб\w*|син\w*|фиолет\w*|оранж\w*|зелен\w*|зелён\w*)\b', low):
            return "suspicious", "AirPods Max без цвета"
    if category == 'Наушники' and re.match(r'^airpods\s*5\b', low):
        if not re.search(r'(?:wireless\s*charging|charging\s*case|беспроводн\w*\s*зарядк\w*|зарядн\w*\s*футляр\w*)', low):
            return "suspicious", "AirPods 5 без указания комплекта"
    if category == 'Акустика' and (brand or '').lower() == 'jbl':
        if re.search(r'\b(?:go|clip|flip|charge|xtreme)\s*\d*\b', low) and not re.search(
                r'\b(?:black|blue|white|red|pink|purple|green|gray|grey|sand|camo|squad|turquoise|orange|yellow|mint|черн\w*|син\w*|голуб\w*|бел\w*|красн\w*|розов\w*|фиолет\w*|зел[её]н\w*|сер\w*)\b', low):
            return "suspicious", "портативная колонка JBL без цвета"
    if category == 'Консоли' and re.fullmatch(r'(?:nintendo\s*)?switch', low):
        return "suspicious", "Nintendo Switch без поколения и комплекта"
    if category == 'Камеры' and re.fullmatch(r'(?:dji|gopro|insta360|nsta360)?\s*(?:action\s*)?(?:camera|combo)', low):
        return "suspicious", "камера без конкретной модели"
    if category == 'Камеры' and (re.fullmatch(r'(?:dji\s*)?osmo\s*camera|(?:экшн\s*)?insta360\s*(?:action\s*)?camera', low)
                                or re.search(r'\brc-n1\b', low)):
        return "suspicious", "камера не определена или пульт ошибочно указан как камера"
    if category == 'Аксессуары' and re.fullmatch(r'(?:apple\s*)?power\s*adapter', low):
        return "suspicious", "адаптер без мощности и разъёма"
    if category == 'Фототехника' and re.fullmatch(r'gimbals|gopro\s*hero\s*13', low):
        return "suspicious", "фототехника без точной модели или комплекта"
    if category == 'Фототехника' and 'vision pro' in low:
        return "suspicious", "Vision Pro ошибочно классифицирован как фототехника"
    if (brand or '').lower() == 'яндекс' and 'станци' in low:
        if not re.search(r'\b(?:black|white|green|orange|purple|gray|grey|blue|red|lilac|turquoise|pink|yellow|ч[её]рн\w*|бел\w*|зел[её]н\w*|оранж\w*|фиолет\w*|сер\w*|син\w*|красн\w*|лилов\w*|бирюз\w*|розов\w*|ж[её]лт\w*|песоч\w*|мятн\w*)\b', low):
            return "suspicious", "Яндекс Станция без цвета"
    if (brand or '').lower() == 'dji' and re.search(r'\bmic\s*(?:3|mini)\b', low):
        if not (re.search(r'\b[12]\s*tx\b', low) and re.search(r'\b1\s*(?:mobile\s*)?rx\b', low)) and not re.search(r'\btransmitter\b', low):
            return "suspicious", "DJI Mic без состава комплекта"

    # Аксессуары и склеенные названия нельзя продавать как само устройство:
    # в прайсе уже встречались «Лопасти Mavic» по цене дрона и Pixel «XL16».
    if category == 'Дроны' and re.search(r'\b(?:лопаст\w*|пропеллер\w*|propeller\w*|blade\w*)\b', low):
        return "suspicious", "аксессуар ошибочно распознан как дрон"
    if category == 'Телефоны' and re.search(r'\b(?:watch|часы|наушники|airpods)\b', low):
        return "suspicious", "несколько устройств склеены в один телефон"
    if brand.lower() == 'google' and category == 'Телефоны' and re.search(r'\bxl\d{1,2}(?:/|\b)', low):
        return "suspicious", "модель Pixel склеена с объёмом памяти"
    if brand.lower() == 'apple' and category == 'Телефоны' and re.match(r'^iphone 18 pro(?: max)?\b', low):
        official_colors = r'\b(?:black|silver|glacier|burgundy)\b'
        other_colors = (r'\b(?:blue|green|orange|pink|white|purple|gold|red|gray|grey|'
                        r'yellow|natural|desert|titanium)\b')
        if re.search(other_colors, low) or not re.search(official_colors, low):
            return "suspicious", "цвет iPhone 18 Pro не подтверждён палитрой Apple"

    # Умные очки: свой ранний вердикт — в имени после модели идут цвет и тип
    # линз («Mahogany / Transition Grey»), общий гейт полноты их не понимает
    if category == 'Умные очки':
        if not _GLASSES_RE.search(name):
            return "suspicious", "очки без модели (Adventurer/Fury/HSTN/Wayfarer?)"
        lo, hi = _PRICE_RANGES['Умные очки']
        if not (lo <= price <= hi):
            return "suspicious", f"цена вне диапазона для очков ({price:,}₽)".replace(",", " ")
        return "clean", ""

    # LEGO: свой ранний вердикт по каталогу Rebrickable (общие правила
    # полноты заточены под электронику и ложно режут названия наборов)
    if brand.upper() == 'LEGO' or category in ('Игрушки', 'LEGO'):
        lv, lr = _lego_verdict(name)
        if lv != "clean":
            return lv, lr
        lo, hi = _PRICE_RANGES.get('LEGO', _PRICE_DEFAULT)
        if not (lo <= price <= hi):
            return "suspicious", f"цена вне диапазона для игрушек ({price:,}₽)".replace(",", " ")
        return "clean", ""

    base_low = _product_base(name, brand).lower()

    # Неполное имя: после удаления бренда и родового типа ничего значимого не осталось.
    # Проверяем и полное имя, и БАЗУ (иначе «Dreame Grey» проходил по цвету).
    _type_re = (r'\b(наушник\w*|колонк\w*|гарнитур\w*|акустик\w*|беспроводн\w*|'
                r'робот\w*|пылесос\w*|планшет\w*|телефон\w*|смартфон\w*|адаптер\w*|'
                r'зарядк\w*|зарядн\w*|кабель|аккумулятор\w*|провод\w*|soundcore|'
                r'magsafe|magic|pencil|стилус|мультипорт|повербанк|powerbank|'
                r'внешний|port|dynamic|pd|чехол\w*|чехл\w*|кейс|case|cover|'
                r'стекло|glass|держател\w*|подставк\w*|earbuds|earphones|'
                r'plaud|диктофон\w*|цифров\w*)\b')
    def _meaning(s):
        s = re.sub(r'[^\w\s]', ' ', s)
        for bw in (brand or '').lower().split():
            if len(bw) >= 2:
                s = re.sub(r'\b' + re.escape(bw) + r'\b', ' ', s)
        return re.sub(_type_re, ' ', s).strip()
    if not _meaning(low) or not _meaning(base_low):
        return "suspicious", "неполное имя (только бренд/тип, без модели)"

    # Явные мисспарсы / мешанина брендов → карантин (не в прайс клиента)
    if re.search(r'\b9fe\b', low):
        return "suspicious", "мисспарс: «9FE» — нет такой модели"
    # токен чужого бренда/линейки в имени → допустимые бренды (пусто = никакие)
    _FOREIGN = {
        'vivo': ('vivo', 'iqoo'), 'blackview': (), 'oukitel': (), 'doogee': (),
        'ulefone': (), 'cubot': (), 'dreame': ('dreame',),
        'freeclip': ('huawei', 'honor'), 'freebuds': ('huawei', 'honor'),
        'momentum': ('sennheiser',), 'inzone': ('sony',),
        'deppa': ('deppa',), 'alientech': ('alientech', 'dji'),
        'tanglecut': ('dreame',),           # Dreame Z40 TangleCut под чужим брендом
        'energea': ('energea',), 'nacon': ('nacon',),
        'razer': ('razer',), 'victrix': ('victrix',),
        'pencilvac': ('dyson',),            # Dyson PencilVac под чужим брендом
        'remax': ('remax',), 'benks': ('benks',), 'baseus': ('baseus',),
        'ugreen': ('ugreen',), 'hoco': ('hoco',),
    }
    for tok, allowed in _FOREIGN.items():
        if tok in low and brand.lower() not in allowed:
            return "suspicious", f"мешанина брендов: «{tok}» под «{brand}»"
    if 'starlink' in low:
        return "suspicious", "Starlink — не профиль магазина"
    if category == 'Телефоны' and re.search(
            r'photography\s*kit|\bkit\b|фотокомплект|комплект\s+фото', low):
        return "suspicious", "фото-комплект/набор — не телефон"

    # Пылесос Dreame H-серии, misdetect как Realme (H12 GT и т.п.)
    if brand.lower() == 'realme' and re.search(r'\bh\d{2}\b', low):
        return "suspicious", "H-серия — пылесос Dreame, не Realme"
    # Яндекс/Steam не делают пылесосы — misdetect бренда (Dreame Z10/H16)
    if category == 'Пылесосы' and brand.lower() in ('яндекс', 'steam', 'valve'):
        return "suspicious", f"«{brand}» не делает пылесосы — бренд спутан"
    # JBL без линейки («JBL 5» — Flip? Clip? Go?) — не определить продукт
    if brand.lower() == 'jbl' and re.fullmatch(r'jbl\s+\d', base_low):
        return "suspicious", "JBL без линейки (Flip/Clip/Go?) — не определить модель"
    # Beats-наушники без слова линейки — чужие buds/огрызки под брендом Beats
    # (проверяем и базу: если линейка потерялась при группировке — тоже мусор)
    if brand.lower() == 'beats' and category == 'Наушники' and not re.search(
            r'solo|studio|fit|powerbeats|flex|pill', base_low):
        return "suspicious", "Beats без линейки (Solo/Studio/Fit/…) — возможно чужой товар"
    # Px/Pi-модели — это Bowers & Wilkins, не Bang & Olufsen
    if brand.lower().startswith('bang') and re.search(r'\bp[xi]\d', low):
        return "suspicious", "Px/Pi — модели Bowers & Wilkins, бренд спутан"
    # B&O без модели (голый «Beoplay»)
    if brand.lower().startswith('bang') and category == 'Наушники' and not re.search(
            r'h\d{2}|\bhx\b|\bex\b|portal|beosound', base_low):
        return "suspicious", "Bang & Olufsen без модели (H95/HX/EX?)"
    # Meta: реальные линейки — VR (Quest/Oculus) и умные очки (Meta Glasses,
    # Oakley Meta, Ray-Ban Meta). Прочее под этим брендом — мисдетект.
    if brand.lower() == 'meta' and not re.search(
            r'quest|oculus|ray-?ban|oakley|glasses|' + '|'.join(_GLASSES_MODELS), low):
        return "suspicious", "Meta без известной линейки (Quest/очки) — уточнить"
    # Fifine — микрофоны; всё прочее под этим брендом — мисдетект
    if brand.lower() == 'fifine' and not re.search(r'микрофон|microphone|fifine', low):
        return "suspicious", "не-микрофон под брендом Fifine — бренд спутан"
    # DJI (дроны/стабы) в клиентских Аксессуарах не место — на разбор
    if brand.lower() == 'dji' and category == 'Аксессуары':
        return "suspicious", "DJI в Аксессуарах — дрон/стаб, разобрать вручную"
    # Сторонний стилус с SKU WR-04A (не Apple Pencil)
    if re.search(r'\bwr-?\d{2}\w?\b', low):
        return "suspicious", "сторонний стилус (WR-код), не Apple Pencil"
    # Огрызок «TV» без продукта
    if category == 'Аксессуары' and re.fullmatch(r'(apple\s+)?tv', base_low):
        return "suspicious", "огрызок «TV» без продукта"
    # Marshall без номера модели (Major без 4/5 — какое поколение?)
    if brand.lower() == 'marshall' and re.fullmatch(
            r'marshall\s+(major|minor|monitor|motif|emberton|willen|acton|stanmore|woburn)',
            base_low):
        return "suspicious", "Marshall без номера поколения"
    # Mad Catz — не профиль магазина, единичные огрызки
    if brand.lower() == 'mad catz':
        return "suspicious", "Mad Catz — разобрать вручную"
    # Огрызки имён насадок Dyson («Круглая», «Дорожная», «Paddle»)
    if brand.lower() == 'dyson' and re.fullmatch(r'(paddle|дорожная|круглая)', base_low):
        return "suspicious", "огрызок имени насадки Dyson"
    # «Dreame mini» — неясно, что за устройство (фен? робот?)
    if re.fullmatch(r'dreame\s+mini', base_low):
        return "suspicious", "Dreame Mini — уточнить тип устройства"
    # Карта памяти SanDisk с именем «GoPro NN» — огрызок
    if brand.lower() == 'sandisk' and 'gopro' in low:
        return "suspicious", "«GoPro» под SanDisk — огрызок имени"
    if category == 'Аксессуары' and re.fullmatch(
            r'(?:xbox|dualsense|airtag|полный\s+\w+|gopro\s+\d+\s*\d*\s*(?:кейс|зарядка))',
            base_low.strip()):
        return "suspicious", "аксессуар без модели/описания — уточнить"
    # Мусорный токен «З300» (склейка буквы и цифр)
    if re.search(r'\bз\d{3}\b', low):
        return "suspicious", "мусорный токен (З300)"
    # Рекламный хвост: телефон/телеграм-ник продавца в имени
    if re.search(r'\+\s*7\s*9\d{2}|@\w{3,}', low):
        return "suspicious", "рекламный хвост (+7…/@ник) в имени"
    # Nothing-наушники всегда «Ear …» (или CMF) — прочее огрызки
    if brand.lower() == 'nothing' and category == 'Наушники' and \
            'ear' not in low and 'cmf' not in low:
        return "suspicious", "Nothing-наушники без «Ear/CMF» — огрызок имени"
    # Huawei-наушники всегда FreeBuds/FreeClip/FreeLace
    if brand.lower() == 'huawei' and category == 'Наушники' and not re.search(
            r'freebuds|freeclip|freelace', low):
        return "suspicious", "Huawei-наушники без линейки FreeBuds/FreeClip"
    # Ремешок часов (42/46mm Link/Buckle) под ярлыком AirTag — спам-префикс
    if 'airtag' in low and re.search(r'\b4[26]\s*mm\b', low):
        return "suspicious", "ремешок часов под ярлыком AirTag"
    # Аксессуар без тип-слова, но с именем девайса — похоже на сам девайс не на месте
    if category == 'Аксессуары' and not re.search(
            r'case|cover|чехол|чехл|кейс|стекло|glass|кабель|cable|зарядк|зарядн|'
            r'charger|адаптер|adapter|magsafe|pencil|стилус|airtag|plaud|подставк|'
            r'держател|pack|strap|loop|wallet|keyring|док|dock|dynamic|powerbank|'
            r'повербанк|аккумул|внешний|переходник|hub|kickstand|camera\s+control|'
            r'sleeve|finewoven|thunderbolt|стайлус|ремеш|band|диктофон|рекордер', low) \
            and re.search(r'iphone|galaxy|redmi|poco|nord|ipad|\bwatch\b|matepad|'
                          r'honor\s+\d|oneplus', low):
        return "suspicious", "в Аксессуарах имя девайса без типа аксессуара"
    # Служебный код Sony Xperia (XQ-…) — не витринное имя
    if re.search(r'\bxq-?[a-z]{2}\d', low):
        return "suspicious", "служебный код Sony (XQ-…), не витринное имя"
    # Голый «Galaxy Tab» без обозначения линейки (S11/A11/Active) — неполный планшет.
    # Проверяем по БАЗЕ (без памяти/цвета), иначе «Tab Plus 256GB» ложно проходит.
    if brand.lower() == 'samsung':
        tb = _product_base(name, brand).lower()
        if re.search(r'galaxy\s+tab', tb) and not re.search(r'tab\s+(?:[sa]\s*\d|active)', tb):
            return "suspicious", "неполный планшет (Galaxy Tab без линейки S/A/Active)"
    # Валидация по эталонной базе AppleDB: позиция Apple/Beats, не совпавшая
    # ни с одной реальной моделью (343 шт., appledb.dev) → карантин.
    # Аксессуары (чехлы/кабели) не проверяем — это не имена устройств.
    if brand.lower() in ('apple', 'beats') and category in (
            'Телефоны', 'Планшеты', 'Ноутбуки', 'Компьютеры',
            'Наушники', 'Умный дом', 'Часы'):
        # у часов после «·» идут цвет/ремешок — сверяем только модельную часть
        if not _appledb_known(_product_base(name.split('·')[0], brand)):
            return "suspicious", "нет такой модели в базе AppleDB — проверить"

    # Валидация Яндекс/Sber/VK по эталону официальных линеек (ru_smart_ref.json)
    if brand.lower() in ('яндекс', 'yandex', 'vk', 'вк', 'sber', 'сбер',
                         'sberdevices') and category in (
            'Умный дом', 'Умные колонки', 'Акустика', 'Телевизоры'):
        if not _rusmart_known(_product_base(name, brand)):
            return "suspicious", "нет такой модели в официальной линейке (Яндекс/Sber/VK)"

    # Телефон без номера модели (голый «Apple/Pixel/Mate/Xiaomi/Poco») → неполное имя.
    # У Apple в телефонах только iPhone (Air — единственная модель без цифры).
    if category == 'Телефоны':
        b = brand.lower()
        if b == 'apple' and 'iphone' not in low:
            return "suspicious", "бренд Apple в телефонах без iPhone-модели"
        if b in ('xiaomi', 'huawei', 'google', 'honor', 'oneplus', 'realme'):
            base_wo = re.sub(r'\b(xiaomi|redmi|poco|mi|note|huawei|google|pixel|honor|'
                             r'oneplus|nord|realme|mate|nova|pura|magic)\b', ' ',
                             _product_base(name, brand).lower())
            if not re.search(r'\d', base_wo):
                return "suspicious", "неполное имя (нет номера модели)"
    if re.search(r'\bnb-?\d{2,}\b', low) or re.search(r'\bpa2\b', low):
        return "suspicious", "мусорный SKU (NB-…/Pa2)"
    # Xiaomi-«телефон» без номера модели (Poco/Poco Pro/голый Xiaomi) → неполное имя
    if brand.lower() == 'xiaomi' and category == 'Телефоны':
        base_wo = re.sub(r'\b(xiaomi|redmi|poco|mi|note)\b', ' ',
                         _product_base(name, brand).lower())
        if not re.search(r'\d', base_wo):
            return "suspicious", "неполное имя (Xiaomi без номера модели)"

    # Путаница категорий товара (спарсились разные вещи в одно имя)
    for a, b in _CONFLICT_PAIRS:
        if a in low and b in low:
            return "suspicious", f"путаница: «{a}» и «{b}» вместе"

    # Аномальная цена для категории (напр. цена зарядки вместо товара)
    lo, hi = _PRICE_RANGES.get(category, _PRICE_DEFAULT)
    if price < lo:
        return "suspicious", f"цена подозрительно низкая ({price:,}₽ < {lo:,}₽ для «{category}»)".replace(",", " ")
    if price > hi:
        return "suspicious", f"цена подозрительно высокая ({price:,}₽ > {hi:,}₽ для «{category}»)".replace(",", " ")

    return "clean", ""


async def _prepare_markup_items(items, collect_suspicious=False, history_prices=None):
    """Группирует товары (с дедупом регистра/пробелов), берёт минимальную
    цену поставщика, применяет наценку и делит на чистые/подозрительные.

    Возвращает список чистых. Если collect_suspicious=True — (clean, suspicious).
    """
    from database import get_parser_markup_rules
    from collections import defaultdict

    rules = await get_parser_markup_rules()
    try:
        from database import get_parser_rounding_rules
        rounding_rules = await get_parser_rounding_rules()
    except Exception:
        rounding_rules = []
    try:
        from database import get_price_overrides
        overrides = await get_price_overrides()
    except Exception:
        overrides = {}
    groups = defaultdict(list)
    clean, suspicious = [], []

    # A single feed cannot cut a known retail price by more than 15% without
    # another independent supplier confirming it. Keep the quote for review.
    import sqlite3
    historical_prices = history_prices if history_prices is not None else {}
    if history_prices is None:
        with sqlite3.connect('/root/sellbuybot/database.db', timeout=30) as history_db:
            import sys
            if '/root/pricebot' not in sys.path:
                sys.path.insert(0, '/root/pricebot')
            from price_history import reference_prices
            historical_prices = reference_prices(history_db)

    # ИИ-нормализация из кэша (заполняется фоновым воркером). Если для названия
    # есть ИИ-разбор — берём его (категория/продукт/вариант/валидность),
    # иначе fallback на правила. Так работает сразу и улучшается со временем.
    try:
        from database import get_norm_cache
        norm_cache = await get_norm_cache([i.get('full_name', '') for i in items])
    except Exception:
        norm_cache = {}

    for item in items:
        full_name = _ru_accessory(item.get('full_name', '')).replace(chr(0xf8ff), ' ')
        # Контаминация «Watch Ultra» в пылесосах (нет таких моделей) + утёкший тип-префикс
        if (item.get('brand', '') or '') in ('Dreame', 'Roborock', 'Tineco'):
            full_name = re.sub(r'\bwatch\s+ultra(\s+\d)?\b', ' ', full_name, flags=re.I)
        full_name = re.sub(r'\b(роботы?|моющие|вертикальн\w*|очиститель\w*|воздуха|'
                           r'пылесос\w*)\b', ' ', full_name, flags=re.I)
        # Эмодзи (🔙 и т.п.) внутри имени рвут регэкспы реклассификатора
        # («Phone 🔙 Tab» не матчил `phone\s+tab` → планшет оставался в Телефонах)
        full_name = re.sub(r'[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002190-\U000021FF️]', ' ', full_name)
        # «без зарядки» (часто склеено с цветом, бывает с латинской e: «бeз») —
        # это вариант комплектации, а слово «зарядки» утаскивало телефон в Аксессуары
        full_name = re.sub(r'б[еe]з\s+зарядк\w*', ' ', full_name, flags=re.I)
        full_name = re.sub(r'\bphone\s+tab\b', 'Galaxy Tab', full_name, flags=re.I)  # мусорное «Phone Tab»
        full_name = re.sub(r'\s+', ' ', full_name).strip()
        item['full_name'] = full_name
        ai = norm_cache.get(full_name)
        # These supplier strings were matched to exact retail configurations
        # below. A later AI-cache entry must not silently turn them back into
        # an incomplete model or change the category.
        if (full_name.startswith((
                'Dyson Airwrap i.d. Multi-Styler and Dryer HS08',
                'Dyson Supersonic Hair Dryer HD08 Origin',
                'Dyson Supersonic Hair Dryer HD15',
                'Dyson V15 Detect Absolute SV47 (Yellow/Nickel)',
                'Watch Ultra 4 49mm Natural',
                'Watch Ultra 4 49mm Black Titanium Ocean Band Translucent Black',
            )) or re.fullmatch(r'Nintendo Switch 2 (?:Black|Choose Your Game Bundle)|JBL PartyBox 330\s*\(?\s*(?:Black|White)\s*\)?', full_name, re.I)):
            ai = None

        if ai:
            # ── путь ИИ ──
            if not ai.get('valid') or not ai.get('in_stock', True):
                sp = item.get('supplier_price') or 0
                suspicious.append({
                    'category': item.get('category', ''), 'brand': item.get('brand', ''),
                    'full_name': full_name, 'supplier_price': sp,
                    'our_price': apply_markup(sp, full_name, item.get('category', ''), rules),
                    'reason': ai.get('reason') or 'отфильтровано ИИ',
                })
                continue
            prod = ai.get('product') or full_name
            var = ai.get('variant') or ''
            item['_eff'] = f"{prod} {var}".strip()
            # Правила-реклассификатор перепроверяют категорию ИИ (Gemini ошибается:
            # планшеты/наушники/бытовую сваливал в Телефоны) — ключевое слово важнее ИИ
            item['_cat'] = "Аксессуары" if ai.get('is_accessory') else _reclassify(
                ai.get('category') or item.get('category', ''), item['_eff'])
            item['_ai_brand'] = ai.get('brand') or item.get('brand', '')
            key = (item['_ai_brand'], item['_cat'], _normalize_group_key(item['_eff']))
            groups[key].append(item)
            continue

        # ── путь правил (fallback, пока ИИ не разобрал) ──
        canon, noise = _canonicalize_name(full_name, item.get('brand', ''))
        if noise:
            sp = item.get('supplier_price') or 0
            suspicious.append({
                'category': item.get('category', ''), 'brand': item.get('brand', ''),
                'full_name': full_name, 'supplier_price': sp,
                'our_price': apply_markup(sp, full_name, item.get('category', ''), rules),
                'reason': noise,
            })
            continue
        item['_eff'] = canon or full_name
        # Exact retail options must survive the generic name cleaner. Without
        # this, a supplier's "Switch 2 Black" became the unbuyable "Switch 2".
        if re.fullmatch(r'Nintendo Switch 2 Black', full_name, re.I):
            item['_eff'] = 'Nintendo Switch 2 Black'
        if re.fullmatch(r'Nintendo Switch 2 Choose Your Game Bundle', full_name, re.I):
            item['_eff'] = 'Nintendo Switch 2 Choose Your Game Bundle'
        jbl_finish = re.fullmatch(r'JBL PartyBox 330\s*\(?\s*(Black|White)\s*\)?', full_name, re.I)
        if jbl_finish:
            item['_eff'] = f'JBL PartyBox 330 {jbl_finish[1].title()}'
        item['_cat'] = _reclassify(item.get('category', ''), item['_eff'])
        if re.match(r'^Marshall Emberton III\b', item['_eff'], re.I):
            item['_cat'] = 'Акустика'
        if re.match(r'^DJI Mic Mini 2\b(?!S)', item['_eff'], re.I):
            item['_cat'] = 'Фототехника'
        dyson_exact = {
            'Dyson Airwrap i.d. Multi-Styler and Dryer HS08 Straight+Wavy Ceramic Patina/Topaz':
                ('Красота', 'Dyson Airwrap i.d. HS08 Straight+Wavy Ceramic Patina/Topaz'),
            'Dyson Supersonic Hair Dryer HD08 Origin Black/Nickel':
                ('Красота', 'Dyson Supersonic HD08 Origin Black/Nickel'),
            'Dyson Supersonic Hair Dryer HD15 Black/Nickel':
                ('Красота', 'Dyson Supersonic HD15 Black/Nickel'),
            'Dyson Supersonic Hair Dryer HD15 Iron/Fuchsia':
                ('Красота', 'Dyson Supersonic HD15 Iron/Fuchsia'),
            'Dyson Supersonic Hair Dryer HD15 Ceramic Pink/Rose Gold with Presentation Case':
                ('Красота', 'Dyson Supersonic HD15 Ceramic Pink/Rose Gold with Presentation Case'),
            'Dyson V15 Detect Absolute SV47 (Yellow/Nickel)':
                ('Пылесосы', 'Dyson V15 Detect Absolute SV47 Yellow/Nickel'),
        }
        if full_name in dyson_exact:
            item['_cat'], item['_eff'] = dyson_exact[full_name]
        watch_exact = {
            'Watch Ultra 4 49mm Natural Sand Trail Loop S/M':
                'Apple Watch Ultra 4 49mm Natural Titanium Sand Trail Loop S/M',
            'Watch Ultra 4 49mm Natural Titanium Sand Trail Loop S/M':
                'Apple Watch Ultra 4 49mm Natural Titanium Sand Trail Loop S/M',
            'Watch Ultra 4 49mm Black Titanium Ocean Band Translucent Black':
                'Apple Watch Ultra 4 49mm Black Titanium Translucent Black Ocean Band',
        }
        if full_name in watch_exact:
            item['_cat'], item['_eff'] = 'Часы', watch_exact[full_name]
        # Бренд по производителю устройства, а не по процессору внутри:
        # «Samsung Galaxy Book … Core Ultra 7» — это Samsung, не Intel
        _low_eff = item['_eff'].lower()
        for _mk, _real in (('lego ', 'LEGO'), ('лего ', 'LEGO'),
                           ('rog xbox ally', 'ASUS'), ('rog ally', 'ASUS'), ('xbox ally', 'ASUS'),
                           ('legion go', 'Lenovo'),
                           ('playstation', 'Sony'), ('dualsense', 'Sony'),
                           ('xbox', 'Microsoft'), ('rog ally', 'ASUS'),
                           ('rog xbox ally', 'ASUS'), ('nintendo', 'Nintendo'),
                           ('steam deck', 'Valve'),
                           ('galaxy book', 'Samsung'), ('macbook', 'Apple'),
                           ('thinkpad', 'Lenovo'), ('ideapad', 'Lenovo'),
                           ('zenbook', 'ASUS'), ('vivobook', 'ASUS'),
                           ('matebook', 'Huawei'), ('megabook', 'TECNO')):
            if _mk in _low_eff and item.get('brand') != _real:
                item['brand'] = _real
                break
        # Умные очки: Ray-Ban/Oakley — оправы, производитель один — Meta.
        # Иначе один товар дублируется под разными брендами.
        if item['_cat'] == 'Умные очки':
            item['brand'] = 'Meta'
        # Dyson-красота: прибор (Airwrap/Supersonic/Airstrait) всегда >15000₽,
        # дешевле — это кейс/насадка/подставка → в Аксессуары (надёжный порог по цене)
        if (item.get('brand', '') == 'Dyson' and item['_cat'] == 'Красота'
                and 0 < (item.get('supplier_price') or 0) < 15000):
            item['_cat'] = 'Аксессуары'
        item['_ai_brand'] = item.get('brand', '')
        norm = _normalize_group_key(item['_eff'])
        key = (item.get('brand', ''), item['_cat'], norm)
        groups[key].append(item)

    from datetime import datetime as _dt
    _now = _dt.now()

    def _price_age_days(it):
        """Возраст цены в днях по КАЛЕНДАРЮ: цена вчерашнего вечера — вчерашняя."""
        try:
            return (_now.date() - _dt.fromisoformat(str(it.get('updated_at'))[:19]).date()).days
        except Exception:
            return 999

    def _price_local_time(it):
        """Время подтверждения поставщика в часовом поясе магазина."""
        value = str(it.get('updated_at') or '')
        try:
            stamp = _dt.fromisoformat(value)
            if stamp.tzinfo is None:
                return value[11:16]
            from zoneinfo import ZoneInfo
            from config import PARSER_TZ
            return stamp.astimezone(ZoneInfo(PARSER_TZ)).strftime('%H:%M')
        except Exception:
            return value[11:16]

    for (brand, category, _norm), group_items in groups.items():
        # Цены у поставщиков меняются по нескольку раз в день. Берём минимум
        # только среди СВЕЖИХ предложений: устаревшая низкая цена = продажа
        # ниже закупки. Если свежих нет — позиция не идёт в прайс.
        fresh = [g for g in group_items if price_is_valid(g.get('updated_at'))]
        if not fresh:
            oldest = min(group_items, key=lambda x: x.get('supplier_price') or 999999999)
            sp_old = oldest.get('supplier_price') or 0
            _win_ok, _win_msg = price_window_state()
            suspicious.append({
                'category': oldest.get('_cat') or oldest.get('category', ''),
                'brand': brand, 'full_name': _clean_display(oldest.get('_eff') or oldest.get('full_name', '')),
                'supplier_price': sp_old, 'our_price': apply_markup(sp_old, '', category, rules),
                'reason': (_win_msg if not _win_ok else
                           f"нет сегодняшней цены (последняя {_price_age_days(oldest)} дн. назад)"),
            })
            # Позицию не выбрасываем, пока цена не перешагнула утренний рубеж:
            # пусть в таблице стоит последняя известная цена со своей датой,
            # иначе в прайсе одни пустые ячейки. Покупателю она не уйдёт —
            # бот и витрина берут только подтверждённое сегодня.
            kept = [g for g in group_items if price_kept_for_admin(g.get('updated_at'))]
            if not kept:
                continue
            group_items = kept
        else:
            group_items = fresh
        # A lone quote far below another supplier for the same exact item
        # needs a human check. Do not publish it as the new market minimum.
        positive = sorted((g for g in group_items if (g.get('supplier_price') or 0) > 0),
                          key=lambda g: int(g.get('supplier_price') or 0))
        if len(positive) >= 2:
            low_offer = positive[0]
            low_price = int(low_offer.get('supplier_price') or 0)
            others = [int(offer.get('supplier_price') or 0) for offer in positive
                      if offer.get('supplier') != low_offer.get('supplier')]
            if others and low_price < min(others) * 0.75:
                kept = []
                for offer in group_items:
                    if (offer.get('supplier') == low_offer.get('supplier')
                            and (offer.get('supplier_price') or 0) < min(others) * 0.75):
                        suspicious.append({
                            'category': category, 'brand': brand,
                            'full_name': offer.get('_eff') or offer.get('full_name', ''),
                            'supplier_price': offer.get('supplier_price') or 0,
                            'our_price': apply_markup(offer.get('supplier_price') or 0,
                                                       offer.get('full_name', ''), category, rules),
                            'reason': 'цена ниже другого поставщика более чем на 25% — проверить вручную',
                        })
                    else:
                        kept.append(offer)
                group_items = kept
        lowest = min(group_items, key=lambda x: x.get('supplier_price') or 999999999)
        supplier_price = lowest.get('supplier_price') or 0
        # Имя: каноническое, иначе самое длинное написание (без флагов/страны)
        canon_names = [g['_eff'] for g in group_items if g.get('_eff') != g.get('full_name')]
        full_name = canon_names[0] if canon_names else max(
            (g.get('full_name', '') for g in group_items), key=len)
        # убираем флаги-эмодзи и коды стран из имени для клиента
        full_name = re.sub(r'[\U0001F1E6-\U0001F1FF]{2}', '', full_name)
        full_name = _clean_display(full_name)
        our_price = apply_markup(supplier_price, full_name, category, rules)

        # Ручные правки админа (панель): своя закупка и/или своя наценка
        ov = overrides.get(f"{brand}|{_product_base(full_name, brand)}")
        manual = ''
        if ov:
            if ov.get('buy_price'):
                supplier_price = int(ov['buy_price'])
                manual = 'закупка'
            if ov.get('markup') is not None:
                our_price = supplier_price + int(ov['markup'])
                manual = (manual + '+наценка') if manual else 'наценка'
            elif ov.get('buy_price'):
                our_price = apply_markup(supplier_price, full_name, category, rules)
            our_price = apply_rounding(our_price, rounding_rules) if rounding_rules else our_price

        verdict, reason = _quality_verdict(brand, category, full_name, our_price)
        row = {
            'category': category, 'brand': brand, 'full_name': full_name,
            'supplier_price': supplier_price, 'our_price': our_price,
            'updated_at': lowest.get('updated_at', ''),
            # кто дал лучшую цену и насколько она свежая — для панели админа
            'supplier': ('вручную' if manual == 'закупка' or manual == 'закупка+наценка'
                         else lowest.get('supplier', '')),
            'price_age': _price_age_days(lowest),
            'price_time': _price_local_time(lowest),
            'markup': max(0, (our_price or 0) - (supplier_price or 0)),
            'manual': manual,
            'offers': sorted(
                [{'supplier': g.get('supplier', ''), 'price': g.get('supplier_price') or 0,
                  'age': _price_age_days(g)} for g in group_items],
                key=lambda x: x['price'] or 999999999),
        }
        if not manual and our_price and len({g.get('supplier') for g in group_items}) < 2:
            try:
                import sys
                if '/root/pricebot' not in sys.path:
                    sys.path.insert(0, '/root/pricebot')
                from variant_catalog import normalize_variant, variant_key
                model = _product_base(full_name, brand)
                variant = normalize_variant(category, brand, model, full_name)
                old_price = historical_prices.get(variant_key(variant)) if variant else None
            except Exception as exc:
                logger.warning('[PARSER] history comparison unavailable: %s', exc)
                old_price = None
            if old_price and our_price < old_price * 0.85:
                suspicious.append({**row, 'reason':
                    f'цена упала более чем на 15% относительно истории ({old_price} ₽) '
                    'и не подтверждена вторым поставщиком'})
                continue
        if verdict == "clean":
            clean.append(row)
        else:
            suspicious.append({**row, 'reason': reason})

    # ── Контроль на уровне КАРТОЧКИ товара ───────────────────────────────
    # Внутри одной позиции цены отличаются максимум в разы из-за памяти.
    # Цена сильно ниже медианы = чужой товар или ошибка прайса (флагман за
    # 8 000 ₽). Плюс убираем дубли с одинаковым видимым именем.
    from statistics import median
    cards = defaultdict(list)
    for row in clean:
        cards[(row['brand'], row['category'],
               _product_base(row['full_name'], row['brand']))].append(row)

    filtered, seen_names = [], set()
    for (brand, category, base), rows in cards.items():
        prices = [r['our_price'] for r in rows if r['our_price']]
        med = median(prices) if prices else 0
        for r in rows:
            key = (brand, category, _normalize_group_key(r['full_name']))
            if key in seen_names:                      # дубль отображаемого имени
                continue
            if med and r['our_price'] and len(prices) >= 3 and (
                    r['our_price'] < med * 0.4 or r['our_price'] > med * 3):
                suspicious.append({**r, 'reason':
                    f"цена выпадает из карточки «{base}» "
                    f"({r['our_price']:,}₽ при медиане {int(med):,}₽)".replace(",", " ")})
                continue
            seen_names.add(key)
            filtered.append(r)
    clean = filtered

    clean.sort(key=lambda x: (x['category'], x['brand'], x['full_name']))
    if collect_suspicious:
        suspicious.sort(key=lambda x: (x['reason'], x['full_name']))
        return clean, suspicious
    return clean

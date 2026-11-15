from contextlib import closing
"""
Модуль работы с Google Sheets — чтение прайса и FAQ + запись (для админа).
Кэширование данных в памяти, чтобы не дёргать API на каждый запрос.
"""

import re
import collections
import time
import logging
import math
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from business_hours import customer_window_open
from variant_catalog import get_variants, normalize_variant, variant_key
from case_catalog import case_price
from catalog_engine import catalog_positions
from typing import Optional

import gspread
from google.oauth2.service_account import Credentials

from config import (
    SHEET_ID, GSHEETS_CREDS_FILE, SHEET_PRICES, SHEET_FAQ, CACHE_TTL,
    COL_SECTION, COL_BRAND, COL_PRODUCT, COL_COST, COL_PRICE,
)

logger = logging.getLogger(__name__)

# ─── Google Sheets клиент ─────────────────────────────────
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

_gc: Optional[gspread.Client] = None


def _get_client() -> gspread.Client:
    """Ленивая инициализация клиента Google Sheets."""
    global _gc
    if _gc is None:
        creds = Credentials.from_service_account_file(GSHEETS_CREDS_FILE, scopes=SCOPES)
        _gc = gspread.authorize(creds)
        logger.info("Google Sheets клиент инициализирован")
    return _gc


# ─── Кэш ──────────────────────────────────────────────────
_cache: dict[str, dict] = {}


def _get_cached(key: str):
    """Получить данные из кэша. Возвращает None если кэш устарел."""
    entry = _cache.get(key)
    if entry and (time.time() - entry["ts"]) < CACHE_TTL:
        return entry["data"]
    return None


def _set_cached(key: str, data):
    """Сохранить данные в кэш."""
    _cache[key] = {"data": data, "ts": time.time()}


def invalidate_cache():
    """Принудительно сбросить весь кэш."""
    _cache.clear()
    logger.info("Кэш сброшен")


# ─── Чтение данных ────────────────────────────────────────

def _find_col(headers: list[str], name: str) -> int:
    """Найти индекс столбца по имени заголовка."""
    for i, h in enumerate(headers):
        if h.strip() == name:
            return i
    return -1


def get_catalog_positions() -> list[tuple[str, str, str]]:
    """Stable launch list plus automatically included validated new models."""
    try:
        return catalog_positions(Path(__file__).with_name("launch_catalog.json"))
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.error("Launch catalog unavailable: %s", error)
        return []


def _approved_positions() -> set[tuple[str, str, str]]:
    return set(get_catalog_positions())


def _authorized_price_sources() -> tuple[set[str], set[tuple[str, str]]]:
    """Read price permissions from the source registry; fail closed on error."""
    try:
        with closing(sqlite3.connect('file:/root/sellbuybot/database.db?mode=ro',
                                 uri=True, timeout=2)) as db:
            suppliers = {name.strip() for (name,) in db.execute(
                "SELECT chat_title FROM parser_sources "
                "WHERE is_active = 1 AND source_type IN ('new', 'updated')")
                if name and name.strip()}
            manual = {(brand, position) for brand, position in db.execute(
                "SELECT brand, position FROM price_overrides WHERE buy_price > 0")}
        return suppliers, manual
    except (OSError, sqlite3.Error) as error:
        logger.error('Price source registry unavailable: %s', error)
        return set(), set()


def _recent_retail_prices() -> dict[str, int] | None:
    """Stable reference for each exact variant; None means unsafe to show prices."""
    try:
        with closing(sqlite3.connect('file:/root/sellbuybot/database.db?mode=ro',
                                 uri=True, timeout=2)) as db:
            from price_history import reference_prices
            return reference_prices(db)
    except (OSError, sqlite3.Error) as error:
        logger.error('Retail price history unavailable: %s', error)
        return None


def _fresh_price_rows(data: list[list[str]], now: datetime | None = None,
                      require_customer_window: bool = True) -> list[list[str]]:
    """Expose only fresh supplier quotes from the approved launch assortment."""
    now = now or datetime.now(ZoneInfo("Europe/Moscow"))
    if (require_customer_window and not customer_window_open(now)) or not data:
        return []
    date_col = _find_col(data[0], "Дата цены")
    supplier_col = _find_col(data[0], "Поставщик")
    if date_col < 0 or supplier_col < 0:
        return []  # old sheet schema cannot prove that any quote is current
    required = [COL_SECTION, COL_BRAND, "Позиция", COL_COST, COL_PRICE]
    columns = [_find_col(data[0], name) for name in required]
    product_col = _find_col(data[0], "Товар")
    approved = _approved_positions()
    authorized_suppliers, manual_prices = _authorized_price_sources()
    historical_prices = _recent_retail_prices()
    if -1 in columns or not approved or not authorized_suppliers or historical_prices is None:
        return []
    rows = []
    for row in data[1:]:
        if date_col >= len(row) or supplier_col >= len(row) or any(col >= len(row) for col in columns):
            continue
        supplier = row[supplier_col].strip()
        if supplier not in authorized_suppliers and not (
                supplier == 'вручную' and
                (row[columns[1]].strip(), row[columns[2]].strip()) in manual_prices):
            continue
        if tuple(row[col].strip() for col in columns[:3]) not in approved:
            continue
        if product_col >= 0 and product_col < len(row):
            if _samsung_s26_key(row[columns[2]], row[product_col]) is None:
                continue
            category, brand, model = (row[col].strip() for col in columns[:3])
            variant = normalize_variant(category, brand, model, row[product_col])
            if variant is None or variant not in get_variants(category, brand, model):
                continue
        else:
            continue
        try:
            cost = int(float(row[columns[3]].replace(" ", "").replace(",", ".")))
            price = int(float(row[columns[4]].replace(" ", "").replace(",", ".")))
            if cost <= 0 or price <= cost:
                continue
        except (ValueError, TypeError):
            continue
        previous = historical_prices.get(variant_key(variant))
        if supplier != 'вручную' and previous and price < previous * 0.85:
            logger.warning('Blocked unconfirmed price drop: %s %s -> %s',
                           variant, previous, price)
            continue
        try:
            stamp = datetime.fromisoformat(row[date_col])
            if stamp.tzinfo is None:
                continue
            stamp = stamp.astimezone(now.tzinfo)
            age = (now - stamp).total_seconds()
            # A verified supplier quote is valid only for its Moscow calendar day.
            # The 09:00 clearing job removes it from the sheet the next morning.
            if stamp.date() == now.date() and age >= 0:
                rows.append(row)
        except (ValueError, TypeError):
            continue
    # One supplier may list the same Samsung colour in English and Russian.
    # Keep the cheapest confirmed offer instead of showing duplicate variants.
    if product_col >= 0:
        unique = {}
        for row in rows:
            name = _samsung_s26_key(row[columns[2]], row[product_col])
            key = (tuple(row[col].strip() for col in columns[:3]), name.casefold())
            old = unique.get(key)
            if old is None or float(row[columns[3]].replace(" ", "").replace(",", ".")) < float(old[columns[3]].replace(" ", "").replace(",", ".")):
                unique[key] = row
        rows = list(unique.values())
    return [data[0], *rows] if rows else []


def _samsung_s26_key(position: str, name: str) -> str | None:
    """Check known S26 configurations and merge supplier colour aliases."""
    position = position.strip()
    name = name.strip()
    models = {
        "Galaxy S26": ({256, 512}, {"Black", "White", "Cobalt Violet", "Sky Blue", "Silver Shadow", "Pink Gold"}),
        "Galaxy S26 Plus": ({256, 512}, {"Black", "White", "Cobalt Violet", "Sky Blue", "Silver Shadow", "Pink Gold"}),
        "Galaxy S26 Ultra": ({256, 512, 1024}, {"Black", "White", "Cobalt Violet", "Sky Blue", "Silver Shadow", "Pink Gold"}),
        "Galaxy S26 FE": ({128, 256, 512}, {"Blueberry", "Graphite", "Pistachio"}),
    }
    if position not in models:
        return name
    match = re.fullmatch(r"Galaxy S26(?: Plus| Ultra| FE)?(?: 5G)?\s+(\d+)/(1TB|\d+(?:GB)?)\s+(.+)", name, re.I)
    if not match:
        return None
    ram = int(match[1])
    storage = 1024 if match[2].upper() == '1TB' else int(re.sub(r'(?i)GB$', '', match[2]))
    colour = match[3].strip()
    allowed_storage, allowed_colours = models[position]
    if storage not in allowed_storage or ram != (8 if position.endswith("FE") else 16 if position.endswith("Ultra") and storage == 1024 else 12):
        return None
    aliases = {
        "чёрный": "Black", "черный": "Black", "белый": "White",
        "голубой": "Sky Blue", "blue": "Sky Blue",
        "фиолетовый": "Cobalt Violet", "violet": "Cobalt Violet",
        "silver": "Silver Shadow",
    }
    colour = aliases.get(colour.casefold(), colour)
    if colour not in allowed_colours:
        return None
    return f"{position} {ram}/{storage}GB {colour}".casefold()


def get_price_data() -> list[list[str]]:
    """
    Получить все данные из листа PriceBot.
    Возвращает список строк (включая заголовок).
    """
    cached = _get_cached("price_data")
    if cached is not None:
        return _fresh_price_rows(cached)

    try:
        gc = _get_client()
        ws = gc.open_by_key(SHEET_ID).worksheet(SHEET_PRICES)
        data = ws.get_all_values()
        _set_cached("price_data", data)
        logger.info(f"Прайс загружен: {len(data) - 1} товаров")
        return _fresh_price_rows(data)
    except Exception as e:
        logger.error(f"Ошибка чтения прайса: {e}")
        entry = _cache.get("price_data")
        if entry:
            return _fresh_price_rows(entry["data"])
        return []


def get_faq_data() -> list[list[str]]:
    """Получить все данные из листа FAQ."""
    cached = _get_cached("faq_data")
    if cached is not None:
        return cached

    try:
        gc = _get_client()
        ws = gc.open_by_key(SHEET_ID).worksheet(SHEET_FAQ)
        data = ws.get_all_values()
        _set_cached("faq_data", data)
        logger.info(f"FAQ загружен: {len(data) - 1} вопросов")
        return data
    except Exception as e:
        logger.error(f"Ошибка чтения FAQ: {e}")
        entry = _cache.get("faq_data")
        if entry:
            return entry["data"]
        return []


# ─── Клиентская бизнес-логика ─────────────────────────────

def get_categories() -> list[str]:
    """The chosen models stay in the menu even without a fresh quote."""
    return list(dict.fromkeys(category for category, _, _ in get_catalog_positions()))


def get_brands_by_category(category: str) -> list[str]:
    """Brands in the chosen assortment, whether or not they have prices."""
    brands = list(dict.fromkeys(brand for cat, brand, _ in get_catalog_positions() if cat == category))
    if category == 'Телефоны' and 'Xiaomi' in brands:
        brands.extend(['POCO', 'Redmi'])
    return brands


def _storage_gb(name: str) -> int:
    """Объём памяти из названия в ГБ (для сортировки): 256GB→256, 1TB→1024, 2TB→2048.
    Нет памяти → 0 (такие идут первыми)."""
    m = re.search(r'(\d+)\s*TB', name, re.IGNORECASE)
    if m:
        return int(m.group(1)) * 1024
    m = re.search(r'(\d+)\s*GB', name, re.IGNORECASE)
    if m:
        return int(m.group(1))
    return 0


def _fmt_price(raw: str) -> str:
    try:
        n = int(float(raw.replace(" ", "").replace(",", ".")))
        return f"{n:,}".replace(",", " ")
    except (ValueError, TypeError):
        return raw


def get_prices(category: str, brand: str) -> list[str]:
    """Список товаров с ценами для категории + бренда, отсортированный по памяти
    (от меньшей к большей) — визуально сгруппировано по объёму."""
    data = get_price_data()
    if not data:
        return []

    col_r = _find_col(data[0], COL_SECTION)
    col_b = _find_col(data[0], COL_BRAND)
    col_t = _find_col(data[0], COL_PRODUCT)
    col_p = _find_col(data[0], COL_PRICE)
    if -1 in (col_r, col_b, col_t, col_p):
        return []

    rows = []
    for row in data[1:]:
        if (col_r < len(row) and col_b < len(row)
                and col_t < len(row) and col_p < len(row)):
            if row[col_r].strip() == category and row[col_b].strip() == brand:
                name = row[col_t].strip()
                rows.append((_extract_model_line(name).lower(), _storage_gb(name), name,
                             _fmt_price(row[col_p].strip())))
    # порядок: линейка модели → память (по возрастанию) → полное имя
    rows.sort(key=lambda x: (x[0], x[1], x[2]))
    return [f"▪️ {name} — {price} руб." for _, _, name, price in rows]


def _extract_model_line(product_name: str) -> str:
    """
    Извлечь линейку модели из названия товара.
    'iPhone 16 Pro Max 256GB eSIM EU' → 'iPhone 16 Pro Max'
    'Galaxy S25 Ultra 512GB' → 'Galaxy S25 Ultra'
    'AirPods Pro 2' → 'AirPods Pro 2'
    'PlayStation VR2 с игрой Horizon' → 'PlayStation VR2'
    """
    import re
    name = product_name.strip()

    # ГЛАВНОЕ: парсер отдаёт имена в виде «Продукт · цвет · размер».
    # Позиция (карточка) — это то, что ДО первого «·»; всё после — варианты,
    # они показываются внутри карточки, а не отдельными кнопками меню.
    if '\u00b7' in name:
        head = name.split('\u00b7')[0].strip(' -–—/,')
        if head:
            return head

    # Убираем memory/storage: 128GB, 256GB, 512GB, 1TB, 2TB
    name = re.sub(r'\b\d+\s*[GTgt][Bb]\b', '', name)
    # Убираем SIM тип: eSIM, Nano SIM, Dual SIM, nano
    name = re.sub(r'\b[eе]?SIM\b', '', name, flags=re.IGNORECASE)
    name = re.sub(r'\bNano\b', '', name, flags=re.IGNORECASE)
    name = re.sub(r'\bDual\b', '', name, flags=re.IGNORECASE)
    # Убираем регионы: EU, US, CN, RU, IN, HK и флаги
    name = re.sub(r'\b(EU|US|CN|RU|IN|HK|JP|KR|UAE|SA|Global|Индия|Европа|Китай|ОАЭ)\b', '', name, flags=re.IGNORECASE)
    name = re.sub(r'[\U0001F1E6-\U0001F1FF]{2}', '', name)
    # Убираем цвета (в т.ч. новые Apple и двухсловные — иначе «iPhone 17 Lavender» станет «моделью»)
    colors = (r'\b(Black|White|Blue|Red|Green|Pink|Gold|Silver|Gray|Grey|Purple|Orange|'
              r'Yellow|Titanium|Natural|Desert|Teal|Midnight|Starlight|Ultramarine|'
              r'Lavender|Sage|Mist|Cosmic|Cloud|Coral|Graphite|Jet|Sierra|Alpine|Cream|'
              r'Slate|Aluminum|Space|Deep|Sky|Light|Amp|Whitestone|Ivory|Moss|Aqua)\b')
    name = re.sub(colors, '', name, flags=re.IGNORECASE)
    # Русские цвета
    colors_ru = r'\b(черн[а-я]*|бел[а-я]*|син[а-я]*|красн[а-я]*|зелен[а-я]*|розов[а-я]*|золот[а-я]*|серебр[а-я]*|сер[а-я]*|фиолетов[а-я]*|голуб[а-я]*|титанов[а-я]*)\b'
    name = re.sub(colors_ru, '', name, flags=re.IGNORECASE)
    # Убираем "с игрой ...", "с зарядкой..." и т.п.
    name = re.sub(r'\s+с\s+\S+.*$', '', name)
    # Чистим мусор
    name = re.sub(r'[/|,\-–]+\s*$', '', name)
    name = re.sub(r'\s+', ' ', name).strip()

    return name if name else product_name.strip()


COL_POSITION = "Позиция"


def _position_of(data, row, col_t) -> str:
    """Карточка товара. Приоритет — колонка «Позиция» из парсера (там уже
    вычислена модель без цвета/памяти); если её нет — старая эвристика."""
    col_pos = _find_col(data[0], COL_POSITION)
    if col_pos != -1 and col_pos < len(row):
        v = row[col_pos].strip()
        if v:
            return v
    return _extract_model_line(row[col_t].strip())


def get_models_by_brand(category: str, brand: str) -> list[str]:
    """
    Получить уникальные модели/линейки для бренда в категории.
    Например для Apple в Телефонах: ['iPhone 16', 'iPhone 16 Pro', 'iPhone 16 Pro Max', ...]
    """
    if category == 'Телефоны' and brand in ('Xiaomi', 'POCO', 'Redmi'):
        return [model for cat, maker, model in get_catalog_positions()
                if cat == category and maker == 'Xiaomi'
                and (model.startswith('Poco ') if brand == 'POCO' else
                     model.startswith('Redmi ') if brand == 'Redmi' else
                     not model.startswith(('Poco ', 'Redmi ')))]
    return [model for cat, maker, model in get_catalog_positions()
            if cat == category and maker == brand]


def get_prices_by_model(category: str, brand: str, model: str) -> list[str]:
    if category == 'Чехлы':
        if not customer_window_open():
            return []
        return [f"▪️ {name} — {_fmt_price(str(price))} руб."
                for name in get_variants(category, brand, model)
                if (price := case_price(brand, model, name)) is not None]
    """
    Получить товары с ценами, отфильтрованные по модели.
    Модель ищется как подстрока в названии товара.
    """
    data = get_price_data()
    if not data:
        return []

    col_r = _find_col(data[0], COL_SECTION)
    col_b = _find_col(data[0], COL_BRAND)
    col_t = _find_col(data[0], COL_PRODUCT)
    col_p = _find_col(data[0], COL_PRICE)
    if -1 in (col_r, col_b, col_t, col_p):
        return []

    model_lower = model.lower()
    rows = []
    for row in data[1:]:
        if (col_r < len(row) and col_b < len(row)
                and col_t < len(row) and col_p < len(row)):
            if (row[col_r].strip() == category
                    and row[col_b].strip() == brand
                    and _position_of(data, row, col_t).lower() == model_lower):
                name = row[col_t].strip()
                rows.append((_storage_gb(name), name, _fmt_price(row[col_p].strip())))
    rows.sort(key=lambda x: (x[0], x[1]))   # память по возрастанию → визуально сгруппировано
    return [f"▪️ {name} — {price} руб." for _, name, price in rows]


def get_variant_price(category: str, brand: str, model: str, variant: str) -> int | None:
    """Fresh price for exactly one validated configuration; never a model minimum."""
    if category == 'Чехлы':
        return case_price(brand, model, variant) if customer_window_open() else None
    data = get_price_data()
    if not data:
        return None
    cols = [_find_col(data[0], name) for name in (COL_SECTION, COL_BRAND, COL_POSITION, COL_PRODUCT, COL_PRICE)]
    if -1 in cols:
        return None
    prices = []
    for row in data[1:]:
        if any(col >= len(row) for col in cols):
            continue
        if [row[col].strip() for col in cols[:3]] != [category, brand, model]:
            continue
        if normalize_variant(category, brand, model, row[cols[3]]) != variant:
            continue
        try:
            prices.append(int(float(row[cols[4]].replace(' ', '').replace(',', '.'))))
        except (ValueError, TypeError):
            continue
    return min(prices) if prices else None


def search_products(query: str, limit: int = 50) -> str:
    """Поиск товаров по свободному тексту (для Gemini)."""
    data = get_price_data()
    if not data:
        return "(товары не найдены)"

    col_r = _find_col(data[0], COL_SECTION)
    col_b = _find_col(data[0], COL_BRAND)
    col_t = _find_col(data[0], COL_PRODUCT)
    col_p = _find_col(data[0], COL_PRICE)
    if -1 in (col_r, col_b, col_t, col_p):
        return "(товары не найдены)"

    search = query.lower()
    results = []

    for row in data[1:]:
        if col_r < len(row) and col_b < len(row) and col_t < len(row) and col_p < len(row):
            combined = f"{row[col_r]} {row[col_b]} {row[col_t]}".lower()
            if search in combined:
                results.append(f"{row[col_r]} | {row[col_b]} | {row[col_t]} | {row[col_p]} руб.")
                if len(results) >= limit:
                    break

    if not results:
        words = [w for w in search.split() if len(w) > 2]
        for row in data[1:]:
            if col_r < len(row) and col_b < len(row) and col_t < len(row) and col_p < len(row):
                combined = f"{row[col_r]} {row[col_b]} {row[col_t]}".lower()
                if any(w in combined for w in words):
                    results.append(f"{row[col_r]} | {row[col_b]} | {row[col_t]} | {row[col_p]} руб.")
                    if len(results) >= limit:
                        break

    return "\n".join(results) if results else "(товары не найдены)"


def get_faq_questions() -> list[str]:
    """Получить список вопросов FAQ."""
    data = get_faq_data()
    if not data:
        return []
    return [row[0].strip() for row in data[1:] if row and row[0].strip()]


def get_faq_answer(question: str) -> Optional[str]:
    """Получить ответ FAQ по вопросу."""
    data = get_faq_data()
    for row in data[1:]:
        if row and len(row) >= 2 and row[0].strip() == question:
            return row[1].strip()
    return None


def get_faq_text() -> str:
    """Получить весь FAQ в текстовом виде (для промпта Gemini)."""
    data = get_faq_data()
    lines = []
    for row in data[1:]:
        if row and len(row) >= 2 and row[0].strip() and row[1].strip():
            lines.append(f"В: {row[0].strip()}\nО: {row[1].strip()}")
    return "\n\n".join(lines)


def search_for_user(query: str, limit: int = 20) -> list[str]:
    """
    Поиск товаров по свободному тексту — для клиента.
    Возвращает список строк "▪️ Товар — Цена руб." или пустой список.
    Сначала точное совпадение, потом пословный поиск.
    """
    data = get_price_data()
    if not data:
        return []

    col_r = _find_col(data[0], COL_SECTION)
    col_b = _find_col(data[0], COL_BRAND)
    col_t = _find_col(data[0], COL_PRODUCT)
    col_p = _find_col(data[0], COL_PRICE)
    if -1 in (col_r, col_b, col_t, col_p):
        return []

    search = query.lower().strip()
    if len(search) < 2:
        return []

    results = []
    seen = set()

    def _fmt_price(raw: str) -> str:
        try:
            n = int(float(raw.replace(" ", "").replace(",", ".")))
            return f"{n:,}".replace(",", " ")
        except (ValueError, TypeError):
            return raw

    def _add_row(row):
        key = (row[col_b].strip(), row[col_t].strip())
        if key in seen:
            return
        seen.add(key)
        price = _fmt_price(row[col_p].strip())
        results.append(f"▪️ {row[col_b].strip()} {row[col_t].strip()} — {price} руб.")

    # 1. Точное совпадение (вся фраза целиком)
    for row in data[1:]:
        if col_r < len(row) and col_b < len(row) and col_t < len(row) and col_p < len(row):
            combined = f"{row[col_r]} {row[col_b]} {row[col_t]}".lower()
            if search in combined:
                _add_row(row)
                if len(results) >= limit:
                    break

    # 2. Пословный поиск (если точного мало)
    if len(results) < 5:
        words = [w for w in search.split() if len(w) > 2]
        if words:
            for row in data[1:]:
                if col_r < len(row) and col_b < len(row) and col_t < len(row) and col_p < len(row):
                    combined = f"{row[col_r]} {row[col_b]} {row[col_t]}".lower()
                    if all(w in combined for w in words):
                        _add_row(row)
                        if len(results) >= limit:
                            break

    # 3. Частичный пословный (хотя бы одно слово)
    if not results:
        words = [w for w in search.split() if len(w) > 2]
        if words:
            for row in data[1:]:
                if col_r < len(row) and col_b < len(row) and col_t < len(row) and col_p < len(row):
                    combined = f"{row[col_r]} {row[col_b]} {row[col_t]}".lower()
                    if any(w in combined for w in words):
                        _add_row(row)
                        if len(results) >= limit:
                            break

    return results


# ─── Админская часть — запись в таблицу ───────────────────

def get_product_count() -> dict:
    """Статистика: кол-во товаров, категорий, брендов."""
    data = get_price_data()
    if not data or len(data) <= 1:
        return {"total": 0, "categories": 0, "brands": 0}

    col_r = _find_col(data[0], COL_SECTION)
    col_b = _find_col(data[0], COL_BRAND)

    cats = set()
    brands = set()
    total = 0
    for row in data[1:]:
        if col_r < len(row) and row[col_r].strip():
            cats.add(row[col_r].strip())
        if col_b < len(row) and row[col_b].strip():
            brands.add(row[col_b].strip())
        total += 1

    return {"total": total, "categories": len(cats), "brands": len(brands)}


def write_products_to_sheet(products: list[dict]) -> tuple[bool, str]:
    """
    Записать товары в лист PriceBot.
    Каждый товар: {section, brand, product, cost, price}
    Добавляет к существующим данным (не перезаписывает).
    """
    if not products:
        return False, "Нет товаров для записи"

    try:
        gc = _get_client()
        ws = gc.open_by_key(SHEET_ID).worksheet(SHEET_PRICES)

        # Получаем текущие данные
        existing = ws.get_all_values()

        # Проверяем/создаём заголовки
        if not existing or not existing[0]:
            ws.update("A1", [[COL_SECTION, COL_BRAND, COL_PRODUCT, COL_COST, COL_PRICE]])
            next_row = 2
        else:
            next_row = len(existing) + 1

        # Формируем строки
        rows = []
        for p in products:
            rows.append([
                p.get("section", ""),
                p.get("brand", ""),
                p.get("product", ""),
                p.get("cost", 0),
                p.get("price", 0),
            ])

        # Записываем
        cell_range = f"A{next_row}"
        ws.update(cell_range, rows, value_input_option="RAW")

        invalidate_cache()
        return True, f"✅ Добавлено {len(rows)} товаров (строки {next_row}–{next_row + len(rows) - 1})"

    except Exception as e:
        logger.error(f"Ошибка записи в таблицу: {e}")
        return False, f"❌ Ошибка: {e}"


def overwrite_products_to_sheet(products: list[dict]) -> tuple[bool, str]:
    """
    Полностью перезаписать лист PriceBot новыми данными.
    """
    if not products:
        return False, "Нет товаров для записи"

    try:
        gc = _get_client()
        ws = gc.open_by_key(SHEET_ID).worksheet(SHEET_PRICES)

        # Очищаем
        ws.clear()

        # Заголовки + данные
        headers = [[COL_SECTION, COL_BRAND, COL_PRODUCT, COL_COST, COL_PRICE]]
        rows = []
        for p in products:
            rows.append([
                p.get("section", ""),
                p.get("brand", ""),
                p.get("product", ""),
                p.get("cost", 0),
                p.get("price", 0),
            ])

        ws.update("A1", headers + rows, value_input_option="RAW")

        invalidate_cache()
        return True, f"✅ Записано {len(rows)} товаров"

    except Exception as e:
        logger.error(f"Ошибка перезаписи: {e}")
        return False, f"❌ Ошибка: {e}"


def clear_price_sheet() -> tuple[bool, str]:
    """Очистить лист PriceBot (оставить заголовки)."""
    try:
        gc = _get_client()
        ws = gc.open_by_key(SHEET_ID).worksheet(SHEET_PRICES)
        ws.clear()
        ws.update("A1", [[COL_SECTION, COL_BRAND, COL_PRODUCT, COL_COST, COL_PRICE]])
        invalidate_cache()
        return True, "✅ Прайс-лист очищен"
    except Exception as e:
        logger.error(f"Ошибка очистки: {e}")
        return False, f"❌ Ошибка: {e}"



# ─── Эмодзи: тип товара и цвет ────────────────────────────────

CAT_EMOJI = {
    "Телефоны": "📱", "Планшеты": "📲", "Ноутбуки": "💻", "Компьютеры": "🖥",
    "Наушники": "🎧", "Умные очки": "🕶", "Умные колонки": "🔊", "Умный дом": "🏠",
    "Пылесосы": "🧹", "Аксессуары": "🔌", "Часы": "⌚", "Телевизоры": "📺",
    "Мониторы": "🖥", "Акустика": "🔊", "Фототехника": "📷", "Дроны": "🚁",
    "Консоли": "🎮", "Периферия": "⌨", "Видеокарты": "🎛", "Процессоры": "⚙",
    "Красота": "💇", "Климатическая техника": "🌬", "Бытовая техника": "🍳",
    "Игрушки": "🧸", "LEGO": "🧱", "VR": "🥽", "Игры": "🎮", "Остальное": "📦",
}

# порядок важен: сначала составные/специфичные оттенки
COLOR_EMOJI = [
    (r"rose\s*gold|розов\w*\s*золот", "🌸"),
    (r"\bpink\b|розов|\bpeach\b|персиков|\bcoral\b|\bkylie\b", "🌸"),
    (r"\bgold\b|золот|\bcurry\b|\byellow\b|жёлт|желт|\bsunflower\b", "🟡"),
    (r"\borange\b|оранж|\bamber\b|\bsandstone\b|\bsanstone\b|\bfox\b", "🟠"),
    (r"\bred\b|красн|\bruby\b|\bmerlot\b|\bcrimson\b|\bscarlet\b", "🔴"),
    (r"\bgreen\b|зелён|зелен|мятн|бирюзов|\bturquoise\b|\bmint\b|\bsage\b|\bjade\b|\bmint\b|\bmoss\b|\bracing\b|\bolive\b", "🟢"),
    (r"\bblue\b|син|голуб|\bsapphire\b|\bindigo\b|\bnavy\b|\bteal\b|\bcosmic\b|"
     r"\baqua\b|\bsky\b|\bultramarine\b|\batlantic\b|\bdenim\b", "🔵"),
    (r"\bpurple\b|фиолет|лилов|сирен|\blavender\b|\bviolet\b|\bamethyst\b|\blilac\b|"
     r"\bplum\b|\bblackberry\b", "🟣"),
    (r"\bbrown\b|коричн|\bmahogany\b|\bchestnut\b|\bcopper\b|\bcooper\b|\btaupe\b|\btan\b|\bdesert\b|\bsaddle\b|"
     r"\bcaramel\b|\bbedrock\b|\bsmoke\b|\bwood\b|\bwarm\b", "🟤"),
    (r"\bblack\b|чёрн|черн|\bmidnight\b|\bgraphite\b|\bobsidian\b|\bonyx\b|"
     r"\bspace\b|\beverest\b|\bslate\b|\bshiny\b|\bmatte\b", "⚫"),
    (r"\bwhite\b|бел|\bsilver\b|серебр|\bstarlight\b|\bnatural\b|\bclear\b|"
     r"\bfrost\b|\blinen\b|\bmoonstone\b|\bivory\b|\bcream\b|\btitanium\b|"
     r"\bgrey\b|\bgray\b|сер\w*|\balpine\b|\bglacier\b|\bcloud\b|\bmist\b", "⚪"),
]


def _color_emoji(name: str) -> str:
    low = (name or "").lower()
    for pat, emo in COLOR_EMOJI:
        if re.search(pat, low):
            return emo
    return "▫️"


# ─── Карточка позиции (формат интернет-магазина) ──────────────

_PHOTOS_CACHE = {"ts": 0.0, "data": {}}


def _photos_map() -> dict:
    """{'бренд|позиция|цвет': url} — фото, загруженные админом в панели."""
    import time as _t, json as _j, sqlite3
    if _t.time() - _PHOTOS_CACHE["ts"] < 120:
        return _PHOTOS_CACHE["data"]
    out = {}
    try:
        con = sqlite3.connect("file:/root/sellbuybot/database.db?mode=ro", uri=True, timeout=3)
        for b, pos, col, fn in con.execute(
                "SELECT brand, position, color, filename FROM product_photos"):
            out[f"{b}|{pos}|{col or ''}"] = "https://sellbuybot.dieza.net/photos/" + fn
        con.close()
    except Exception:
        pass
    _PHOTOS_CACHE["ts"] = _t.time()
    _PHOTOS_CACHE["data"] = out
    return out


_STOP_WORDS = {'with', 'to', 'for', 'and', 'the', 'от', 'для', 'с', 'и', 'в',
               'bluetooth', 'гарнитура', 'наушники', 'беспроводные', 'смарт',
               'headphones', 'earbuds', 'b&w', 'gen', 'high-speed', 'наушник',
               'apple', 'samsung', 'xiaomi', 'huawei', 'dyson', 'meta', 'sony',
               'оригинал', 'original', 'new', 'новый'}



_COLOR_WORDS = (r'black|white|blue|silver|gold|grey|gray|green|red|pink|purple|orange|'
                r'yellow|navy|midnight|starlight|graphite|natural|desert|teal|tan|beige|'
                r'chestnut|copper|cooper|coral|taupe|moss|violet|plum|sand|stone|amber|'
                r'ruby|sapphire|jade|ivory|cream|aurora|prussian|lavender|mint|olive|'
                r'burgundy|forest|glacier|cloud|mist|sky|deep|shiny|matte|clear|smoke|'
                r'чёрн\w*|черн\w*|бел\w*|син\w*|красн\w*|зелён\w*|зелен\w*|розов\w*|'
                r'золот\w*|серебр\w*|сер\w*|фиолетов\w*|голуб\w*|бирюзов\w*|лилов\w*')


def _extract_color(tail: str) -> tuple[str, str]:
    """Из длинного хвоста достаёт ЦВЕТ (для группировки и фото), остальное —
    описание товара. «Аккумулятор Benks ArmorGo Black» → («Black», «Аккумулятор Benks ArmorGo»)."""
    words = tail.split()
    idx = None
    for i, w in enumerate(words):
        if re.fullmatch(_COLOR_WORDS, w, re.I):
            idx = i
            break
    if idx is None:
        return (tail, "")
    color = " ".join(words[idx:])
    rest = " ".join(words[:idx])
    return (color.strip(), rest.strip())

def _split_variant(position: str, full_name: str) -> tuple[str, str]:
    """Вариант → (группа, характеристики).

    Вариант считается как РАЗНОСТЬ СЛОВ между полным именем и позицией:
    имя не всегда начинается с позиции (слова переставлены при нормализации),
    поэтому «обрезать префикс» не работает. Группа — визуальный признак
    (цвет/исполнение), на неё вешается фото; характеристики — измеримое
    (память, SIM, связь, размер, мощность, ёмкость, длина).
    """
    def toks(t):
        t = re.sub(r"\s*/\s*", " / ", (t or "").strip())
        return [w for w in re.split(r"[\s·,()]+", t) if w]

    pos_left = collections.Counter(w.lower() for w in toks(position))
    rest = []
    for w in toks(full_name):
        lw = w.lower()
        if pos_left.get(lw):
            pos_left[lw] -= 1
            continue
        if lw in _STOP_WORDS:
            continue
        rest.append(w)
    tail = re.sub(r"\s*/\s*", " / ", " ".join(rest)).strip(" ·-—,/")
    if not tail:
        return ("", "")

    specs = []

    def take(pattern, fmt=None):
        nonlocal tail
        m = re.search(pattern, tail, re.I)
        if m:
            val = m.group(0).strip()
            specs.append(fmt(val) if fmt else re.sub(r"\s+", "", val))
            tail = tail[:m.start()] + " " + tail[m.end():]
            return True
        return False

    take(r"\b\d+\s*/\s*\d+\s*[GT]B\b|\b\d+\s*[GT]B\b")
    take(r"\bSIM\s*\+\s*e[- ]?SIM\b|\be[- ]?SIM\s*\+\s*SIM\b|"
         r"\b2\s*SIM\b|\bDual\s*SIM\b|\be[- ]?SIM\b|\bNano[- ]?SIM\b|\bSIM\b",
         lambda v: ("SIM + eSIM" if "+" in v else
                    ("2 SIM" if re.search(r"2|dual", v, re.I) else
                     ("eSIM" if re.search(r"e[- ]?sim", v, re.I) else "SIM"))))
    take(r"\bWi-?Fi\s*\+\s*Cellular\b|\bCellular\b|\bWi-?Fi\b|\bLTE\b|\b5G\b")
    take(r"\b\d{2,3}\s*(?:мм|mm)\b", lambda v: re.sub(r"\s*(мм|mm)$", " мм", v.strip()))
    take(r"\b\d{2,3}\s*[WwВт]{1,2}\b", lambda v: re.sub(r"\s+", "", v).upper())
    take(r"\bSnapdragon\b|\bExynos\b", lambda v: v.capitalize())
    take(r"\b\d{3,6}\s*mAh\b")
    take(r"\b\d+(?:[.,]\d+)?\s*(?:m|м)\b(?!\w)")
    take(r"\b(?:milanese|sport|link|alpine|trail|ocean|solo|braided|modern|leather|"
         r"nylon|woven|magnetic)\s*(?:loop|band|bracelet|buckle)?\b",
         lambda v: " ".join(w.capitalize() for w in v.split()))
    take(r"\b(?:GPS\s*\+\s*Cellular|GPS)\b")
    take(r"\b(?:S|M|L|XL)\s*/\s*(?:S|M|L|XL)\b")

    if "/" in tail:
        head, rest = tail.split("/", 1)
        rest = rest.strip(" ·")
        if rest:
            specs.insert(0, rest)
        tail = head
    tail = re.sub(r"\s+", " ", tail).strip(" ·-—,/")
    if len(tail) > 22:                      # длинный хвост: вычленяем цвет
        color, rest = _extract_color(tail)
        if rest:
            specs.insert(0, rest)
        tail = color
    return (tail, " · ".join([x for x in specs if x]))


def build_position_card(category: str, brand: str, position: str) -> tuple[str, str]:
    """(photo_url, html_text) — карточка товара как в интернет-магазине:
    заголовок, цена «от», варианты сгруппированы по цвету и разделены пустой строкой."""
    import html as _html
    if (category, brand, position) not in _approved_positions():
        return ("", "")
    data = get_price_data()
    if not data:
        return ("", f"🛍 <b>{_html.escape(position)}</b>\n\nЦена сейчас не подтверждена. Нажмите «Узнать цену», и менеджер проверит наличие и стоимость.")
    col_r = _find_col(data[0], COL_SECTION)
    col_b = _find_col(data[0], COL_BRAND)
    col_t = _find_col(data[0], COL_PRODUCT)
    col_p = _find_col(data[0], COL_PRICE)
    if -1 in (col_r, col_b, col_t, col_p):
        return ("", "")

    rows = []
    for row in data[1:]:
        if col_p >= len(row):
            continue
        if (row[col_r].strip() == category and row[col_b].strip() == brand
                and _position_of(data, row, col_t).lower() == position.lower()):
            name = row[col_t].strip()
            price_raw = row[col_p].strip()
            try:
                price = int(re.sub(r"[^\d]", "", price_raw) or 0)
            except ValueError:
                price = 0
            rows.append((name, price))
    if not rows:
        return ("", f"🛍 <b>{_html.escape(position)}</b>\n\nЦена сейчас не подтверждена. Нажмите «Узнать цену», и менеджер проверит наличие и стоимость.")

    groups = {}
    best = {}
    for name, price in rows:
        color, spec = _split_variant(position, name)
        key = (color or "—", spec)
        if key not in best or price < best[key][0]:
            best[key] = (price, name)      # один товар — одна (минимальная) цена
    for (color, spec), (price, name) in best.items():
        groups.setdefault(color, []).append((spec, price, name))

    prices = [p for _, p in rows if p]
    lo = min(prices) if prices else 0
    e = _html.escape
    out = [f"{CAT_EMOJI.get(category, '🛍')} <b>{e(position)}</b>"]
    out.append(f"<i>{e(category)}</i>" if brand.lower() == category.lower()
               else f"<i>{e(category)}</i> · {e(brand)}")
    out.append("")
    if lo:
        out.append(f"💰 <b>от {lo:,} ₽</b>".replace(",", " "))
        out.append("")

    for color in sorted(groups):
        items = sorted(groups[color], key=lambda x: (_storage_gb(x[2]), x[1]))
        if color and color != "—":
            out.append(f"{_color_emoji(color)} <b>{e(color)}</b>")
        for spec, price, _n in items:
            # полное имя моноширинным — в Telegram копируется одним тапом
            out.append(f"<b>{e(_n)}</b> — {price:,} ₽".replace(",", " "))
        out.append("")

    photos = _photos_map()
    url = ""
    for color in list(groups) + [""]:
        url = photos.get(f"{brand}|{position}|{color}") or photos.get(f"{brand}|{position}|")
        if url:
            break
    return (url or "", "\n".join(out).strip())


def find_position(text: str):
    """(категория, бренд, позиция) по точному имени позиции — из любого места,
    без опоры на состояние диалога (оно теряется при рестарте бота)."""
    q = (text or "").strip().lower()
    if not q:
        return None
    for position in get_catalog_positions():
        if position[2].lower() == q:
            return position
    return None

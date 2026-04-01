# ===== MAIN.PY =====
import asyncio
import hashlib
import logging
import re
from datetime import datetime, timedelta, time as dt_time
from pyrogram import Client, filters
from pyrogram.types import Message as PyroMessage
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from config import API_ID, API_HASH, BOT_TOKEN, MONITOR_CHATS, ADMIN_ID, AUTOPOST_MIN_INTERVAL, PREDEFINED_CHATS, PARSER_SOURCE_CHATS
from dictionaries import (
    BRANDS as DICT_BRANDS,
    SPAM_MARKERS, WTB_MARKERS, WTS_MARKERS, SERVICE_MARKERS,
    IPHONE_NAKED_PATTERNS, SAMSUNG_NAKED_PATTERNS,
    APPLE_WATCH_NAKED_PATTERNS, MACBOOK_NAKED_PATTERNS,
    DYSON_NAKED_PATTERNS, GARMIN_NAKED_PATTERNS,
    STORAGE as DICT_STORAGE, COLORS as DICT_COLORS, CONNECTIVITY as DICT_CONNECTIVITY,
)
from database import (
    init_db, cleanup_old_data,
    get_radar_settings, get_autoreply_settings,
    save_listing, get_listing, is_blacklisted,
    get_categories_tree, build_breadcrumbs,
    match_pricelist, get_templates,
    get_all_radar_users,
    get_autopost_users, get_pricelist, update_autopost_last_sent,
    update_listing_type,
    save_admin_log,
    get_filter_presets_by_ids,
    get_active_rules_with_data,
    init_parser_tables, is_parser_source,
    get_parser_message_links, update_parser_message_link_hash,
    add_parser_source,
    init_requests_tables,
    init_subscription_tables,
    get_type_correction,
)
from bot import bot, dp, router, set_bot_commands, listing_buttons_kb

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Pyrogram userbot
userbot = Client(
    "sellbuy_session",
    api_id=API_ID,
    api_hash=API_HASH,
)


# ============================================================
# КЛАССИФИКАТОР СООБЩЕНИЙ
# ============================================================

WTB_PATTERNS = [
    r'\bкуплю\b', r'\bищу\b', r'\bнужен\b', r'\bнужна\b', r'\bнужно\b', r'\bнужны\b',
    r'\bwtb\b', r'\bw\.t\.b\b',
    r'\bкупить\b', r'\bприобрету\b', r'\bтребуется\b',
    r'\bзаберу\b', r'\bвозьму\b', r'\bскуплю\b',
    r'\bкто продаст\b', r'\bкто продает\b', r'\bкто продаёт\b',
    r'\bпредложите\b', r'\bинтересует\b', r'\bв поиске\b',
    r'\bесть у кого\b', r'\bкто может предложить\b',
]

WTS_PATTERNS = [
    r'\bпродам\b', r'\bпродаю\b', r'\bпрода[её]тся\b',
    r'\bwts\b', r'\bw\.t\.s\b',
    r'\bцена\b', r'\bпрайс\b', r'\bв наличии\b', r'\bналичие\b',
    r'\bотдам\b', r'\bуступлю\b', r'\bменяю\b',
    r'\bсток\b', r'\bоптом\b', r'\bрозница\b',
    r'\bзвоните\b', r'\bпишите\b', r'\bобращайтесь\b',
    r'\bесть в наличии\b', r'\bпредлагаю\b',
]

SPAM_PATTERNS = [
    r'\bподписывайтесь\b', r'\bподписаться\b',
    r'\bперейти по ссылке\b', r'\bжми на ссылку\b',
    r'\bбесплатно\b.*\bзаработ\b', r'\bзаработ\b.*\bбесплатно\b',
    r'\bсхема заработка\b', r'\bпассивный доход\b',
    r'\bказино\b', r'\bбукмекер\b',
    r'\b1xbet\b', r'\bpin-up\b',
    r'\bкриптовалют\b.*\bсигнал\b',
    r'\bработа на дому\b', r'\bудалённая работа\b', r'\bудаленная работа\b',
    r'\bнабираем\s+сотрудников\b', r'\bтребуются\s+сотрудники\b',
    r'\bинтим\b', r'\bэскорт\b',
]

ADS_PATTERNS = [
    r'\bреклама\b', r'\bспонсор\b', r'\bпромо\b',
    r'\bакция\b.*\bскидк\b', r'\bскидк\b.*\bакция\b',
    r'\bраспродажа\b', r'\bчерная пятница\b',
    r'\bуникальное предложение\b', r'\bтолько сегодня\b',
    r'\bуспей\b.*\bкупить\b',
]

# Маркеры системных/бот сообщений — отфильтровывать как спам
_BOT_SYSTEM_MARKERS = [
    "@botsbaseru", "@father_bots", "сообщение удалено",
    "запрещено писать", "бот не работает",
    "качество, которому можно доверять",
    "жми /start", "нажми /start", "введи /start",
    "для обратной связи писать", "goodbuy.ru",
    # Admin action messages from channel bots
    "действие: ограничен", "действие: замолчан",
    "вы используете запрещенное слово",
    "переслал(а) сообщение. действие:",
    "ограничен(а) до", "ограничен до",
    "ограничена до",
]

# Regex для артикулов Apple: MW0W3, MC6J4, MW133, MDE04, MH6X3 и т.п.
# Формат: M + заглавная + 3 символа (буквы/цифры)
_APPLE_SKU_RE = re.compile(r'\bM[A-Z][A-Z0-9]{3}\b')


def _macbook_model_from_text(lower: str) -> str:
    """Умное определение модели MacBook по регулярным выражениям."""
    chip_m = re.search(r'\bm([2-5])(?:\s*(pro|max|ultra))?\b', lower)
    chip_str = ""
    if chip_m:
        chip_str = f" M{chip_m.group(1)}"
        if chip_m.group(2):
            chip_str += f" {chip_m.group(2).capitalize()}"

    air_m = re.search(r'\bair\s+1([35])\b', lower)
    if air_m:
        size = "13" if air_m.group(1) == "3" else "15"
        return f"Air {size}{chip_str}"

    # "Air 256Gb" — storage present but no screen size
    if re.search(r'\bair\b', lower):
        return f"Air{chip_str}"

    pro_m = re.search(r'\bpro\s+1([46])\b', lower)
    if pro_m:
        size = "14" if pro_m.group(1) == "4" else "16"
        return f"Pro {size}{chip_str}"

    if chip_str:
        return chip_str.strip()
    return ""


def _detect_brand_product_model(lower: str, original: str) -> tuple[str, str, str]:
    """Многопроходное определение бренда/продукта/модели из dictionaries.BRANDS."""
    # Проход 1: бренд + продукт (оба ключевых слова в тексте)
    for brand_name, brand_data in DICT_BRANDS.items():
        if not any(alias in lower for alias in brand_data["aliases"]):
            continue
        for prod_name, prod_data in brand_data["products"].items():
            if not any(alias in lower for alias in prod_data["aliases"]):
                continue
            for model_name, model_aliases in prod_data["models"].items():
                if any(ma in lower for ma in model_aliases):
                    return brand_name, prod_name, model_name
            # Продукт найден, модель не определена → для MacBook пробуем умный парсер
            if brand_name == "Apple" and prod_name == "MacBook":
                smart_model = _macbook_model_from_text(lower)
                return brand_name, prod_name, smart_model
            return brand_name, prod_name, ""
        return brand_name, "", ""

    # Проход 2: только продукт (без упоминания бренда) — для уникальных ключевых слов (>=7 символов)
    for brand_name, brand_data in DICT_BRANDS.items():
        for prod_name, prod_data in brand_data["products"].items():
            for alias in prod_data["aliases"]:
                if len(alias) >= 7 and alias in lower:
                    for model_name, model_aliases in prod_data["models"].items():
                        if any(ma in lower for ma in model_aliases):
                            return brand_name, prod_name, model_name
                    if brand_name == "Apple" and prod_name == "MacBook":
                        smart_model = _macbook_model_from_text(lower)
                        return brand_name, prod_name, smart_model
                    return brand_name, prod_name, ""

    # Проход 3: голый MacBook (Air 13 M4 без слова macbook)
    for pat in MACBOOK_NAKED_PATTERNS:
        if re.search(pat, lower):
            return "Apple", "MacBook", _macbook_model_from_text(lower)

    # Проход 4: голые номера iPhone (17 pro max без слова iphone)
    for pat in IPHONE_NAKED_PATTERNS:
        m = re.search(pat, lower)
        if m:
            return "Apple", "iPhone", m.group(0).strip().title()

    # Проход 5: голые Samsung (s25 ultra без samsung)
    for pat in SAMSUNG_NAKED_PATTERNS:
        m = re.search(pat, lower)
        if m:
            model = m.group(0).strip().upper()
            if "flip" in model.lower() or "fold" in model.lower():
                return "Samsung", "Galaxy Z", model
            return "Samsung", "Galaxy S", model

    # Проход 6: голые Apple Watch (S11 42mm без "Apple Watch")
    for pat in APPLE_WATCH_NAKED_PATTERNS:
        m = re.search(pat, lower)
        if m:
            return "Apple", "Apple Watch", m.group(0).strip().title()

    # Проход 7: голые Dyson (HS09, V15, Airwrap без слова Dyson)
    for pat in DYSON_NAKED_PATTERNS:
        m = re.search(pat, lower)
        if m:
            matched = m.group(0).strip()
            # Определяем подтип продукта
            if any(x in matched for x in ("hs", "airwrap", "airstrait", "supersonic")):
                return "Dyson", "Dyson Стайлеры", matched.upper()
            if any(x in matched for x in ("hd",)):
                return "Dyson", "Dyson Фены", matched.upper()
            return "Dyson", "Dyson Пылесосы", matched.upper()

    # Проход 8: голые Garmin (Fenix, Venu, Instinct без слова Garmin)
    for pat in GARMIN_NAKED_PATTERNS:
        m = re.search(pat, lower)
        if m:
            return "Garmin", "Garmin", m.group(0).strip().title()

    # Проход 9: артикул Apple (MW133, MDE04 и т.п.) — определяем продукт по контексту
    m = _APPLE_SKU_RE.search(original)
    if m:
        if any(w in lower for w in ("ipad", "айпад")):
            return "Apple", "iPad", ""
        if any(w in lower for w in ("iphone", "айфон")):
            return "Apple", "iPhone", ""
        if any(w in lower for w in ("airpods", "аирподс")):
            return "Apple", "AirPods", ""
        if any(w in lower for w in ("watch", "часы")):
            return "Apple", "Apple Watch", ""
        mac_model = _macbook_model_from_text(lower)
        return "Apple", "MacBook" if mac_model else "", mac_model or m.group(0)

    return "", "", ""


def _extract_specs(lower: str, existing_model: str = "") -> str:
    """Извлекает память, цвет, тип SIM из текста и возвращает строку для добавления к model.
    Возвращает только то, чего ещё нет в existing_model."""
    existing = existing_model.lower()
    parts = []

    # Память: 64GB / 128GB / 256GB / 512GB / 1TB / 2TB
    found_storage = ""
    for label, aliases in DICT_STORAGE.items():
        for a in aliases:
            if a in lower:
                found_storage = label
                break
        if found_storage:
            break
    if found_storage:
        # Проверяем что числовая часть (128, 256, 512...) ещё не в модели как целое слово
        storage_num = found_storage.replace("GB", "").replace("TB", "").lower().strip()
        already_in = (
            found_storage.lower() in existing
            or bool(re.search(r'\b' + re.escape(storage_num) + r'(?:gb|тб|tb|гб)?\b', existing))
        )
        if not already_in:
            parts.append(found_storage)

    # Цвет: Black, White, Blue, ...
    found_color = ""
    for label, aliases in DICT_COLORS.items():
        for a in aliases:
            if a in lower:
                found_color = label
                break
        if found_color:
            break
    if found_color and found_color.lower() not in existing:
        parts.append(found_color)

    # Тип подключения: eSIM, 1SIM, 2SIM, ...
    found_conn = ""
    for label, aliases in DICT_CONNECTIVITY.items():
        for a in aliases:
            if a in lower:
                found_conn = label
                break
        if found_conn:
            break
    if found_conn and found_conn.lower() not in existing:
        parts.append(found_conn)

    return " ".join(parts)


def classify_message(text: str) -> dict:
    stripped = text.strip()
    lower = stripped.lower()

    result = {
        "msg_type": "other",
        "brand": "",
        "product": "",
        "model": "",
        "price": 0,
        "currency": "RUB",
        "is_spam": 0,
    }

    # Слишком короткие сообщения — игнорируем
    if len(stripped) < 3:
        result["msg_type"] = "spam"
        result["is_spam"] = 1
        return result

    # Спам: маркеры из словаря (подстроки)
    for marker in SPAM_MARKERS:
        if marker in lower:
            result["msg_type"] = "spam"
            result["is_spam"] = 1
            return result

    # Спам: системные/бот сообщения
    for marker in _BOT_SYSTEM_MARKERS:
        if marker in lower:
            result["msg_type"] = "spam"
            result["is_spam"] = 1
            return result

    # Сервисные сообщения (ремонт, разблокировка, iCloud) — не торговля, но не спам
    for marker in SERVICE_MARKERS:
        if marker in lower:
            result["msg_type"] = "service"
            result["is_spam"] = 0
            return result

    # Спам: regex паттерны
    for pat in SPAM_PATTERNS:
        if re.search(pat, lower):
            result["msg_type"] = "spam"
            result["is_spam"] = 1
            return result

    # Реклама
    for pat in ADS_PATTERNS:
        if re.search(pat, lower):
            result["msg_type"] = "ads"
            return result

    # Подсчёт WTB/WTS сигналов (regex + маркеры словаря)
    wtb_score = sum(1 for p in WTB_PATTERNS if re.search(p, lower))
    wts_score = sum(1 for p in WTS_PATTERNS if re.search(p, lower))
    for marker in WTB_MARKERS:
        if marker in lower:
            wtb_score += 1
    for marker in WTS_MARKERS:
        if marker in lower:
            wts_score += 1

    # "?" в конце = сигнал спроса
    if stripped.rstrip().endswith('?'):
        wtb_score += 2

    # Формат "цвет/спека-количество": "gray-1", "black-2", "wf gray-1" = явный WTB-список
    _QTY_SUFFIX = re.compile(
        r'\b(?:black|white|gray|grey|silver|gold|blue|purple|green|sand|violet|pink|'
        r'starlight|midnight|ceramic|titanium|ultramarine|coral|red|orange|yellow|'
        r'lte|wifi|wf|sim|esim|чёрн|черн|бел|роз|голуб|серебр|золот|зелен|'
        r'синий|синих|белый|черный)\s*-\s*\d{1,2}\b'
    )
    if _QTY_SUFFIX.search(lower):
        wtb_score += 3

    # Префикс "Это [продукт]" = запрос покупки из канального бота
    if re.match(r'^это\s+(iphone|ipad|macbook|samsung|airpods|watch|sony|dyson|garmin|apple|часы|планшет|ноутбук|телефон|наушники|артикул)', lower):
        wtb_score += 3

    # "Артикул товара" = запрос артикула = WTB
    if 'артикул товара' in lower or 'это артикул' in lower:
        wtb_score += 3

    # Сильные WTS-сигналы: явные продажные глаголы
    _STRONG_WTS = re.compile(r'\b(продам|продаю|продаётся|продается|wts|w\.t\.s|отдам|уступлю)\b')
    has_strong_wts = bool(_STRONG_WTS.search(lower))

    if wtb_score > wts_score:
        # Если есть явный "продам" даже при большем WTB-счёте — WTS побеждает
        if has_strong_wts and wts_score >= wtb_score - 1:
            result["msg_type"] = "wts"
        else:
            result["msg_type"] = "wtb"
    elif wts_score > wtb_score:
        result["msg_type"] = "wts"
    elif wtb_score > 0:
        # Ничья: "продам если кому нужен" — есть явный WTS-глагол → WTS
        result["msg_type"] = "wts" if has_strong_wts else "wtb"

    # Определение бренда/продукта/модели
    brand, product, model = _detect_brand_product_model(lower, stripped)
    result["brand"] = brand
    result["product"] = product

    # Добавляем спецификации (память + цвет + SIM) — только если есть бренд/продукт
    if brand or product:
        specs = _extract_specs(lower, model)
        if specs:
            result["model"] = (model + " " + specs).strip() if model else specs
        else:
            result["model"] = model
    else:
        result["model"] = model

    # Извлечение цены (только реальные цены: 1 000 — 1 000 000 руб)
    price_patterns = [
        (r'(\d[\d\s]*)\s*₽', "RUB"),
        (r'(\d[\d\s]*)\s*руб', "RUB"),
        (r'(\d[\d\s]*)\s*р\b', "RUB"),
        (r'(\d[\d\s]*)\s*\$', "USD"),
        (r'(\d[\d\s]*)\s*usd', "USD"),
        (r'\$\s*(\d[\d\s]*)', "USD"),
        # Цена перед флагом-эмодзи региона: "66999🇨🇳", "125000🇦🇪"
        (r'(\d{4,6})\s*[\U0001F1E6-\U0001F1FF]', "RUB"),
    ]
    for ppat, curr in price_patterns:
        m = re.search(ppat, lower)
        if m:
            raw = m.group(1).replace(" ", "").strip()
            try:
                price = float(raw)
                if 1000 <= price <= 1_000_000:
                    result["price"] = price
                    result["currency"] = curr
                    break
            except ValueError:
                pass

    # Цена в формате "50.000" (точка как разделитель тысяч)
    if result["price"] == 0:
        m = re.search(r'\b(\d{2,3})\.(\d{3})\b', lower)
        if m:
            price = float(m.group(1) + m.group(2))
            if 1000 <= price <= 1_000_000:
                result["price"] = price
                result["currency"] = "RUB"

    # ЖЕЛЕЗОБЕТОННОЕ ПРАВИЛО: есть цена → это предложение (WTS)
    # Единственное исключение: явные WTB-маркеры и НЕТ ни одного WTS-маркера
    if result["price"] > 0:
        if wtb_score > 0 and wts_score == 0 and not has_strong_wts:
            result["msg_type"] = "wtb"  # "куплю за 80к" — покупка с ценой
        else:
            result["msg_type"] = "wts"  # цена есть → продажа

    # Эвристика без цены: известный бренд + нет WTS сигналов → спрос (WTB)
    if result["price"] == 0 and result["msg_type"] == "other" and result.get("brand"):
        if wts_score == 0:
            result["msg_type"] = "wtb"

    return result


# ============================================================
# МАППИНГ КАТЕГОРИЙ
# ============================================================

BRAND_CATEGORY_MAP = {
    "Apple": "apple", "Samsung": "samsung", "Xiaomi": "xiaomi",
    "Sony": "sony", "Dyson": "dyson", "Jbl": "jbl",
}

PRODUCT_CATEGORY_MAP = {
    "Iphone": "iphone", "Ipad": "ipad", "Macbook": "macbook",
    "Airpods": "airpods", "Apple Watch": "apple_watch", "Imac": "imac",
    "Galaxy S": "galaxy_s", "Galaxy Z": "galaxy_z", "Galaxy Tab": "galaxy_tab",
    "Galaxy Buds": "galaxy_buds", "Redmi": "redmi", "Poco": "poco",
    "Playstation": "playstation", "Xperia": "xperia",
}


async def resolve_category(brand: str, product: str) -> tuple[int, str]:
    categories = await get_categories_tree()
    if product:
        slug = PRODUCT_CATEGORY_MAP.get(product, product.lower().replace(" ", "_"))
        for cat in categories:
            if cat["slug"] == slug and cat["approved"]:
                breadcrumbs = await build_breadcrumbs(cat["id"])
                return cat["id"], breadcrumbs
    if brand:
        slug = BRAND_CATEGORY_MAP.get(brand, brand.lower().replace(" ", "_"))
        for cat in categories:
            if cat["slug"] == slug and cat["approved"]:
                breadcrumbs = await build_breadcrumbs(cat["id"])
                return cat["id"], breadcrumbs
    return 0, ""


# ============================================================
# ФОРМИРОВАНИЕ УВЕДОМЛЕНИЯ
# ============================================================

def format_notification(listing_data: dict) -> str:
    msg_type = listing_data.get("msg_type", "other")
    breadcrumbs = listing_data.get("breadcrumbs", "")
    raw_text = listing_data.get("raw_text", "")
    price = listing_data.get("price", 0)
    currency = listing_data.get("currency", "RUB")
    sender_username = listing_data.get("sender_username", "")
    brand = listing_data.get("brand", "")
    product = listing_data.get("product", "")
    model = listing_data.get("model", "")
    chat_id = listing_data.get("chat_id", 0)
    message_id = listing_data.get("message_id", 0)
    chat_username = listing_data.get("chat_username", "")
    chat_title = listing_data.get("chat_title", "")

    type_markers = {
        "wtb": "🔵 Спрос",
        "wts": "🟠 Предложение",
        "service": "🛠 Услуги",
        "crypto": "💰 Крипта",
        "buyout": "🏪 Выкуп техники",
        "exchange": "💳 Обмен валюты",
        "storage": "📦 Хранение",
        "repair": "🔧 Ремонт техники",
        "delivery": "🚚 Курьерская доставка",
        "warranty": "🛡 Гарантия и страховка",
        "spam": "🚫 Спам",
        "ads": "📢 Реклама",
        "other": "❓ Прочее",
    }
    marker = type_markers.get(msg_type, "❓ Прочее")

    # Хлебные крошки: Категория / Бренд / Продукт+Модель
    crumb_parts = []
    if breadcrumbs:
        crumb_parts.append(breadcrumbs)
    if brand:
        crumb_parts.append(brand)
    if model:
        # Последний элемент: "iPhone 14 128GB Black" (product + model)
        item_name = f"{product} {model}".strip() if product else model
        crumb_parts.append(item_name)
    crumbs_line = ""
    if crumb_parts:
        crumbs_line = f"\n📂 {' / '.join(crumb_parts)}"

    price_line = ""
    if price > 0:
        curr_symbol = {"RUB": "₽", "USD": "$"}.get(currency, currency)
        price_line = f"\n💰 <b>{price:,.0f} {curr_symbol}</b>"

    sender_line = ""
    if sender_username:
        sender_line = f"\n👤 @{sender_username}"

    # Ссылка на чат-источник
    chat_line = ""
    if chat_id and message_id:
        chat_name = chat_title or chat_username or str(chat_id)
        if chat_username:
            url = f"https://t.me/{chat_username}/{message_id}"
        else:
            # Supergroup: -100XXXXXXXXXX → XXXXXXXXXX
            abs_id = str(abs(chat_id))
            if abs_id.startswith("100"):
                abs_id = abs_id[3:]
            url = f"https://t.me/c/{abs_id}/{message_id}"
        chat_line = f"\n💬 <a href=\"{url}\">{chat_name}</a>"

    return (
        f"<b>{marker}</b>{crumbs_line}\n"
        f"{'━' * 30}\n"
        f"{raw_text}"
        f"{price_line}"
        f"{sender_line}"
        f"{chat_line}"
    )


# ============================================================
# ПРОВЕРКА ФИЛЬТРОВ ПОЛЬЗОВАТЕЛЯ
# ============================================================

def _matches_filter(listing_data: dict, fs: dict) -> bool:
    """Проверяет одно сообщение против одного набора фильтров (настроек или пресета)."""
    msg_type = listing_data.get("msg_type", "other")
    if msg_type == "wtb" and not fs.get("show_wtb", 1):
        return False
    if msg_type == "wts" and not fs.get("show_wts", 1):
        return False
    if msg_type == "other" and not fs.get("show_other", 0):
        return False
    if msg_type == "spam" and not fs.get("show_spam", 0):
        return False
    if msg_type == "ads" and not fs.get("show_ads", 0):
        return False

    # include_categories может называться "categories" (radar_settings) или "include_categories" (пресет)
    incl_cats = fs.get("include_categories", fs.get("categories", []))
    excl_cats = fs.get("exclude_categories", [])
    incl_brands = fs.get("include_brands", [])
    excl_brands = fs.get("exclude_brands", [])
    listing_cat = listing_data.get("category_id", 0)

    if incl_cats and listing_cat and listing_cat not in incl_cats:
        return False
    if excl_cats and listing_cat and listing_cat in excl_cats:
        return False

    listing_brand = (listing_data.get("brand") or "").lower()
    if incl_brands and listing_brand and listing_brand not in [b.lower() for b in incl_brands]:
        return False
    if excl_brands and listing_brand and listing_brand in [b.lower() for b in excl_brands]:
        return False

    raw_lower = listing_data.get("raw_text", "").lower()
    plus_words = fs.get("plus_words", "")
    if plus_words:
        plus_list = [w.strip().lower() for w in plus_words.split(",") if w.strip()]
        if plus_list and not any(w in raw_lower for w in plus_list):
            return False

    minus_words = fs.get("minus_words", "")
    if minus_words:
        minus_list = [w.strip().lower() for w in minus_words.split(",") if w.strip()]
        if any(w in raw_lower for w in minus_list):
            return False

    return True


def _in_work_schedule(settings: dict, require_enabled: bool = False) -> bool:
    """Check if current time falls within the user's work schedule.

    require_enabled=True  → autoreply mode: returns False if schedule not configured.
    require_enabled=False → radar mode: 24/7 when schedule disabled (returns True).
    """
    schedule = settings.get("work_schedule") or {}
    if not isinstance(schedule, dict):
        return not require_enabled
    enabled = bool(schedule.get("enabled", False))
    if not enabled:
        return not require_enabled
    try:
        sh, sm = map(int, schedule.get("start", "00:00").split(":"))
        eh, em = map(int, schedule.get("end", "23:59").split(":"))
        start_t = dt_time(sh, sm)
        end_t = dt_time(eh, em)
        now = datetime.now().time()
        if start_t <= end_t:
            return start_t <= now <= end_t
        else:  # overnight range e.g. 22:00 – 06:00
            return now >= start_t or now <= end_t
    except Exception:
        return not require_enabled


async def should_notify_user(user_id: int, listing_data: dict) -> bool:
    settings = await get_radar_settings(user_id)
    if not settings or settings.get("status") != "active":
        return False

    if not _in_work_schedule(settings, require_enabled=False):
        return False

    sender_id = listing_data.get("sender_id", 0)
    if sender_id and await is_blacklisted(user_id, sender_id):
        return False

    # Фильтр по выбранным чатам пользователя
    monitor_chats = settings.get("monitor_chats", [])
    if monitor_chats:
        chat_username = (listing_data.get("chat_username") or "").lstrip("@").lower()
        if chat_username not in [c.lstrip("@").lower() for c in monitor_chats]:
            return False

    # Если выбраны активные пресеты — проверяем по ним (OR-логика)
    active_ids = settings.get("active_preset_ids", [])
    if active_ids:
        presets = await get_filter_presets_by_ids(user_id, active_ids)
        return any(_matches_filter(listing_data, p["data"]) for p in presets)

    # Иначе — обычные ручные настройки
    return _matches_filter(listing_data, settings)


# ============================================================
# АВТООТВЕТЧИК
# ============================================================

async def try_autoreply(user_id: int, listing_data: dict, source_message: PyroMessage = None):
    if listing_data.get("msg_type") != "wtb":
        return

    settings = await get_autoreply_settings(user_id)
    if not settings or not settings.get("enabled"):
        return

    radar = await get_radar_settings(user_id)
    if not _in_work_schedule(radar or {}, require_enabled=True):
        return

    brand = listing_data.get("brand", "")
    product = listing_data.get("product", "")
    model = listing_data.get("model", "")

    if not brand and not product:
        return

    matches = await match_pricelist(user_id, brand, product, model)
    if not matches:
        return

    # Формируем текст ответа
    reply_text = "📋 <b>У нас есть в наличии:</b>\n\n"
    for item in matches:
        curr_symbol = {"RUB": "₽", "USD": "$"}.get(item.get("currency", "RUB"), "₽")
        line = f"• {item.get('brand', '')} {item.get('product', '')} {item.get('model', '')}".strip()
        if item.get("price", 0) > 0:
            line += f" — <b>{item['price']:,.0f} {curr_symbol}</b>"
        if item.get("description"):
            line += f"\n  <i>{item['description']}</i>"
        reply_text += line + "\n"

    reply_text += "\nПишите для уточнения деталей 👇"

    # Отправляем через клиент пользователя или fallback → Pyrogram userbot
    if source_message:
        try:
            import sessions as user_sessions
            client = await user_sessions.get_client(user_id)
            if client:
                try:
                    await client.send_message(
                        source_message.chat.id,
                        reply_text,
                        reply_to=source_message.id,
                    )
                    logger.info(f"[AUTOREPLY] Sent via user session for user {user_id}")
                    return
                except Exception as e:
                    logger.warning(f"[AUTOREPLY] User session failed, falling back: {e}")
                finally:
                    await client.disconnect()
        except Exception:
            pass
        try:
            await userbot.send_message(
                source_message.chat.id,
                reply_text,
                reply_to_message_id=source_message.id,
            )
            logger.info(f"[AUTOREPLY] Sent via userbot for user {user_id}")
        except Exception as e:
            logger.error(f"[AUTOREPLY] Failed to send: {e}")
    else:
        logger.info(f"[AUTOREPLY] No source_message, skip send for user {user_id}")


async def try_rules_autoreply(user_id: int, listing_data: dict, source_message: PyroMessage):
    """Проверяет связки шаблон+фильтр и отправляет ответ если есть совпадение."""
    radar = await get_radar_settings(user_id)
    if not _in_work_schedule(radar or {}, require_enabled=True):
        return

    sender_id = listing_data.get("sender_id", 0)
    if sender_id and await is_blacklisted(user_id, sender_id):
        return

    rules = await get_active_rules_with_data(user_id)
    if not rules:
        return

    for rule in rules:
        if not rule.get("template_text"):
            continue
        if _matches_filter(listing_data, rule["preset_data"]):
            sent = False
            try:
                import sessions as user_sessions
                client = await user_sessions.get_client(user_id)
                if client:
                    try:
                        await client.send_message(
                            source_message.chat.id,
                            rule["template_text"],
                            reply_to=source_message.id,
                        )
                        sent = True
                        logger.info(
                            f"[RULES_AR] user={user_id} rule={rule['id']} via user session"
                        )
                    except Exception as e:
                        logger.warning(f"[RULES_AR] User session failed, falling back: {e}")
                    finally:
                        await client.disconnect()
            except Exception:
                pass
            if not sent:
                try:
                    await userbot.send_message(
                        source_message.chat.id,
                        rule["template_text"],
                        reply_to_message_id=source_message.id,
                    )
                    logger.info(
                        f"[RULES_AR] user={user_id} rule={rule['id']} "
                        f"preset=«{rule.get('preset_name','')}» via userbot"
                    )
                except Exception as e:
                    logger.error(f"[RULES_AR] Failed to send reply: {e}")
            break  # одна связка = один ответ за сообщение


# ============================================================
# ОБРАБОТЧИК СООБЩЕНИЙ ИЗ ЧАТОВ (polling)
# ============================================================

_seen_message_ids = {}  # (chat_id, msg_id) -> content_hash or True
_wts_content_seen: dict = {}   # (sender_id, text_hash) -> True  (permanent for WTS)
_wtb_content_seen: dict = {}   # (sender_id, text_hash) -> datetime (30-min window for WTB)
_gemini_queue: asyncio.Queue = asyncio.Queue()  # (listing_id, text) для фонового обогащения
_chat_id_to_username: dict[int, str] = {}  # chat_id → username (заполняется при старте)


def _text_hash(text: str) -> str:
    # Strip all non-alphanumeric-cyrillic chars so punctuation/emoji don't prevent match
    normalized = re.sub(r'[^\w]', '', text.lower())
    return hashlib.md5(normalized.encode()).hexdigest()[:12]


async def process_chat_message(message: PyroMessage, force_reparse: bool = False):
    """Обрабатывает одно сообщение из чата"""
    try:
        text = message.text or message.caption or ""

        # Check if message is from a parser source
        if await is_parser_source(message.chat.id):
            chat_title = getattr(message.chat, 'title', '') or str(message.chat.id)

            # Get source filter settings
            from database import get_parser_source
            import json as _json
            _src = await get_parser_source(message.chat.id)
            _filter_brands = _json.loads(_src.get('filter_brands') or '[]') if _src else []
            _filter_cats = _json.loads(_src.get('filter_categories') or '[]') if _src else []

            # Handle Excel document from parser source chat
            doc = message.document
            if doc and getattr(doc, 'file_name', None) and doc.file_name.lower().endswith('.xlsx'):
                unique_key = doc.file_unique_id or doc.file_id or ""
                content_hash = _text_hash(unique_key)
                msg_key = (message.chat.id, message.id)
                if not force_reparse and _seen_message_ids.get(msg_key) == content_hash:
                    return
                _seen_message_ids[msg_key] = content_hash
                if len(_seen_message_ids) > 10000:
                    keys = list(_seen_message_ids.keys())[:5000]
                    for k in keys:
                        del _seen_message_ids[k]
                try:
                    buf = await userbot.download_media(message, in_memory=True)
                    from parser_module import parse_excel_bytes, process_parser_excel_items
                    items = parse_excel_bytes(buf, supplier=chat_title)
                    count = await process_parser_excel_items(items, chat_title, message.chat.id,
                                                             filter_brands=_filter_brands,
                                                             filter_categories=_filter_cats)
                    if count > 0:
                        logger.info(f"[PARSER] Updated {count} items from Excel in {chat_title} (msg_id={message.id})")
                except Exception as e:
                    logger.error(f"[PARSER] Excel parse error from {chat_title}: {e}")
                return

            # Для парсер-источников дедупликация по хешу контента, не по message_id
            # Это позволяет повторно парсить при редактировании сообщения
            content_hash = _text_hash(text)
            msg_key = (message.chat.id, message.id)
            if not force_reparse and _seen_message_ids.get(msg_key) == content_hash:
                return
            _seen_message_ids[msg_key] = content_hash
            if len(_seen_message_ids) > 10000:
                # Очищаем старые записи
                keys = list(_seen_message_ids.keys())[:5000]
                for k in keys:
                    del _seen_message_ids[k]

            if not text or len(text) < 5:
                return

            from parser_module import process_parser_message
            count = await process_parser_message(text, chat_title, message.chat.id,
                                                  filter_brands=_filter_brands,
                                                  filter_categories=_filter_cats)
            if count > 0:
                logger.info(f"[PARSER] Updated {count} items from {chat_title} (msg_id={message.id})")
            return  # Don't process as regular radar message

        # Regular (radar) chats: skip very short messages
        if not text or len(text) < 5:
            return

        # Дедупликация по message_id для обычных чатов
        msg_key = (message.chat.id, message.id)
        if msg_key in _seen_message_ids:
            return
        _seen_message_ids[msg_key] = True
        if len(_seen_message_ids) > 10000:
            keys = list(_seen_message_ids.keys())[:5000]
            for k in keys:
                del _seen_message_ids[k]

        classified = classify_message(text)

        # Применяем обученные поправки (ручные коррекции типа сообщения)
        th = _text_hash(text)
        learned_type = await get_type_correction(th)
        if learned_type:
            classified["msg_type"] = learned_type

        # Дедупликация по контенту (кросс-чат: один пользователь = одно сообщение)
        sender_id = message.from_user.id if message.from_user else 0
        if sender_id:
            content_key = (sender_id, th)
            msg_type = classified["msg_type"]
            now = datetime.now()
            if msg_type == "wts":
                # WTS: один и тот же пользователь + тот же текст = всегда дубль
                if content_key in _wts_content_seen:
                    return
                _wts_content_seen[content_key] = True
                if len(_wts_content_seen) > 100000:
                    keys = list(_wts_content_seen.keys())[:50000]
                    for k in keys:
                        del _wts_content_seen[k]
            else:
                # Все остальные типы (wtb, other, service и т.д.):
                # дубль если то же сообщение от того же пользователя в течение 30 минут
                if content_key in _wtb_content_seen:
                    if (now - _wtb_content_seen[content_key]).total_seconds() < 1800:
                        return
                _wtb_content_seen[content_key] = now
                if len(_wtb_content_seen) > 100000:
                    cutoff = now - timedelta(hours=1)
                    expired = [k for k, v in _wtb_content_seen.items() if v < cutoff]
                    for k in expired:
                        del _wtb_content_seen[k]
        category_id, breadcrumbs = await resolve_category(
            classified.get("brand", ""),
            classified.get("product", "")
        )

        sender_username = ""
        if message.from_user:
            sender_username = message.from_user.username or ""

        listing_data = {
            "chat_id": message.chat.id,
            "message_id": message.id,
            "chat_username": (getattr(message.chat, "username", "") or "").lower()
                             or _chat_id_to_username.get(message.chat.id, ""),
            "chat_title": getattr(message.chat, "title", "") or "",
            "sender_id": message.from_user.id if message.from_user else 0,
            "sender_username": sender_username,
            "msg_type": classified["msg_type"],
            "brand": classified["brand"],
            "product": classified["product"],
            "model": classified["model"],
            "price": classified["price"],
            "currency": classified["currency"],
            "category_id": category_id,
            "breadcrumbs": breadcrumbs,
            "raw_text": text[:2000],
            "is_spam": classified["is_spam"],
        }

        listing_id = await save_listing(listing_data)
        if not listing_id:
            return

        listing_data["id"] = listing_id

        # Gemini fallback — в фоне, без блокировки основного потока
        if (
            classified["is_spam"] == 0
            and classified["msg_type"] not in ("service", "ads")
            and len(text.strip()) >= 10
            and (not classified["brand"] or not classified["product"])
        ):
            await _gemini_queue.put((listing_id, text))

        notification_text = format_notification(listing_data)

        logger.info(f"📨 [{classified['msg_type'].upper()}] {classified.get('brand','')} {classified.get('product','')} | chat={message.chat.id}")

        users = await get_all_radar_users()
        passed_to_any = False
        for user in users:
            uid = user["user_id"]
            try:
                if await should_notify_user(uid, listing_data):
                    passed_to_any = True
                    await bot.send_message(
                        uid,
                        notification_text,
                        reply_markup=listing_buttons_kb(listing_id, sender_username, user_id=uid, sender_id=listing_data.get("sender_id", 0)),
                        disable_web_page_preview=True,
                    )
                    await try_autoreply(uid, listing_data, message)
                await try_rules_autoreply(uid, listing_data, message)
            except Exception as e:
                logger.error(f"Failed to notify user {uid}: {e}")

        chat_title = getattr(message.chat, "title", "") or str(message.chat.id)
        await save_admin_log(
            chat_id=message.chat.id,
            chat_title=chat_title,
            text_preview=text[:50],
            msg_type=classified["msg_type"],
            passed_filter=1 if passed_to_any else 0,
        )

    except Exception as e:
        logger.error(f"Error processing message: {e}")


async def poll_chats():
    """Поллинг чатов каждые 3 секунды"""
    await asyncio.sleep(5)
    logger.info("🔄 Chat polling started!")

    # Авторегистрация чатов из PARSER_SOURCE_CHATS в parser_sources
    for src in PARSER_SOURCE_CHATS:
        await add_parser_source(src["chat_id"], src["title"])
        logger.info(f"✅ Auto-registered parser source: {src['title']} ({src['chat_id']})")

    # Собираем все чаты для мониторинга: фиксированные ID + предопределённые по username
    all_chat_ids = list(MONITOR_CHATS)
    predefined_ids: dict[str, int] = {}  # username → resolved chat_id

    for chat_info in PREDEFINED_CHATS:
        username = chat_info["username"]
        try:
            chat = await userbot.get_chat(username)
            predefined_ids[username] = chat.id
            _chat_id_to_username[chat.id] = username.lower()
            if chat.id not in all_chat_ids:
                all_chat_ids.append(chat.id)
            logger.info(f"✅ PREDEFINED: @{username} ({chat.title}) — id={chat.id}")
        except Exception as e:
            logger.warning(f"⚠️ Cannot resolve @{username}: {e}")

    # Load parser sources (включая авторегистрированные)
    from database import get_parser_sources
    parser_sources = await get_parser_sources()
    for src in parser_sources:
        if src.get('is_active') and src.get('chat_id') not in all_chat_ids:
            all_chat_ids.append(src['chat_id'])
            logger.info(f"✅ PARSER SOURCE: {src.get('chat_title', src['chat_id'])}")

    while True:
        for chat_id in all_chat_ids:
            try:
                async for message in userbot.get_chat_history(chat_id, limit=50):
                    await process_chat_message(message)
            except Exception as e:
                logger.error(f"Poll error {chat_id}: {e}")
        await asyncio.sleep(3)


async def poll_message_links():
    """Воркер: периодически re-fetches закреплённых сообщений (обновляемые прайсы).
    Запускается каждые 30 минут. Если контент изменился — парсит заново."""
    await asyncio.sleep(30)  # дать время основному polling запуститься
    logger.info("🔗 Message links polling worker started!")

    while True:
        try:
            links = await get_parser_message_links()
            for link in links:
                try:
                    messages = await userbot.get_messages(link["chat_id"], link["message_id"])
                    msg = messages if not isinstance(messages, list) else (messages[0] if messages else None)
                    if not msg:
                        continue
                    text = msg.text or msg.caption or ""
                    if not text or len(text) < 5:
                        continue
                    content_hash = _text_hash(text)
                    if content_hash == link.get("last_content_hash"):
                        continue  # контент не изменился
                    # Контент изменился — парсим
                    from parser_module import process_parser_message
                    from database import get_parser_source
                    import json as _json
                    chat_title = link.get("label") or str(link["chat_id"])
                    _lsrc = await get_parser_source(link["chat_id"])
                    _lfb = _json.loads(_lsrc.get('filter_brands') or '[]') if _lsrc else []
                    _lfc = _json.loads(_lsrc.get('filter_categories') or '[]') if _lsrc else []
                    count = await process_parser_message(text, chat_title, link["chat_id"],
                                                         filter_brands=_lfb,
                                                         filter_categories=_lfc)
                    await update_parser_message_link_hash(link["id"], content_hash)
                    if count > 0:
                        logger.info(f"[MSG LINK] Reparsed '{chat_title}' msg={link['message_id']}: {count} items updated")
                except Exception as e:
                    logger.error(f"[MSG LINK] Error fetching {link}: {e}")
        except Exception as e:
            logger.error(f"[MSG LINK] Worker error: {e}")
        await asyncio.sleep(1800)  # 30 минут


# ============================================================
# ВОРКЕР АВТОПОСТИНГА
# ============================================================

async def autopost_worker():
    """Периодический постинг прайсов в чаты"""
    while True:
        try:
            users = await get_autopost_users()
            now = datetime.now()

            for user_settings in users:
                uid = user_settings["user_id"]
                interval_min = user_settings.get("interval_min", 30)
                # Enforce minimum interval
                interval_min = max(interval_min, AUTOPOST_MIN_INTERVAL // 60)
                last_sent_raw = user_settings.get("last_sent_at", "")

                # Проверяем интервал
                if last_sent_raw:
                    try:
                        last_sent = datetime.fromisoformat(last_sent_raw)
                        if (now - last_sent).total_seconds() < interval_min * 60:
                            continue
                    except ValueError:
                        pass

                target_chats = user_settings.get("chats", [])
                if not target_chats:
                    continue

                pricelist = await get_pricelist(uid)
                if not pricelist:
                    continue

                # Фильтр по выбранным категориям
                cat_filter = user_settings.get("categories", [])
                if cat_filter:
                    pricelist = [p for p in pricelist if p.get("category_id") in cat_filter]

                if not pricelist:
                    continue

                # Формируем текст поста
                post_text = _format_autopost(pricelist)

                # Получаем клиент пользователя или fallback → Pyrogram userbot
                import sessions as user_sessions
                user_client = await user_sessions.get_client(uid)

                # Отправляем в каждый чат
                for chat_id in target_chats:
                    try:
                        if user_client:
                            await user_client.send_message(chat_id, post_text)
                        else:
                            await userbot.send_message(str(chat_id), post_text)
                        logger.info(f"[AUTOPOST] user={uid} → chat={chat_id}")
                    except Exception as e:
                        logger.error(f"[AUTOPOST] Failed to post to {chat_id}: {e}")

                if user_client:
                    await user_client.disconnect()

                await update_autopost_last_sent(uid)

        except Exception as e:
            logger.error(f"[AUTOPOST] Worker error: {e}")

        await asyncio.sleep(60)  # Проверка каждую минуту


def _format_autopost(items: list) -> str:
    """Форматирует прайс для публикации в чат"""
    if not items:
        return ""
    lines = ["📋 <b>Прайс-лист</b>\n"]
    current_brand = None
    for item in items[:20]:  # Максимум 20 позиций в одном посте
        brand = item.get("brand", "")
        if brand != current_brand:
            current_brand = brand
            if brand:
                lines.append(f"\n<b>{brand}</b>")
        product = item.get("product", "")
        model = item.get("model", "")
        price = item.get("price", 0)
        currency = item.get("currency", "RUB")
        description = item.get("description", "")
        curr_symbol = {"RUB": "₽", "USD": "$"}.get(currency, currency)
        line = f"  • {product} {model}".strip()
        if description:
            line += f" — {description}"
        if price > 0:
            line += f" <b>{price:,.0f}{curr_symbol}</b>"
        lines.append(line)
    lines.append("\n✍️ Пишите в личку для заказа")
    return "\n".join(lines)


# ============================================================
# ПЕРИОДИЧЕСКАЯ ОЧИСТКА
# ============================================================

async def periodic_cleanup():
    """Очистка данных старше 30 дней, каждые 6 часов"""
    while True:
        try:
            await cleanup_old_data()
            logger.info("🧹 Данные старше 30 дней очищены")
        except Exception as e:
            logger.error(f"Cleanup error: {e}")
        await asyncio.sleep(6 * 3600)


async def parser_schedule_worker():
    """Runs scheduled exports"""
    while True:
        try:
            from database import get_export_settings
            from parser_module import run_export
            now = datetime.now()
            current_time = now.strftime('%H:%M')
            for etype in ['master', 'our_prices', 'tilda', 'avito']:
                settings = await get_export_settings(etype)
                if settings.get('schedule_enabled') and settings.get('schedule_time') == current_time:
                    logger.info(f"[PARSER] Scheduled export: {etype}")
                    success, msg = await run_export(etype)
                    logger.info(f"[PARSER] Export {etype}: {msg}")
        except Exception as e:
            logger.error(f"[PARSER] schedule worker error: {e}")
        await asyncio.sleep(60)


async def gemini_enrich_worker():
    """Фоновое обогащение листингов через Gemini с паузами между вызовами."""
    from gemini_classifier import gemini_enrich
    from database import update_listing_enrichment
    logger.info("🤖 Gemini enrich worker запущен")
    while True:
        try:
            listing_id, text = await _gemini_queue.get()
            enriched = await gemini_enrich(text)
            if enriched and any(enriched.get(k) for k in ("brand", "product", "model", "type")):
                await update_listing_enrichment(
                    listing_id,
                    brand=enriched.get("brand", ""),
                    product=enriched.get("product", ""),
                    model=enriched.get("model", ""),
                    msg_type=enriched.get("type") if enriched.get("type") in ("wtb", "wts") else None,
                )
                logger.debug(f"[GEMINI] Enriched listing {listing_id}: {enriched.get('brand')} {enriched.get('product')}")
            # Пауза 10 минут между вызовами — аналитика не срочная, токены не жжём
            await asyncio.sleep(600)
        except Exception as e:
            logger.debug(f"[GEMINI] worker error: {e}")
            await asyncio.sleep(60)


# ============================================================
# ЗАПУСК
# ============================================================

async def run_aiogram():
    await dp.start_polling(bot, allowed_updates=["message", "callback_query", "pre_checkout_query"])


async def main():
    await init_db()
    await init_parser_tables()
    await init_requests_tables()
    await init_subscription_tables()
    await set_bot_commands()

    logger.info("🚀 Запуск бота и userbot...")

    await userbot.start()
    me = await userbot.get_me()
    logger.info(f"✅ Userbot запущен: @{me.username}")

    # Резолвим второго администратора
    try:
        from config import SECOND_ADMIN_USERNAME, ADMIN_IDS
        second = await bot.get_chat(f"@{SECOND_ADMIN_USERNAME}")
        if second and second.id not in ADMIN_IDS:
            ADMIN_IDS.append(second.id)
            logger.info(f"✅ Второй админ @{SECOND_ADMIN_USERNAME} (id={second.id}) добавлен")
    except Exception as e:
        logger.warning(f"⚠️ Не удалось резолвить второго админа: {e}")

    for chat_id in MONITOR_CHATS:
        try:
            chat = await userbot.get_chat(chat_id)
            logger.info(f"✅ Чат '{chat.title}' — доступен")
        except Exception as e:
            logger.error(f"❌ Чат {chat_id} — недоступен: {e}")

    # Фоновые задачи
    asyncio.create_task(periodic_cleanup())
    asyncio.create_task(autopost_worker())
    asyncio.create_task(poll_chats())
    asyncio.create_task(poll_message_links())
    asyncio.create_task(parser_schedule_worker())
    asyncio.create_task(gemini_enrich_worker())

    # Запускаем webapp server
    try:
        from webapp_server import run_webapp_server
        asyncio.create_task(run_webapp_server(bot, userbot))
        logger.info("✅ Web App server запущен")
    except ImportError:
        logger.warning("webapp_server не найден, Web App недоступен")

    try:
        await run_aiogram()
    finally:
        await userbot.stop()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())

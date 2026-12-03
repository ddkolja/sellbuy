"""
Двуязычие бота (RU/EN). Язык хранится per-user в JSON (переживает рестарт).
По умолчанию — русский. Названия товаров/брендов не переводим (они универсальны),
переводим интерфейс и названия категорий; роутинг идёт по русским значениям.
"""
import json
import os
import threading

_LANG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_lang.json")
_lock = threading.Lock()
_cache: dict[str, str] | None = None

LANGS = ("ru", "en")
DEFAULT_LANG = "ru"


def _load() -> dict[str, str]:
    global _cache
    if _cache is None:
        try:
            with open(_LANG_FILE, encoding="utf-8") as f:
                _cache = json.load(f)
        except Exception:
            _cache = {}
    return _cache


def get_lang(uid: int) -> str:
    return _load().get(str(uid), DEFAULT_LANG)


def set_lang(uid: int, lang: str) -> None:
    if lang not in LANGS:
        return
    with _lock:
        data = _load()
        data[str(uid)] = lang
        try:
            with open(_LANG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception:
            pass


# ── Названия категорий (русское значение в таблице → английский показ) ──
CATS_TR = {
    "Телефоны": "Phones", "Планшеты": "Tablets", "Наушники": "Headphones",
    "Часы": "Watches", "Ноутбуки": "Laptops", "Компьютеры": "Computers",
    "Телевизоры": "TVs", "Мониторы": "Monitors", "Аксессуары": "Accessories",
    "Фототехника": "Cameras", "Дроны": "Drones", "Консоли": "Consoles",
    "Игры": "Games", "LEGO": "LEGO", "Игрушки": "Toys", "VR": "VR", "Умный дом": "Smart Home", "Умные колонки": "Smart Speakers", "Умные очки": "Smart Glasses",
    "Красота": "Beauty", "Бытовая техника": "Home Appliances",
    "Климатическая техника": "Climate", "Пылесосы": "Vacuums",
    "Акустика": "Speakers", "Процессоры": "CPUs", "Видеокарты": "GPUs",
    "Периферия": "Peripherals", "Остальное": "Other",
}
_CATS_TR_REV = {v.lower(): k for k, v in CATS_TR.items()}


def tr_cat(cat: str, lang: str) -> str:
    """Русская категория → показ на языке пользователя."""
    return CATS_TR.get(cat, cat) if lang == "en" else cat


def untr_cat(text: str, lang: str) -> str:
    """Показанная кнопка категории → русское значение для роутинга/таблицы."""
    if lang == "en":
        return _CATS_TR_REV.get(text.strip().lower(), text)
    return text


# ── Строки интерфейса ──
T = {
    "hello":        {"ru": "👋 Veranda BY на связи!", "en": "👋 Veranda BY is here!"},
    "test_notice": {"ru": "🧪 Бот работает в тестовом режиме.\n\nЦены и наличие могут меняться, возможны ошибки. Перед покупкой нажмите «Подтвердить цену и наличие»: менеджер проверит товар и сообщит окончательную стоимость. Если цена не указана, нажмите «Узнать цену».",
                    "en": "🧪 This bot is in test mode.\n\nPrices and availability may change, and errors are possible. Before buying, tap ‘Confirm price and availability’: a manager will check the item and give you the final price. If no price is shown, tap ‘Ask for price’."},
    "start_prompt": {"ru": "Выберите категорию или напишите название товара.",
                     "en": "Choose a category or type a product name."},
    "btn_contact":  {"ru": "✍️ Написать нам", "en": "✍️ Contact us"},
    "btn_faq":      {"ru": "❓ FAQ", "en": "❓ FAQ"},
    "btn_refresh":  {"ru": "🔄 Обновить", "en": "🔄 Refresh"},
    "btn_admin":    {"ru": "⚙️ Админ-панель", "en": "⚙️ Admin"},
    "btn_lang":     {"ru": "🌐 Language", "en": "🌐 Язык"},
    "btn_back":     {"ru": "🔙 Назад", "en": "🔙 Back"},
    "pick_brand":   {"ru": "Выберите бренд:", "en": "Choose a brand:"},
    "pick_model":   {"ru": "{brand} — выберите модель:", "en": "{brand} — choose a model:"},
    "not_found":    {"ru": "Товаров не найдено.", "en": "No products found."},
    "found_for":    {"ru": "🔍 Найдено по запросу «{q}»:", "en": "🔍 Results for “{q}”:"},
    "nothing":      {"ru": "🤔 Ничего не найдено.\n\nВыберите раздел из меню или напишите название товара 👇",
                     "en": "🤔 Nothing found.\n\nPick a section from the menu or type a product name 👇"},
    "lang_set":     {"ru": "✅ Язык переключён на русский.", "en": "✅ Language switched to English."},
    "lang_pick":    {"ru": "🌐 Выберите язык:", "en": "🌐 Choose language:"},
}


def t(key: str, lang: str, **kw) -> str:
    s = T.get(key, {}).get(lang) or T.get(key, {}).get("ru") or key
    return s.format(**kw) if kw else s

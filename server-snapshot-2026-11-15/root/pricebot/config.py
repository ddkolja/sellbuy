"""
Конфигурация прайс-бота Veranda BY.
Один бот: клиентская часть (прайс, FAQ, AI) + админка (загрузка прайсов, управление).
"""
import os

def _required(name):
    """Секреты живут в /etc/sellbuy/*.env (права 600), а не в коде."""
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f'Не задана переменная окружения {name}: добавьте её в /etc/sellbuy/*.env')
    return value

# --- Telegram ---
BOT_TOKEN = _required("BOT_TOKEN")
ADMIN_ID = 297946910

# --- Google Sheets ---
SHEET_ID = "1IH2OKG8w3_hwLksRLuaYBLQxecZ9yT5JGAj5x0cgxHM"
GSHEETS_CREDS_FILE = os.path.join(os.path.dirname(__file__), "service_account.json")

# Названия листов
SHEET_PRICES = "PriceBot"
SHEET_FAQ = "FAQ"

# Столбцы прайс-листа (как в таблице)
COL_SECTION = "Раздел"
COL_BRAND = "Бренд"
COL_PRODUCT = "Товар"
COL_COST = "Входная цена"
COL_PRICE = "Наша цена"

# --- Gemini AI ---
GEMINI_API_KEY = _required("GEMINI_API_KEY")
GEMINI_MODEL = "gemini-2.5-flash"

# --- Подписка (проверка что пользователь подписан на канал) ---
REQUIRED_CHANNEL = "@veranda_by_shop"

# --- Кэш ---
# Время жизни кэша данных из таблицы (секунды)
CACHE_TTL = 120  # 2 минуты

# --- Наценка по умолчанию (%) ---
# Применяется при загрузке прайса, если не указана "Наша цена"
DEFAULT_MARKUP_PERCENT = 15

# --- Логирование ---
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# ===== CONFIG.PY =====
import os

def _required(name):
    """Секреты живут в /etc/sellbuy/*.env (права 600), а не в коде."""
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f'Не задана переменная окружения {name}: добавьте её в /etc/sellbuy/*.env')
    return value

BOT_TOKEN = _required("BOT_TOKEN")
API_ID = 20732867
API_HASH = _required("API_HASH")
ADMIN_ID = 297946910
ADMIN_IDS = [ADMIN_ID]           # расширяется при старте (второй admin @ddtradepro)
SECOND_ADMIN_USERNAME = "ddtradepro"
PRICE_MANAGERS = [ADMIN_ID, 5740007734]  # доступ к модулю "Наши цены"
MONITOR_CHATS = [-1001344677793]

# Чаты-источники для парсинга в Мастер таблицу (auto-registered as parser_sources)
PARSER_SOURCE_CHATS = [
    {"chat_id": -1001291236326, "title": "Big Sale Apple"},
    {"chat_id": -1001660200793, "title": "CX"},
    {"chat_id": -1001357830335, "title": "Прайс"},
    {"chat_id": -1001751022775, "title": "Профи ОПТ"},
    {"chat_id": -1002139580960, "title": "Smart Opt"},
    {"chat_id": -1001872958466, "title": "Artem VIP-17"},
    {"chat_id": -1001498669562, "title": "Бананы"},
]

PREDEFINED_CHATS = [
    {"username": "gorbushka_moskva",      "title": "Горбушка Москва"},
    {"username": "gorbushka_sale",        "title": "Горбушка Sale"},
    {"username": "gorbushka13",           "title": "Горбушка"},
    {"username": "gorbushka_market_chat", "title": "Горбушка Market"},
    {"username": "gorbushka_opt",         "title": "Горбушка Опт"},
    {"username": "tamoshub",              "title": "Тамошхаб"},
    {"username": "Baraxolka_apple",       "title": "Барахолка Apple"},
    {"username": "savel_ru",              "title": "Савёл"},
    {"username": "AppleRUMoskva",         "title": "Apple RU Москва"},
    {"username": "gorbushka_digital",     "title": "Горбушка Digital"},
    {"username": "gorbushka_trade",       "title": "Горбушка Trade"},
]
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://sellbuybot.dieza.net")
WEBAPP_PORT = int(os.getenv("WEBAPP_PORT", "8080"))
DB_PATH = "database.db"
AUTOPOST_MIN_INTERVAL = 1800   # секунд (30 минут)
HISTORY_DAYS = 302

# ── Расписание парсера цен ──────────────────────────────────
# Магазин/ТЦ работает 10:00–21:00. Вне окна парсер спит.
# Утром (до PEAK_END) сканируем часто, днём — раз в час.
PARSER_TZ          = "Europe/Moscow"   # UTC+3 (Москва/Минск)
PARSER_WORK_START  = 10                # час открытия (вкл.)
PARSER_WORK_END    = 20                # час закрытия (выкл.)
PARSER_PEAK_END    = 12                # до этого часа — частый скан
PARSER_SCAN_PEAK   = 900               # интервал утром, сек (15 мин)
PARSER_SCAN_NORMAL = 900               # интервал днём, сек (15 мин): у поставщиков
                                       # цена меняется по нескольку раз в день
PARSER_SCAN_DEPTH  = 150               # сколько последних сообщений сканировать
SSL_CERT = "/etc/letsencrypt/live/bot.dieza.net/fullchain.pem"
SSL_KEY = "/etc/letsencrypt/live/bot.dieza.net/privkey.pem"

GEMINI_API_KEY = _required("GEMINI_API_KEY")

PARSER_MASTER_SHEET_ID = "1LxjQPb7Q6GOgC0L8BV5CB3N3r4PYZDmt7FvsUTxMoLE"
PARSER_TILDA_SHEET_ID = "1JjV4hfxCp7KUnk4cRDPB04m2s3RhIxKWxHKAJ1UAqhQ"
PARSER_AVITO_SHEET_ID = "1bX0kGB4aXZg9nqooQn36OQVlEP8JlqSSJTAy8SjZsmY"
PARSER_MARKUP_SHEET_ID = "1IH2OKG8w3_hwLksRLuaYBLQxecZ9yT5JGAj5x0cgxHM"
GSHEETS_CREDS_FILE = "service_account.json"

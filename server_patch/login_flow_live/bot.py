# ===== BOT.PY =====
import csv
import io
import json
import logging
import re
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton, WebAppInfo, BotCommand,
    LabeledPrice, PreCheckoutQuery,
)
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from config import BOT_TOKEN, ADMIN_ID, ADMIN_IDS, WEBAPP_URL, PRICE_MANAGERS
from database import (
    get_user, save_user, get_radar_settings, save_radar_settings,
    get_pricelist, add_pricelist_item, delete_pricelist_item, upsert_pricelist_items,
    get_templates, get_template, add_template, update_template, delete_template,
    get_stats, get_top_wtb, get_top_wts,
    add_blacklist, remove_blacklist, get_blacklist, is_blacklisted, update_blacklist_types,
    submit_chat_request, get_pending_chats, approve_chat, reject_chat,
    get_user_stats,
    get_autopost_settings, save_autopost_settings,
    get_autoreply_settings, save_autoreply_settings,
    mark_listing_spam, update_listing_category, get_listing,
    get_categories_tree, get_category, add_category,
    approve_category, get_pending_categories, build_breadcrumbs,
    match_pricelist, update_listing_type,
    get_admin_stats_hour, get_admin_log_recent,
    get_parser_stats, get_parser_items, upsert_parser_item, clear_manual_parser_items, clear_parser_items,
    get_saved_requests,
    get_active_subscription, save_subscription,
    save_type_correction,
    get_parser_message_links, add_parser_message_link, delete_parser_message_link,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
dp = Dispatcher()
router = Router()
dp.include_router(router)

# ── Text hash (for type-correction learning) ───────────────────────────────────

def _is_staff(uid: int) -> bool:
    """Сотрудник магазина: владелец или менеджер цен — им доступна панель."""
    return uid in set(ADMIN_IDS) | set(PRICE_MANAGERS)


async def _can_use_pro(uid: int) -> bool:
    """Кто пользуется рабочими функциями бота (свой аккаунт, свой радар,
    своя рассылка): сотрудники магазина и любой с активной PRO-подпиской."""
    if _is_staff(uid):
        return True
    try:
        from database import get_active_subscription
        return bool(await get_active_subscription(uid))
    except Exception:
        return False


def _wa_url(page: str, uid: int) -> str:
    """URL мини-аппа с подписанным токеном доступа. Токен даёт вход даже когда
    Telegram не передал initData (восстановленный из кэша вебвью и т.п.) —
    тот же механизм, что у команды /web."""
    from webapp_server import make_web_token
    return f"{WEBAPP_URL}/{page}?uid={uid}&token={make_web_token(uid)}"


async def _send_web_access(message: Message) -> None:
    """Проверяет сотрудника и выдаёт персональную кнопку входа в панель."""
    from webapp_server import WEB_TOKEN_TTL

    uid = message.from_user.id
    if uid not in set(ADMIN_IDS) | set(PRICE_MANAGERS):
        await message.answer("⛔ Доступ к панели только для сотрудников магазина.")
        return

    page = "index.html" if uid in set(ADMIN_IDS) else "prices.html"
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="Открыть панель",
            url=_wa_url(page, uid),
        )
    ]])
    days = WEB_TOKEN_TTL // 86400
    await message.answer(
        "✅ Аккаунт подтверждён.\n\n"
        f"Доступ действует {days} дней. Нажмите кнопку ниже:",
        reply_markup=keyboard,
    )


def _text_hash_bot(text: str) -> str:
    import hashlib
    normalized = re.sub(r'[^\w]', '', text.lower())
    return hashlib.md5(normalized.encode()).hexdigest()[:12]


# ── Navigation stack (in-memory) ───────────────────────────────────────────────
_current_screen: dict[int, str] = {}
_nav_stacks: dict[int, list] = {}


def _nav_enter(uid: int, new_screen: str):
    """Пушит текущий экран в стек и ставит новый как текущий."""
    prev = _current_screen.get(uid, "main")
    if prev != new_screen:
        stack = _nav_stacks.setdefault(uid, [])
        stack.append(prev)
        _nav_stacks[uid] = stack[-8:]
    _current_screen[uid] = new_screen


def _nav_reset(uid: int):
    _current_screen[uid] = "main"
    _nav_stacks[uid] = []


def _nav_back(uid: int) -> str:
    stack = _nav_stacks.get(uid, [])
    if stack:
        prev = stack.pop()
        _current_screen[uid] = prev
        return prev
    _current_screen[uid] = "main"
    return "main"


async def set_bot_commands():
    commands = [
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="stop", description="Остановить все процессы"),
        BotCommand(command="radar", description="Перехват запросов"),
        BotCommand(command="price", description="Мои прайсы"),
        BotCommand(command="analytics", description="Анализ рынка"),
        BotCommand(command="admin", description="Панель администратора"),
        BotCommand(command="stats", description="[Admin] Статистика за час"),
        BotCommand(command="log", description="[Admin] Последние 20 сообщений"),
        BotCommand(command="restart", description="[Admin] Перезапустить бота"),
        BotCommand(command="web", description="Веб-панель в браузере"),
        BotCommand(command="auth", description="Авторизовать Telegram аккаунт"),
        BotCommand(command="logout", description="Отозвать авторизацию аккаунта"),
    ]
    await bot.set_my_commands(commands)


# ── Keyboards ──────────────────────────────────────────────────────────────────

def main_menu_kb(is_admin: bool = False, is_price_manager: bool = False, uid: int = 0):
    pricelist_btn = KeyboardButton(
        text="📋 Мои прайсы", 
        web_app=WebAppInfo(url=_wa_url("pricelist.html", uid))
    ) if uid else KeyboardButton(text="📋 Мои прайсы")
    
    keyboard = [
        [KeyboardButton(text="🎯 Перехват запросов"), KeyboardButton(text="📮 Автопостинг")],
        [pricelist_btn, KeyboardButton(text="📊 Анализ рынка")],
        [KeyboardButton(text="💬 Шаблоны ответов"), KeyboardButton(text="🤖 Автоответчик")],
        [KeyboardButton(text="📨 Запросы")],
        [KeyboardButton(text="⚙️ Настройки"), KeyboardButton(text="👤 Мой профиль")],
    ]
    if is_admin:
        keyboard.append([KeyboardButton(text="📈 Статистика"), KeyboardButton(text="📝 Лог")])
    if is_admin or is_price_manager:
        prices_btn = KeyboardButton(
            text="💰 Наши цены",
            web_app=WebAppInfo(url=_wa_url("prices.html", uid)),
        ) if uid else KeyboardButton(text="💰 Наши цены")
        keyboard.append([prices_btn])
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


def main_menu_kb_for(uid: int) -> ReplyKeyboardMarkup:
    """Строит главное меню с учётом прав конкретного пользователя."""
    return main_menu_kb(is_admin=(uid in ADMIN_IDS), is_price_manager=(uid in PRICE_MANAGERS), uid=uid)


def parser_menu_kb(uid=0):
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="⚙️ Настройки парсера", web_app=WebAppInfo(url=_wa_url("parser.html", uid)))],
        [KeyboardButton(text="Обновить базу"), KeyboardButton(text="Очистить базу")],
        [KeyboardButton(text="Обновить Мастер-таблицу"), KeyboardButton(text="Очистить таблицу")],
        [KeyboardButton(text="Загрузить прайс"), KeyboardButton(text="Меню")],
    ], resize_keyboard=True)



def _upload_kb():
    """Keyboard shown while in upload mode."""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="✅ Завершить загрузку")]],
        resize_keyboard=True
    )


def requests_menu_kb(uid=0):
    btn = (
        KeyboardButton(text="📝 Конструктор запросов", web_app=WebAppInfo(url=_wa_url("requests.html", uid)))
        if uid else KeyboardButton(text="📝 Конструктор запросов")
    )
    return ReplyKeyboardMarkup(keyboard=[
        [btn],
        [KeyboardButton(text="🔙 Меню")],
    ], resize_keyboard=True)


def profile_menu_kb():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="💎 Подписка")],
        [KeyboardButton(text="🔙 Меню")],
    ], resize_keyboard=True)


SUBSCRIPTION_PLANS = {
    "pro":   {"name": "Pro",   "stars": 1000, "rub": 1500, "emoji": "⚡"},
    "max":   {"name": "Max",   "stars": 2000, "rub": 2500, "emoji": "🔥"},
    "ultra": {"name": "Ultra", "stars": 3000, "rub": 4000, "emoji": "💎"},
}


def subscription_plans_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚡ Pro — 1 000 ⭐ (~1 500 руб)", callback_data="sub_buy_pro")],
        [InlineKeyboardButton(text="🔥 Max — 2 000 ⭐ (~2 500 руб)", callback_data="sub_buy_max")],
        [InlineKeyboardButton(text="💎 Ultra — 3 000 ⭐ (~4 000 руб)", callback_data="sub_buy_ultra")],
    ])


def radar_menu_kb(uid=0, status="stopped", show_wtb=1, show_wts=1, show_spam=0, show_ignored=0):
    settings_btn = (
        KeyboardButton(text="⚙️ Настройки", web_app=WebAppInfo(url=_wa_url("radar.html", uid)))
        if uid
        else KeyboardButton(text="⚙️ Настройки")
    )
    if status == "active":
        row1 = [KeyboardButton(text="⏹ Стоп"), settings_btn]
    else:
        row1 = [KeyboardButton(text="▶️ Запуск"), settings_btn]
    wtb_txt = "🟢 Спрос (вкл.)" if show_wtb else "🔴 Спрос (выкл.)"
    wts_txt = "🟢 Предложения (вкл.)" if show_wts else "🔴 Предложения (выкл.)"
    spam_txt = "🚫 Спам: Показан" if show_spam else "🚫 Спам: Скрыт"
    ignored_txt = "👤 Игнор: показан" if show_ignored else "👤 Игнор: скрыт"
    return ReplyKeyboardMarkup(
        keyboard=[
            row1,
            [KeyboardButton(text=wtb_txt), KeyboardButton(text=wts_txt)],
            [
                KeyboardButton(text="📋 Мои прайсы", web_app=WebAppInfo(url=_wa_url("pricelist.html", uid))) if uid else KeyboardButton(text="📋 Мои прайсы"),
                KeyboardButton(text="💬 Шаблоны ответов"),
                KeyboardButton(text="🤖 Автоответчик"),
            ],
            [KeyboardButton(text=spam_txt), KeyboardButton(text=ignored_txt)],
            [KeyboardButton(text="◀️ Назад")],
        ],
        resize_keyboard=True,
    )


def autopost_menu_kb(status="stopped"):
    if status == "active":
        row1 = [KeyboardButton(text="⏸ Пауза постинга"), KeyboardButton(text="⏹ Стоп постинг")]
    elif status == "paused":
        row1 = [KeyboardButton(text="📮 Запустить рассылку"), KeyboardButton(text="⏹ Стоп постинг")]
    else:
        row1 = [KeyboardButton(text="📮 Запустить рассылку")]
    return ReplyKeyboardMarkup(
        keyboard=[row1, [KeyboardButton(text="⚙️ Настройки постинга")], [KeyboardButton(text="◀️ Назад")]],
        resize_keyboard=True,
    )


def autoreply_menu_kb(uid=0, enabled=False):
    row1 = (
        [KeyboardButton(text="❌ Выключить автоответ")]
        if enabled
        else [KeyboardButton(text="✅ Включить автоответ")]
    )
    rules_btn = (
        KeyboardButton(text="🔗 Связки ответов",
                       web_app=WebAppInfo(url=_wa_url("rules.html", uid)))
        if uid else KeyboardButton(text="🔗 Связки ответов")
    )
    return ReplyKeyboardMarkup(
        keyboard=[
            row1,
            [KeyboardButton(text="⚙️ Настроить правила")],
            [rules_btn],
            [KeyboardButton(text="◀️ Назад")],
        ],
        resize_keyboard=True,
    )


def pricelist_menu_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📂 Открыть управление базой")],
            [KeyboardButton(text="◀️ Назад")],
        ],
        resize_keyboard=True,
    )


def analytics_menu_kb(uid: int = 0):
    btn = (
        KeyboardButton(text="📊 Аналитика", web_app=WebAppInfo(url=_wa_url("analytics.html", uid)))
        if uid else KeyboardButton(text="📊 Аналитика")
    )
    return ReplyKeyboardMarkup(
        keyboard=[
            [btn],
            [KeyboardButton(text="◀️ Назад")],
        ],
        resize_keyboard=True,
    )


def templates_menu_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📝 Мои шаблоны"), KeyboardButton(text="➕ Новый шаблон")],
            [KeyboardButton(text="◀️ Назад")],
        ],
        resize_keyboard=True,
    )


def settings_menu_kb(uid: int = 0):
    auth_btn = (
        KeyboardButton(
            text="🔑 Авторизация аккаунта",
            web_app=WebAppInfo(url=_wa_url("auth.html", uid)),
        )
        if uid else KeyboardButton(text="🔑 Авторизация аккаунта")
    )
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👥 Аккаунты"), KeyboardButton(text="🚫 Игнор-лист")],
            [auth_btn],
            [KeyboardButton(text="🔄 Обновить данные")],
            [KeyboardButton(text="➕ Предложить чат"), KeyboardButton(text="❓ Справка")],
            [KeyboardButton(text="◀️ Назад")],
        ],
        resize_keyboard=True,
    )


def back_only_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="◀️ Назад")]],
        resize_keyboard=True,
    )


def listing_buttons_kb(listing_id, sender_username="", user_id=0, sender_id=0, linked_tpl_id=0, linked_tpl_name=""):
    u = sender_username or "none"
    row3 = [
        InlineKeyboardButton(text="💬 Ответить", callback_data=f"reply_{listing_id}_{u}"),
    ]
    if linked_tpl_id:
        lbl = f"⚡ {linked_tpl_name}" if linked_tpl_name else "⚡ Быстрый шаблон"
        row3.append(InlineKeyboardButton(
            text=lbl,
            callback_data=f"sendtpl_{listing_id}_{u}_{linked_tpl_id}"
        ))
    row3.append(InlineKeyboardButton(text="💬 Шаблоном", callback_data=f"tplreply_{listing_id}_{u}"))
    if sender_username and sender_username not in ("", "none"):
        row3.append(InlineKeyboardButton(text="💬 Лично", url=f"https://t.me/{sender_username}"))
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🚫 Спам", callback_data=f"spam_{listing_id}"),
                InlineKeyboardButton(text="👤 Игнор", callback_data=f"ignore_{listing_id}"),
            ],
            [
                InlineKeyboardButton(text="⚙️ Изменить категорию", callback_data=f"editcat_{listing_id}"),
                InlineKeyboardButton(text="⚙️ Изменить перехват", callback_data=f"chgtype_{listing_id}"),
            ],
            row3,
        ]
    )


def type_select_kb(listing_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔵 Спрос", callback_data=f"settype_{listing_id}_wtb"),
                InlineKeyboardButton(text="🟠 Предложение", callback_data=f"settype_{listing_id}_wts"),
            ],
            [
                InlineKeyboardButton(text="🛠 Услуги", callback_data=f"settype_{listing_id}_service"),
                InlineKeyboardButton(text="💰 Крипта", callback_data=f"settype_{listing_id}_crypto"),
            ],
            [
                InlineKeyboardButton(text="🏪 Выкуп техники", callback_data=f"settype_{listing_id}_buyout"),
                InlineKeyboardButton(text="💳 Обмен валюты", callback_data=f"settype_{listing_id}_exchange"),
            ],
            [
                InlineKeyboardButton(text="📦 Хранение", callback_data=f"settype_{listing_id}_storage"),
                InlineKeyboardButton(text="🔧 Ремонт техники", callback_data=f"settype_{listing_id}_repair"),
            ],
            [
                InlineKeyboardButton(text="🚚 Курьерская доставка", callback_data=f"settype_{listing_id}_delivery"),
                InlineKeyboardButton(text="🛡 Гарантия и страховка", callback_data=f"settype_{listing_id}_warranty"),
            ],
            [
                InlineKeyboardButton(text="❓ Прочее", callback_data=f"settype_{listing_id}_other"),
            ],
            [InlineKeyboardButton(text="◀️ Назад", callback_data=f"cancelrecat_{listing_id}")],
        ]
    )


def listing_edit_kb(listing_id, is_admin=False):
    buttons = []
    if is_admin:
        buttons.append([
            InlineKeyboardButton(text="🔵 Спрос", callback_data=f"settype_{listing_id}_wtb"),
            InlineKeyboardButton(text="🟠 Предложение", callback_data=f"settype_{listing_id}_wts"),
        ])
        buttons.append([
            InlineKeyboardButton(text="🛠 Услуги", callback_data=f"settype_{listing_id}_service"),
            InlineKeyboardButton(text="💰 Крипта", callback_data=f"settype_{listing_id}_crypto"),
        ])
        buttons.append([
            InlineKeyboardButton(text="🏪 Выкуп техники", callback_data=f"settype_{listing_id}_buyout"),
            InlineKeyboardButton(text="💳 Обмен валюты", callback_data=f"settype_{listing_id}_exchange"),
        ])
        buttons.append([
            InlineKeyboardButton(text="📦 Хранение", callback_data=f"settype_{listing_id}_storage"),
            InlineKeyboardButton(text="🔧 Ремонт техники", callback_data=f"settype_{listing_id}_repair"),
        ])
        buttons.append([
            InlineKeyboardButton(text="🚚 Курьерская доставка", callback_data=f"settype_{listing_id}_delivery"),
            InlineKeyboardButton(text="🛡 Гарантия и страховка", callback_data=f"settype_{listing_id}_warranty"),
        ])
        buttons.append([
            InlineKeyboardButton(text="❓ Прочее", callback_data=f"settype_{listing_id}_other"),
        ])
    buttons.append([
        InlineKeyboardButton(text="📂 Изменить категорию", callback_data=f"editcat_{listing_id}"),
    ])
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data=f"cancelrecat_{listing_id}"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def category_select_kb(categories, listing_id):
    buttons = [
        [InlineKeyboardButton(text=c["name"], callback_data=f"setcat_{listing_id}_{c['id']}")]
        for c in categories
    ]
    buttons.append([InlineKeyboardButton(text="➕ Добавить новую", callback_data=f"newcat_{listing_id}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data=f"cancelrecat_{listing_id}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def template_select_kb(templates, listing_id, username, default_tpl_id=0):
    buttons = []
    for t in templates:
        is_default = t['id'] == default_tpl_id
        label = ("✅ " if is_default else "📝 ") + (t.get('name') or t['text'][:25])
        buttons.append([InlineKeyboardButton(
            text=label,
            callback_data=f"sendtpl_{listing_id}_{username}_{t['id']}",
        )])
    buttons.append([InlineKeyboardButton(text="❌ Отмена", callback_data=f"cancelrecat_{listing_id}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ignore_type_kb(listing_id):
    """Keyboard to choose what type of messages to ignore from a user."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔵 Только спрос (куплю)", callback_data=f"ignoretype_{listing_id}_wtb"),
            InlineKeyboardButton(text="🟠 Только предложения (продам)", callback_data=f"ignoretype_{listing_id}_wts"),
        ],
        [
            InlineKeyboardButton(text="🚷 Оба типа", callback_data=f"ignoretype_{listing_id}_both"),
            InlineKeyboardButton(text="❌ Отмена", callback_data="cancelaction"),
        ]
    ])


# ── FSM States ─────────────────────────────────────────────────────────────────

class TemplateStates(StatesGroup):
    waiting_name = State()
    waiting_text = State()


class ReplyStates(StatesGroup):
    waiting_text = State()


class BlacklistStates(StatesGroup):
    waiting_username = State()


class AddChatStates(StatesGroup):
    waiting_link = State()


class NewCategoryStates(StatesGroup):
    waiting_name = State()


class PriceUploadStates(StatesGroup):
    waiting_data = State()


class LinkAddStates(StatesGroup):
    waiting_url = State()


# ── Core commands ──────────────────────────────────────────────────────────────

@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    _nav_reset(message.from_user.id)
    await save_user({
        "user_id": message.from_user.id,
        "username": message.from_user.username or "",
        "first_name": message.from_user.first_name or "",
        "started_at": datetime.now().isoformat(),
    })
    start_arg = (message.text or "").split(maxsplit=1)
    if len(start_arg) == 2 and start_arg[1].startswith("login_"):
        challenge = start_arg[1][len("login_"):]
        if not _is_staff(message.from_user.id):
            await message.answer("⛔ Доступ к панели только для сотрудников магазина.")
            return
        from webapp_server import _web_login_pending, _purge_web_logins
        _purge_web_logins()
        if challenge not in _web_login_pending:
            await message.answer("Запрос входа истёк. Вернитесь на сайт и нажмите «Войти через Telegram» ещё раз.")
            return
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Подтвердить вход", callback_data=f"web_login:{challenge}")
        ]])
        await message.answer(
            "🔐 Вход в панель SellBuy на sellbuybot.dieza.net.\n"
            "Подтверждайте только если вы сами нажали «Войти через Telegram» на сайте.\n"
            "После подтверждения открытая вкладка сама покажет панель.",
            reply_markup=keyboard,
        )
        return
    if len(start_arg) == 2 and start_arg[1].strip().lower() == "web":
        await _send_web_access(message)
        return
    await message.answer(
        "👋 <b>Добро пожаловать в Торговый Снайпер!</b>\n\n"
        "🎯 Перехватывай запросы\n"
        "📋 Управляй прайсами\n"
        "📮 Автопостинг — автоматические сообщения в группы\n"
        "🤖 Автоответчик — автоматические ответы на запросы\n"
        "📊 Анализ рынка — полный анализ рынка\n"
        "📝 Добавляй и редактируй шаблоны ответов\n\n"
        "Выбери раздел 👇",
        reply_markup=main_menu_kb_for(message.from_user.id),
    )


@router.callback_query(F.data.startswith("web_login:"))
async def confirm_web_login(callback: CallbackQuery):
    """Явное подтверждение входа владельцем Telegram-аккаунта."""
    if not _is_staff(callback.from_user.id):
        await callback.answer("Нет доступа к панели", show_alert=True)
        return
    from webapp_server import approve_web_login
    challenge = (callback.data or "").split(":", 1)[1]
    if not approve_web_login(challenge, callback.from_user.id):
        await callback.answer("Запрос истёк. Начните вход на сайте заново.", show_alert=True)
        return
    await callback.answer("Вход подтверждён")
    try:
        await callback.message.edit_text(
            "✅ Вход подтверждён. Вернитесь в Safari — открытая вкладка сама покажет панель."
        )
    except Exception:
        logger.exception("Could not update web login confirmation message")


@router.message(Command("restart"))
async def cmd_restart(message: Message, state: FSMContext):
    if message.fromuser.id not in ADMIN_IDS:
        await message.answer("⛔ Нет доступа")
        return
    await message.answer("🔄 Перезапускаю бота...")
    import subprocess
    subprocess.Popen(["systemctl", "restart", "sellbuybot"])


@router.message(Command("aggregate"))
async def cmd_aggregate(message: Message, state: FSMContext):
    """#4: Ручной запуск агрегации для старых данных."""
    if message.from_user.id not in ADMIN_IDS:
        return
    await message.answer("🔄 Запуск принудительной агрегации всех данных...")
    from database import aggregate_old_listings
    try:
        await aggregate_old_listings(cutoff_days=0)
        await message.answer("✅ Агрегация завершена успешно!")
    except Exception as e:
        await message.answer(f"❌ Ошибка агрегации: {e}")
@router.message(Command("stop"))
async def cmd_stop(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    s = await get_radar_settings(uid)
    if s:
        s["status"] = "stopped"
        await save_radar_settings(uid, s)
    ap = await get_autopost_settings(uid)
    if ap:
        ap["status"] = "stopped"
        await save_autopost_settings(uid, ap)
    ar = await get_autoreply_settings(uid)
    if ar:
        ar["enabled"] = 0
        await save_autoreply_settings(uid, ar)
    await message.answer("🛑 <b>Все процессы остановлены.</b>",
                         reply_markup=main_menu_kb_for(uid))


async def _render_screen(message: Message, screen: str, uid: int):
    """Рендерит экран по имени (для навигации назад)."""
    if screen == "radar":
        s = await get_radar_settings(uid) or {}
        status = s.get("status", "stopped")
        emoji = {"active": "🟢", "paused": "⏸", "stopped": "🔴"}.get(status, "🔴")
        status_ru = {"active": "АКТИВЕН", "paused": "НА ПАУЗЕ", "stopped": "ОСТАНОВЛЕН"}.get(status, status.upper())
        await message.answer(
            f"🎯 <b>Перехват запросов</b>\n\nСтатус: {emoji} <b>{status_ru}</b>",
            reply_markup=await _radar_kb(uid),
        )
    elif screen == "autopost":
        ap = await get_autopost_settings(uid)
        status = ap.get("status", "stopped") if ap else "stopped"
        await message.answer("📮 <b>Автопостинг</b>", reply_markup=autopost_menu_kb(status))
    elif screen == "pricelist":
        items = await get_pricelist(uid)
        await message.answer(
            f"📋 <b>Мои прайсы</b>\n\nПозиций: <b>{len(items)}</b>",
            reply_markup=pricelist_menu_kb(),
        )
    elif screen == "analytics":
        await message.answer("📊 <b>Анализ рынка</b>", reply_markup=analytics_menu_kb(uid))
    elif screen == "templates":
        await message.answer("💬 <b>Шаблоны ответов</b>", reply_markup=templates_menu_kb())
    elif screen == "autoreply":
        ar = await get_autoreply_settings(uid)
        enabled = bool(ar.get("enabled", 0)) if ar else False
        await message.answer("🤖 <b>Автоответчик</b>", reply_markup=autoreply_menu_kb(uid, enabled))
    elif screen == "settings":
        await message.answer("⚙️ <b>Настройки</b>", reply_markup=settings_menu_kb(uid))
    else:
        await message.answer("🏠 <b>Главное меню</b>",
                             reply_markup=main_menu_kb_for(uid))


@router.message(F.text == "◀️ Назад")
async def go_back(message: Message, state: FSMContext):
    await state.set_state(None)
    uid = message.from_user.id
    screen = _nav_back(uid)
    await _render_screen(message, screen, uid)


# Legacy support
@router.message(F.text.in_({"Меню", "🔙 Меню"}))
async def go_back_legacy(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    _nav_reset(uid)
    await message.answer("🏠 <b>Главное меню</b>",
                         reply_markup=main_menu_kb_for(uid))


# ── Radar module ───────────────────────────────────────────────────────────────

async def _radar_kb(uid: int) -> ReplyKeyboardMarkup:
    """Строит клавиатуру радара с текущими настройками из БД."""
    s = await get_radar_settings(uid) or {}
    return radar_menu_kb(
        uid=uid,
        status=s.get("status", "stopped"),
        show_wtb=int(s.get("show_wtb", 1)),
        show_wts=int(s.get("show_wts", 1)),
        show_spam=int(s.get("show_spam", 0)),
        show_ignored=int(s.get("show_ignored", 0)),
    )


@router.message(F.text == "🎯 Перехват запросов")
async def radar_module(message: Message):
    uid = message.from_user.id
    _nav_enter(uid, "radar")
    s = await get_radar_settings(uid) or {}
    status = s.get("status", "stopped")
    emoji = {"active": "🟢", "paused": "⏸", "stopped": "🔴"}.get(status, "🔴")
    status_ru = {"active": "АКТИВЕН", "paused": "НА ПАУЗЕ", "stopped": "ОСТАНОВЛЕН"}.get(status, status.upper())
    # Update reply keyboard
    await message.answer(
        f"Статус радара: {emoji} {status_ru}",
        reply_markup=await _radar_kb(uid),
    )
    # Welcome message with inline actions
    inline_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="⚙️ Настройки фильтров",
            web_app=WebAppInfo(url=_wa_url("radar.html", uid)),
        )],
        [InlineKeyboardButton(text="▶️ Запустить", callback_data="radar_start")],
    ])
    await message.answer(
        f"🎯 <b>Перехват запросов</b>\n\n"
        "Перехватывает объявления о купле-продаже из торговых чатов и присылает их тебе.\n\n"
        "⚙️ Настрой фильтры — выбери категории, бренды и ключевые слова.\n"
        "▶️ Запусти радар — объявления начнут приходить в реальном времени.",
        reply_markup=inline_kb,
    )


@router.message(F.text == "▶️ Запуск")
async def radar_start(message: Message):
    uid = message.from_user.id
    s = await get_radar_settings(uid) or {}
    s["status"] = "active"
    s["user_id"] = uid
    s.setdefault("show_wtb", 1)
    s.setdefault("show_wts", 1)
    s.setdefault("show_spam", 0)
    s.setdefault("show_ignored", 0)
    await save_radar_settings(uid, s)
    await message.answer(
        "🟢 <b>Радар запущен!</b>",
        reply_markup=radar_menu_kb(
            uid=uid, status="active",
            show_wtb=int(s.get("show_wtb", 1)),
            show_wts=int(s.get("show_wts", 1)),
            show_spam=int(s.get("show_spam", 0)),
            show_ignored=int(s.get("show_ignored", 0)),
        ),
    )


@router.message(F.text == "⏹ Стоп")
async def radar_stop(message: Message):
    uid = message.from_user.id
    s = await get_radar_settings(uid) or {}
    s["status"] = "stopped"
    await save_radar_settings(uid, s)
    await message.answer(
        "🔴 <b>Радар остановлен</b>",
        reply_markup=radar_menu_kb(
            uid=uid, status="stopped",
            show_wtb=int(s.get("show_wtb", 1)),
            show_wts=int(s.get("show_wts", 1)),
            show_spam=int(s.get("show_spam", 0)),
            show_ignored=int(s.get("show_ignored", 0)),
        ),
    )


@router.callback_query(F.data == "radar_start")
async def cb_radar_start_inline(call: CallbackQuery):
    uid = call.from_user.id
    s = await get_radar_settings(uid) or {}
    s["status"] = "active"
    s["user_id"] = uid
    s.setdefault("show_wtb", 1)
    s.setdefault("show_wts", 1)
    s.setdefault("show_spam", 0)
    s.setdefault("show_ignored", 0)
    await save_radar_settings(uid, s)
    await call.answer("🟢 Радар запущен!")
    await call.message.answer(
        "🟢 <b>Радар запущен!</b>",
        reply_markup=await _radar_kb(uid),
    )


@router.message(F.text.in_({"🟢 Спрос (вкл.)", "🔴 Спрос (выкл.)"}))
async def radar_toggle_wtb(message: Message):
    uid = message.from_user.id
    s = await get_radar_settings(uid) or {}
    s["show_wtb"] = 0 if s.get("show_wtb", 1) else 1
    await save_radar_settings(uid, s)
    await message.answer(
        f"{'🟢 Спрос включён' if s['show_wtb'] else '🔴 Спрос выключен'}",
        reply_markup=await _radar_kb(uid),
    )


@router.message(F.text.in_({"🟢 Предложения (вкл.)", "🔴 Предложения (выкл.)"}))
async def radar_toggle_wts(message: Message):
    uid = message.from_user.id
    s = await get_radar_settings(uid) or {}
    s["show_wts"] = 0 if s.get("show_wts", 1) else 1
    await save_radar_settings(uid, s)
    await message.answer(
        f"{'🟢 Предложения включены' if s['show_wts'] else '🔴 Предложения выключены'}",
        reply_markup=await _radar_kb(uid),
    )


@router.message(F.text.in_({"🚫 Спам: Скрыт", "🚫 Спам: Показан"}))
async def radar_toggle_spam(message: Message):
    uid = message.from_user.id
    s = await get_radar_settings(uid) or {}
    s["show_spam"] = 0 if s.get("show_spam", 0) else 1
    await save_radar_settings(uid, s)
    await message.answer(
        f"{'🚫 Спам показан' if s['show_spam'] else '🚫 Спам скрыт'}",
        reply_markup=await _radar_kb(uid),
    )


@router.message(F.text.in_({"👤 Игнор: скрыт", "👤 Игнор: показан"}))
async def radar_toggle_ignored(message: Message):
    uid = message.from_user.id
    s = await get_radar_settings(uid) or {}
    s["show_ignored"] = 0 if s.get("show_ignored", 0) else 1
    await save_radar_settings(uid, s)
    await message.answer(
        f"{'👤 Объявления из игнора показаны' if s['show_ignored'] else '👤 Объявления из игнора скрыты'}",
        reply_markup=await _radar_kb(uid),
    )


# ── Autopost module ────────────────────────────────────────────────────────────

@router.message(F.text == "📮 Автопостинг")
async def autopost_module(message: Message):
    uid = message.from_user.id
    _nav_enter(uid, "autopost")
    ap = await get_autopost_settings(uid)
    status = ap.get("status", "stopped") if ap else "stopped"
    emoji = {"active": "🟢", "paused": "⏸", "stopped": "🔴"}.get(status, "🔴")
    await message.answer(
        f"📮 <b>Автопостинг</b>\n\nСтатус: {emoji} <b>{status.upper()}</b>\n\n"
        "Настрой расписание и выбери чаты для публикации 👇",
        reply_markup=autopost_menu_kb(status),
    )


@router.message(F.text == "📮 Запустить рассылку")
async def autopost_start(message: Message):
    uid = message.from_user.id
    if not await _can_use_pro(uid):
        await message.answer(
            "⛔ Автопостинг входит в PRO-подписку.\n"
            "Оформить: 💎 Подписка в меню.")
        return
    ap = await get_autopost_settings(uid) or {}
    ap["status"] = "active"
    ap["user_id"] = uid
    ap.setdefault("interval_min", 30)
    ap.setdefault("chats", [])
    await save_autopost_settings(uid, ap)
    await message.answer("🟢 <b>Автопостинг запущен!</b>", reply_markup=autopost_menu_kb("active"))


@router.message(F.text == "⏸ Пауза постинга")
async def autopost_pause(message: Message):
    uid = message.from_user.id
    ap = await get_autopost_settings(uid) or {}
    ap["status"] = "paused"
    await save_autopost_settings(uid, ap)
    await message.answer("⏸ <b>Автопостинг на паузе</b>", reply_markup=autopost_menu_kb("paused"))


@router.message(F.text == "⏹ Стоп постинг")
async def autopost_stop(message: Message):
    uid = message.from_user.id
    ap = await get_autopost_settings(uid) or {}
    ap["status"] = "stopped"
    await save_autopost_settings(uid, ap)
    await message.answer("🔴 <b>Автопостинг остановлен</b>", reply_markup=autopost_menu_kb("stopped"))


@router.message(F.text == "⚙️ Настройки постинга")
async def autopost_settings_btn(message: Message):
    uid = message.from_user.id
    url = _wa_url("autopost.html", uid)
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⚙️ Открыть настройки постинга", web_app=WebAppInfo(url=url))],
            [KeyboardButton(text="◀️ Назад")],
        ],
        resize_keyboard=True,
    )
    await message.answer("⚙️ <b>Настройки автопостинга</b>\n\nОткрой настройки для выбора чатов и расписания:", reply_markup=kb)


# ── Pricelist module ───────────────────────────────────────────────────────────

@router.message(F.text == "📋 Мои прайсы")
async def pricelist_module(message: Message):
    uid = message.from_user.id
    _nav_enter(uid, "pricelist")
    url = _wa_url("pricelist.html", uid)
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📂 Управление базой", web_app=WebAppInfo(url=url))],
            [KeyboardButton(text="◀️ Назад")],
        ],
        resize_keyboard=True,
    )
    await message.answer("📂 Открой управление базой для изменения списка ваших товаров:", reply_markup=kb)



# ── Analytics module ───────────────────────────────────────────────────────────

@router.message(F.text == "📊 Анализ рынка")
async def analytics_module(message: Message):
    uid = message.from_user.id
    _nav_enter(uid, "analytics")
    stats = await get_stats()
    await message.answer(
        f"📊 <b>Анализ рынка</b>\n\n"
        f"За последние 30 дней:\n"
        f"📨 Всего: <b>{stats['total']}</b>\n"
        f"🟢 Спрос (WTB): <b>{stats['wtb']}</b>\n"
        f"🔵 Предложения (WTS): <b>{stats['wts']}</b>\n"
        f"🚫 Спам: <b>{stats['spam']}</b>\n\n"
        "Открой аналитику для детального анализа 👇",
        reply_markup=analytics_menu_kb(uid),
    )


# ── Templates module ───────────────────────────────────────────────────────────

@router.message(F.text == "💬 Шаблоны ответов")
async def templates_module(message: Message):
    uid = message.from_user.id
    _nav_enter(uid, "templates")
    url = _wa_url("templates.html", uid)
    templates = await get_templates(uid)
    await message.answer(
        f"💬 <b>Шаблоны ответов</b>\n\nШаблонов: <b>{len(templates)}</b>\n\n"
        "Создавай, редактируй и удаляй шаблоны 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📝 Управление шаблонами", web_app=WebAppInfo(url=url))],
        ]),
    )


@router.message(TemplateStates.waiting_name)
async def new_template_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await state.set_state(TemplateStates.waiting_text)
    await message.answer("✏️ Теперь введите текст шаблона:")


@router.message(TemplateStates.waiting_text)
async def new_template_text(message: Message, state: FSMContext):
    data = await state.get_data()
    uid = message.from_user.id
    await add_template(uid, data["name"], message.text)
    await state.clear()
    await message.answer(f"✅ Шаблон «{data['name']}» сохранён!", reply_markup=templates_menu_kb())


# ── Autoreply module ───────────────────────────────────────────────────────────

@router.message(F.text == "🤖 Автоответчик")
async def autoreply_module(message: Message):
    uid = message.from_user.id
    _nav_enter(uid, "autoreply")
    ar = await get_autoreply_settings(uid)
    enabled = bool(ar.get("enabled", 0)) if ar else False
    status_text = "🟢 Включён" if enabled else "🔴 Выключен"
    url = _wa_url("autoreply.html", uid)
    await message.answer(
        f"🤖 <b>Автоответчик</b>\n\nСтатус: {status_text}\n\n"
        "Автоматически отвечает на запросы, совпадающие с вашим прайсом.\n"
        "Работает только при полном совпадении бренда и продукта.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⚙️ Настроить правила", web_app=WebAppInfo(url=url))],
        ]),
    )


@router.message(F.text == "✅ Включить автоответ")
async def autoreply_enable(message: Message):
    uid = message.from_user.id
    ar = await get_autoreply_settings(uid) or {}
    ar["enabled"] = 1
    ar.setdefault("rules", "[]")
    await save_autoreply_settings(uid, ar)
    await message.answer("✅ <b>Автоответчик включён!</b>", reply_markup=autoreply_menu_kb(uid, True))


@router.message(F.text == "❌ Выключить автоответ")
async def autoreply_disable(message: Message):
    uid = message.from_user.id
    ar = await get_autoreply_settings(uid) or {}
    ar["enabled"] = 0
    await save_autoreply_settings(uid, ar)
    await message.answer("❌ <b>Автоответчик выключен</b>", reply_markup=autoreply_menu_kb(uid, False))


@router.message(F.text == "⚙️ Настроить правила")
async def autoreply_settings_btn(message: Message):
    uid = message.from_user.id
    url = _wa_url("autoreply.html", uid)
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⚙️ Правила автоответчика", web_app=WebAppInfo(url=url))],
            [KeyboardButton(text="◀️ Назад")],
        ],
        resize_keyboard=True,
    )
    await message.answer("⚙️ Настройки правил автоответчика:", reply_markup=kb)


# ── Settings module ────────────────────────────────────────────────────────────

@router.message(F.text == "⚙️ Настройки")
async def settings_module(message: Message):
    uid = message.from_user.id
    _nav_enter(uid, "settings")
    await message.answer(
        "⚙️ <b>Настройки</b>\n\nУправление аккаунтами и фильтрами 👇",
        reply_markup=settings_menu_kb(uid),
    )


@router.message(F.text == "👥 Аккаунты")
async def accounts_info(message: Message):
    import sessions as user_sessions
    uid = message.from_user.id
    authorised = await user_sessions.is_authorised(uid)
    auth_status = "✅ авторизован" if authorised else "❌ не авторизован"
    await message.answer(
        "👥 <b>Аккаунты</b>\n\n"
        f"🤖 Бот-аккаунт: активен\n"
        f"👤 Userbot (Pyrogram): активен\n"
        f"🔑 Ваш Telegram-аккаунт: {auth_status}\n\n"
        "Используйте кнопку «🔑 Авторизация аккаунта» для входа.",
        reply_markup=settings_menu_kb(uid),
    )


@router.message(F.text == "🚫 Игнор-лист")
async def blacklist_menu(message: Message):
    uid = message.from_user.id
    bl = await get_blacklist(uid)
    if not bl:
        text = "🚫 <b>Игнор-лист пуст</b>"
    else:
        text = "🚫 <b>Игнор-лист:</b>\n\n"
        for item in bl:
            name = item.get("blocked_username") or str(item["blocked_user_id"])
            text += f"• @{name}\n"
    buttons = [[InlineKeyboardButton(text="➕ Добавить в игнор", callback_data="add_blacklist")]]
    if bl:
        for item in bl:
            name = item.get("blocked_username") or str(item["blocked_user_id"])
            buttons.append([
                InlineKeyboardButton(text=f"🗑 @{name}", callback_data=f"rmbl_{item['blocked_user_id']}"),
            ])
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))


@router.message(F.text == "➕ Предложить чат")
async def suggest_chat_start(message: Message, state: FSMContext):
    await state.set_state(AddChatStates.waiting_link)
    await message.answer(
        "➕ <b>Предложить чат для мониторинга</b>\n\n"
        "Отправьте ссылку на Telegram-чат (например: @chatname или https://t.me/chatname):",
        reply_markup=back_only_kb(),
    )


@router.message(AddChatStates.waiting_link)
async def suggest_chat_receive(message: Message, state: FSMContext):
    uid = message.from_user.id
    link = message.text.strip()
    await submit_chat_request(uid, link)
    await state.clear()
    await message.answer(
        "✅ <b>Заявка отправлена!</b>\n\nАдминистратор рассмотрит её в ближайшее время.",
        reply_markup=settings_menu_kb(uid),
    )


@router.message(F.text == "❓ Справка")
async def help_info(message: Message):
    uid = message.from_user.id
    await message.answer(
        "❓ <b>Справка</b>\n\n"
        "🎯 <b>Перехват запросов</b> — мониторинг чатов на запросы купли-продажи\n"
        "📮 <b>Автопостинг</b> — автоматическая публикация прайса в чаты\n"
        "📋 <b>Прайс и услуги</b> — управление базой товаров\n"
        "📊 <b>Анализ рынка</b> — статистика и аналитика\n"
        "💬 <b>Шаблоны</b> — быстрые ответы на запросы\n"
        "🤖 <b>Автоответчик</b> — автоматические ответы при совпадении с прайсом\n\n"
        "По вопросам обратитесь к администратору.",
        reply_markup=settings_menu_kb(uid),
    )


# ── Profile module ─────────────────────────────────────────────────────────────

@router.message(F.text == "👤 Мой профиль")
async def profile_module(message: Message):
    uid = message.from_user.id
    user = await get_user(uid)
    stats = await get_user_stats(uid)
    radar = await get_radar_settings(uid)
    autopost = await get_autopost_settings(uid)
    autoreply = await get_autoreply_settings(uid)
    sub = await get_active_subscription(uid)

    radar_status = radar.get("status", "stopped") if radar else "stopped"
    autopost_status = autopost.get("status", "stopped") if autopost else "stopped"
    autoreply_enabled = bool(autoreply.get("enabled", 0)) if autoreply else False

    name = (user.get("first_name", "") if user else "") or (message.from_user.first_name or "")
    username = (user.get("username", "") if user else "") or (message.from_user.username or "")

    emoji_r = {"active": "🟢", "paused": "⏸", "stopped": "🔴"}.get(radar_status, "🔴")
    emoji_a = {"active": "🟢", "paused": "⏸", "stopped": "🔴"}.get(autopost_status, "🔴")

    if sub:
        plan_info = SUBSCRIPTION_PLANS.get(sub['plan'], {})
        plan_emoji = plan_info.get('emoji', '💎')
        plan_name = plan_info.get('name', sub['plan'].capitalize())
        try:
            exp_dt = datetime.fromisoformat(sub['expires_at'])
            exp_str = exp_dt.strftime('%d.%m.%Y')
        except Exception:
            exp_str = sub['expires_at'][:10]
        sub_line = f"{plan_emoji} <b>{plan_name}</b> до {exp_str}"
    else:
        sub_line = "Нет активной подписки"

    await message.answer(
        f"👤 <b>Мой профиль</b>\n\n"
        f"Имя: <b>{name}</b>\n"
        f"Username: @{username}\n"
        f"ID: <code>{uid}</code>\n\n"
        f"📦 Позиций в прайсе: <b>{stats['pricelist_items']}</b>\n"
        f"💬 Шаблонов: <b>{stats['templates']}</b>\n"
        f"🚫 В игнор-листе: <b>{stats['blocked']}</b>\n\n"
        f"🎯 Радар: {emoji_r} {radar_status.upper()}\n"
        f"📮 Автопостинг: {emoji_a} {autopost_status.upper()}\n"
        f"🤖 Автоответчик: {'🟢 Включён' if autoreply_enabled else '🔴 Выключен'}\n\n"
        f"💎 Подписка: {sub_line}",
        reply_markup=profile_menu_kb(),
    )


# ── Subscription handlers ──────────────────────────────────────────────────────

@router.message(F.text == "💎 Подписка")
async def subscription_info(message: Message):
    uid = message.from_user.id
    sub = await get_active_subscription(uid)

    if sub:
        plan_info = SUBSCRIPTION_PLANS.get(sub['plan'], {})
        plan_emoji = plan_info.get('emoji', '💎')
        plan_name = plan_info.get('name', sub['plan'].capitalize())
        try:
            exp_dt = datetime.fromisoformat(sub['expires_at'])
            exp_str = exp_dt.strftime('%d.%m.%Y')
        except Exception:
            exp_str = sub['expires_at'][:10]
        status_text = (
            f"✅ У вас активна подписка <b>{plan_emoji} {plan_name}</b>\n"
            f"Действует до: <b>{exp_str}</b>\n\n"
            f"Вы можете продлить подписку или выбрать тариф выше:"
        )
    else:
        status_text = (
            "💎 <b>Подписка</b>\n\n"
            "Выберите тариф для доступа ко всем возможностям бота.\n"
            "Оплата производится через Telegram Stars ⭐\n\n"
            "Подписка действует <b>30 дней</b> с момента оплаты."
        )

    await message.answer(
        status_text,
        reply_markup=subscription_plans_kb(),
    )


@router.callback_query(F.data.startswith("sub_buy_"))
async def cb_sub_buy(call: CallbackQuery):
    plan_key = call.data.replace("sub_buy_", "")
    plan = SUBSCRIPTION_PLANS.get(plan_key)
    if not plan:
        await call.answer("Неизвестный тариф", show_alert=True)
        return

    await call.answer()
    await bot.send_invoice(
        chat_id=call.from_user.id,
        title=f"Подписка {plan['emoji']} {plan['name']}",
        description=(
            f"Подписка {plan['name']} на 30 дней.\n"
            f"Открывает все функции бота без ограничений."
        ),
        payload=f"sub_{plan_key}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"Подписка {plan['name']}", amount=plan['stars'])],
    )


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_successful_payment(message: Message):
    uid = message.from_user.id
    payment = message.successful_payment
    payload = payment.invoice_payload  # "sub_pro" / "sub_max" / "sub_ultra"
    plan_key = payload.replace("sub_", "")
    plan = SUBSCRIPTION_PLANS.get(plan_key)

    if not plan:
        await message.answer("⚠️ Платёж получен, но не удалось определить тариф. Обратитесь к администратору.")
        return

    payment_id = payment.telegram_payment_charge_id
    await save_subscription(uid, plan_key, plan['stars'], payment_id)

    expires = (datetime.now() + timedelta(days=30)).strftime('%d.%m.%Y')

    await message.answer(
        f"✅ <b>Оплата прошла успешно!</b>\n\n"
        f"Тариф: {plan['emoji']} <b>{plan['name']}</b>\n"
        f"Стоимость: <b>{plan['stars']} ⭐</b>\n"
        f"Действует до: <b>{expires}</b>\n\n"
        f"Спасибо за поддержку! 🙏",
        reply_markup=profile_menu_kb(),
    )


# ── Web App Data handler ───────────────────────────────────────────────────────

@router.message(F.web_app_data)
async def handle_web_app_data(message: Message):
    uid = message.from_user.id
    try:
        data = json.loads(message.web_app_data.data)
    except Exception:
        await message.answer("❌ Ошибка при получении данных из Web App")
        return

    action = data.get("type", data.get("action", ""))

    if action == "radar_autostart":
        # Sent by webapp when "Запустить радар" toggle is ON
        s = await get_radar_settings(uid) or {}
        s["status"] = "active"
        await save_radar_settings(uid, s)
        await message.answer("🟢 <b>Радар запущен!</b>", reply_markup=await _radar_kb(uid))

    elif action == "add_custom_chat":
        title = data.get("title", "")
        link = data.get("link", "")
        chat_id_raw = data.get("chat_id", "")
        
        chat_id = 0
        if chat_id_raw:
            try:
                chat_id = int(chat_id_raw)
            except:
                pass
                
        username = link.split("/")[-1] if "/" in link else link.replace("@", "")
        
        from database import add_parser_source, delete_parser_source
        await add_parser_source(
            chat_id=chat_id if chat_id else None,
            chat_title=title,
            chat_username=username,
            added_by=uid
        )
        await message.answer(f"✅ <b>Источник «{title}» успешно добавлен!</b>\nТеперь бот будет отслеживать его для всех пользователей.")

    elif action == "delete_custom_chat":
        source_id = data.get("id")
        if source_id:
            from database import delete_parser_source
            await delete_parser_source(int(source_id))
            await message.answer("🗑 <b>Источник удален!</b>")

    elif action == "radar_settings":
        s = await get_radar_settings(uid) or {}
        s["categories"] = data.get("include_categories", data.get("categories", s.get("categories", [])))
        s["exclude_categories"] = data.get("exclude_categories", s.get("exclude_categories", []))
        s["include_brands"] = data.get("include_brands", s.get("include_brands", []))
        s["exclude_brands"] = data.get("exclude_brands", s.get("exclude_brands", []))
        s["plus_words"] = data.get("plus_words", s.get("plus_words", ""))
        s["minus_words"] = data.get("minus_words", s.get("minus_words", ""))
        s["show_wtb"] = data.get("show_wtb", s.get("show_wtb", 0))
        s["show_wts"] = data.get("show_wts", s.get("show_wts", 0))
        s["show_other"] = data.get("show_other", s.get("show_other", 0))
        s.setdefault("show_spam", 0)
        s.setdefault("show_ads", 0)
        s["status"] = data.get("status", "active")
        await save_radar_settings(uid, s)
        wtb_txt = "вкл" if s.get("show_wtb") else "выкл"
        wts_txt = "вкл" if s.get("show_wts") else "выкл"
        other_txt = "вкл" if s.get("show_other") else "выкл"
        status_txt = "запущен" if s["status"] == "active" else "остановлен"
        await message.answer(
            f"✅ <b>Фильтры сохранены, радар {status_txt}!</b>\n"
            f"🟢 Спрос: {wtb_txt} · 🔵 Предложения: {wts_txt} · ❔ Прочее: {other_txt}",
            reply_markup=await _radar_kb(uid),
        )

    elif action == "autopost_settings":
        ap = await get_autopost_settings(uid) or {}
        ap["interval_min"] = max(int(data.get("interval_min", 30)), 30)
        ap["chats"] = data.get("chats", ap.get("chats", []))
        ap["categories"] = data.get("categories", ap.get("categories", []))
        ap["status"] = "active"
        await save_autopost_settings(uid, ap)
        await message.answer(
            "✅ <b>Настройки автопостинга сохранены!</b>",
            reply_markup=autopost_menu_kb("active"),
        )

    elif action == "autoreply_settings":
        ar = await get_autoreply_settings(uid) or {}
        ar["rules"] = json.dumps(data.get("enabled_items", []))
        # webapp only toggles rules. The enable/disable is done from the telegram button
        await save_autoreply_settings(uid, ar)
        enabled = bool(ar.get("enabled", 0))
        await message.answer(
            "✅ <b>Настройки автоответчика сохранены!</b>\n\nВыбрано товаров для автоответа: <b>{}</b>".format(len(data.get("enabled_items", []))),
            reply_markup=autoreply_menu_kb(uid, enabled),
        )

    elif action == "pricelist_add":
        item = {
            "brand": data.get("brand", ""),
            "product": data.get("product", ""),
            "model": data.get("model", ""),
            "price": float(data.get("price", 0)),
            "currency": data.get("currency", "RUB"),
            "description": data.get("description", ""),
            "category_id": int(data.get("category_id", 0)),
        }
        await add_pricelist_item(uid, item)
        # Отправлять ответ не нужно, так как WebApp останется открытым/состояние обновится, 
        # но мы можем подтвердить просто текстом в чат:
        await message.answer("✅ <b>Позиция добавлена!</b>")

    elif action == "pricelist_update":
        item_id = int(data.get("item_id", 0))
        if item_id:
            item = {
                "brand": data.get("brand", ""),
                "product": data.get("product", ""),
                "model": data.get("model", ""),
                "price": float(data.get("price", 0)),
                "currency": data.get("currency", "RUB"),
                "description": data.get("description", ""),
                "category_id": int(data.get("category_id", 0)),
            }
            from database import update_pricelist_item
            await update_pricelist_item(uid, item_id, item)
            await message.answer(f"✅ <b>Позиция #{item_id} обновлена!</b>")

    elif action == "pricelist_delete":
        item_id = int(data.get("item_id", 0))
        if item_id:
            await delete_pricelist_item(uid, item_id)
        await message.answer("🗑 <b>Позиция удалена</b>")

    elif action == "pricelist_sync":
        sheets_url = data.get("sheets_url", "")
        if sheets_url:
            await _sync_pricelist_from_sheets(message, uid, sheets_url)
        else:
            await message.answer("❌ Не указана ссылка на Google Sheets", reply_markup=pricelist_menu_kb())

    else:
        await message.answer(f"✅ Данные получены",
                             reply_markup=main_menu_kb_for(uid))


async def _sync_pricelist_from_sheets(message: Message, uid: int, sheets_url: str):
    try:
        import aiohttp
        m = re.search(r'/spreadsheets/d/([a-zA-Z0-9_-]+)', sheets_url)
        if not m:
            await message.answer("❌ Неверная ссылка на Google Sheets", reply_markup=pricelist_menu_kb())
            return
        sheet_id = m.group(1)
        csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv"

        async with aiohttp.ClientSession() as session:
            async with session.get(csv_url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status != 200:
                    await message.answer(
                        f"❌ Ошибка загрузки таблицы (HTTP {resp.status})",
                        reply_markup=pricelist_menu_kb(),
                    )
                    return
                csv_text = await resp.text(encoding="utf-8")

        reader = csv.DictReader(io.StringIO(csv_text))
        fieldnames = [f.lower().strip() for f in (reader.fieldnames or [])]

        COL_MAP = {
            "brand": ["brand", "бренд", "марка"],
            "product": ["product", "товар", "продукт", "наименование"],
            "model": ["model", "модель"],
            "price": ["price", "цена", "стоимость"],
            "currency": ["currency", "валюта"],
            "description": ["description", "описание", "примечание"],
        }
        col_idx = {}
        for key, variants in COL_MAP.items():
            for v in variants:
                if v in fieldnames:
                    col_idx[key] = v
                    break

        items = []
        for row in reader:
            row_lower = {k.lower().strip(): v for k, v in row.items()}
            item = {
                "brand": row_lower.get(col_idx.get("brand", "__"), ""),
                "product": row_lower.get(col_idx.get("product", "__"), ""),
                "model": row_lower.get(col_idx.get("model", "__"), ""),
                "currency": row_lower.get(col_idx.get("currency", "__"), "RUB") or "RUB",
                "description": row_lower.get(col_idx.get("description", "__"), ""),
                "category_id": 0,
            }
            price_raw = row_lower.get(col_idx.get("price", "__"), "0") or "0"
            try:
                item["price"] = float(str(price_raw).replace(" ", "").replace(",", "."))
            except ValueError:
                item["price"] = 0.0
            if item["brand"] or item["product"]:
                items.append(item)

        if not items:
            await message.answer(
                "❌ Таблица пустая или не удалось распознать колонки",
                reply_markup=pricelist_menu_kb(),
            )
            return

        await upsert_pricelist_items(uid, items)
        await message.answer(
            f"✅ <b>Прайс синхронизирован!</b>\n\nЗагружено позиций: <b>{len(items)}</b>",
            reply_markup=pricelist_menu_kb(),
        )
    except Exception as e:
        logger.error(f"Sheets sync error: {e}")
        await message.answer(f"❌ Ошибка синхронизации: {e}", reply_markup=pricelist_menu_kb())


# ── Inline callbacks ───────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("ignore_"))
async def cb_ignore(call: CallbackQuery):
    lid = int(call.data.split("_")[1])
    listing = await get_listing(lid)
    if listing and listing.get("sender_id"):
        await add_blacklist(call.from_user.id, listing["sender_id"], listing.get("sender_username", ""))
        await call.answer("🚷 Пользователь добавлен в игнор-лист")
    else:
        await call.answer("🚷 Добавлено в игнор")
    try:
        await call.message.delete()
    except Exception:
        pass


@router.callback_query(F.data.startswith("spam_"))
async def cb_spam(call: CallbackQuery):
    lid = int(call.data.split("_")[1])
    await mark_listing_spam(lid)
    await call.answer("📢 Отмечено как спам")
    try:
        await call.message.delete()
    except Exception:
        pass


@router.callback_query(F.data.startswith("ignoretype_"))
async def cb_ignoretype(call: CallbackQuery):
    parts = call.data.split("_")
    lid = int(parts[1])
    block_type = parts[2]  # wtb, wts, or both
    uid = call.from_user.id
    listing = await get_listing(lid)
    if not listing or not listing.get("sender_id"):
        await call.answer("❗️ Нет данных")
        return
    await add_blacklist(uid, listing["sender_id"], listing.get("sender_username", ""), block_types=block_type)
    type_labels = {"wtb": "🔵 спрос (куплю)", "wts": "🟠 предложения (продам)", "both": "🚷 все сообщения"}
    label = type_labels.get(block_type, block_type)
    await call.answer(f"🚧 Игнорирую: {label}")
    try:
        await call.message.delete()
    except Exception:
        pass


@router.callback_query(F.data.startswith("chgtype_"))
async def cb_chgtype(call: CallbackQuery):
    lid = int(call.data.split("_")[1])
    await call.message.edit_reply_markup(reply_markup=type_select_kb(lid))
    await call.answer()


@router.callback_query(F.data.startswith("recat_"))
async def cb_recat(call: CallbackQuery):
    lid = int(call.data.split("_")[1])
    await call.message.edit_reply_markup(
        reply_markup=listing_edit_kb(lid, is_admin=(call.from_user.id in ADMIN_IDS))
    )
    await call.answer()


@router.callback_query(F.data.startswith("cancelrecat_"))
async def cb_cancelrecat(call: CallbackQuery):
    lid = int(call.data.split("_")[1])
    listing = await get_listing(lid)
    u = listing.get("sender_username", "") if listing else ""
    sender_id = listing.get("sender_id", 0) if listing else 0
    await call.message.edit_reply_markup(
        reply_markup=listing_buttons_kb(lid, u, user_id=call.from_user.id, sender_id=sender_id)
    )
    await call.answer()


@router.callback_query(F.data.startswith("editcat_"))
async def cb_editcat(call: CallbackQuery):
    lid = int(call.data.split("_")[1])
    cats = await get_categories_tree()
    approved = [c for c in cats if c.get("approved")]
    await call.message.edit_reply_markup(
        reply_markup=category_select_kb(approved, lid)
    )
    await call.answer()


@router.callback_query(F.data.startswith("setcat_"))
async def cb_setcat(call: CallbackQuery):
    parts = call.data.split("_")
    lid = int(parts[1])
    cat_id = int(parts[2])
    breadcrumbs = await build_breadcrumbs(cat_id)
    await update_listing_category(lid, cat_id, breadcrumbs)
    listing = await get_listing(lid)
    u = listing.get("sender_username", "") if listing else ""
    sender_id = listing.get("sender_id", 0) if listing else 0
    await call.message.edit_reply_markup(
        reply_markup=listing_buttons_kb(lid, u, user_id=call.from_user.id, sender_id=sender_id)
    )
    await call.answer(f"✅ Категория: {breadcrumbs}")


TYPE_NAMES = {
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
    "other": "❓ Прочее",
}


@router.callback_query(F.data.startswith("settype_"))
async def cb_settype(call: CallbackQuery):
    parts = call.data.split("_")
    lid = int(parts[1])
    new_type = parts[2]
    await update_listing_type(lid, new_type)

    listing = await get_listing(lid)
    u = listing.get("sender_username", "") if listing else ""
    sender_id = listing.get("sender_id", 0) if listing else 0
    new_marker = TYPE_NAMES.get(new_type, "❓ Прочее")
    new_kb = listing_buttons_kb(lid, u, user_id=call.from_user.id, sender_id=sender_id)

    # Save learning correction so future similar messages are classified correctly
    raw_text = (listing or {}).get("raw_text", "")
    if raw_text:
        th = _text_hash_bot(raw_text)
        await save_type_correction(th, new_type, raw_text)

    # Update message text (replace first line — the type marker) and revert keyboard
    try:
        current_html = call.message.html_text or ""
        lines = current_html.split('\n', 1)
        new_first = f"<b>{new_marker}</b>"
        new_text = new_first + ('\n' + lines[1] if len(lines) > 1 else '')
        await call.message.edit_text(
            new_text,
            reply_markup=new_kb,
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
    except Exception:
        # Fallback: just update keyboard if text edit fails
        await call.message.edit_reply_markup(reply_markup=new_kb)

    await call.answer(f"✅ {new_marker}")


@router.callback_query(F.data.startswith("newcat_"))
async def cb_newcat_start(call: CallbackQuery, state: FSMContext):
    lid = int(call.data.split("_")[1])
    await state.set_state(NewCategoryStates.waiting_name)
    await state.update_data(listing_id=lid)
    await call.message.answer("📂 Введите название новой категории:")
    await call.answer()


@router.message(NewCategoryStates.waiting_name)
async def new_category_name(message: Message, state: FSMContext):
    cat_name = message.text.strip()
    is_admin = message.from_user.id in ADMIN_IDS
    approved = 1 if is_admin else 0
    await add_category(0, cat_name, approved=approved)
    await state.clear()
    if is_admin:
        await message.answer(
            f"✅ Категория «{cat_name}» добавлена!",
            reply_markup=main_menu_kb_for(message.from_user.id),
        )
    else:
        await message.answer(
            f"✅ Категория «{cat_name}» предложена!\nОна появится после одобрения администратором.",
            reply_markup=main_menu_kb_for(message.from_user.id),
        )


@router.callback_query(F.data.startswith("reply_"))
async def cb_reply_start(call: CallbackQuery, state: FSMContext):
    parts = call.data.split("_", 2)
    lid = int(parts[1])
    username = parts[2] if len(parts) > 2 else "none"
    await state.set_state(ReplyStates.waiting_text)
    await state.update_data(listing_id=lid, username=username)
    prompt = f"💬 Введите текст ответа для @{username}:" if username != "none" else "💬 Введите текст ответа:"
    await call.message.answer(prompt, reply_markup=back_only_kb())
    await call.answer()


@router.message(ReplyStates.waiting_text)
async def reply_send(message: Message, state: FSMContext):
    data = await state.get_data()
    username = data.get("username", "none")
    await state.clear()
    uid = message.from_user.id
    if username and username != "none":
        await message.answer(
            f"✅ Ответ готов!\n\nОтправьте @{username}:\n\n<i>{message.text}</i>",
            reply_markup=main_menu_kb_for(uid),
        )
    else:
        await message.answer("✅ Текст готов!", reply_markup=main_menu_kb_for(uid))


@router.callback_query(F.data.startswith("tplreply_"))
async def cb_tplreply(call: CallbackQuery):
    parts = call.data.split("_", 2)
    lid = int(parts[1])
    username = parts[2] if len(parts) > 2 else "none"
    uid = call.from_user.id
    templates = await get_templates(uid)
    if not templates:
        await call.answer("У вас нет шаблонов. Создайте их в разделе «Шаблоны ответов».", show_alert=True)
        return
    await call.message.edit_reply_markup(
        reply_markup=template_select_kb(templates, lid, username)
    )
    await call.answer()


@router.callback_query(F.data.startswith("sendtpl_"))
async def cb_sendtpl(call: CallbackQuery):
    parts = call.data.split("_")
    lid = int(parts[1])
    # Поддержка юзернеймов с подчеркиваниями: tpl_id всегда последний, username посередине
    tpl_id = int(parts[-1]) if len(parts) > 3 else 0
    username = "_".join(parts[2:-1]) if len(parts) > 3 else "none"
    uid = call.from_user.id
    tpl = await get_template(uid, tpl_id)
    if not tpl:
        await call.answer("Шаблон не найден", show_alert=True)
        return
    listing = await get_listing(lid)
    u = listing.get("sender_username", "") if listing else ""
    sender_id = listing.get("sender_id", 0) if listing else 0
    await call.message.edit_reply_markup(
        reply_markup=listing_buttons_kb(lid, u, user_id=uid, sender_id=sender_id)
    )
    tpl_text = tpl.get("text", "")

    sent = False
    # Отправляем ЛИЧНОЕ СООБЩЕНИЕ отправителю, а не в чат
    # Используем username если есть, чтобы избежать ошибок PeerIdInvalid в Pyrogram
    target_user_id = username if (username and username != "none") else sender_id

    if target_user_id:
        try:
            import sessions as user_sessions
            client = await user_sessions.get_client(uid)
            if client:
                try:
                    await client.send_message(target_user_id, tpl_text)
                    sent = True
                except Exception as e:
                    if "entity" in str(e).lower() and listing:
                        chat_id = listing.get('chat_id')
                        msg_id = listing.get('message_id')
                        if chat_id and msg_id:
                            try:
                                await client.get_messages(chat_id, ids=msg_id)
                                await client.send_message(target_user_id, tpl_text)
                                sent = True
                            except Exception as e2:
                                logger.error(f"Failed entity discovery: {e2}")
                    if not sent:
                        logger.error(f"Failed to send template DM via user session: {e}")
                finally:
                    await client.disconnect()
        except Exception as e:
            logger.error(f"User session error: {e}")

        if not sent:
            try:
                import sys
                main_module = sys.modules.get('__main__')
                if main_module and hasattr(main_module, 'userbot'):
                    await main_module.userbot.send_message(target_user_id, tpl_text)
                    sent = True
            except Exception as e:
                logger.error(f"Failed to send template DM via main userbot: {e}")

    if sent:
        if username and username != "none":
            await call.message.answer(f"✅ Шаблон отправлен в личку @{username}:\n\n<i>{tpl_text}</i>")
        else:
            await call.message.answer(f"✅ Шаблон отправлен в личку:\n\n<i>{tpl_text}</i>")
        await call.answer("✅ Отправлено")
    else:
        hint = "❌ <b>Не удалось отправить</b> — возможно, пользователь первым не писал боту или закрыл личные сообщения.\n\n"
        if username and username != "none":
            hint += f"Напишите вручную: @{username}\n\n"
        else:
            hint += f"Отправитель не имеет username (ID: {sender_id})\n\n"
        hint += f"Текст для копирования:\n<code>{tpl_text}</code>"
        
        btn = []
        if username and username != "none":
            btn.append([InlineKeyboardButton(text=f"Написать @{username}", url=f"https://t.me/{username}")])
            
        await call.message.answer(hint, reply_markup=InlineKeyboardMarkup(inline_keyboard=btn) if btn else None)
        await call.answer("❌ Не удалось отправить", show_alert=True)


@router.callback_query(F.data == "cancelaction")
async def cb_cancelaction(call: CallbackQuery):
    await call.answer("Отменено")
    try:
        await call.message.delete()
    except Exception:
        pass


@router.callback_query(F.data == "add_blacklist")
async def cb_add_blacklist_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(BlacklistStates.waiting_username)
    await call.message.answer(
        "🚫 Введите username или числовой ID пользователя для блокировки:",
        reply_markup=back_only_kb(),
    )
    await call.answer()


@router.message(BlacklistStates.waiting_username)
async def blacklist_add_receive(message: Message, state: FSMContext):
    uid = message.from_user.id
    text = message.text.strip().lstrip("@")
    await state.clear()
    try:
        blocked_id = int(text)
        await add_blacklist(uid, blocked_id, "")
        await message.answer(
            f"🚫 Пользователь <code>{blocked_id}</code> добавлен в игнор-лист",
            reply_markup=settings_menu_kb(uid),
        )
    except ValueError:
        await message.answer(
            f"⚠️ Пожалуйста, введите числовой ID пользователя.",
            reply_markup=settings_menu_kb(uid),
        )


@router.callback_query(F.data.startswith("rmbl_"))
async def cb_remove_blacklist(call: CallbackQuery):
    uid = call.from_user.id
    blocked_id = int(call.data.split("_")[1])
    await remove_blacklist(uid, blocked_id)
    await call.answer("✅ Удалено из игнор-листа")
    try:
        await call.message.delete()
    except Exception:
        pass


@router.callback_query(F.data.startswith("deltpl_"))
async def cb_delete_template(call: CallbackQuery):
    uid = call.from_user.id
    tpl_id = int(call.data.split("_")[1])
    await delete_template(uid, tpl_id)
    await call.answer("🗑 Шаблон удалён")
    try:
        await call.message.delete()
    except Exception:
        pass


# ── Admin stats & log ─────────────────────────────────────────────────────────

@router.message(Command("stats"))
@router.message(F.text == "📈 Статистика")
async def admin_stats(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    s = await get_admin_stats_hour()
    lines = [
        "📈 <b>Статистика за последний час</b>\n",
        f"📨 Всего сообщений из чатов: <b>{s['total']}</b>",
        f"✅ Прошли фильтры (отправлены): <b>{s['passed']}</b>",
        f"❌ Отброшено фильтрами: <b>{s['rejected']}</b>",
    ]
    if s["chats"]:
        lines.append("\n<b>По чатам:</b>")
        for ch in s["chats"]:
            lines.append(f"  • {ch['title']} — <b>{ch['cnt']}</b> сообщ.")
    else:
        lines.append("\nСообщений за последний час не было.")
    await message.answer("\n".join(lines))





@router.message(Command("log"))
@router.message(F.text == "📝 Лог")
async def admin_log(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return

    # Parse optional limit argument: /log 50
    limit = 100
    parts = (message.text or '').split()
    if len(parts) > 1:
        try:
            limit = max(1, min(500, int(parts[1])))
        except ValueError:
            pass

    entries = await get_admin_log_recent(limit)
    if not entries:
        await message.answer("📝 <b>Лог пуст</b>")
        return

    TYPE_EMOJI = {
        "wtb": "🔵", "wts": "🟠", "service": "🛠", "crypto": "💰",
        "buyout": "🏪", "exchange": "💳", "storage": "📦",
        "repair": "🔧", "delivery": "🚚", "warranty": "🛡",
        "spam": "🚫", "ads": "📢", "other": "❓",
    }

    lines = []
    for e in entries:
        emoji = TYPE_EMOJI.get(e["msg_type"], "❔")
        result = "✅" if e["passed_filter"] else "❌"
        title = (e["chat_title"] or str(e["chat_id"]))[:25]
        preview = (e["text_preview"] or "—")[:70]
        ts = e["created_at"][5:16].replace("T", " ")  # MM-DD HH:MM
        lines.append(
            f"{emoji}{result} <b>{title}</b> [{ts}]\n"
            f"   <i>{preview}</i>"
        )

    # Split into chunks of max 4000 chars
    header = f"📝 <b>Лог — последние {len(entries)} записей:</b>\n\n"
    chunks = []
    current = header
    for line in lines:
        if len(current) + len(line) + 3 > 4000:
            chunks.append(current)
            current = ""
        current += line + "\n\n"
    if current.strip():
        chunks.append(current)

    for i, chunk in enumerate(chunks):
        suffix = f"\n<i>Часть {i+1}/{len(chunks)}</i>" if len(chunks) > 1 else ""
        await message.answer(chunk.strip() + suffix)


# ── Admin panel ────────────────────────────────────────────────────────────────

@router.message(Command("addlink"))
async def cmd_add_link(message: Message):
    """Добавить ссылку на конкретное сообщение для периодического парсинга.
    Использование: /addlink https://t.me/c/1234567890/42 Название
    или:           /addlink https://t.me/chatname/42 Название"""
    if message.from_user.id not in ADMIN_IDS:
        return
    args = message.text.split(maxsplit=2)
    if len(args) < 2:
        await message.answer(
            "📎 <b>Добавление ссылки на сообщение</b>\n\n"
            "Использование:\n"
            "<code>/addlink https://t.me/c/CHATID/MSGID Название</code>\n\n"
            "Пример:\n"
            "<code>/addlink https://t.me/c/1291236326/5 Big Sale Apple прайс</code>"
        )
        return
    url = args[1].strip()
    label = args[2].strip() if len(args) > 2 else ""
    # Парсим t.me/c/CHATID/MSGID или t.me/username/MSGID
    import re
    m = re.search(r't\.me/c/(\d+)/(\d+)', url)
    if m:
        chat_id = -int("100" + m.group(1))
        msg_id = int(m.group(2))
    else:
        m = re.search(r't\.me/\w+/(\d+)', url)
        if m:
            msg_id = int(m.group(1))
            chat_id = 0  # надо резолвить — упрощение: просим указать chat_id
            await message.answer("⚠️ Для публичных чатов используй формат t.me/c/CHATID/MSGID")
            return
        else:
            await message.answer("❌ Не удалось распознать ссылку. Используй формат: https://t.me/c/CHATID/MSGID")
            return
    ok = await add_parser_message_link(chat_id, msg_id, label)
    if ok:
        await message.answer(f"✅ Ссылка добавлена!\nchat_id: <code>{chat_id}</code>\nmsg_id: <code>{msg_id}</code>\nМетка: {label or '—'}")
    else:
        await message.answer("⚠️ Ссылка уже существует или ошибка.")


@router.message(Command("links"))
async def cmd_list_links(message: Message):
    """Список закреплённых ссылок для polling."""
    if message.from_user.id not in ADMIN_IDS:
        return
    links = await get_parser_message_links()
    if not links:
        await message.answer("📭 Нет добавленных ссылок.\n\nДобавь: /addlink https://t.me/c/CHATID/MSGID Название")
        return
    text = "📎 <b>Ссылки для периодического парсинга</b>\n\n"
    buttons = []
    for lnk in links:
        chat_raw = str(lnk["chat_id"]).replace("-100", "")
        url = f"https://t.me/c/{chat_raw}/{lnk['message_id']}"
        last = lnk.get("last_parsed_at") or "ещё не парсилось"
        text += f"• <a href='{url}'>{lnk.get('label') or url}</a>\n  🕐 {last}\n"
        buttons.append([InlineKeyboardButton(
            text=f"🗑 {lnk.get('label') or url[:30]}",
            callback_data=f"dellink_{lnk['id']}"
        )])
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), disable_web_page_preview=True)


@router.callback_query(F.data.startswith("dellink_"))
async def cb_delete_link(call: CallbackQuery):
    if call.from_user.id not in ADMIN_IDS:
        return
    link_id = int(call.data.split("_")[1])
    await delete_parser_message_link(link_id)
    await call.answer("🗑 Ссылка удалена")
    await call.message.delete()


@router.message(F.text == "📡 Источники парсинга")
async def parser_links_menu(message: Message, state: FSMContext):
    if message.from_user.id not in PRICE_MANAGERS:
        return
    from database import get_parser_sources
    sources = await get_parser_sources()
    links = await get_parser_message_links()

    text = "📡 <b>Источники парсинга</b>\n\n"

    # Новые сообщения
    text += "🟢 <b>Новые сообщения</b> (парсятся автоматически)\n"
    if sources:
        for src in sources:
            if not src.get('is_active'):
                continue
            title = src.get('chat_title') or str(src['chat_id'])
            text += f"  • {title}\n"
    else:
        text += "  — нет источников\n"

    text += "\n"

    # Обновляемые сообщения
    text += "🔄 <b>Обновляемые сообщения</b> (проверяются каждые 30 мин)\n"
    buttons = []
    if links:
        for lnk in links:
            chat_raw = str(lnk["chat_id"]).replace("-100", "")
            url = f"https://t.me/c/{chat_raw}/{lnk['message_id']}"
            last = lnk.get("last_parsed_at") or "ещё не парсилось"
            label = lnk.get('label') or url
            text += f"  • <a href='{url}'>{label}</a>\n    🕐 {last}\n"
            buttons.append([InlineKeyboardButton(
                text=f"🗑 {label[:40]}",
                callback_data=f"dellink_{lnk['id']}"
            )])
    else:
        text += "  — нет ссылок\n"

    text += "\n➕ Чтобы добавить обновляемое сообщение — нажми кнопку ниже."
    buttons.append([InlineKeyboardButton(text="➕ Добавить ссылку", callback_data="addlink_start")])
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), disable_web_page_preview=True)


@router.callback_query(F.data == "addlink_start")
async def cb_addlink_start(call: CallbackQuery, state: FSMContext):
    if call.from_user.id not in PRICE_MANAGERS:
        return
    await call.answer()
    await call.message.answer(
        "📎 Отправь ссылку на сообщение-прайс:\n\n"
        "<code>https://t.me/c/CHATID/MSGID Название</code>\n\n"
        "Пример:\n"
        "<code>https://t.me/c/1291236326/5 Big Sale Apple</code>\n\n"
        "Название — необязательно. Для отмены нажми <b>🔙 Меню</b>."
    )
    await state.set_state(LinkAddStates.waiting_url)


@router.message(LinkAddStates.waiting_url, F.text)
async def parser_link_input(message: Message, state: FSMContext):
    if message.from_user.id not in PRICE_MANAGERS:
        return
    text = message.text.strip()
    if text in ("🔙 Меню", "🔙 Назад"):
        await state.clear()
        await message.answer("Отменено.", reply_markup=parser_menu_kb(message.from_user.id))
        return
    parts = text.split(maxsplit=1)
    url = parts[0]
    label = parts[1].strip() if len(parts) > 1 else ""
    import re as _re
    m = _re.search(r't\.me/c/(\d+)/(\d+)', url)
    if not m:
        await message.answer("❌ Не удалось распознать ссылку. Формат: <code>https://t.me/c/CHATID/MSGID</code>")
        return
    chat_id = -int("100" + m.group(1))
    msg_id = int(m.group(2))
    ok = await add_parser_message_link(chat_id, msg_id, label)
    await state.clear()
    if ok:
        await message.answer(
            f"✅ Ссылка добавлена!\n"
            f"chat_id: <code>{chat_id}</code>\n"
            f"msg_id: <code>{msg_id}</code>\n"
            f"Метка: {label or '—'}",
            reply_markup=parser_menu_kb(message.from_user.id)
        )
    else:
        await message.answer("⚠️ Ссылка уже существует или ошибка.", reply_markup=parser_menu_kb(message.from_user.id))


@router.message(Command("admin"))
async def admin_panel(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    pending_chats = await get_pending_chats()
    pending_cats = await get_pending_categories()
    text = "👑 <b>Панель администратора</b>\n\n"
    text += f"📋 Заявки на чаты: <b>{len(pending_chats)}</b>\n"
    text += f"📂 Новые категории: <b>{len(pending_cats)}</b>\n"

    buttons = []
    if pending_chats:
        text += "\n<b>Заявки на чаты:</b>\n"
        for req in pending_chats[:5]:
            text += f"• {req['link']} (от ID {req['user_id']})\n"
            buttons.append([
                InlineKeyboardButton(text=f"✅ {req['link'][:20]}", callback_data=f"approvechat_{req['id']}"),
                InlineKeyboardButton(text="❌", callback_data=f"rejectchat_{req['id']}"),
            ])
    if pending_cats:
        text += "\n<b>Предложенные категории:</b>\n"
        for cat in pending_cats[:5]:
            text += f"• {cat['name']}\n"
            buttons.append([
                InlineKeyboardButton(text=f"✅ {cat['name'][:20]}", callback_data=f"approvecat_{cat['id']}"),
                InlineKeyboardButton(text="❌ Отклонить", callback_data=f"rejectcat_{cat['id']}"),
            ])

    kb = InlineKeyboardMarkup(inline_keyboard=buttons) if buttons else None
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("approvechat_"))
async def cb_approve_chat(call: CallbackQuery):
    if call.from_user.id not in ADMIN_IDS:
        await call.answer("Нет прав")
        return
    req_id = int(call.data.split("_")[1])
    await approve_chat(req_id)
    await call.answer("✅ Чат одобрен")
    try:
        await call.message.edit_text(call.message.text + "\n✅ Одобрено")
    except Exception:
        pass


@router.callback_query(F.data.startswith("rejectchat_"))
async def cb_reject_chat(call: CallbackQuery):
    if call.from_user.id not in ADMIN_IDS:
        await call.answer("Нет прав")
        return
    req_id = int(call.data.split("_")[1])
    await reject_chat(req_id)
    await call.answer("❌ Заявка отклонена")
    try:
        await call.message.edit_text(call.message.text + "\n❌ Отклонено")
    except Exception:
        pass


@router.callback_query(F.data.startswith("approvecat_"))
async def cb_approve_category(call: CallbackQuery):
    if call.from_user.id not in ADMIN_IDS:
        await call.answer("Нет прав")
        return
    cat_id = int(call.data.split("_")[1])
    await approve_category(cat_id)
    await call.answer("✅ Категория одобрена")
    try:
        await call.message.edit_text(call.message.text + "\n✅ Категория одобрена")
    except Exception:
        pass


@router.callback_query(F.data.startswith("rejectcat_"))
async def cb_reject_category(call: CallbackQuery):
    if call.from_user.id not in ADMIN_IDS:
        await call.answer("Нет прав")
        return
    cat_id = int(call.data.split("_")[1])
    import aiosqlite
    async with aiosqlite.connect("database.db") as db:
        await db.execute("DELETE FROM categories WHERE id=?", (cat_id,))
        await db.commit()
    await call.answer("❌ Категория отклонена")
    try:
        await call.message.edit_text(call.message.text + "\n❌ Категория отклонена")
    except Exception:
        pass


# ── Auth module (Telethon per-user sessions via WebApp) ────────────────────────

@router.message(Command("auth"))
async def auth_cmd(message: Message):
    uid = message.from_user.id
    if not await _can_use_pro(uid):
        await message.answer(
            "⛔ Подключение своего Telegram-аккаунта входит в PRO-подписку.\n"
            "Оформить: 💎 Подписка в меню.")
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="🔑 Авторизовать аккаунт",
            web_app=WebAppInfo(url=_wa_url("auth.html", uid)),
        )
    ]])
    await message.answer(
        "🔑 <b>Авторизация Telegram-аккаунта</b>\n\n"
        "Нажмите кнопку ниже, чтобы войти через безопасную форму.\n"
        "Код подтверждения вводится в мини-приложении и не появляется в чате.",
        reply_markup=kb,
    )


@router.message(Command("web"))
async def web_cmd(message: Message):
    """Персональная ссылка в веб-панель. Только владельцу и менеджерам цен."""
    await _send_web_access(message)


@router.message(Command("logout"))
async def logout_cmd(message: Message):
    import sessions as user_sessions
    uid = message.from_user.id
    await user_sessions.revoke_session(uid)
    await message.answer(
        "🔓 <b>Авторизация отозвана.</b>\n\n"
        "Бот больше не имеет доступа к вашему аккаунту.",
        reply_markup=settings_menu_kb(uid),
    )


# ── Parser module handlers ─────────────────────────────────────────────────────

@router.message(F.text == "💰 Наши цены")
async def parser_module(message: Message):
    if message.from_user.id not in PRICE_MANAGERS:
        return
    uid = message.from_user.id
    _nav_enter(uid, "parser")
    stats = await get_parser_stats()
    await message.answer(
        f"💰 <b>Наши цены</b>\n\n"
        f"📦 Товаров в базе: <b>{stats['total_items']}</b>\n"
        f"📡 Источников: <b>{stats['sources_count']}</b>\n"
        f"🕐 Последнее обновление: <b>{stats['last_update'] or 'нет данных'}</b>",
        reply_markup=parser_menu_kb(uid)
    )


@router.message(F.text == "Обновить базу")
async def parser_update_db(message: Message):
    if message.from_user.id not in PRICE_MANAGERS:
        return
    await message.answer("⏳ Запущен сбор свежих прайсов из Telegram. Это займет некоторое время...")
    import asyncio
    import aiohttp
    from config import WEBAPP_PORT
    
    async def run_req():
        try:
            async with aiohttp.ClientSession() as s:
                # На сервере настроен SSL на 443 порту, ломимся туда
                async with s.post(f"https://127.0.0.1/api/parser/reparse", json={"chat_ids": []}, ssl=False) as r:
                    res = await r.json()
                    total = res.get('total', 0)
                    await bot.send_message(message.chat.id, f"✅ База успешно обновлена.\nСобрано позиций: <b>{total}</b>")
        except Exception as e:
            await bot.send_message(message.chat.id, f"❌ Ошибка при обновлении базы: {e}")
            
    asyncio.create_task(run_req())


@router.message(F.text == "Очистить базу")
async def parser_clear_db(message: Message):
    if message.from_user.id not in PRICE_MANAGERS:
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Да, удалить всё", callback_data="parser_clear_db_confirm"),
        InlineKeyboardButton(text="Отмена", callback_data="parser_cancel")
    ]])
    await message.answer("⚠️ Вы уверены, что хотите удалить <b>все</b> сырые прайсы из базы?\n\nОни будут собраны заново при следующем обновлении.", reply_markup=kb)


@router.callback_query(F.data == "parser_clear_db_confirm")
async def parser_clear_db_confirm(call: CallbackQuery):
    if call.from_user.id not in PRICE_MANAGERS: return
    from database import clear_parser_items
    await clear_parser_items()
    await call.message.edit_text("✅ База парсера полностью очищена.")


@router.callback_query(F.data == "parser_cancel")
async def parser_cancel(call: CallbackQuery):
    await call.message.edit_text("Действие отменено.")


@router.message(F.text == "Обновить Мастер-таблицу")
async def parser_update_master(message: Message):
    if message.from_user.id not in PRICE_MANAGERS:
        return
    await message.answer("⏳ Выгружаю данные из базы в Мастер-таблицу Google Sheets...")
    from parser_module import run_export
    success, msg = await run_export('master')
    await run_export('markup')
    await message.answer(f"{'✅' if success else '❌'} Мастер-таблица: {msg}", reply_markup=parser_menu_kb(message.from_user.id))


@router.message(F.text == "Очистить таблицу")
async def parser_clear_master(message: Message):
    if message.from_user.id not in PRICE_MANAGERS:
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Да, стереть всё", callback_data="parser_clear_sheet_master"),
        InlineKeyboardButton(text="Отмена", callback_data="parser_cancel")
    ]])
    await message.answer("⚠️ <b>ВНИМАНИЕ!</b>\n\nЭто действие:\n1. Полностью очистит <b>локальную базу</b> цен\n2. Очистит листы в <b>Google Sheets</b>\n\nВы уверены?", reply_markup=kb)



@router.callback_query(F.data.startswith("parser_clear_sheet_"))
async def parser_clear_sheet_confirm(call: CallbackQuery):
    if call.from_user.id not in PRICE_MANAGERS: return
    etype = call.data.replace("parser_clear_sheet_", "")
    from parser_module import clear_sheet
    from database import clear_parser_items
    
    await call.answer("Очистка...")
    
    # Если чистим Мастер-таблицу, удаляем данные и из локальной базы тоже
    if etype == 'master':
        await clear_parser_items()
    
    success, err = await clear_sheet(etype)
    if success:
        await call.message.edit_text(f"✅ База и лист {etype} успешно очищены.")
    else:
        await call.message.edit_text(f"❌ Ошибка очистки листа: {err}")


def _detect_col_map(header: list[str]) -> dict:
    """Определяет какая колонка что означает по ключевым словам в заголовке."""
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


_PRICE_SUFFIX_RE = re.compile(r'^(.*?)[\s\-–—]+(\d{4,7})\s*$')
_FLAG_RE_PAIR = re.compile(r'[\U0001F1E6-\U0001F1FF]{2}')


def _extract_flags_from_name(name: str) -> str:
    """Extract flag emoji from text and convert to ISO 2-letter codes."""
    flags = []
    for m in _FLAG_RE_PAIR.finditer(name):
        emoji = m.group()
        code = chr(ord(emoji[0]) - 0x1F1E6 + ord('A')) + chr(ord(emoji[1]) - 0x1F1E6 + ord('A'))
        if code not in flags:
            flags.append(code)
    return '+'.join(sorted(flags)) if flags else ""


def _clean_name(name: str) -> str:
    """Remove flag emoji and extra whitespace from a product name."""
    cleaned = _FLAG_RE_PAIR.sub('', name)
    return re.sub(r'\s+', ' ', cleaned).strip()


def _parse_price(s: str) -> int:
    cleaned = re.sub(r"[^\d.]", "", str(s))
    try:
        return int(float(cleaned))
    except Exception:
        return 0


def _parse_price_text(text: str) -> list[dict]:
    """Парсит текст в список товаров. Поддерживает tab/;/,/| разделители,
    заголовки, а также однострочный формат 'Название 🇭🇰-85000'."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return []

    # Определяем разделитель (tab, ;, |, ,)
    sep = None
    for s in ["\t", ";", "|", ","]:
        if lines[0].count(s) >= 1:
            sep = s
            break

    if sep:
        # ── Многоколоночный режим ─────────────────────────────────────
        rows = [re.split(re.escape(sep), line) for line in lines]
        first = [c.strip() for c in rows[0]]
        col_map = _detect_col_map(first)
        data_start = 1 if col_map else 0
        if not col_map:
            ncols = len(first)
            if ncols == 2:
                col_map = {"full_name": 0, "our_price": 1}
            elif ncols == 3:
                col_map = {"brand": 0, "full_name": 1, "our_price": 2}
            elif ncols >= 4:
                col_map = {"sku": 0, "full_name": 1, "our_price": 2, "supplier_price": 3}

        items = []
        for row in rows[data_start:]:
            cells = [c.strip() for c in row]
            if not any(cells):
                continue

            def get(field, _cells=cells):
                idx = col_map.get(field)
                return _cells[idx] if idx is not None and idx < len(_cells) else ""

            raw_name = get("full_name") or get("brand") or (cells[0] if cells else "")
            flags = get("flags") or _extract_flags_from_name(raw_name)
            full_name = _clean_name(raw_name)
            sku = get("sku") or re.sub(r"[^a-zA-Z0-9_-]", "_", full_name)[:30].strip("_")
            items.append({
                "sku": sku,
                "brand": _clean_name(get("brand")),
                "full_name": full_name,
                "category": get("category"),
                "flags": flags,
                "supplier_price": _parse_price(get("supplier_price")),
                "our_price": _parse_price(get("our_price")),
                "supplier": get("supplier"),
            })
        return items

    # ── Однострочный режим: "Название 🇭🇰-85000" или "Название  85000" ──
    items = []
    for line in lines:
        # Пропускаем заголовок (нет цифр совсем)
        if not re.search(r'\d', line):
            continue
        m = _PRICE_SUFFIX_RE.match(line)
        if m:
            raw_name = m.group(1).strip()
            price = int(m.group(2))
        else:
            raw_name = line
            price = 0
        if not raw_name:
            continue
        flags = _extract_flags_from_name(raw_name)
        full_name = _clean_name(raw_name)
        if not full_name:
            continue
        sku = re.sub(r"[^a-zA-Z0-9_-]", "_", full_name)[:30].strip("_")
        items.append({
            "sku": sku,
            "brand": "",
            "full_name": full_name,
            "category": "",
            "flags": flags,
            "supplier_price": price,   # цена из прайса = входная цена (закупочная)
            "our_price": 0,
            "supplier": "",
        })
    return items


async def _enrich_item(it: dict) -> dict | None:
    """Обогащает позицию: извлекает бренд/продукт/модель/категорию через parse_message.
    Если позиция не проходит валидацию — возвращает None."""
    try:
        from parser_engine import parse_message
        from parser_module import _build_full_name, generate_sku, _validate_item
        
        raw_name = it.get("full_name", "")
        # Normalize standalone storage numbers (512 → 512GB) for better detection
        name_for_parse = re.sub(
            r'\b(64|128|256|512|1024)\b(?!\s*(?:gb|гб|tb|тб))',
            r'\1GB', raw_name, flags=re.IGNORECASE
        )
        parsed = parse_message(name_for_parse)
        brand = parsed.get("brand") or ""
        if not brand and it.get("supplier_price"):
            # FALLBACK: Если бренд не найден, но есть цена — берем первое слово из названия
            brand = (raw_name.split()[0] if raw_name.split() else "Other").strip()
            
        product  = parsed.get("product") or ""
        model    = parsed.get("model") or ""
        storage  = parsed.get("storage") or ""
        color    = parsed.get("color") or ""
        category = parsed.get("category") or it.get("category", "Остальное")
        flags    = it.get("flags", "")
        
        # Строгая валидация по категориям
        if not _validate_item(brand, product, model, storage, category):
            return None
            
        full_name = _build_full_name(brand, product, model, storage, color)
        sku = generate_sku(brand, product, model, storage, flags)
        
        res = dict(it)
        res.update(brand=brand, product=product, full_name=full_name, category=category, sku=sku)
        return res
    except Exception:
        return None



async def _import_items(items: list[dict], supplier_default: str = "manual") -> tuple[int, int]:
    """Сохраняет список товаров в parser_items. Возвращает (добавлено, пропущено)."""
    from database import get_parser_markup_rules
    from parser_module import apply_markup
    rules = await get_parser_markup_rules()

    added = 0
    skipped = 0
    for it in items:
        # Обогащение и валидация
        enriched = await _enrich_item(it)
        if not enriched:
            skipped += 1
            continue
            
        it = enriched
        supplier_price = it.get("supplier_price", 0)
        our_price = it.get("our_price", 0)
        # Если наша цена не задана — применяем наценку к закупочной
        if our_price == 0 and supplier_price > 0:
            our_price = apply_markup(supplier_price, it.get("full_name", ""), it.get("category", ""), rules)

        ok = await upsert_parser_item(
            sku=it.get("sku") or "unknown",
            brand=it.get("brand", ""),
            product=it.get("product", ""),
            full_name=it.get("full_name", ""),
            category=it.get("category", ""),
            flags=it.get("flags", ""),
            supplier_price=supplier_price,
            our_price=our_price,
            supplier=it.get("supplier") or supplier_default,
        )

        if ok:
            added += 1
        else:
            skipped += 1
    return added, skipped


@router.message(F.text == "🗑 Очистить таблицу")
async def parser_clear_table(message: Message):
    if message.from_user.id not in PRICE_MANAGERS:
        return
    await clear_parser_items()
    await message.answer(
        "🗑 Мастер-таблица очищена.\n\n"
        "Теперь можешь загрузить актуальный прайс.",
        reply_markup=parser_menu_kb(message.from_user.id)
    )


@router.message(F.text == "📥 Загрузить прайс")
async def parser_upload_start(message: Message, state: FSMContext):
    if message.from_user.id not in PRICE_MANAGERS:
        return
    await state.set_state(PriceUploadStates.waiting_data)
    await message.answer(
        "📥 <b>Загрузка прайса в мастер-таблицу</b>\n\n"
        "Отправляй прайсы один за другим. После каждого — отчёт.\n\n"
        "📝 <b>Текст</b> — строки прайса прямо в сообщение\n"
        "📄 <b>TXT / CSV</b> — файл с данными\n"
        "📊 <b>Excel .xlsx</b> — таблица\n\n"
        "<b>Форматы строк:</b>\n"
        "<code>Название модели-85000</code>  (цена в конце)\n"
        "<code>Название | Цена</code>  (с разделителем)\n"
        "<code>Бренд | Товар | Цена</code>\n\n"
        "Флаги регионов (🇭🇰🇦🇪) в названии распознаются автоматически.\n\n"
        "Нажми <b>✅ Завершить загрузку</b> когда всё загружено.",
        reply_markup=_upload_kb()
    )


@router.message(PriceUploadStates.waiting_data, F.text == "✅ Завершить загрузку")
async def parser_upload_finish(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("✅ Загрузка завершена.", reply_markup=parser_menu_kb(message.from_user.id))


@router.message(PriceUploadStates.waiting_data, F.text)
async def parser_upload_text(message: Message, state: FSMContext):
    if message.from_user.id not in PRICE_MANAGERS:
        return
    items = _parse_price_text(message.text)
    if not items:
        await message.answer(
            "⚠️ Не удалось распознать данные. Проверь формат.\n\n"
            "Пример: <code>iPhone 16 Pro 🇭🇰-85000</code> или через разделитель <code>|</code>",
            reply_markup=_upload_kb()
        )
        return
    await message.answer(f"⏳ Распознано <b>{len(items)}</b> строк, сохраняю...")
    added, skipped = await _import_items(items)
    # Auto-sync to master Google Sheets
    sync_line = ""
    try:
        from parser_module import run_export
        ok, msg = await run_export('master')
        await run_export('markup')
        sync_line = f"\n📤 Google Sheets: {msg}"
    except Exception as e:
        sync_line = f"\n⚠️ Синхронизация не удалась: {e}"
    await message.answer(
        f"✅ Прайс принят!\n\n"
        f"📦 Добавлено/обновлено: <b>{added}</b>\n"
        f"⏭ Пропущено (дубли/дешевле): <b>{skipped}</b>"
        f"{sync_line}\n\n"
        f"Можешь прислать ещё прайс или нажать <b>✅ Завершить загрузку</b>.",
        reply_markup=_upload_kb()
    )


@router.message(PriceUploadStates.waiting_data, F.document)
async def parser_upload_file(message: Message, state: FSMContext, bot: Bot):
    if message.from_user.id not in PRICE_MANAGERS:
        return
    import io
    doc = message.document
    fname = (doc.file_name or "").lower()

    file = await bot.get_file(doc.file_id)
    buf = io.BytesIO()
    await bot.download_file(file.file_path, destination=buf)
    buf.seek(0)

    items = []
    try:
        if fname.endswith(".xlsx"):
            import openpyxl
            wb = openpyxl.load_workbook(buf, read_only=True, data_only=True)
            ws = wb.active
            rows = [[str(cell.value or "").strip() for cell in row] for row in ws.iter_rows()]
            if not rows:
                await message.answer("⚠️ Файл пустой.", reply_markup=_upload_kb())
                return
            col_map = _detect_col_map(rows[0])
            data_start = 1 if col_map else 0
            if not col_map:
                ncols = len(rows[0])
                if ncols == 2:
                    col_map = {"full_name": 0, "our_price": 1}
                elif ncols == 3:
                    col_map = {"brand": 0, "full_name": 1, "our_price": 2}
                elif ncols >= 4:
                    col_map = {"sku": 0, "full_name": 1, "our_price": 2, "supplier_price": 3}
            for row in rows[data_start:]:
                if not any(row):
                    continue
                def get(field, _row=row):
                    idx = col_map.get(field)
                    return _row[idx] if idx is not None and idx < len(_row) else ""
                raw_name = get("full_name") or get("brand") or row[0]
                flags = get("flags") or _extract_flags_from_name(raw_name)
                full_name = _clean_name(raw_name)
                sku = get("sku") or re.sub(r"[^a-zA-Z0-9_-]", "_", full_name)[:30].strip("_")
                items.append({
                    "sku": sku, "brand": _clean_name(get("brand")), "full_name": full_name,
                    "category": get("category"), "flags": flags,
                    "supplier_price": _parse_price(get("supplier_price")),
                    "our_price": _parse_price(get("our_price")),
                    "supplier": get("supplier"),
                })
        elif fname.endswith(".csv") or fname.endswith(".txt"):
            import chardet
            raw = buf.read()
            enc = chardet.detect(raw).get("encoding") or "utf-8"
            text = raw.decode(enc, errors="replace")
            items = _parse_price_text(text)
        else:
            await message.answer("⚠️ Поддерживаются форматы: .xlsx, .csv, .txt")
            return
    except Exception as e:
        await message.answer(f"⚠️ Ошибка чтения файла: {e}")
        return

    if not items:
        await message.answer("⚠️ В файле не найдено данных. Проверь формат.", reply_markup=_upload_kb())
        return

    await message.answer(f"⏳ Распознано <b>{len(items)}</b> строк, сохраняю...")
    added, skipped = await _import_items(items)
    # Auto-sync to master Google Sheets
    sync_line = ""
    try:
        from parser_module import run_export
        ok, msg = await run_export('master')
        await run_export('markup')
        sync_line = f"\n📤 Google Sheets: {msg}"
    except Exception as e:
        sync_line = f"\n⚠️ Синхронизация не удалась: {e}"
    await message.answer(
        f"✅ Прайс принят!\n\n"
        f"📦 Добавлено/обновлено: <b>{added}</b>\n"
        f"⏭ Пропущено (дубли/дешевле): <b>{skipped}</b>"
        f"{sync_line}\n\n"
        f"Можешь прислать ещё прайс или нажать <b>✅ Завершить загрузку</b>.",
        reply_markup=_upload_kb()
    )


# ── Requests module handlers ────────────────────────────────────────────────────

@router.message(F.text == "📨 Запросы")
async def requests_module(message: Message):
    uid = message.from_user.id
    _nav_enter(uid, "requests")
    saved = await get_saved_requests(uid)
    await message.answer(
        f"📨 <b>Запросы</b>\n\n"
        f"Отправляйте запросы в чаты от своего имени через Telegram-аккаунт.\n\n"
        f"💾 Сохранённых шаблонов: <b>{len(saved)}</b>\n\n"
        f"Нажмите <b>Конструктор запросов</b> чтобы создать и отправить запрос.",
        reply_markup=requests_menu_kb(uid)
    )


@router.message(F.text == "🔙 Меню")
async def parser_back_to_menu(message: Message, state: FSMContext):
    uid = message.from_user.id
    await state.clear()
    _nav_reset(uid)
    user = await get_user(uid)
    await message.answer("Главное меню", reply_markup=main_menu_kb_for(uid))


# ============================================================
# ОБРАБОТЧИКИ МОДУЛЯ МОНИТОРИНГА ЗАПРОСОВ
# ============================================================

# Хранилище ожидающих ответов: user_id → {sender_id, sender_username, chat_id}
_pending_req_reply: dict[int, dict] = {}


@router.callback_query(F.data.startswith("req_reply_pm:"))
async def req_reply_pm_handler(call: CallbackQuery, state: FSMContext):
    """Пользователь нажал «Ответить в личку» на ответ продавца."""
    parts = call.data.split(":")
    sender_id = int(parts[1]) if len(parts) > 1 else 0
    sender_username = parts[2] if len(parts) > 2 else ""

    if not sender_id:
        await call.answer("Ошибка: нет ID отправителя", show_alert=True)
        return

    _pending_req_reply[call.from_user.id] = {
        "sender_id": sender_id,
        "sender_username": sender_username,
    }

    target = f"@{sender_username}" if sender_username else f"ID {sender_id}"
    await call.message.answer(
        f"✏️ <b>Вы пишете в личку: {target}</b>\n\n"
        f"Введите текст сообщения. Оно будет отправлено от вашего имени через Telethon-аккаунт.\n\n"
        f"/cancel — отменить",
        reply_markup=None
    )
    await call.answer()


@router.message(F.text.startswith("/cancel"))
async def cancel_req_reply(message: Message, state: FSMContext):
    uid = message.from_user.id
    if uid in _pending_req_reply:
        del _pending_req_reply[uid]
        await message.answer("❌ Отменено")
        return
    # Pass to other handlers
    await message.answer("Нечего отменять")


# ВАЖНО: фильтр обязателен. Голый @router.message() съедает ВСЕ сообщения
# и блокирует хендлеры, зарегистрированные позже (в т.ч. из main.py).
@router.message(lambda m: bool(m.from_user and m.from_user.id in _pending_req_reply))
async def handle_req_reply_text(message: Message, state: FSMContext):
    """Перехватываем текст ответа в личку продавцу если ожидаем ввод."""
    uid = message.from_user.id
    if uid not in _pending_req_reply:
        return  # не наш кейс

    pending = _pending_req_reply.pop(uid)
    sender_id = pending["sender_id"]
    sender_username = pending.get("sender_username", "")

    reply_text = message.text or ""
    if not reply_text:
        await message.answer("Пустое сообщение, отмена")
        return

    import sessions as user_sessions
    client = await user_sessions.get_client(uid)
    if not client:
        await message.answer(
            "⚠️ Нет авторизации Telethon. Войдите через /auth"
        )
        return

    target = f"@{sender_username}" if sender_username else sender_id
    try:
        await client.send_message(target, reply_text)
        await message.answer(
            f"✅ Сообщение отправлено в личку <b>{target}</b>:\n\n"
            f"<i>{reply_text[:200]}</i>"
        )
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: {e}")
    finally:
        await client.disconnect()


@router.callback_query(F.data.startswith("req_summary:"))
async def req_summary_handler(call: CallbackQuery):
    """Показываем сводку ответов на запрос, отсортированных по цене."""
    from database import get_session_responses, get_request_session
    session_id = int(call.data.split(":")[1])
    session = await get_request_session(session_id)
    if not session:
        await call.answer("Сессия не найдена", show_alert=True)
        return

    responses = await get_session_responses(session_id)
    if not responses:
        await call.answer("Ответов пока нет", show_alert=True)
        return

    def fmt_price(p):
        return f"{p:,.0f}".replace(",", " ") + " ₽" if p > 0 else ""

    def sender_tag(r):
        return f"@{r['sender_username']}" if r['sender_username'] else (r['sender_name'] or "неизвестный")

    with_price = [r for r in responses if r['price'] > 0]
    no_price = [r for r in responses if r['price'] <= 0]

    lines = [f"📊 <b>Ответы на «{session.get('name', '?')}»</b>"]
    lines.append(f"Получено: <b>{len(responses)}</b> ответ(ов)\n")

    if with_price:
        lines.append("💰 <b>По цене (меньше → больше):</b>")
        for i, r in enumerate(with_price, 1):
            tag = sender_tag(r)
            lines.append(f"{i}. <b>{fmt_price(r['price'])}</b> • {tag}")

    if no_price:
        if with_price:
            lines.append("")
        lines.append("📝 <b>Без цены:</b>")
        for r in no_price:
            tag = sender_tag(r)
            preview = (r['text'] or "")[:60].replace("\n", " ")
            lines.append(f"• {tag}: «{preview}»")

    await call.message.answer("\n".join(lines))
    await call.answer()

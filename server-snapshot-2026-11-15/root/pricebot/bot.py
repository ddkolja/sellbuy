"""
Прайс-бот Veranda BY — единый Telegram бот.

👥 Клиентская часть:
   - Просмотр прайса по категориям/брендам
   - FAQ
   - Gemini AI консультант
   - Написать менеджеру

🔧 Админская часть (только для ADMIN_ID):
   - Загрузка прайсов (текст / Excel)
   - /count — статистика товаров
   - /clear — очистить прайс
   - /newday — обнулить (то же что clear)
   - /add — добавить товары вручную
   - /help — справка
   - /myid — узнать свой ID
   - Ответ клиентам через inline кнопку

Polling-режим — стабильно работает на сервере, не зависает.
"""

import asyncio
import logging
import html
import json
import io
import re
import secrets
from collections import defaultdict

from aiogram import Bot, Dispatcher, types, F, BaseMiddleware
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
    CallbackQuery, LinkPreviewOptions, Message,
    MenuButtonWebApp, WebAppInfo,
)
from aiogram.enums import ParseMode

from config import BOT_TOKEN, ADMIN_ID
from sheets import (
    get_categories, get_brands_by_category, get_prices,
    get_models_by_brand, get_prices_by_model,
    search_products, search_for_user, get_faq_questions, get_faq_answer,
    get_faq_text, invalidate_cache,
    get_product_count, write_products_to_sheet, clear_price_sheet,
    get_catalog_positions,
    get_variant_price, get_price_data,
)
from variant_catalog import COLORS, get_variants, find_variant, variant_key, normalize_variant
from case_catalog import case_groups, case_variants, case_price
from parser import parse_text_pricelist, parse_excel_bytes
from gemini import ask_gemini
from i18n import get_lang, set_lang, t, tr_cat, untr_cat
from request_routing import recipients_for, can_reply
from business_hours import customer_window_open, closed_message
from usage_analytics import UsageAnalytics
from shared_requests import SharedRequests
import cart

# ─── Логирование ──────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("pricebot")
usage = UsageAnalytics("/root/pricebot/usage.sqlite3", BOT_TOKEN, ADMIN_ID,
                       excluded_ids={5740007734, 6335862685})
shared_requests = SharedRequests("/root/pricebot/shared_requests.sqlite3")
cart.init()


def track(user_id: int, event: str, **labels):
    """Analytics must never interrupt a customer's request."""
    try:
        usage.record(user_id, event, **labels)
    except Exception:
        logger.exception("Could not record usage event %s", event)

# ─── Бот и диспетчер ─────────────────────────────────────
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


# ─── Режим «бот недоступен» ────────────────────────────────
# Пока флаг-файл существует, клиенты получают сообщение о недоступности.
# Сотрудники магазина видят бота как обычно — цены, разделы, всё.
MAINTENANCE_FLAG = "/root/pricebot/maintenance.flag"
MANAGER_ID = 5740007734  # @veranda_by39
STAFF_IDS = {ADMIN_ID, MANAGER_ID, 6335862685}


def maintenance_on() -> bool:
    import os
    return os.path.exists(MAINTENANCE_FLAG)


def maintenance_text() -> str:
    try:
        with open(MAINTENANCE_FLAG) as f:
            custom = f.read().strip()
        if custom:
            return custom
    except Exception:
        pass
    return ("🛠 <b>Бот временно недоступен</b>\n\n"
            "Обновляем прайс — скоро вернёмся.\n"
            "По срочным вопросам пишите менеджеру.")


class MaintenanceMiddleware(BaseMiddleware):
    """Never accept Telegram actions outside Moscow business hours."""

    async def __call__(self, handler, event, data):
        user = getattr(event, "from_user", None)
        uid = getattr(user, "id", 0)
        try:
            usage.record_user(user, is_message=isinstance(event, types.Message))
        except Exception:
            logger.exception("Could not register Telegram user")
        is_open = customer_window_open()
        is_maintenance = maintenance_on()
        if (uid != ADMIN_ID and not is_open) or (is_maintenance and uid not in STAFF_IDS):
            if not is_open:
                track(uid, "outside_hours")
            try:
                message = closed_message() if not is_open else maintenance_text()
                if isinstance(event, types.CallbackQuery):
                    await event.answer(message, show_alert=True)
                else:
                    await event.answer(message,
                                       parse_mode=ParseMode.HTML,
                                       reply_markup=types.ReplyKeyboardRemove())
            except Exception:
                pass
            return None
        track(uid, "activity")
        return await handler(event, data)


dp.message.middleware(MaintenanceMiddleware())
dp.callback_query.middleware(MaintenanceMiddleware())


# ─── Состояния пользователей (в памяти) ────────────────
# user_state[uid] = {"cat": "Телефоны", "brand": "Apple"} — текущий уровень навигации
# user_state[uid] = "chat" — режим AI-чата
user_state: dict[int, dict | str] = {}               # user_id → состояние
chat_history: dict[int, list[dict]] = defaultdict(list)  # user_id → история Gemini
admin_reply_to: dict[int, tuple[int, str]] = {}     # manager_id → (customer_id, item)
shared_reply_to: dict[int, str] = {}                 # manager_id → request_id
admin_mode: dict[int, str] = {}                      # admin_id → режим (add_prices, etc.)

MAX_HISTORY = 10


# ═══════════════════════════════════════════════════════════
# КЛАВИАТУРЫ
# ═══════════════════════════════════════════════════════════

def make_keyboard(buttons: list[str], cols: int = 2) -> ReplyKeyboardMarkup:
    """Создать ReplyKeyboard из списка строк."""
    rows = []
    row = []
    for btn in buttons:
        row.append(KeyboardButton(text=btn))
        if len(row) == cols:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)



# ─── Витрина клиента: категории для НЕ-админов (управляется из панели sellbuybot) ───
_client_cats_cache = {"ts": 0.0, "cats": None}
_CLIENT_CATS_DEFAULT = ["Телефоны", "Наушники", "Умный дом", "Умные колонки", "Умные очки",
                        "Планшеты", "Ноутбуки", "Аксессуары", "Пылесосы", "Компьютеры", "LEGO"]

def get_client_cats() -> list[str]:
    """Категории витрины. Источник — файл панели на этой же машине;
    HTTP через внешний домен НЕ используем: Cloudflare режет серверные
    запросы (403) и мы молча уезжали в дефолтный список."""
    import time as _time, json as _j, urllib.request as _ur
    if _client_cats_cache["cats"] is not None and _time.time() - _client_cats_cache["ts"] < 60:
        return _client_cats_cache["cats"]
    cats = []
    try:
        with open("/root/sellbuybot/client_categories.json") as f:
            cats = _j.load(f).get("categories") or []
    except Exception:
        try:   # запасной путь — локальный порт панели, без Cloudflare
            with _ur.urlopen("http://127.0.0.1:9443/api/client-categories", timeout=5) as r:
                cats = _j.load(r).get("categories") or []
        except Exception:
            pass
    if cats:
        _client_cats_cache["ts"] = _time.time()
        _client_cats_cache["cats"] = cats
        return cats
    return _client_cats_cache["cats"] or _CLIENT_CATS_DEFAULT


def main_menu_keyboard(is_admin: bool = False, lang: str = "ru") -> ReplyKeyboardMarkup:
    """Главное меню.

    Товар выбирают в витрине — разделам и спискам в переписке делать нечего.
    В меню остаётся то, ради чего человек заходит в чат: корзина, его заказы,
    вопросы и связь с нами.
    """
    btns = [PROFILE_BUTTON, CART_BUTTON, ORDERS_BUTTON, t("btn_faq", lang),
            t("btn_contact", lang), t("btn_refresh", lang), t("btn_lang", lang)]
    if is_admin:
        btns.append(t("btn_admin", lang))
    keyboard = make_keyboard(btns, cols=2)
    # Витрина открывается окном внутри Telegram: сетка, фото, фильтры, корзина.
    keyboard.keyboard.insert(0, [KeyboardButton(text=CATALOG_BUTTON,
                                                web_app=WebAppInfo(url=SHOP_URL))])
    return keyboard


def admin_panel_keyboard() -> ReplyKeyboardMarkup:
    """Меню админа."""
    return make_keyboard([
        "📥 Загрузить прайс",
        "📊 Статистика",
        "🗑 Очистить прайс",
        "🔄 Сбросить кэш",
        "🔙 Назад",
    ], cols=2)


# ═══════════════════════════════════════════════════════════
# КОМАНДЫ — /start, /help, /myid, /count, /clear, /newday
# ═══════════════════════════════════════════════════════════

@dp.message(CommandStart())
async def cmd_start(message: Message):
    """Вход в бота."""
    uid = message.from_user.id
    track(uid, "start")
    user_state.pop(uid, None)
    chat_history.pop(uid, None)
    admin_mode.pop(uid, None)

    is_admin = uid == ADMIN_ID
    lang = get_lang(uid)
    await message.answer(t("test_notice", lang))
    await message.answer(
        t("hello", lang) + "\n\n" + t("start_prompt", lang),
        reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    """Справка."""
    uid = message.from_user.id
    text = (
        "📋 <b>Veranda BY — прайс-бот</b>\n\n"
        "Выберите категорию → бренд → увидите цены.\n"
        "Можете задать вопрос — AI поможет!\n"
    )
    if uid == ADMIN_ID:
        text += (
            "\n\n🔧 <b>Админ-команды:</b>\n"
            "/count — 📊 статистика товаров\n"
            "/analytics — 👥 посетители и популярные разделы\n"
            "/clear — 🗑 очистить прайс\n"
            "/newday — 🌅 новый день (= очистить)\n"
            "/myid — 🆔 узнать свой ID\n"
            "/help — ❓ эта справка\n\n"
            "📥 <b>Загрузка прайса:</b>\n"
            "Нажми «⚙️ Админ-панель» → «📥 Загрузить прайс»\n"
            "Отправь текст или Excel файл."
        )
    await message.answer(text, parse_mode=ParseMode.HTML)


@dp.message(Command("myid"))
async def cmd_myid(message: Message):
    """Узнать свой ID."""
    await message.answer(f"🆔 Твой ID: <code>{message.from_user.id}</code>", parse_mode=ParseMode.HTML)


@dp.message(Command("count"))
async def cmd_count(message: Message):
    """Статистика товаров."""
    stats = get_product_count()
    await message.answer(
        f"📊 <b>Статистика прайса:</b>\n\n"
        f"📦 Товаров: <b>{stats['total']}</b>\n"
        f"📁 Категорий: <b>{stats['categories']}</b>\n"
        f"🏷 Брендов: <b>{stats['brands']}</b>",
        parse_mode=ParseMode.HTML,
    )


@dp.message(Command("analytics"))
async def cmd_analytics(message: Message):
    """Private usage report; historical data begins when tracking was enabled."""
    if message.from_user.id != ADMIN_ID:
        await message.answer("⛔ Только для администратора")
        return
    try:
        today, week, month = (usage.summary(days) for days in (1, 7, 30))
    except Exception:
        logger.exception("Could not read usage analytics")
        await message.answer("Не удалось прочитать статистику. Проверьте журнал бота.")
        return
    if not month["since"]:
        await message.answer("📊 Учёт посещений включён. Пока обращений нет; данные начнут появляться после действий покупателей.")
        return
    ev = month["events"]
    count = lambda name: ev.get(name, {}).get("count", 0)
    lines = [
        "📊 <b>Использование прайс-бота</b>",
        f"Учёт с {month['since']} (МСК); сотрудники исключены.",
        "",
        f"👥 Покупателей: сегодня <b>{today['active_users']}</b> · 7 дней <b>{week['active_users']}</b> · 30 дней <b>{month['active_users']}</b>",
        f"🚀 Запусков /start: {count('start')}",
        f"📱 Просмотров вариантов: {count('variant')}",
        f"💬 Запросов цены: {count('price_request')}",
        f"✅ Проверок перед покупкой: {count('price_confirmation')}",
        f"🔒 Обращений в закрытое время: {count('outside_hours')}",
        "",
        "<b>Категории за 30 дней (открытия · люди):</b>",
    ]
    lines += [f"{i}. {html.escape(cat)} — {views} · {users}"
              for i, (cat, views, users) in enumerate(month["categories"], 1)] or ["Пока нет данных"]
    lines.append("\n<b>Бренды за 30 дней (открытия):</b>")
    lines += [f"{i}. {html.escape(brand)} ({html.escape(cat)}) — {views}"
              for i, (cat, brand, views) in enumerate(month["brands"], 1)] or ["Пока нет данных"]
    lines.append("\n<b>Модели за 30 дней (открытия):</b>")
    lines += [f"{i}. {html.escape(model)} — {views}"
              for i, (model, views) in enumerate(month["models"], 1)] or ["Пока нет данных"]
    await message.answer("\n".join(lines), parse_mode=ParseMode.HTML)


@dp.message(Command("clear", "newday"))
async def cmd_clear(message: Message):
    """Очистить прайс (только админ)."""
    if message.from_user.id != ADMIN_ID:
        await message.answer("⛔ Только для администратора")
        return

    await message.answer("⏳ Очищаю прайс-лист...")
    ok, msg = clear_price_sheet()
    await message.answer(msg)


# ═══════════════════════════════════════════════════════════
# КНОПКИ НАВИГАЦИИ
# ═══════════════════════════════════════════════════════════

@dp.message(F.text.in_({"🌐 Language", "🌐 Язык"}))
async def btn_language(message: Message):
    """Переключение языка RU⇄EN (сохраняется между сессиями)."""
    uid = message.from_user.id
    new_lang = "en" if get_lang(uid) == "ru" else "ru"
    set_lang(uid, new_lang)
    await message.answer(
        t("lang_set", new_lang),
        reply_markup=main_menu_keyboard(is_admin=(uid == ADMIN_ID), lang=new_lang),
    )


@dp.message(F.text.in_({"🔙 Назад", "🔄 Обновить", "🔙 Back", "🔄 Refresh"}))
async def btn_back_or_refresh(message: Message):
    """Назад / Обновить."""
    uid = message.from_user.id
    lang = get_lang(uid)
    user_state.pop(uid, None)
    chat_history.pop(uid, None)
    admin_mode.pop(uid, None)

    if message.text in ("🔄 Обновить", "🔄 Refresh"):
        invalidate_cache()

    await message.answer(
        t("hello", lang),
        reply_markup=main_menu_keyboard(is_admin=(uid == ADMIN_ID), lang=lang),
    )


@dp.message(F.text.in_({"✍️ Написать нам", "✍️ Contact us"}))
async def btn_contact(message: Message):
    """Написать менеджеру — включаем режим чата с Gemini."""
    uid = message.from_user.id
    track(uid, "contact")
    lang = get_lang(uid)
    chat_history.pop(uid, None)
    user_state[uid] = "chat"  # Включаем AI-чат
    txt = ("💬 Напишите ваш вопрос — AI-консультант поможет!\n\n"
           "Если нужен живой менеджер — просто скажите.\n"
           "Нажмите 🔙 Назад чтобы вернуться.") if lang == "ru" else (
           "💬 Ask your question — the AI assistant will help!\n\n"
           "Need a human manager — just say so.\n"
           "Tap 🔙 Back to return.")
    await message.answer(txt, reply_markup=make_keyboard([t("btn_back", lang)], cols=1))


@dp.message(F.text == "❓ FAQ")
async def btn_faq_list(message: Message):
    """Список FAQ."""
    lang = get_lang(message.from_user.id)
    track(message.from_user.id, "faq")
    questions = get_faq_questions()
    if not questions:
        await message.answer("FAQ пока пуст." if lang == "ru" else "FAQ is empty yet.")
        return
    btns = questions + [t("btn_back", lang)]
    await message.answer("Вопросы:" if lang == "ru" else "Questions:",
                         reply_markup=make_keyboard(btns, cols=2))


# ═══════════════════════════════════════════════════════════
# АДМИН-ПАНЕЛЬ
# ═══════════════════════════════════════════════════════════

@dp.message(F.text == "⚙️ Админ-панель")
async def btn_admin_panel(message: Message):
    """Панель администратора."""
    if message.from_user.id != ADMIN_ID:
        return
    admin_mode.pop(message.from_user.id, None)
    await message.answer(
        "🔧 <b>Админ-панель</b>\n\nВыберите действие:",
        parse_mode=ParseMode.HTML,
        reply_markup=admin_panel_keyboard(),
    )


@dp.message(F.text == "📥 Загрузить прайс")
async def btn_upload_price(message: Message):
    """Режим загрузки прайса."""
    if message.from_user.id != ADMIN_ID:
        return
    admin_mode[message.from_user.id] = "upload_price"
    await message.answer(
        "📥 <b>Загрузка прайс-листа</b>\n\n"
        "Отправь мне:\n"
        "• 📄 <b>Текст</b> — построчно товары с ценами\n"
        "• 📎 <b>Excel файл</b> (.xlsx)\n\n"
        "Поддерживаемые форматы текста:\n"
        "<code>Товар — Цена</code>\n"
        "<code>Бренд | Товар | Цена</code>\n"
        "<code>Раздел | Бренд | Товар | Входная | Наша</code>\n\n"
        "Нажми 🔙 Назад чтобы отменить.",
        parse_mode=ParseMode.HTML,
        reply_markup=make_keyboard(["🔙 Назад"], cols=1),
    )


@dp.message(F.text == "📊 Статистика")
async def btn_stats(message: Message):
    """Статистика (кнопка)."""
    if message.from_user.id != ADMIN_ID:
        return
    await cmd_analytics(message)


@dp.message(F.text == "🗑 Очистить прайс")
async def btn_clear_price(message: Message):
    """Очистить прайс (кнопка)."""
    if message.from_user.id != ADMIN_ID:
        return
    await message.answer(
        "⚠️ Точно очистить весь прайс?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да, очистить", callback_data="confirm_clear"),
                InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_clear"),
            ]
        ])
    )


@dp.message(F.text == "🔄 Сбросить кэш")
async def btn_reset_cache(message: Message):
    """Сбросить кэш данных."""
    if message.from_user.id != ADMIN_ID:
        return
    invalidate_cache()
    await message.answer("✅ Кэш сброшен! Данные обновятся при следующем запросе.")


# ═══════════════════════════════════════════════════════════
# CALLBACKS — подтверждение очистки, ответ клиенту
# ═══════════════════════════════════════════════════════════

@dp.callback_query(F.data == "confirm_clear")
async def cb_confirm_clear(callback: CallbackQuery):
    """Подтвердить очистку."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("⛔ Только для админа")
        return
    await callback.message.edit_text("⏳ Очищаю...")
    ok, msg = clear_price_sheet()
    await callback.message.edit_text(msg)
    await callback.answer()


@dp.callback_query(F.data == "cancel_clear")
async def cb_cancel_clear(callback: CallbackQuery):
    """Отменить очистку."""
    await callback.message.edit_text("❌ Отменено")
    await callback.answer()


@dp.callback_query(F.data.startswith(("replyid:", "reply_")))
async def cb_reply(callback: CallbackQuery):
    """Manager chooses the customer and item for a direct reply."""
    if not can_reply(callback.from_user.id):
        await callback.answer("⛔ Только для менеджера")
        return
    if not customer_window_open():
        await callback.answer(closed_message(), show_alert=True)
        return
    if callback.data.startswith("replyid:"):
        request_id = callback.data.split(":", 1)[1]
        request = shared_requests.get(request_id)
        if not request or callback.from_user.id not in [r for r, _ in shared_requests.deliveries(request_id)]:
            await callback.answer("Заявка не найдена или недоступна.", show_alert=True)
            return
        if request["status"] != "open":
            await callback.message.answer(shared_request_status(request))
            await callback.answer()
            return
        shared_reply_to[callback.from_user.id] = request_id
        admin_mode[callback.from_user.id] = "shared_reply"
        await callback.message.answer(
            f"✏️ Заявка {request_id}: {request['item']}\nНапишите ответ покупателю. "
            "После отправки оба менеджера увидят его здесь."
        )
        await callback.answer()
        return
    parts = callback.data.split("_")
    target_chat_id = int(parts[1])
    catalog = get_catalog_positions()
    item = catalog[int(parts[2])][2] if len(parts) > 2 and int(parts[2]) < len(catalog) else ""
    if len(parts) > 3 and item:
        category, brand, model = catalog[int(parts[2])]
        item = find_variant(category, brand, model, parts[3]) or item
    # Requests sent before this release already carry a common ID in both
    # managers' Telegram messages. Bring them under the shared status too.
    old_request_id = re.search(r"Заявка:\s*([0-9A-F]{8})", callback.message.text or "")
    if old_request_id and item:
        request_id = old_request_id.group(1)
        shared_requests.create_if_absent(request_id, target_chat_id, item)
        category, brand, model = catalog[int(parts[2])]
        for recipient in recipients_for(category, brand, model) or [ADMIN_ID]:
            shared_requests.add_delivery(request_id, recipient, 0)
        shared_requests.add_delivery(request_id, callback.from_user.id, callback.message.message_id)
        request = shared_requests.get(request_id)
        if request["status"] != "open":
            await callback.message.answer(shared_request_status(request))
        else:
            shared_reply_to[callback.from_user.id] = request_id
            admin_mode[callback.from_user.id] = "shared_reply"
            await callback.message.answer(
                f"✏️ Заявка {request_id}: {item}\nНапишите ответ покупателю. "
                "После отправки оба менеджера увидят его здесь."
            )
        await callback.answer()
        return
    admin_reply_to[callback.from_user.id] = (target_chat_id, item)
    admin_mode[callback.from_user.id] = "reply"
    await callback.message.answer("✏️ Напиши ответ — я перешлю клиенту:")
    await callback.answer()


def shared_request_status(request):
    if request["status"] == "answered":
        return (f"✅ Заявка {request['id']} закрыта.\n"
                f"Товар: {request['item']}\n"
                f"Ответил(а): {request['responder_name']}\n\n"
                f"Ответ покупателю:\n{request['answer']}")
    if request["status"] == "uncertain":
        return (f"⚠️ Заявка {request['id']}: доставка ответа не подтверждена. "
                "Не отправляйте повторно, сначала проверьте переписку с покупателем.")
    return f"⏳ Заявка {request['id']}: ответ уже отправляет другой менеджер."


# ═══════════════════════════════════════════════════════════
# КОРЗИНА И ЗАКАЗ
# ═══════════════════════════════════════════════════════════

CART_BUTTON = "🧺 Корзина"
SHOWCASE_BUTTON = "🛍 Всё в наличии"
SHOP_URL = "https://verandaby.ru/shop/"
CATALOG_BUTTON = "🛍 Каталог"
PROFILE_BUTTON = "👤 Профиль"
ORDERS_BUTTON = "📦 Мои заказы"
PAGE_SIZE = 10
_showcase_cache = {"ts": 0.0, "items": []}
ORDER_API = "http://127.0.0.1:9502/api/v1/order"
_variant_index_cache = {"ts": 0.0, "data": {}}


def variant_index() -> dict:
    """{ключ варианта: (раздел, бренд, позиция, название)} — обратный указатель.

    В корзине лежит только ключ: название и цена берутся заново при каждом показе.
    """
    import time as _time
    if _time.time() - _variant_index_cache["ts"] < 120 and _variant_index_cache["data"]:
        return _variant_index_cache["data"]
    index = {}
    for category, brand, model in get_catalog_positions():
        for name in get_variants(category, brand, model):
            index[variant_key(name)] = (category, brand, model, name)
    _variant_index_cache.update(ts=_time.time(), data=index)
    return index


def money(value: int) -> str:
    return f"{value:,} ₽".replace(",", " ")


def cart_view(user_id: int) -> tuple[str, InlineKeyboardMarkup | None]:
    """Корзина как она есть сейчас: с проверкой цен по сегодняшнему прайсу."""
    index = variant_index()
    rows = cart.lines(user_id)
    if not rows:
        return ("🧺 <b>Корзина пуста</b>\n\nОткройте каталог и добавьте то, что нужно.", None)

    lines_out, buttons, total, unavailable = [], [], 0, 0
    for position, (key, quantity) in enumerate(rows, 1):
        found = index.get(key)
        if not found:
            cart.remove(user_id, key)       # товар ушёл из каталога — строке не место
            continue
        category, brand, model, name = found
        price = get_variant_price(category, brand, model, name)
        if price is None:
            unavailable += 1
            lines_out.append(f"{position}. <b>{html.escape(name)}</b> × {quantity}\n"
                             f"    ⚠️ сейчас нет в наличии")
        else:
            total += price * quantity
            lines_out.append(f"{position}. <b>{html.escape(name)}</b> × {quantity}\n"
                             f"    {money(price * quantity)}")
        short = name if len(name) <= 22 else name[:21] + "…"
        buttons.append([
            InlineKeyboardButton(text="➖", callback_data=f"cart:minus:{key}"),
            InlineKeyboardButton(text=short, callback_data="cart:noop"),
            InlineKeyboardButton(text="➕", callback_data=f"cart:plus:{key}"),
            InlineKeyboardButton(text="✖️", callback_data=f"cart:del:{key}"),
        ])

    if not lines_out:
        return ("🧺 <b>Корзина пуста</b>\n\nОткройте каталог и добавьте то, что нужно.", None)

    text = ["🧺 <b>Корзина</b>", ""] + lines_out + ["", f"💰 <b>Итого: {money(total)}</b>"]
    if unavailable:
        text.append("Уберите позиции без наличия — с ними заказ не уйдёт.")
    text.append("Цены предварительные: менеджер подтвердит наличие и итог.")
    if not unavailable:
        buttons.append([InlineKeyboardButton(text="✅ Оформить заказ",
                                             callback_data="cart:checkout")])
    buttons.append([InlineKeyboardButton(text="🗑 Очистить", callback_data="cart:clear")])
    return ("\n".join(text), InlineKeyboardMarkup(inline_keyboard=buttons))


async def show_cart(message: Message, user_id: int):
    text, keyboard = cart_view(user_id)
    await message.answer(text, parse_mode=ParseMode.HTML, reply_markup=keyboard)


def showcase_items() -> list:
    """Build the showcase from validated offers, without pricing every catalog SKU."""
    import time as _time
    if _time.time() - _showcase_cache["ts"] < 60:
        return _showcase_cache["items"]
    offers = {}
    data = get_price_data()  # Already checks trading hours, source, SKU and price safety.
    if data:
        header = data[0]
        required = ("Раздел", "Бренд", "Позиция", "Товар", "Наша цена")
        if all(name in header for name in required):
            cols = [header.index(name) for name in required]
            for row in data[1:]:
                if any(col >= len(row) for col in cols):
                    continue
                category, brand, model, raw_name, raw_price = (row[col].strip() for col in cols)
                name = normalize_variant(category, brand, model, raw_name)
                if not name:
                    continue
                try:
                    price = int(float(raw_price.replace(" ", "").replace(",", ".")))
                except (TypeError, ValueError):
                    continue
                key = (category, brand, model, name)
                offers[key] = min(price, offers.get(key, price))
    if customer_window_open():
        for category, brand, model in case_groups():
            for name in case_variants(brand, model):
                price = case_price(brand, model, name)
                if price is not None:
                    offers[(category, brand, model, name)] = price
    items = [(*key, price) for key, price in offers.items()]
    items.sort(key=lambda x: (x[0], x[1], x[2], x[4]))
    _showcase_cache.update(ts=_time.time(), items=items)
    return items


def showcase_page(page: int) -> tuple[str, InlineKeyboardMarkup | None]:
    items = showcase_items()
    if not items:
        return ("Сейчас в наличии ничего нет. Загляните в рабочие часы — "
                "цены поставщики присылают утром.", None)
    pages = max(1, (len(items) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = items[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]

    out = [f"🛍 <b>В наличии сегодня: {len(items)}</b>", ""]
    numbers = []
    for offset, (category, brand, model, name, price) in enumerate(chunk, 1):
        out.append(f"<b>{offset}.</b> {html.escape(name)}\n     {money(price)}")
        numbers.append(InlineKeyboardButton(
            text=f"🧺 {offset}", callback_data=f"cart:add:{variant_key(name)}"))
    out.append("")
    out.append(f"Страница {page + 1} из {pages}. Жмите номер — товар уйдёт в корзину.")

    rows = [numbers[i:i + 5] for i in range(0, len(numbers), 5)]
    moves = []
    if page:
        moves.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"show:{page - 1}"))
    if page + 1 < pages:
        moves.append(InlineKeyboardButton(text="Ещё ➡️", callback_data=f"show:{page + 1}"))
    if moves:
        rows.append(moves)
    rows.append([InlineKeyboardButton(text="🧺 Корзина", callback_data="cart:open")])
    return ("\n".join(out), InlineKeyboardMarkup(inline_keyboard=rows))


@dp.message(Command("all"))
@dp.message(F.text == SHOWCASE_BUTTON)
async def cmd_showcase(message: Message):
    if message.from_user.id != ADMIN_ID and not customer_window_open():
        await message.answer(closed_message())
        return
    track(message.from_user.id, "category", category="витрина")
    loading = await message.answer("⏳ Открываю товары…")
    text, keyboard = await asyncio.to_thread(showcase_page, 0)
    await loading.edit_text(text, parse_mode=ParseMode.HTML, reply_markup=keyboard)


@dp.callback_query(F.data.startswith("show:"))
async def cb_showcase_page(callback: CallbackQuery):
    try:
        page = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer()
        return
    await callback.answer("Открываю страницу…")
    text, keyboard = await asyncio.to_thread(showcase_page, page)
    try:
        await callback.message.edit_text(text, parse_mode=ParseMode.HTML,
                                         reply_markup=keyboard)
    except Exception:
        pass


@dp.message(Command("profile"))
@dp.message(F.text == PROFILE_BUTTON)
async def cmd_profile(message: Message):
    user = message.from_user
    name = html.escape(user.full_name or str(user.id))
    handle = f"@{user.username}" if user.username else "не указан"
    lines = [f"👤 <b>{name}</b>",
             f"Telegram: {html.escape(handle)}",
             f"Ваш номер: <code>{user.id}</code>", ""]
    if user.id == ADMIN_ID:
        lines.append("Доступ: владелец")
    elif can_reply(user.id):
        lines.append("Доступ: сотрудник")
    else:
        lines.append("Доступ: покупатель")
    in_cart = cart.count(user.id)
    lines.append(f"В корзине: {in_cart}" if in_cart else "Корзина пуста")
    await message.answer("\n".join(lines), parse_mode=ParseMode.HTML)


@dp.message(Command("orders"))
@dp.message(F.text == ORDERS_BUTTON)
async def cmd_orders(message: Message):
    orders = my_orders(message.from_user.id)
    if not orders:
        await message.answer("Заказов пока нет. Загляните в каталог — "
                             "добавленное попадёт в корзину.")
        return
    lines = ["📦 <b>Ваши заказы</b>", ""]
    for number, placed_at, total, items in orders:
        when = placed_at[:16].replace("T", " ")
        lines.append(f"<b>№{number}</b> · {when}\n"
                     f"{items} поз. · {money(total)}")
    await message.answer("\n".join(lines), parse_mode=ParseMode.HTML)


def my_orders(user_id: int, limit: int = 10) -> list:
    """Последние заказы этого человека из общего журнала заявок."""
    import sqlite3
    try:
        with sqlite3.connect('file:/var/lib/veranda-api/orders.sqlite3?mode=ro',
                             uri=True, timeout=3) as db:
            rows = db.execute(
                "SELECT number, created_at, payload FROM orders "
                "ORDER BY number DESC LIMIT 200").fetchall()
    except sqlite3.Error:
        return []
    mine = []
    for number, placed_at, payload in rows:
        try:
            order = json.loads(payload)
        except ValueError:
            continue
        if order.get('telegram_id') != user_id:
            continue
        total = sum(int(x.get('price', 0)) * int(x.get('quantity', 1))
                    for x in order.get('items', []))
        mine.append((number, placed_at, total, len(order.get('items', []))))
        if len(mine) >= limit:
            break
    return mine


@dp.message(Command("cart"))
@dp.message(F.text == CART_BUTTON)
async def cmd_cart(message: Message):
    await show_cart(message, message.from_user.id)


@dp.callback_query(F.data == "cart:noop")
async def cb_cart_noop(callback: CallbackQuery):
    await callback.answer()


@dp.callback_query(F.data.startswith("cart:add:"))
async def cb_cart_add(callback: CallbackQuery):
    key = callback.data.split(":", 2)[2]
    found = variant_index().get(key)
    if not found:
        await callback.answer("Вариант устарел. Откройте каталог ещё раз.", show_alert=True)
        return
    if callback.from_user.id != ADMIN_ID and not customer_window_open():
        await callback.answer(closed_message(), show_alert=True)
        return
    quantity = cart.add(callback.from_user.id, key)
    if not quantity:
        await callback.answer(f"В корзине уже {cart.MAX_LINES} разных позиций.",
                              show_alert=True)
        return
    track(callback.from_user.id, "cart_add", category=found[0], brand=found[1],
          model=found[2], detail=found[3])
    await callback.answer(f"Добавлено. В корзине: {cart.count(callback.from_user.id)}")


@dp.callback_query(F.data.startswith(("cart:plus:", "cart:minus:", "cart:del:")))
async def cb_cart_line(callback: CallbackQuery):
    action, key = callback.data.split(":")[1], callback.data.split(":", 2)[2]
    if action == "del":
        cart.remove(callback.from_user.id, key)
    else:
        cart.change(callback.from_user.id, key, 1 if action == "plus" else -1)
    text, keyboard = cart_view(callback.from_user.id)
    try:
        await callback.message.edit_text(text, parse_mode=ParseMode.HTML,
                                         reply_markup=keyboard)
    except Exception:
        pass                                 # текст не изменился — Telegram ругается, нам всё равно
    await callback.answer()


@dp.callback_query(F.data == "cart:clear")
async def cb_cart_clear(callback: CallbackQuery):
    cart.clear(callback.from_user.id)
    try:
        await callback.message.edit_text("🧺 <b>Корзина пуста</b>", parse_mode=ParseMode.HTML)
    except Exception:
        pass
    await callback.answer("Корзина очищена")


@dp.callback_query(F.data == "cart:checkout")
async def cb_cart_checkout(callback: CallbackQuery):
    if not cart.lines(callback.from_user.id):
        await callback.answer("Корзина пуста.", show_alert=True)
        return
    if callback.from_user.id != ADMIN_ID and not customer_window_open():
        await callback.answer(closed_message(), show_alert=True)
        return
    cart.set_stage(callback.from_user.id, "phone")
    await callback.message.answer(
        "📞 Оставьте телефон — менеджер позвонит, подтвердит наличие и итог.\n"
        "Нажмите кнопку ниже или напишите номер сообщением.",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="📞 Отправить мой телефон", request_contact=True)],
                      [KeyboardButton(text="✖️ Отменить оформление")]],
            resize_keyboard=True, one_time_keyboard=True))
    await callback.answer()


async def submit_order(message: Message, phone: str):
    """Заявка уходит туда же, куда с сайта: общая проверка цен и общая нумерация."""
    import aiohttp
    user = message.from_user
    payload = {
        "channel": "bot",
        "name": user.full_name or str(user.id),
        "phone": phone,
        "telegram": f"@{user.username}" if user.username else f"ID {user.id}",
        "comment": "",
        "items": [{"key": key, "quantity": quantity}
                  for key, quantity in cart.lines(user.id)],
    }
    menu = main_menu_keyboard(is_admin=user.id == ADMIN_ID, lang=get_lang(user.id))
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(ORDER_API, json=payload) as response:
                answer = await response.json()
                status = response.status
    except Exception:
        logger.exception("Order from %s was not delivered", user.id)
        cart.set_stage(user.id, "")
        await message.answer("❌ Не получилось передать заказ. Попробуйте ещё раз "
                             "или напишите нам.", reply_markup=menu)
        return

    cart.set_stage(user.id, "")
    if status == 200 and answer.get("ok"):
        cart.clear(user.id)
        track(user.id, "order", detail=str(answer.get("order_id")))
        await message.answer(
            f"✅ <b>Заказ №{answer['order_id']} принят</b>\n\n"
            f"Итого: {money(int(answer.get('total') or 0))}\n"
            "Менеджер свяжется с вами по этому телефону, подтвердит наличие "
            "и окончательную сумму. Оплата при получении, наличными.",
            parse_mode=ParseMode.HTML, reply_markup=menu)
        return
    if answer.get("reason") == "out_of_stock":
        gone = "\n".join(f"• {html.escape(name)}" for name in answer.get("items", []))
        await message.answer(f"⚠️ Пока вы собирались, эти позиции ушли:\n{gone}\n\n"
                             "Уберите их из корзины и оформите заново.", reply_markup=menu)
        return
    await message.answer("❌ " + (answer.get("message") or "Заказ не принят."),
                         reply_markup=menu)


def in_checkout(message: Message) -> bool:
    return cart.stage(message.from_user.id) == "phone"


@dp.message(F.contact, in_checkout)
async def handle_checkout_contact(message: Message):
    await submit_order(message, message.contact.phone_number)


@dp.message(F.text == "✖️ Отменить оформление")
async def handle_checkout_cancel(message: Message):
    cart.set_stage(message.from_user.id, "")
    await message.answer("Оформление отменено, корзина сохранена.",
                         reply_markup=main_menu_keyboard(
                             is_admin=message.from_user.id == ADMIN_ID,
                             lang=get_lang(message.from_user.id)))


@dp.message(F.text, in_checkout)
async def handle_checkout_phone(message: Message):
    phone = re.sub(r"[^\d+]", "", message.text or "")
    if len(re.sub(r"\D", "", phone)) < 9:
        await message.answer("Это не похоже на телефон. Напишите номер целиком "
                             "или нажмите кнопку «Отправить мой телефон».")
        return
    await submit_order(message, phone)


# ═══════════════════════════════════════════════════════════
# ЗАГРУЗКА ФАЙЛОВ (Excel)
# ═══════════════════════════════════════════════════════════

@dp.message(F.document)
async def handle_document(message: Message):
    """Обработка загруженного файла (Excel)."""
    uid = message.from_user.id
    if uid != ADMIN_ID:
        return

    doc = message.document
    filename = doc.file_name or ""

    if not filename.lower().endswith((".xlsx", ".xls", ".txt", ".csv")):
        await message.answer("❌ Поддерживаются только файлы: .xlsx, .txt, .csv")
        return

    await message.answer("⏳ Загружаю и разбираю файл...")

    try:
        file = await bot.download(doc)
        file_bytes = file.read()

        if filename.lower().endswith((".xlsx", ".xls")):
            products = parse_excel_bytes(file_bytes, filename)
        else:
            # TXT / CSV
            text = file_bytes.decode("utf-8", errors="ignore")
            products = parse_text_pricelist(text)

        if not products:
            await message.answer("❌ Не удалось разобрать товары из файла.")
            return

        await message.answer(f"📋 Найдено <b>{len(products)}</b> товаров. Записываю...", parse_mode=ParseMode.HTML)

        ok, msg = write_products_to_sheet(products)
        await message.answer(msg)

        if ok:
            admin_mode.pop(uid, None)

    except Exception as e:
        logger.error(f"Ошибка обработки файла: {e}")
        await message.answer(f"❌ Ошибка: {e}")


# ═══════════════════════════════════════════════════════════
# ОСНОВНОЙ ОБРАБОТЧИК ТЕКСТА
# ═══════════════════════════════════════════════════════════

@dp.message(F.text)
async def handle_text(message: Message):
    """Обработка всех текстовых сообщений."""
    uid = message.from_user.id
    text = message.text.strip()
    lang = get_lang(uid)

    if can_reply(uid) and admin_mode.get(uid) == "shared_reply" and uid in shared_reply_to:
        request_id = shared_reply_to.pop(uid)
        admin_mode.pop(uid, None)
        if not customer_window_open():
            await message.answer(closed_message() + " Ответ покупателю сейчас не отправлен.")
            return
        request = shared_requests.get(request_id)
        if not request:
            await message.answer("❌ Заявка не найдена.")
            return
        if len(text) > 3500:
            await message.answer("Ответ слишком длинный. Сократите его до 3500 символов и нажмите кнопку ответа ещё раз.")
            return
        if not shared_requests.claim(request_id, uid):
            await message.answer(shared_request_status(shared_requests.get(request_id)))
            return
        try:
            await bot.send_message(
                request["customer_id"],
                f"💬 Ответ менеджера по {request['item']}:\n\n{text}",
            )
        except Exception:
            logger.exception("Customer delivery uncertain for price request %s", request_id)
            shared_requests.uncertain(request_id)
            await message.answer(shared_request_status(shared_requests.get(request_id)))
            return
        shared_requests.complete(request_id, message.from_user.full_name or str(uid), text)
        status_text = shared_request_status(shared_requests.get(request_id))
        for recipient_id, original_message_id in shared_requests.deliveries(request_id):
            if original_message_id:
                try:
                    await bot.edit_message_reply_markup(
                        chat_id=recipient_id, message_id=original_message_id, reply_markup=None,
                    )
                except Exception:
                    logger.exception("Could not remove button for request %s recipient %s", request_id, recipient_id)
            try:
                await bot.send_message(recipient_id, status_text)
            except Exception:
                logger.exception("Could not notify recipient %s about request %s", recipient_id, request_id)
        return

    # ─── Админ: ответ клиенту ───
    if can_reply(uid) and admin_mode.get(uid) == "reply" and uid in admin_reply_to:
        if not customer_window_open():
            admin_reply_to.pop(uid, None)
            admin_mode.pop(uid, None)
            await message.answer(closed_message() + " Ответ покупателю сейчас не отправлен.")
            return
        target, item = admin_reply_to.pop(uid)
        admin_mode.pop(uid, None)
        try:
            subject = f" по {item}" if item else ""
            await bot.send_message(target, f"💬 Ответ менеджера{subject}:\n\n{text}")
            await message.answer("✅ Отправлено!")
        except Exception as e:
            await message.answer(f"❌ Ошибка отправки: {e}")
        return

    # ─── Админ: загрузка прайса текстом ───
    if uid == ADMIN_ID and admin_mode.get(uid) == "upload_price":
        # Проверяем что это похоже на прайс (есть цифры)
        if re.search(r"\d{4,}", text):
            await message.answer("⏳ Разбираю прайс-лист...")
            products = parse_text_pricelist(text)
            if products:
                await message.answer(
                    f"📋 Найдено <b>{len(products)}</b> товаров. Записываю...",
                    parse_mode=ParseMode.HTML,
                )
                ok, msg = write_products_to_sheet(products)
                await message.answer(msg)
                if ok:
                    admin_mode.pop(uid, None)
            else:
                await message.answer(
                    "❌ Не удалось разобрать товары.\n\n"
                    "Проверь формат:\n"
                    "<code>Товар — Цена</code>\n"
                    "<code>Бренд | Товар | Цена</code>",
                    parse_mode=ParseMode.HTML,
                )
            return

    # ─── FAQ ответ ───
    faq_answer = get_faq_answer(text)
    if faq_answer:
        track(uid, "faq")
        await message.answer(
            f"💡 {faq_answer}",
            reply_markup=make_keyboard([t("btn_back", lang), "❓ FAQ"], cols=2),
        )
        return

    # ─── Категории (в EN кнопка приходит на англ. → маппим на русское значение) ───
    cats = get_categories()
    cat_ru = untr_cat(text, lang)
    if cat_ru in cats:
        track(uid, "category", category=cat_ru)
        brands = get_brands_by_category(cat_ru)
        if len(brands) == 1:
            # Один бренд — показываем модели или сразу цены
            await show_models_or_prices(message, cat_ru, brands[0])
        else:
            user_state[uid] = {"cat": cat_ru}
            btns = brands + [t("btn_back", lang)]
            await message.answer(t("pick_brand", lang), reply_markup=make_keyboard(btns, cols=2))
        return

    # ─── Бренд (если выбрана категория) ───
    state = user_state.get(uid)
    if isinstance(state, dict) and "cat" in state and "brand" not in state:
        saved_cat = state["cat"]
        brands = get_brands_by_category(saved_cat)
        if text in brands:
            await show_models_or_prices(message, saved_cat, text)
            return

    # ─── Модель (если выбран бренд) ───
    if isinstance(state, dict) and "brand" in state:
        saved_cat = state["cat"]
        saved_brand = state["brand"]
        models = get_models_by_brand(saved_cat, saved_brand)
        if text in models:
            # Карточка товара как в интернет-магазине: фото (если админ загрузил),
            # заголовок, цена «от», варианты сгруппированы по цвету
            catalog_brand = ('Xiaomi' if saved_cat == 'Телефоны'
                             and saved_brand in ('POCO', 'Redmi') else saved_brand)
            if not await send_position_card(message, saved_cat, catalog_brand, text):
                await message.answer(t("not_found", lang))
            return

    # ─── Имя позиции из меню (работает и после перезапуска бота) ───
    from sheets import find_position
    pos = find_position(text)
    if pos and await send_position_card(message, pos[0], pos[1], pos[2]):
        user_state[uid] = {"cat": pos[0], "brand": pos[1]}
        return

    # ─── Поиск товара по тексту (быстрый, без AI) ───
    found = search_for_user(text)
    if found:
        track(uid, "search", detail=text)
        header = t("found_for", lang, q=text) + "\n\n"
        for i in range(0, len(found), 30):
            chunk = found[i:i + 30]
            msg = (header if i == 0 else "") + "\n".join(chunk)
            await message.answer(msg)
        return

    # ─── Режим чата (после «Написать нам») → Gemini AI ───
    if user_state.get(uid) == "chat":
        await handle_free_text(message)
        return

    # ─── Неизвестный текст → подсказка ───
    await message.answer(
        t("nothing", lang),
        reply_markup=main_menu_keyboard(is_admin=(uid == ADMIN_ID), lang=lang),
    )


# ═══════════════════════════════════════════════════════════
# НАВИГАЦИЯ — МОДЕЛИ / ЦЕНЫ
# ═══════════════════════════════════════════════════════════


async def send_position_card(message, category: str, brand: str, position: str) -> bool:
    """A model is navigation only; each actionable button is one exact SKU."""
    from sheets import build_position_card
    photo, _ = build_position_card(category, brand, position)
    if message.from_user.id != ADMIN_ID and not customer_window_open():
        await message.answer(closed_message(), reply_markup=types.ReplyKeyboardRemove())
        return True
    catalog = get_catalog_positions()
    if (category, brand, position) not in catalog:
        return False
    track(message.from_user.id, "model", category=category, brand=brand, model=position)
    index = catalog.index((category, brand, position))
    variants = get_variants(category, brand, position)
    if not variants:
        await message.answer("Проверенных вариантов этой модели пока нет. "
                             "Запрос без конкретной комплектации не отправляется.")
        return True
    # Снимок — маленьким превью в том же сообщении: отдельный кадр во всю ширину
    # отодвигал бы список конфигураций за край экрана.
    preview = LinkPreviewOptions(url=photo, prefer_small_media=True,
                                 show_above_text=True) if photo else None
    text, keyboard = position_page(index, category, brand, position, 0,
                                   message.from_user.id)
    await message.answer(text, parse_mode=ParseMode.HTML,
                         link_preview_options=preview, reply_markup=keyboard)
    return True


# У чехлов в названии дважды сказано то, что человек уже выбрал: модель
# телефона и цвет. На кнопке от этого остаётся каша из одинаковых хвостов.
_LABEL_NOISE = (
    r",?\s*цвет[а-яё]?\s.*$",                 # «…, цвет черный (Black)»
    r",?\s*(?:принт|с принтом)\s.*$",
    r"\s+для\s+(?:Samsung\s+|Apple\s+)?[^,]*",  # «…для Samsung Galaxy S26 Ultra»
    r"\s*совместим\s+с\s+MagSafe",
    r"\s*с\s+поддержкой\s+MAGSAFE",
)


def variant_label(position: str, name: str, drop: str = "") -> str:
    """Короткая подпись кнопки: без имени позиции и без того, что уже выбрано."""
    label = name[len(position):].strip() if name.startswith(position) else name
    if drop:
        label = re.sub(rf"\b{re.escape(drop)}\b", "", label, flags=re.IGNORECASE)
    for noise in _LABEL_NOISE:
        shorter = re.sub(noise, "", label, flags=re.IGNORECASE)
        if len(shorter.strip()) >= 6:          # не стираем подпись целиком
            label = shorter
    label = re.sub(r"\(\s*\)", "", label)              # пустые скобки от вырезанного
    return re.sub(r"\s{2,}", " ", label).strip(" ,·") or name


def storage_label(name: str) -> str:
    """«256GB», «1TB» — как написано в названии; пусто, если памяти нет."""
    found = re.search(r"\b(\d+\s*(?:GB|TB))\b", name, re.IGNORECASE)
    return found.group(1).upper().replace(" ", "") if found else ""


def short(label: str, limit: int = 34) -> str:
    return label if len(label) <= limit else label[:limit - 1] + "…"


def strip_common_prefix(labels: list) -> list:
    """Убрать одинаковое начало: у чехлов различие сидит в хвосте названия.

    «Чехол силиконовый Benks Mist…» три раза подряд не говорит ничего —
    отличаются они цветом, а он в конце.
    """
    if len(labels) < 2:
        return labels
    first, last = min(labels), max(labels)
    size = 0
    while size < len(first) and size < len(last) and first[size] == last[size]:
        size += 1
    common = first[:size].rsplit(" ", 1)[0]      # режем по слову, не по букве
    if len(common) < 8:
        return labels
    return [x[len(common):].strip(" ,·-") or x for x in labels]


def color_label(name: str) -> str:
    """Цвет из названия — тот же справочник, которым пользуется каталог."""
    best = ""
    for color in COLORS:
        if re.search(rf"\b{re.escape(color)}\b", name, re.I) and len(color) > len(best):
            best = color
    return best


def position_page(index: int, category: str, brand: str, position: str,
                  page: int, user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    """Конфигурации списком, цена — в самой кнопке.

    Одна кнопка — одна конфигурация, как привычно. Цена стоит там же, где
    нажимают: искать её глазами в отдельном списке не нужно. Нажатие на
    конфигурацию с ценой кладёт товар в корзину и никого не дёргает;
    где цены нет — открывается карточка, и спросить менеджера можно оттуда,
    отдельным осознанным нажатием.
    """
    from sheets import CAT_EMOJI
    variants = get_variants(category, brand, position)
    pages = max(1, (len(variants) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = variants[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]

    head = f"{CAT_EMOJI.get(category, '🛍')} <b>{html.escape(position)}</b>"
    if pages > 1:
        head += (f"\n<i>{page * PAGE_SIZE + 1}–{page * PAGE_SIZE + len(chunk)} "
                 f"из {len(variants)}</i>")

    rows = []
    for name in chunk:
        price = get_variant_price(category, brand, position, name)
        label = variant_label(position, name)
        if price is None:
            rows.append([InlineKeyboardButton(
                text=f"{label} · по запросу",
                callback_data=f"sku:{index}:{variant_key(name)}")])
        else:
            rows.append([InlineKeyboardButton(
                text=f"{label} · {money(price)}",
                callback_data=f"cart:add:{variant_key(name)}")])

    moves = []
    if page:
        moves.append(InlineKeyboardButton(text="⬅️", callback_data=f"pos:{index}:{page - 1}"))
    if page + 1 < pages:
        moves.append(InlineKeyboardButton(text="Ещё ➡️", callback_data=f"pos:{index}:{page + 1}"))
    if moves:
        rows.append(moves)
    in_cart = cart.count(user_id)
    if in_cart:
        rows.append([InlineKeyboardButton(text=f"🧺 Корзина ({in_cart})",
                                          callback_data="cart:open")])
    return (head, InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("pos:"))
async def cb_position_page(callback: CallbackQuery):
    try:
        _, raw_index, raw_page = callback.data.split(":", 2)
        index = int(raw_index)
        category, brand, position = get_catalog_positions()[index]
    except (ValueError, IndexError):
        await callback.answer("Список устарел. Откройте каталог ещё раз.", show_alert=True)
        return
    text, keyboard = position_page(index, category, brand, position,
                                   int(raw_page), callback.from_user.id)
    try:
        await callback.message.edit_text(text, parse_mode=ParseMode.HTML,
                                         reply_markup=keyboard)
    except Exception:
        pass
    await callback.answer()


@dp.callback_query(F.data.startswith("sku:"))
async def cb_show_variant(callback: CallbackQuery):
    try:
        _, raw_index, key = callback.data.split(":", 2)
        index = int(raw_index)
        category, brand, model = get_catalog_positions()[index]
        variant = find_variant(category, brand, model, key)
    except (ValueError, IndexError):
        variant = None
    if not variant:
        await callback.answer("Вариант устарел. Откройте каталог ещё раз.", show_alert=True)
        return
    track(callback.from_user.id, "variant", category=category, brand=brand,
          model=model, detail=variant)
    price = get_variant_price(category, brand, model, variant)
    sim_note = "\n📱 Поддержка SIM: nano-SIM и eSIM." if category == "Телефоны" and brand in ("Samsung", "Google") else ""
    # Цена есть — человек кладёт в корзину сам. Дёргать менеджера на каждое
    # нажатие нельзя: это просмотр каталога, а не обращение.
    if price is None:
        text = f"🛍 <b>{html.escape(variant)}</b>{sim_note}\n\nСейчас подтверждённой цены нет."
        buttons = [[InlineKeyboardButton(text="💬 Узнать цену",
                                         callback_data=f"askv:{index}:{key}")]]
    else:
        text = (f"🛍 <b>{html.escape(variant)}</b>{sim_note}\n\n"
                f"💰 {price:,} ₽\nЦена предварительная. Менеджер подтвердит её и наличие "
                f"после оформления.").replace(',', ' ')
        buttons = [[InlineKeyboardButton(text="🧺 В корзину",
                                         callback_data=f"cart:add:{key}")]]
    in_cart = cart.count(callback.from_user.id)
    if in_cart:
        buttons.append([InlineKeyboardButton(text=f"🧺 Корзина ({in_cart})",
                                             callback_data="cart:open")])
    await callback.message.answer(text, parse_mode=ParseMode.HTML,
                                  reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()


@dp.callback_query(F.data == "cart:open")
async def cb_cart_open(callback: CallbackQuery):
    await show_cart(callback.message, callback.from_user.id)
    await callback.answer()


@dp.callback_query(F.data.startswith(("ask:", "confirm:", "askv:", "confirmv:")))
async def cb_price_request(callback: CallbackQuery):
    """Route a customer request to configured recipients; reply returns through this bot."""
    if callback.data.startswith(("ask:", "confirm:")):
        await callback.answer("Выберите конкретный вариант товара в каталоге.", show_alert=True)
        return
    try:
        action, raw_index, key = callback.data.split(":", 2)
        index = int(raw_index)
        category, brand, position = get_catalog_positions()[index]
        variant = find_variant(category, brand, position, key)
    except (ValueError, IndexError):
        await callback.answer("Карточка устарела. Откройте каталог ещё раз.", show_alert=True)
        return
    if not variant:
        await callback.answer("Вариант устарел. Откройте каталог ещё раз.", show_alert=True)
        return
    user = callback.from_user
    name = f"@{user.username}" if user.username else (user.full_name or str(user.id))
    kind = "Проверить цену перед покупкой" if action == "confirmv" else "Узнать цену"
    current_price = get_variant_price(category, brand, position, variant)
    details = f"{current_price:,} ₽".replace(',', ' ') if current_price is not None else "Свежей цены в прайсе нет"
    if user.id != ADMIN_ID and not customer_window_open():
        await callback.answer(closed_message(), show_alert=True)
        return
    sim_line = "Поддержка SIM: nano-SIM и eSIM\n" if category == "Телефоны" and brand in ("Samsung", "Google") else ""
    request_id = secrets.token_hex(4).upper()
    note = (f"🛎 <b>{kind}</b>\n\n"
            f"Заявка: <code>{request_id}</code>\n"
            f"Товар: <b>{html.escape(variant)}</b> ({html.escape(brand)})\n"
            f"{sim_line}"
            f"Клиент: {html.escape(name)} · ID {user.id}\n\n"
            f"Сейчас в боте:\n{html.escape(details)}")
    recipients = recipients_for(category, brand, position)
    if not recipients:
        recipients = [ADMIN_ID]  # Новые товары без правила всегда попадают владельцу.
    shared_requests.create(request_id, user.id, variant)
    delivered = 0
    for recipient in recipients:
        try:
            sent = await bot.send_message(
                recipient, note, parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="💬 Ответить покупателю", callback_data=f"replyid:{request_id}")]
                ]),
            )
            shared_requests.add_delivery(request_id, recipient, sent.message_id)
            delivered += 1
            logger.info("Price request %s delivered to %s as message %s",
                        request_id, recipient, sent.message_id)
        except Exception:
            logger.exception("Price request %s failed for Telegram ID %s", request_id, recipient)
    if delivered != len(recipients):
        logger.error("Price request %s delivered to %s of %s recipients",
                     request_id, delivered, len(recipients))
    if not delivered:
        await callback.answer("Не удалось передать запрос. Попробуйте позже.", show_alert=True)
        return
    track(user.id, "price_confirmation" if action == "confirmv" else "price_request",
          category=category, brand=brand, model=position, detail=variant)
    await callback.answer("Запрос отправлен")
    await callback.message.answer("✅ Запрос передан менеджеру. Ответ придёт сюда, в этот чат.")


async def show_models_or_prices(message: Message, category: str, brand: str):
    """Show the small fixed assortment, including models without a price."""
    uid = message.from_user.id
    track(uid, "brand", category=category, brand=brand)
    models = get_models_by_brand(category, brand)
    lang = get_lang(uid)
    user_state[uid] = {"cat": category, "brand": brand}
    btns = models + [t("btn_back", lang)]
    await message.answer(
        "🛍 " + t("pick_model", lang, brand=brand),
        reply_markup=make_keyboard(btns, cols=2),
    )


# ═══════════════════════════════════════════════════════════
# ОТПРАВКА ПРАЙСА
# ═══════════════════════════════════════════════════════════

async def send_prices(message: Message, category: str, brand: str):
    """Отправить прайс-лист."""
    items = get_prices(category, brand)
    if not items:
        await message.answer("Товаров не найдено.")
        return
    for i in range(0, len(items), 30):
        chunk = items[i:i + 30]
        header = f"🏷 {brand}:\n\n" if i == 0 else ""
        await message.answer(header + "\n".join(chunk))


# ═══════════════════════════════════════════════════════════
# GEMINI AI
# ═══════════════════════════════════════════════════════════

async def handle_free_text(message: Message):
    """Свободный текст → Gemini AI."""
    uid = message.from_user.id
    text = message.text.strip()

    catalog = search_products(text)
    faq_text = get_faq_text()

    history = chat_history[uid]
    history.append({"r": "u", "t": text})
    if len(history) > MAX_HISTORY:
        history[:] = history[-MAX_HISTORY:]

    conv = "\n".join(
        f"{'Клиент' if h['r'] == 'u' else 'Консультант'}: {h['t']}"
        for h in history
    )

    answer = await ask_gemini(catalog, faq_text, conv)
    if uid != ADMIN_ID and not customer_window_open():
        await message.answer(closed_message(), reply_markup=types.ReplyKeyboardRemove())
        return

    if answer is None or answer == "MANAGER":
        await forward_to_admin(message)
        return

    history.append({"r": "b", "t": answer})
    await message.answer(answer)


async def forward_to_admin(message: Message):
    """Переслать вопрос менеджеру."""
    if message.from_user.id != ADMIN_ID and not customer_window_open():
        await message.answer(closed_message(), reply_markup=types.ReplyKeyboardRemove())
        return
    user = message.from_user
    name = f"@{user.username}" if user.username else (user.first_name or "Аноним")
    text = message.text or ""

    await bot.send_message(
        MANAGER_ID,
        f"📩 От {html.escape(name)}:\n\n{html.escape(text)}",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="💬 Ответить",
                callback_data=f"reply_{message.chat.id}"
            )]
        ]),
    )
    await message.answer("⏳ Вопрос передан менеджеру!")


# ═══════════════════════════════════════════════════════════
# ЗАПУСК
# ═══════════════════════════════════════════════════════════

async def main():
    """Запуск бота в polling-режиме."""
    logger.info("🚀 Pricebot Veranda BY запускается...")
    try:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="Каталог",
                                         web_app=WebAppInfo(url=SHOP_URL)))
        logger.info("Кнопка-меню ведёт в витрину: %s", SHOP_URL)
    except Exception:
        logger.exception("Не удалось назначить кнопку-меню витрины")
    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("✅ Бот запущен! Polling...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

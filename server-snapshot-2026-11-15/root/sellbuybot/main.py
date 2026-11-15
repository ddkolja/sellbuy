# Web handlers import main; reuse the running script and its Telegram clients.
import sys
if __name__ == "__main__":
    sys.modules["main"] = sys.modules[__name__]

from price_freshness import message_timestamp, is_fresh
# ===== MAIN.PY =====
import asyncio
import hashlib
import logging
import re
from datetime import datetime, timedelta, time as dt_time
from pyrogram import Client, filters
from pyrogram.types import Message as PyroMessage
from aiogram import F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command

from config import API_ID, API_HASH, BOT_TOKEN, MONITOR_CHATS, ADMIN_ID, AUTOPOST_MIN_INTERVAL, PREDEFINED_CHATS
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
    save_listing, get_listing, is_blacklisted, update_blacklist_types,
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
    init_user_chats_table,
    init_request_monitoring_tables,
    init_subscription_tables,
    get_type_correction,
    check_recent_duplicate,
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
# REALTIME EVENT HANDLER — закрытые чаты, группы, каналы
# Срабатывает МГНОВЕННО на любое сообщение в любом чате
# (включая закрытые/приватные, без поллинга)
# ============================================================

# chat_id -> время последнего realtime-сообщения (loop time).
# Источник, из которого недавно приходило сообщение, читается реалтайм-
# хендлером напрямую — активно долбить его историю (get_chat_history)
# не нужно, а её CHANNEL_INVALID для таких чатов — ложная тревога
# (min-peer: нет access_hash в кэше, хотя членство и поток есть).
_last_realtime_at: dict[int, float] = {}


@userbot.on_message()
async def on_new_chat_message(client, message: PyroMessage):
    """Реал-тайм хендлер: обрабатывает ВСЕ входящие сообщения
    из групп и каналов где состоит юзербот (в т.ч. закрытые)."""
    global _last_message_at
    _last_message_at = asyncio.get_event_loop().time()  # #18: сбрасываем таймер тишины
    _last_realtime_at[message.chat.id] = _last_message_at
    logger.info(f"DEBUG RT: Realtime update from {message.chat.id} (ID: {message.id})")
    try:
        await process_chat_message(message)
    except Exception as e:
        logger.error(f"Error in on_new_chat_message: {e}")

# ============================================================
# 🔄 Обновить данные — тихое обновление одной кнопкой.
# Пересобирает peer-кэш, переподключает сессии, принудительно
# опрашивает все источники. НИКОМУ ничего не рассылает —
# только краткий отчёт нажавшему (сообщение редактируется).
# ============================================================

async def force_refresh_all() -> dict:
    """Принудительный снимок ВСЕХ источников прямо сейчас (независимо от
    расписания) + экспорт цен. Возвращает результат по каждому источнику —
    используется кнопкой в боте и кнопкой «Обновить» в веб-панели.
    """
    global _last_peer_refresh, _last_fallback_poll
    import aiosqlite
    import os as _os_local

    _last_peer_refresh = 0.0
    try:
        await _refresh_peer_cache()
    except Exception:
        pass
    helpers = await _get_parser_clients()

    from database import get_parser_sources
    sources = await get_parser_sources()
    users_map = await _load_users_map()
    ok, failed = [], []
    for src in sources:
        if not src.get('is_active') or not src.get('chat_id'):
            continue
        cid = src['chat_id']
        title = src.get('chat_title') or str(cid)
        stype = src.get('source_type') or 'new'
        owner_uid = _owner_uid_for_source(src, users_map)
        failed.append((cid, src.get('id'), title, stype, owner_uid))

    if failed:
        _last_fallback_poll = 0.0
        await _fallback_poll_sources(failed)

    # Итоговый статус по каждому источнику из БД
    async with aiosqlite.connect('database.db') as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT chat_id, chat_title, access_error FROM parser_sources WHERE is_active=1")
        rows = await cur.fetchall()
    healthy = [r["chat_title"] for r in rows if not r["access_error"]]
    dead = [r["chat_title"] for r in rows if r["access_error"]]

    # Do not report/perform an update when no source could be read.
    exported = False
    if healthy:
        try:
            from parser_module import run_export
            ok_exp, _ = await run_export('markup')
            exported = bool(ok_exp)
        except Exception:
            pass

    return {
        "updated": healthy, "failed": dead,
        "sessions": len(helpers), "exported": exported,
    }


async def force_refresh_one(chat_id: int) -> dict:
    """Принудительный снимок ОДНОГО источника прямо сейчас + экспорт цен.
    Быстрый — для кнопки «обновить» у конкретного источника."""
    import aiosqlite, os as _os_local
    global _last_fallback_poll

    from database import get_parser_sources
    sources = await get_parser_sources()
    users_map = await _load_users_map()
    src = next((s for s in sources if s.get('chat_id') == chat_id and s.get('is_active')), None)
    if not src:
        return {"ok": False, "error": "Источник не найден"}

    title = src.get('chat_title') or str(chat_id)
    stype = src.get('source_type') or 'new'
    owner_uid = _owner_uid_for_source(src, users_map)

    err = None
    try:
        _last_fallback_poll = 0.0
        await _fallback_poll_sources([(chat_id, src.get('id'), title, stype, owner_uid)])
    except Exception as e:
        err = str(e)

    # актуальный статус + число позиций
    async with aiosqlite.connect('database.db') as db:
        db.row_factory = aiosqlite.Row
        r = await (await db.execute(
            "SELECT access_error FROM parser_sources WHERE chat_id=?", (chat_id,))).fetchone()
        c = await (await db.execute(
            "SELECT COUNT(*) c, MAX(updated_at) last FROM parser_items WHERE supplier=?", (title,))).fetchone()
    access_error = r["access_error"] if r else None

    if not access_error and not err:
        try:
            from parser_module import run_export
            await run_export('markup')
        except Exception:
            pass

    return {
        "ok": not access_error and not err,
        "title": title,
        "items": c["c"] if c else 0,
        "error": access_error or err,
    }


@router.message(F.text == "🔄 Обновить данные")
async def cmd_silent_refresh(message):
    from config import ADMIN_IDS, PRICE_MANAGERS
    if message.from_user.id not in set(ADMIN_IDS) | set(PRICE_MANAGERS):
        await message.answer("⛔ Нет доступа")
        return
    status = await message.answer("⏳ Обновляю данные…")
    res = await force_refresh_all()
    lines = [("✅ <b>Обновление завершено</b>" if not res["failed"] else "⚠️ <b>Обновлено частично</b>" if res["updated"] else "⛔ <b>Источники не обновлены</b>"), ""]
    lines.append(f"📡 Работают: {len(res['updated'])}")
    if res["failed"]:
        lines.append(f"⛔ Недоступны: {len(res['failed'])} — {', '.join(res['failed'][:8])}")
    lines.append(f"🔐 Дополнительных сессий Telegram: {res['sessions']}")
    lines.append("💰 Прайс пересобран из доступных данных" if res["exported"] else "⏸ Выгрузка не запускалась: ни один источник не прочитан" if not res["updated"] else "⚠️ Экспорт цен не удался")
    try:
        await status.edit_text("\n".join(lines))
    except Exception:
        pass


# ============================================================
# /join — вступление юзербота в чаты по инвайт-ссылкам
# ============================================================

@router.message(Command("join"))
async def cmd_join(message):
    from config import ADMIN_IDS, PRICE_MANAGERS
    if message.from_user.id not in set(ADMIN_IDS) | set(PRICE_MANAGERS):
        await message.answer("⛔ Нет доступа")
        return
    links = [p.strip() for p in message.text.split()[1:]
             if 't.me/' in p or p.startswith('@') or p.startswith('+')]
    if not links:
        await message.answer(
            "Пришли ссылки-приглашения одной командой:\n"
            "<code>/join https://t.me/+abc… https://t.me/+def…</code>\n\n"
            "Бот вступит в чаты аккаунтом-парсером, и источники "
            "подхватятся автоматически в течение минуты."
        )
        return
    await message.answer(f"⏳ Вступаю в {len(links)} чат(ов)...")
    results = []
    for link in links:
        try:
            chat = await userbot.join_chat(link)
            results.append(f"✅ {chat.title} — вступил (id={chat.id})")
        except Exception as e:
            err = str(e)
            if 'USER_ALREADY_PARTICIPANT' in err:
                results.append(f"☑️ {link} — уже состою")
            else:
                results.append(f"❌ {link}\n{err[:150]}")
    await message.answer("\n\n".join(results))


# ============================================================
# /mychats — список всех чатов юзербота (регистрируется здесь,
#   т.к. userbot уже запущен в этом модуле)
# ============================================================

@router.message(Command("mychats"))
async def cmd_mychats(message):
    from config import ADMIN_IDS
    if message.from_user.id not in ADMIN_IDS:
        await message.answer("⛔ Нет доступа")
        return

    await message.answer("⏳ Получаю список чатов из вашего аккаунта...")

    try:
        groups = []
        channels = []

        async for dialog in userbot.get_dialogs():
            chat = dialog.chat
            chat_type = str(chat.type)
            title = chat.title or "Без названия"
            cid = chat.id
            username = f"@{chat.username}" if chat.username else "—"

            if "group" in chat_type or "supergroup" in chat_type:
                groups.append((title, cid, username))
            elif "channel" in chat_type:
                channels.append((title, cid, username))

        def make_chunk(items, header):
            lines = [f"<b>{header}</b>\n"]
            for title, cid, uname in items:
                lines.append(f"• <code>{cid}</code>  {title}  {uname}")
            return "\n".join(lines)

        if groups:
            for i in range(0, len(groups), 30):
                chunk = groups[i:i+30]
                await message.answer(make_chunk(chunk, f"👥 Группы ({i+1}–{i+len(chunk)} из {len(groups)})"))

        if channels:
            for i in range(0, len(channels), 30):
                chunk = channels[i:i+30]
                await message.answer(make_chunk(chunk, f"📢 Каналы ({i+1}–{i+len(chunk)} из {len(channels)})"))

        if not groups and not channels:
            await message.answer("📭 Чатов не найдено.")
        else:
            await message.answer(
                f"✅ <b>Итого:</b> {len(groups)} групп, {len(channels)} каналов\n\n"
                "ID в формате <code>-100XXXXXXXXXX</code> — скопируйте нужный и вставьте при добавлении чата."
            )

    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}")
        logger.error(f"[mychats] {e}")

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

    # Аксессуары и запчасти
    acc_parts = []
    if "чехол" in lower:
        case_brand = ""
        for cb in ["pitaka", "uag", "spigen", "uniq", "fine woven", "silicone case", "clear case", "leather case"]:
            if cb in lower:
                case_brand = cb.title()
                break
        acc_parts.append(f"(Чехол {case_brand})" if case_brand else "(Чехол)")
        
    if "кейс" in lower or "футляр" in lower:
        acc_parts.append("(Кейс)")
        
    if "правый наушник" in lower:
        acc_parts.append("(Правый наушник)")
        
    if "левый наушник" in lower:
        acc_parts.append("(Левый наушник)")
        
    if "ремешок" in lower or "браслет" in lower:
        acc_parts.append("(Ремешок)")

    for acc in acc_parts:
        if acc.lower() not in existing:
            parts.append(acc)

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

    # #2: "продам если/когда/при" — conditional sale = WTS, даже если WTB выше
    _CONDITIONAL_WTS = re.compile(r'\bпродам\s+(если|когда|при|кому|за)\b')
    if _CONDITIONAL_WTS.search(lower):
        has_strong_wts = True
        wts_score += 3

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

    # AirPods Max без цвета — не конкретная позиция, сбрасываем
    if product == "AirPods" and result["model"].startswith("Max"):
        model_lower = result["model"].lower()
        _airpods_max_colors = [
            "blue", "midnight", "starlight", "orange", "purple",
            "black", "white", "silver", "red", "green",
            "dark forest", "frost blue",
            "синий", "чёрный", "белый", "серебристый",
        ]
        if not any(c in model_lower for c in _airpods_max_colors):
            result["brand"] = ""
            result["product"] = ""
            result["model"] = ""

    # #3: Парсинг количества в WTB-запросах: "куплю 3 штуки", "нужно 5 пар"
    result["quantity"] = 1
    if result.get("msg_type") == "wtb" or wtb_score > wts_score:
        _QTY_RE = re.compile(
            r'(\d{1,3})\s*(?:шт(?:ук)?[а-яи]?|пар[а-я]?|единиц[а-я]?|штуки|штук|pcs|pieces)',
            re.IGNORECASE
        )
        m_qty = _QTY_RE.search(lower)
        if m_qty:
            qty = int(m_qty.group(1))
            if 1 < qty <= 100:   # разумный диапазон
                result["quantity"] = qty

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
        # Прайс-листы: Airpods - 15000 или Airpods - 42 000
        (r'(?:-|—|➡️|=)\s*(\d{1,3}(?:[\s\xa0]\d{3}){1,2}|\d{4,7})\b', "RUB"),
        # Прайс-листы: цена в конце строки (42000 или 42 000)
        (r'(?m)\b(\d{1,3}(?:[\s\xa0]\d{3}){1,2}|\d{4,7})\s*$', "RUB"),
    ]
    for ppat, curr in price_patterns:
        m = re.search(ppat, lower)
        if m:
            raw = m.group(1).replace(" ", "").strip()
            try:
                price = float(raw)
                if 1000 <= price <= 1_000_000 and not (2020 <= price <= 2030):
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
            if 1000 <= price <= 1_000_000 and not (2020 <= price <= 2030):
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

    raw_lower = listing_data.get("raw_text", "").lower()
    plus_words = fs.get("plus_words", "")
    minus_words = fs.get("minus_words", "")
    plus_list = [w.strip().lower() for w in plus_words.split(",") if w.strip()] if plus_words else []
    minus_list = [w.strip().lower() for w in minus_words.split(",") if w.strip()] if minus_words else []

    # include_categories может называться "categories" (radar_settings) или "include_categories" (пресет)
    incl_cats = fs.get("include_categories", fs.get("categories", []))
    excl_cats = fs.get("exclude_categories", [])
    incl_brands = fs.get("include_brands", [])
    excl_brands = fs.get("exclude_brands", [])
    listing_cat = listing_data.get("category_id", 0)

    # ── Фильтр по категориям ───────────────────────────────────────────────────
    if incl_cats:
        if listing_cat:
            # Сообщение классифицировано — должно точно попадать в нужную категорию
            if listing_cat not in incl_cats:
                return False
        else:
            # Сообщение НЕ классифицировано (category_id=0) — проверяем по ключевым словам.
            # Если плюс-слова заданы и хотя бы одно есть в тексте — пропускаем.
            # Если плюс-слов нет совсем — блокируем (раз задана категория, нужна точность).
            if not plus_list or not any(w in raw_lower for w in plus_list):
                return False

    if excl_cats and listing_cat and listing_cat in excl_cats:
        return False

    # ── Фильтр по брендам ─────────────────────────────────────────────────────
    listing_brand = (listing_data.get("brand") or "").lower()
    if incl_brands and listing_brand and listing_brand not in [b.lower() for b in incl_brands]:
        return False
    if excl_brands and listing_brand and listing_brand in [b.lower() for b in excl_brands]:
        return False

    # ── Плюс-слова (независимо от категорий) ──────────────────────────────────
    # Если уже проверяли в ветке "не классифицировано" — дублирования не страшны (идемпотентно)
    if plus_list and not any(w in raw_lower for w in plus_list):
        return False

    # ── Минус-слова ───────────────────────────────────────────────────────────
    if minus_list and any(w in raw_lower for w in minus_list):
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
    msg_type = listing_data.get("msg_type", "other")
    if sender_id and await is_blacklisted(user_id, sender_id, msg_type):
        return False

    chat_username = (listing_data.get("chat_username") or "").lstrip("@").lower()
    chat_id_str = str(listing_data.get("chat_id", ""))

    # Глобальный список чатов — всегда из настроек пользователя, не из пресетов
    monitor_chats = settings.get("monitor_chats", [])
    if monitor_chats:
        monitor_clean = [c.lstrip("@").lower().strip() for c in monitor_chats]
        # Если чат не совпадает ни по юзернейму, ни по ID — отсекаем
        if chat_username not in monitor_clean and chat_id_str not in monitor_clean:
            return False

    # Пресеты — только фильтры по типу/словам/категориям (без привязки к чатам)
    active_ids = settings.get("active_preset_ids", [])
    if active_ids:
        presets = await get_filter_presets_by_ids(user_id, active_ids)
        return any(_matches_filter(listing_data, p["data"]) for p in presets)

    # Без пресетов — обычные ручные настройки
    return _matches_filter(listing_data, settings)


# ============================================================
# АВТООТВЕТЧИК
# ============================================================

async def try_autoreply(user_id: int, listing_data: dict, source_message: PyroMessage = None):
    # Разрешаем "wtb" и "other" — проверка точного вхождения сделает иногда строже
    if listing_data.get("msg_type") not in ("wtb", "other"):
        return

    settings = await get_autoreply_settings(user_id)
    if not settings or not settings.get("enabled"):
        return

    # Расписание: если задано и включено — проверяем. Если не задано — работаем 24/7.
    radar = await get_radar_settings(user_id)
    if radar and _in_work_schedule(radar, require_enabled=True) is False and bool((radar.get('work_schedule') or {}).get('enabled')):
        return

    logger.info(f"[AUTOREPLY] Checking for user {user_id}, msg_type={listing_data.get('msg_type')}")

    # Получаем правила (ID товаров), которые юзер выбрал для автоответа
    import json
    try:
        rules = json.loads(settings.get("rules", "[]"))
    except:
        rules = []
    
    logger.info(f"[AUTOREPLY] user={user_id} rules={rules}")
    if not rules:
        logger.info(f"[AUTOREPLY] user={user_id}: no rules configured, skipping")
        return

    from database import get_pricelist
    pricelist = await get_pricelist(user_id)
    logger.info(f"[AUTOREPLY] user={user_id} pricelist count={len(pricelist) if pricelist else 0}")
    if not pricelist:
        return

    raw_lower = listing_data.get("raw_text", "").lower()
    import re
    raw_lower_clean = re.sub(r'\s+', ' ', raw_lower)

    # 1. Проверяем наличие маркеров покупки (или если парсер точно уверен, что это 'wtb')
    buy_keywords = ["куплю", "купим", "предложите", "ищу", "нужен", "нужна", "нужны", "надо", "возьму", "заберу", "покупка"]
    is_buying = listing_data.get("msg_type") == "wtb" or any(kw in raw_lower_clean for kw in buy_keywords)
    if not is_buying:
        logger.info(f"[AUTOREPLY] user={user_id}: no buy intent detected, skipping")
        return

    # 2. Стоп-слова: мы продаем новые целые товары. Если ищут б/у или запчасти — пропускаем.
    negative_keywords = ["левый", "правый", "кейс", "коробк", "б/у", " б у", " б.у", "бу ", "реплик", "копи", "цветн", "запчаст"]
    neg_hit = [n for n in negative_keywords if n in raw_lower_clean]
    if neg_hit:
        logger.info(f"[AUTOREPLY] user={user_id}: blocked by negative keywords {neg_hit}")
        return

    matches = []
    for item in pricelist:
        if item.get("id") not in rules:
            continue
            
        brand = item.get("brand", "").strip()
        product = item.get("product", "").strip()
        model = item.get("model", "").strip()
        parts = [p for p in (brand, product, model) if p]
        if not parts:
            continue
            
        full_name = " ".join(parts).lower()
        full_name_clean = re.sub(r'\s+', ' ', full_name)
        
        logger.info(f"[AUTOREPLY] Checking item '{full_name_clean}' in message '{raw_lower_clean[:80]}'")
        if full_name_clean in raw_lower_clean:
            matches.append(item)
            logger.info(f"[AUTOREPLY] MATCH: '{full_name_clean}'")

    if not matches:
        logger.info(f"[AUTOREPLY] user={user_id}: no price list items matched in message")
        return

    # Формируем текст ответа строго по шаблону
    # Название позиции — цена (без знака рубля)
    lines = []
    for item in matches:
        brand = item.get("brand", "").strip()
        product = item.get("product", "").strip()
        model = item.get("model", "").strip()
        parts = [p for p in (brand, product, model) if p]
        
        line = " ".join(parts)
        line = re.sub(r'\s+', ' ', line)
        if item.get("price", 0) > 0:
            formatted_price = f"{item['price']:,.0f}".replace(',', ' ')
            line += f" — <b>{formatted_price}</b>"
        lines.append(line)

    reply_text = "\n\n".join(lines)

    # Отправляем ЛИЧНОЕ СООБЩЕНИЕ
    username = listing_data.get("sender_username", "")
    sender_id = listing_data.get("sender_id", 0)
    target_sender = username if (username and username != "none") else sender_id
    if not target_sender:
        logger.info(f"[AUTOREPLY] No sender_id, skipping send for user {user_id}")
        return
    
    sent = False
    try:
        import sessions as user_sessions
        client = await user_sessions.get_client(user_id)
        if client:
            try:
                await client.send_message(target_sender, reply_text)
                sent = True
                logger.info(f"[AUTOREPLY] DM sent via user session for user {user_id} → sender {target_sender}")
            except Exception as e:
                # Пытаемся заставить Telethon извлечь сущность из сообщения
                if "entity" in str(e).lower():
                    chat_id = listing_data.get("chat_id")
                    msg_id = listing_data.get("message_id")
                    if chat_id and msg_id:
                        try:
                            await client.get_messages(chat_id, ids=msg_id)
                            await client.send_message(target_sender, reply_text)
                            sent = True
                            logger.info(f"[AUTOREPLY] Entity discovery succeeded for user {user_id}")
                        except Exception as e2:
                            logger.warning(f"[AUTOREPLY] Entity discovery failed: {e2}")
                if not sent:
                    logger.warning(f"[AUTOREPLY] User session failed, falling back: {e}")
            finally:
                await client.disconnect()
    except Exception as e:
        logger.error(f"[AUTOREPLY] User session connection failed: {e}")
    
    if not sent:
        try:
            await userbot.send_message(target_sender, reply_text)
            logger.info(f"[AUTOREPLY] DM sent via userbot for user {user_id} → sender {target_sender}")
        except Exception as e:
            logger.error(f"[AUTOREPLY] Failed to send DM: {e}")


async def try_rules_autoreply(user_id: int, listing_data: dict, source_message: PyroMessage):
    """Проверяет связки шаблон+фильтр и отправляет ответ если есть совпадение."""
    radar = await get_radar_settings(user_id)
    if not _in_work_schedule(radar or {}, require_enabled=True):
        return

    sender_id = listing_data.get("sender_id", 0)
    msg_type = listing_data.get("msg_type", "other")
    if sender_id and await is_blacklisted(user_id, sender_id, msg_type):
        return

    rules = await get_active_rules_with_data(user_id)
    if not rules:
        return

    # Отправляем ЛИЧНОЕ СООБЩЕНИЕ
    username = listing_data.get("sender_username", "")
    target_sender = username if (username and username != "none") else sender_id
    if not target_sender:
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
                        await client.send_message(target_sender, rule["template_text"])
                        sent = True
                        logger.info(f"[RULES_AR] user={user_id} rule={rule['id']} DM → {target_sender} via user session")
                    except Exception as e:
                        if "entity" in str(e).lower():
                            chat_id = listing_data.get("chat_id")
                            msg_id = listing_data.get("message_id")
                            if chat_id and msg_id:
                                try:
                                    await client.get_messages(chat_id, ids=msg_id)
                                    await client.send_message(target_sender, rule["template_text"])
                                    sent = True
                                    logger.info(f"[RULES_AR] Entity discovery succeeded")
                                except Exception as e2:
                                    logger.warning(f"[RULES_AR] Entity discovery failed: {e2}")
                        if not sent:
                            logger.warning(f"[RULES_AR] User session failed, falling back: {e}")
                    finally:
                        await client.disconnect()
            except Exception as e:
                logger.error(f"[RULES_AR] User session connection error: {e}")
            
            if not sent:
                try:
                    await userbot.send_message(target_sender, rule["template_text"])
                    logger.info(f"[RULES_AR] user={user_id} rule={rule['id']} DM → {target_sender} via userbot")
                except Exception as e:
                    logger.error(f"[RULES_AR] Failed to send DM: {e}")
            break  # одна связка = один ответ за сообщение


# ============================================================
# ОБРАБОТЧИК СООБЩЕНИЙ ИЗ ЧАТОВ (polling)
# ============================================================

_seen_message_ids = {}  # (chat_id, msg_id) -> content_hash or True
_seen_message_ids_lock = asyncio.Lock()  # protect atomic check-and-set against race conditions
_cross_chat_dedup: dict = {}  # (sender_id, msg_type, text_hash) -> timestamp — кросс-чат дедуп
_cross_chat_dedup_lock = asyncio.Lock()
_wts_content_seen: dict = {}   # (sender_id, text_hash) -> True  (permanent for WTS)
_wtb_content_seen: dict = {}   # (sender_id, text_hash) -> datetime (30-min window for WTB)
_gemini_queue: asyncio.Queue = asyncio.Queue()  # (listing_id, text) для фонового обогащения
_chat_id_to_username: dict[int, str] = {}  # chat_id → username (заполняется при старте)


def _text_hash(text: str) -> str:
    # Strip all non-alphanumeric-cyrillic chars so punctuation/emoji don't prevent match
    normalized = re.sub(r'[^\w]', '', text.lower())
    return hashlib.md5(normalized.encode()).hexdigest()[:12]


def _case_excel_filename(name: str) -> bool:
    """Accept only today's case sheets, never a reposted old price file."""
    from zoneinfo import ZoneInfo
    filename = (name or '').lower()
    if not filename.endswith('.xlsx'):
        return False
    if 'apple original' in filename or 'samsung_original' in filename:
        return False  # these supplier sheets contain unverified 1:1 copies
    if not re.search(r'case|чехл|benks|hoco|k-doo|mosbros|airity|продукция_ip18', filename):
        return False
    match = re.search(r'(?<!\d)(\d{2})[.\-_](\d{2})[.\-_](20\d{2})(?!\d)', filename)
    if match:
        from datetime import date
        try:
            file_day = date(int(match[3]), int(match[2]), int(match[1]))
        except ValueError:
            return False
        if file_day != datetime.now(ZoneInfo('Europe/Moscow')).date():
            return False
    return True


def _prepare_case_excel_items(items: list) -> list:
    """Keep exact third-party cases separate from phone/device positions."""
    brands = ('benks', 'hoco', 'kzdoo', 'k-doo', 'mosbros', 'airity', 'baseus',
              'maxco', 'pitaka', 'uag')
    prepared = []
    for item in items:
        name = item.get('full_name', '')
        if (not item.get('sku') or not re.search(r'iphone|\biph?\s*\d|\bip\s*\d|galaxy|samsung|ipad|macbook|airpods', name, re.I)
                or re.search(r'1\s*:\s*1|реплик|копи[яи]|replica|fake', name, re.I)):
            continue
        brand = next((b.title() for b in brands if re.search(rf'\b{re.escape(b)}\b', name, re.I)), 'Аксессуары')
        prepared.append({**item, 'brand': brand, 'category': 'Чехлы'})
    return prepared


async def process_chat_message(message: PyroMessage, force_reparse: bool = False):
    """Обрабатывает одно сообщение из чата"""
    logger.info(f"DEBUG: Received message in chat {message.chat.id} (ID: {message.id})")
    try:
        text = message.text or message.caption or ""

        # Check if message is from a parser source
        if await is_parser_source(message.chat.id):
            if not force_reparse and not _parser_schedule()[0]:
                return
            confirmed_at = message_timestamp(message)
            if not is_fresh(confirmed_at):
                return
            chat_title = getattr(message.chat, 'title', '') or str(message.chat.id)

            # Get source filter settings
            from database import get_parser_source
            import json as _json
            _src = await get_parser_source(message.chat.id)

            # Источники типа 'updated' парсятся ТОЛЬКО через привязанные ссылки (poll_message_links).
            # Не хватаем каждое новое сообщение из канала!
            if _src and _src.get('source_type') == 'updated' and not force_reparse:
                return

            _filter_brands = _json.loads(_src.get('filter_brands') or '[]') if _src else []
            _filter_cats = _json.loads(_src.get('filter_categories') or '[]') if _src else []

            # Handle Excel document from parser source chat
            doc = message.document
            case_excel = bool(_src and _src.get('source_type') == 'case_excel')
            if case_excel and not _case_excel_filename(getattr(doc, 'file_name', '') or ''):
                return
            if doc and getattr(doc, 'file_name', None) and doc.file_name.lower().endswith('.xlsx'):
                unique_key = doc.file_unique_id or doc.file_id or ""
                content_hash = _text_hash(unique_key + confirmed_at)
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
                    if case_excel:
                        from case_excel import parse_case_excel_bytes
                        items = parse_case_excel_bytes(buf, filename=doc.file_name, supplier=chat_title)
                    else:
                        items = parse_excel_bytes(buf, supplier=chat_title)
                    from go_shadow_feed import emit_approved_excel
                    await emit_approved_excel(message.chat.id, message.id, doc.file_name,
                                              buf, confirmed_at, items)
                    count = await process_parser_excel_items(items, chat_title, message.chat.id,
                                                             filter_brands=_filter_brands,
                                                             filter_categories=_filter_cats, confirmed_at=confirmed_at)
                    if count > 0:
                        logger.info(f"[PARSER] Updated {count} items from Excel in {chat_title} (msg_id={message.id})")
                except Exception as e:
                    logger.error(f"[PARSER] Excel parse error from {chat_title}: {e}")
                return

            # Для парсер-источников дедупликация по хешу контента, не по message_id
            # Это позволяет повторно парсить при редактировании сообщения
            content_hash = _text_hash(text + confirmed_at)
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
                                                  filter_categories=_filter_cats, confirmed_at=confirmed_at,
                                                  message_id=message.id)
            if count > 0:
                logger.info(f"[PARSER] Updated {count} items from {chat_title} (msg_id={message.id})")
            return  # Don't process as regular radar message

        # Regular (radar) chats: skip very short messages
        if not text or len(text) < 5:
            return

        # Дедупликация по message_id для обычных чатов (атомарно — защита от race condition)
        msg_key = (message.chat.id, message.id)
        async with _seen_message_ids_lock:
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
            msg_type = classified["msg_type"]
            text_h = _text_hash(text)
            dedup_key = (sender_id, msg_type, text_h)
            now_ts = datetime.now().timestamp()
            window = 1800  # 30 min
            async with _cross_chat_dedup_lock:
                # Чистим устаревшие записи
                expired = [k for k, ts in _cross_chat_dedup.items() if now_ts - ts > window]
                for k in expired:
                    del _cross_chat_dedup[k]
                if dedup_key in _cross_chat_dedup:
                    logger.info(f"🔄 Cross-chat dup skipped: sender={sender_id} type={msg_type}")
                    return
                _cross_chat_dedup[dedup_key] = now_ts
            # Дополнительная проверка через БД (устойчиво к перезагрузкам)
            is_dup = await check_recent_duplicate(sender_id, msg_type, text, window_seconds=window)
            if is_dup:
                return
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

        # Реальные объявления «Продам» из читаемых радаром чатов также питают
        # прайс-каталог. WTB/спам/сервисные сообщения сюда не попадают.
        if classified["msg_type"] == "wts" and classified["is_spam"] == 0:
            try:
                from parser_module import process_parser_message
                confirmed_at = message_timestamp(message)
                await process_parser_message(
                    text,
                    getattr(message.chat, "title", "") or str(message.chat.id),
                    message.chat.id,
                    confirmed_at=confirmed_at,
                    message_id=message.id,
                )
            except Exception as exc:
                logger.error(f"Realtime price ingestion failed: {exc}")

        users = await get_all_radar_users()
        passed_to_any = False
        for user in users:
            uid = user["user_id"]
            try:
                if await should_notify_user(uid, listing_data):
                    passed_to_any = True
                    # Ищем привязанный шаблон через правила автоответчика
                    linked_tpl_id = 0
                    linked_tpl_name = ""
                    try:
                        rules = await get_active_rules_with_data(uid)
                        for rule in rules:
                            if rule.get("template_id") and _matches_filter(listing_data, rule["preset_data"]):
                                linked_tpl_id = rule["template_id"]
                                linked_tpl_name = rule.get("template_name") or (rule.get("template_text", "")[:20] + "...")
                                break
                    except Exception:
                        pass
                    await bot.send_message(
                        uid,
                        notification_text,
                        reply_markup=listing_buttons_kb(listing_id, sender_username, user_id=uid, sender_id=listing_data.get("sender_id", 0), linked_tpl_id=linked_tpl_id, linked_tpl_name=linked_tpl_name),
                        disable_web_page_preview=True,
                    )

                # Автоответчик вызывается для КОНКРЕТНОГО пользователя на каждое сообщение.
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


_last_peer_refresh = 0.0


async def _refresh_peer_cache() -> None:
    """Прогружает peer-кэш сессии полным списком диалогов.

    После пересоздания session-файла кэш peer'ов пуст, и get_chat_history
    по chat_id падает с CHANNEL_INVALID для чатов, не приславших ни одного
    сообщения с момента создания сессии. Листинг диалогов записывает
    access_hash всех чатов аккаунта в сессию — следующий цикл опроса
    проходит без ошибок. Не чаще раза в 30 минут.
    """
    global _last_peer_refresh
    now = asyncio.get_event_loop().time()
    if now - _last_peer_refresh < 1800:
        return
    _last_peer_refresh = now
    try:
        count = 0
        async for _dialog in userbot.get_dialogs():
            count += 1
        logger.info(f"🔄 Peer-кэш обновлён по списку диалогов: {count} чатов")
    except Exception as e:
        logger.error(f"Не удалось обновить peer-кэш: {e}")


# ============================================================
# ФОЛБЭК-ПОЛЛИНГ через пользовательские Telethon-сессии
# Источники, добавленные с другого аккаунта (например @veranda_by39),
# главный юзербот читать не может — он в тех чатах не состоит.
# Фолбэк опрашивает их через авторизованные сессии из sessions/
# (авторизация — командой /auth в боте).
# ============================================================

_helper_clients: dict[int, object] = {}   # user_id -> TelegramClient (Telethon)
_helper_warm: set[int] = set()            # сессии с прогретым entity-кэшем
_fallback_ok_chats: set[int] = set()      # чаты, которые сейчас читаются фолбэком
_last_fallback_poll = 0.0
_owner_read_ok: set[int] = set()          # чаты, читаемые сессией владельца


async def _load_users_map() -> dict[str, int]:
    """username (lower, без @) -> user_id — для резолва владельца источника."""
    import aiosqlite
    out: dict[str, int] = {}
    try:
        async with aiosqlite.connect('database.db') as db:
            async for uid, uname in await db.execute(
                    "SELECT user_id, username FROM users WHERE username IS NOT NULL AND username<>''"):
                out[str(uname).lower().lstrip('@')] = uid
    except Exception:
        pass
    return out


def _owner_uid_for_source(src: dict, users_map: dict[str, int]) -> int | None:
    """Кто добавил источник и состоит в чате — его сессией и надо читать.
    1) явный added_by; 2) резолв chat_username → user_id."""
    preferred = users_map.get('veranda_by39')
    if preferred:
        return preferred
    ab = src.get('added_by')
    if ab:
        try:
            return int(ab)
        except (TypeError, ValueError):
            pass
    un = (src.get('chat_username') or '').strip().lower().lstrip('@')
    if un:
        return users_map.get(un)
    return None


_helper_lock = asyncio.Lock()


async def _get_helper_clients() -> dict:
    """Подключённые авторизованные Telethon-сессии из папки sessions/.
    Под общим локом: keepalive и кнопки обновления не создают параллельно
    второй клиент на тот же .session (иначе SQLite «database is locked»)."""
    async with _helper_lock:
        return await _get_helper_clients_locked()


async def _get_helper_clients_locked() -> dict:
    import os as _os
    from telethon import TelegramClient as _TC
    from config import API_ID as _AID, API_HASH as _AH

    clients: dict[int, object] = {}
    try:
        files = [f for f in _os.listdir("sessions")
                 if f.startswith("user_") and f.endswith(".session")]
    except FileNotFoundError:
        return clients

    import sessions as _user_sessions

    for f in files:
        try:
            uid = int(f[len("user_"):-len(".session")])
        except ValueError:
            continue
        # Пока пользователь проходит /auth (по коду или QR) — файл сессии
        # трогать НЕЛЬЗЯ: параллельный клиент перезапишет свежий ключ.
        if (uid in getattr(_user_sessions, "_auth_starting", set())
                or uid in getattr(_user_sessions, "_pending", {})
                or getattr(_user_sessions, "_pending_qr", {}).get(uid, {}).get('status')
                   in ('waiting', 'password_needed')):
            continue
        cl = _helper_clients.get(uid)
        if cl is None:
            cl = _TC(f"sessions/user_{uid}", _AID, _AH)
        try:
            if not cl.is_connected():
                _helper_warm.discard(uid)
                await cl.connect()
            if not await cl.is_user_authorized():
                # Неавторизованную сессию не держим открытой — иначе
                # клиент затрёт файл, когда пользователь авторизуется через /auth
                await cl.disconnect()
                _helper_clients.pop(uid, None)
                _helper_warm.discard(uid)
                continue
            _helper_clients[uid] = cl
            if uid not in _helper_warm:
                # Прогреваем entity-кэш списком диалогов, иначе
                # iter_messages(chat_id) не найдёт приватный чат
                async for _ in cl.iter_dialogs():
                    pass
                _helper_warm.add(uid)
            clients[uid] = cl
        except Exception as e:
            logger.warning(f"⚠️ Helper-сессия user_{uid} не поднялась: {type(e).__name__}: {e}")
            try:
                await cl.disconnect()
            except Exception:
                pass
            _helper_clients.pop(uid, None)
            _helper_warm.discard(uid)
    return clients


async def _get_parser_clients() -> dict:
    from parser_readers import select_readers
    from config import ADMIN_IDS
    users = await _load_users_map()
    return await select_readers(await _get_helper_clients(), userbot,
                                users.get('veranda_by39'), ADMIN_IDS)


async def _fallback_poll_sources(failed: list, enforce_schedule=False) -> None:
    """Читает источники сессией того, кто их добавил и состоит в чате.

    Каждый источник читается ГЛАЗАМИ ВЛАДЕЛЬЦА (кто добавил чат) — его
    Telethon-сессией. Если сессии владельца нет/недоступна — пробуем
    остальные подключённые сессии как запасной вариант.

    failed: список (chat_id, src_id, chat_title, source_type, owner_uid).
    """
    global _last_fallback_poll
    import aiosqlite
    now = asyncio.get_event_loop().time()
    if now - _last_fallback_poll < 60:
        return
    _last_fallback_poll = now

    clients = await _get_parser_clients()
    if not clients:
        async with aiosqlite.connect('database.db') as db:
            for chat_id, src_id, *_ in failed:
                if src_id:
                    await db.execute("UPDATE parser_sources SET access_error=? WHERE id=?",
                        ("Нет подключённой сессии для чтения источника", src_id))
            await db.commit()
        return

    from parser_module import process_parser_message
    from database import get_parser_source
    import json as _json

    from config import PARSER_SCAN_DEPTH
    for chat_id, src_id, chat_title, source_type, owner_uid in failed:
        if enforce_schedule and not _parser_schedule()[0]:
            return
        # Снимок ленты читает ВСЕ источники, включая каталоги (updated):
        # весь чат целиком, дедуп по хешу — ручные привязки постов не нужны.

        # Порядок чтения: сначала сессия владельца, потом остальные
        order = []
        if owner_uid and owner_uid in clients:
            order.append((owner_uid, clients[owner_uid]))
        for uid, cl in clients.items():
            if uid != owner_uid:
                order.append((uid, cl))

        # Владелец известен, но его сессии нет — читать некому
        if owner_uid and owner_uid not in clients and not order:
            _fallback_ok_chats.discard(chat_id)
            if src_id:
                async with aiosqlite.connect('database.db') as db:
                    await db.execute(
                        "UPDATE parser_sources SET access_error=? WHERE id=?",
                        (f"нет сессии аккаунта-владельца (id {owner_uid}) — подключите её через /auth", src_id))
                    await db.commit()
            continue

        success = False
        last_err = ""
        for uid, cl in order:
            try:
                src = await get_parser_source(chat_id)
                fb = _json.loads(src.get('filter_brands') or '[]') if src else []
                fc = _json.loads(src.get('filter_categories') or '[]') if src else []
                got = 0
                async for m in cl.iter_messages(chat_id, limit=PARSER_SCAN_DEPTH):
                    if enforce_schedule and not _parser_schedule()[0]:
                        return
                    confirmed_at = message_timestamp(m)
                    if not is_fresh(confirmed_at):
                        continue
                    text = m.message or getattr(m, "caption", None) or ""
                    file = getattr(m, 'file', None)
                    if source_type == 'case_excel' and not _case_excel_filename(getattr(file, 'name', '') or ''):
                        continue
                    if file and (getattr(file, 'name', '') or '').lower().endswith('.xlsx'):
                        key = (chat_id, m.id)
                        ch = _text_hash(str(getattr(file, 'id', '')) + confirmed_at)
                        if _seen_message_ids.get(key) == ch:
                            continue
                        from parser_module import parse_excel_bytes, process_parser_excel_items
                        buf = await cl.download_media(m, file=bytes)
                        from io import BytesIO
                        if source_type == 'case_excel':
                            from case_excel import parse_case_excel_bytes
                            parsed = parse_case_excel_bytes(buf, filename=file.name, supplier=chat_title)
                        else:
                            parsed = parse_excel_bytes(BytesIO(buf), supplier=chat_title)
                        from go_shadow_feed import emit_approved_excel
                        await emit_approved_excel(chat_id, m.id, file.name, buf,
                                                  confirmed_at, parsed)
                        count = await process_parser_excel_items(parsed, chat_title, chat_id,
                            filter_brands=fb, filter_categories=fc, confirmed_at=confirmed_at)
                        got += count or 0
                        _seen_message_ids[key] = ch
                        continue
                    if not text or len(text) < 5:
                        continue
                    # Дедуп по (chat, msg)+хеш: неизменённые посты пропускаем,
                    # отредактированные (правка цен) — перечитываем.
                    ch = _text_hash(text + confirmed_at)
                    key = (chat_id, m.id)
                    if _seen_message_ids.get(key) == ch:
                        continue
                    _seen_message_ids[key] = ch
                    got += await process_parser_message(
                        text, chat_title, chat_id,
                        filter_brands=fb, filter_categories=fc, confirmed_at=confirmed_at,
                        message_id=m.id) or 0
                success = True
                is_owner = (uid == owner_uid)
                if is_owner:
                    _owner_read_ok.add(chat_id)
                else:
                    _owner_read_ok.discard(chat_id)
                if chat_id not in _fallback_ok_chats:
                    tag = "владельца" if is_owner else f"user_{uid}"
                    logger.info(f"🔁 Источник «{chat_title}» читается сессией {tag}")
                _fallback_ok_chats.add(chat_id)
                if src_id:
                    async with aiosqlite.connect('database.db') as db:
                        await db.execute("UPDATE parser_sources SET access_error=NULL WHERE id=?", (src_id,))
                        await db.commit()
                if got:
                    logger.info(f"[PARSER] {got} позиций из «{chat_title}» (сессия user_{uid})")
                break
            except Exception as e:
                last_err = str(e)
                logger.debug(f"Чтение user_{uid} → {chat_title}: {e}")
        if not success:
            _fallback_ok_chats.discard(chat_id)
            _owner_read_ok.discard(chat_id)
            if src_id and last_err:
                async with aiosqlite.connect('database.db') as db:
                    await db.execute("UPDATE parser_sources SET access_error=? WHERE id=?",
                                     (f"нет доступа ни у одной сессии: {last_err[:150]}", src_id))
                    await db.commit()


async def gemini_normalize_worker():
    """Фоновая ИИ-нормализация товаров: постепенно прогоняет все названия из
    parser_items через Gemini и наполняет кэш parser_norm_cache. Каждое
    название нормализуется один раз. Не блокирует парсинг."""
    await asyncio.sleep(90)
    logger.info("🧠 ИИ-нормализатор товаров запущен")
    while True:
        try:
            from database import get_parser_items, get_norm_cache, norm_cache_size
            from gemini_normalize import normalize_names
            items = await get_parser_items()
            names = list(dict.fromkeys(i.get('full_name', '') for i in items if i.get('full_name')))
            cached = await get_norm_cache(names)
            todo = [n for n in names if n not in cached]
            if todo:
                # обрабатываем порцию за цикл, чтобы не долбить API разом
                portion = todo[:200]
                await normalize_names(portion)
                logger.info(f"🧠 Нормализовано ещё {len(portion)}, в кэше {await norm_cache_size()} из {len(names)}")
            else:
                logger.info(f"🧠 ИИ-кэш полон: {await norm_cache_size()} названий")
        except Exception as e:
            logger.error(f"gemini_normalize_worker: {e}")
        await asyncio.sleep(600)  # каждые 10 мин порция


async def session_keepalive_worker():
    """Держит пользовательские сессии живыми и следит за их здоровьем.

    Раз в час пингует каждую авторизованную сессию (get_me) — активную
    сессию Telegram не завершает по неактивности. Если сессия умерла
    (завершена в «Устройствах» или самим Telegram) — немедленно
    уведомляет владельца в боте, а не молчит, как раньше.
    """
    known_alive: set[int] = set()
    await asyncio.sleep(120)  # даём боту подняться
    while True:
        try:
            clients = await _get_helper_clients()
            for uid, cl in clients.items():
                try:
                    await cl.get_me()  # пинг: сессия числится активной
                except Exception as e:
                    logger.warning(f"Keepalive-пинг user_{uid}: {e}")
            # Сессии, которые были живы и пропали — умерли извне
            for uid in list(known_alive):
                if uid not in clients:
                    known_alive.discard(uid)
                    logger.error(f"⚠️ Сессия user_{uid} завершена извне!")
                    try:
                        await bot.send_message(
                            uid,
                            "⚠️ <b>Доступ к вашему аккаунту прерван</b>\n\n"
                            "Сессия завершена (вручную в «Настройки → Устройства» "
                            "или самим Telegram). Бот больше не может читать ваши чаты.\n\n"
                            "Восстановить доступ: /auth → «🔑 Авторизовать аккаунт»",
                        )
                    except Exception:
                        pass
                    from config import ADMIN_IDS as _ADM
                    for aid in _ADM:
                        try:
                            await bot.send_message(aid, f"⚠️ Сессия пользователя {uid} завершена извне — источники на её чтении остановлены.")
                        except Exception:
                            pass
            known_alive.update(clients.keys())
        except Exception as e:
            logger.error(f"session_keepalive: {e}")
        await asyncio.sleep(3600)


async def _helper_fetch_message(chat_id: int, message_id: int):
    """Достаёт одно сообщение через helper-сессии (для закреплённых прайсов).
    Возвращает сообщение с датой или None."""
    clients = await _get_parser_clients()
    for uid, cl in clients.items():
        try:
            m = await cl.get_messages(chat_id, ids=message_id)
            if m and (m.message or ""):
                return m
        except Exception as e:
            logger.debug(f"Фолбэк-ссылка user_{uid} → {chat_id}/{message_id}: {e}")
    return None


def _parser_schedule(now=None) -> tuple[bool, int]:
    """Daily Moscow window, with sleep capped at its exact boundary."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from math import ceil
    from config import (PARSER_TZ, PARSER_WORK_START, PARSER_WORK_END,
                        PARSER_PEAK_END, PARSER_SCAN_PEAK, PARSER_SCAN_NORMAL)
    tz = ZoneInfo(PARSER_TZ)
    now = datetime.now(tz) if now is None else now.astimezone(tz)
    opening = now.replace(hour=PARSER_WORK_START, minute=0, second=0, microsecond=0)
    closing = now.replace(hour=PARSER_WORK_END, minute=0, second=0, microsecond=0)
    if now < opening:
        return False, max(1, ceil((opening - now).total_seconds()))
    if now >= closing:
        return False, max(1, ceil((opening + timedelta(days=1) - now).total_seconds()))
    interval = PARSER_SCAN_PEAK if now.hour < PARSER_PEAK_END else PARSER_SCAN_NORMAL
    return True, min(interval, max(1, ceil((closing - now).total_seconds())))


async def poll_chats():
    """Сканер источников прайс-парсера (parser_sources).
    Работает по расписанию магазина (config.PARSER_*): утром часто,
    днём раз в час, ночью спит. Радар-чаты покрываются реал-тайм
    хендлером @userbot.on_message независимо от этого расписания.
    """
    await asyncio.sleep(5)
    logger.info("🔄 Parser source polling started!")

    # Резолв PREDEFINED_CHATS для _chat_id_to_username маппинга (нужен для уведомлений)
    for chat_info in PREDEFINED_CHATS:
        username = chat_info["username"]
        try:
            chat = await userbot.get_chat(username)
            _chat_id_to_username[chat.id] = username.lower()
            logger.info(f"✅ PREDEFINED mapped: @{username} ({chat.title}) — id={chat.id}")
        except Exception as e:
            logger.warning(f"⚠️ Cannot resolve @{username}: {e}")

    import os as _os
    poll_cycle = 0
    _was_active = None
    while True:
        # Расписание магазина: вне рабочих часов парсер спит
        active, sched_sleep = _parser_schedule()
        if not active:
            if _was_active is not False:
                logger.info(f"🌙 Парсер вне рабочих часов — сон ~{sched_sleep // 60} мин")
                _was_active = False
            await asyncio.sleep(min(sched_sleep, 1800))
            continue
        if _was_active is False:
            logger.info("☀️ Рабочие часы — парсер активен")
        _was_active = True

        poll_cycle += 1
        _peer_refresh_needed = False
        failed_sources = []  # (chat_id, src_id, chat_title, source_type, owner_uid)
        try:
            from database import get_parser_sources
            parser_sources = await get_parser_sources()
            users_map = await _load_users_map()
            parser_chat_ids = []  # (chat_id, src_id, chat_title, source_type, owner_uid)

            for src in parser_sources:
                if not src.get('is_active'):
                    continue
                cid = src.get('chat_id')

                # Резолвим username → chat_id если ещё не известен
                if not cid:
                    uname = src.get('chat_username', '').strip().lstrip('@')
                    if uname:
                        try:
                            chat = await userbot.get_chat(uname)
                            cid = chat.id
                            import aiosqlite
                            async with aiosqlite.connect('database.db') as db:
                                await db.execute("UPDATE parser_sources SET chat_id=? WHERE id=?", (cid, src['id']))
                                await db.commit()
                            logger.info(f"✅ Resolved parser source @{uname} -> {cid}")
                        except Exception as e:
                            logger.error(f"Cannot resolve parser source @{uname}: {e}")
                            continue

                if cid:
                    parser_chat_ids.append((cid, src.get('id'),
                                            src.get('chat_title') or str(cid),
                                            src.get('source_type') or 'new',
                                            _owner_uid_for_source(src, users_map)))

            # Живые сессии (для выбора «глаз владельца»). Обновляем раз в цикл.
            live_sessions = set((await _get_parser_clients()).keys())

            # Поллим только источники прайс-парсера
            import aiosqlite
            now_loop = asyncio.get_event_loop().time()
            for chat_id, src_id, chat_title, source_type, owner_uid in parser_chat_ids:
                failed_sources.append((chat_id, src_id, chat_title, source_type, owner_uid))

        except Exception as e:
            logger.error(f"Error in poll_chats: {e}")

        # CHANNEL_INVALID лечится прогрузкой peer-кэша списком диалогов:
        # после пересоздания session-файла кэш пуст, и чаты без свежих
        # сообщений невозможно опросить напрямую по chat_id.
        if _peer_refresh_needed:
            _peer_refresh_needed = False
            await _refresh_peer_cache()

        # Недоступные источники пробуем читать через helper-сессии
        if failed_sources:
            try:
                await _fallback_poll_sources(failed_sources, enforce_schedule=True)
            except Exception as e:
                logger.error(f"Фолбэк-поллинг: {e}")

        # После снимка обновляем таблицы:
        #  • markup — прайс для клиентов (@verandaby_bot), БЕЗ флагов;
        #  • master — Мастер-таблица (вся инфа + Регион + вкладки по поставщикам).
        try:
            from parser_module import run_export
            ok, msg = await run_export('markup')
            logger.info(f"[PARSER] Авто-экспорт прайса клиентам: {msg}")
        except Exception as e:
            logger.error(f"[PARSER] Авто-экспорт markup: {e}")
        try:
            from parser_module import run_export
            _ok, _msg = await run_export('master')
            logger.info(f"[PARSER] Авто-экспорт Мастер-таблицы: {_msg}")
        except Exception as e:
            logger.error(f"[PARSER] Авто-экспорт master: {e}")

        # Спим до следующего снимка по расписанию (15 мин утром / 1 час днём)
        await asyncio.sleep(min(_parser_schedule()[1], 1800))



async def poll_message_links():
    """Воркер: периодически re-fetches закреплённых сообщений (обновляемые прайсы).
    Запускается каждые 30 минут. Если контент изменился — парсит заново."""
    await asyncio.sleep(30)  # дать время основному polling запуститься
    logger.info("🔗 Message links polling worker started!")

    while True:
        active, delay = _parser_schedule()
        if not active:
            await asyncio.sleep(min(delay, 1800))
            continue
        try:
            links = await get_parser_message_links()
            for link in links:
                if not _parser_schedule()[0]:
                    break
                if not link.get('is_active', 1):
                    continue
                try:
                    text = ""
                    try:
                        messages = await userbot.get_messages(link["chat_id"], link["message_id"])
                        msg = messages if not isinstance(messages, list) else (messages[0] if messages else None)
                        if msg:
                            text = msg.text or msg.caption or ""
                    except Exception as primary_err:
                        # Главный юзербот не видит чат — пробуем helper-сессии
                        msg = await _helper_fetch_message(link["chat_id"], link["message_id"])
                        text = (msg.message or "") if msg else ""
                        if not text:
                            raise primary_err
                    if not text or len(text) < 5:
                        continue
                    confirmed_at = message_timestamp(msg)
                    if not is_fresh(confirmed_at):
                        continue
                    content_hash = _text_hash(text + confirmed_at)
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
                                                         filter_categories=_lfc, confirmed_at=confirmed_at,
                                                         message_id=link["message_id"])
                    await update_parser_message_link_hash(link["id"], content_hash)
                    if count > 0:
                        logger.info(f"[MSG LINK] Reparsed '{chat_title}' msg={link['message_id']}: {count} items updated")
                except Exception as e:
                    logger.error(f"[MSG LINK] Error fetching {link}: {e}")
        except Exception as e:
            logger.error(f"[MSG LINK] Worker error: {e}")
        await asyncio.sleep(min(1800, _parser_schedule()[1]))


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

async def _notify_restart():
    """#8: уведомляем всех активных пользователей радара о рестарте бота."""
    await asyncio.sleep(3)  # ждём пока бот полностью инициализируется
    try:
        users = await get_all_radar_users()
        for u in users:
            uid = u.get("user_id") if isinstance(u, dict) else getattr(u, "user_id", None)
            if not uid:
                continue
            try:
                await bot.send_message(
                    uid,
                    "🔄 <b>Бот был перезапущен.</b>\n\n"
                    "Ваш радар автоматически возобновлён ✅\n"
                    "Если уведомления не приходят — остановите и запустите радар снова.",
                    parse_mode="HTML",
                )
            except Exception:
                pass  # пользователь заблокировал бота или другая ошибка
    except Exception as e:
        logger.error(f"[restart notify] {e}")


# Глобальный счётчик последнего входящего сообщения для #18
_last_message_at: float = 0.0


async def parser_silence_monitor():
    """#18: алерт администратору если парсер молчит > 30 минут."""
    global _last_message_at
    _last_message_at = asyncio.get_event_loop().time()
    await asyncio.sleep(60)  # даём боту стартовать
    SILENCE_THRESHOLD = 30 * 60  # 30 минут
    alerted = False
    while True:
        await asyncio.sleep(5 * 60)  # проверяем каждые 5 минут
        try:
            elapsed = asyncio.get_event_loop().time() - _last_message_at
            if elapsed > SILENCE_THRESHOLD and not alerted:
                for admin_id in ADMIN_IDS:
                    try:
                        mins = int(elapsed // 60)
                        await bot.send_message(
                            admin_id,
                            f"⚠️ <b>Парсер молчит уже {mins} минут!</b>\n\n"
                            "Ни одного входящего сообщения из чатов.\n"
                            "Проверь подключение userbot и список источников.",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
                alerted = True
            elif elapsed <= SILENCE_THRESHOLD:
                alerted = False  # сбрасываем флаг когда сообщения возобновились
        except Exception as e:
            logger.error(f"[silence monitor] {e}")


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
            for etype in ['master', 'markup', 'tilda', 'avito']:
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
    await init_user_chats_table()
    await init_request_monitoring_tables()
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
    # poll_message_links отключён: снимок ленты (poll_chats) читает весь чат
    # целиком, ручные привязки постов больше не нужны. Оставлено на случай
    # legacy-режима — включить обратно, если понадобятся точечные привязки.
    # asyncio.create_task(poll_message_links())
    asyncio.create_task(parser_schedule_worker())
    asyncio.create_task(gemini_enrich_worker())
    asyncio.create_task(parser_silence_monitor())  # #18: алерт тишины парсера
    asyncio.create_task(session_keepalive_worker())  # держим пользовательские сессии живыми
    # ИИ-нормализатор выключен: у Gemini-ключа нулевая квота. Включить, когда
    # будет рабочий ключ с биллингом: asyncio.create_task(gemini_normalize_worker())

    # #8: уведомляем всех активных пользователей о рестарте
    asyncio.create_task(_notify_restart())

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
    loop = asyncio.get_event_loop()
    loop.run_until_complete(main())

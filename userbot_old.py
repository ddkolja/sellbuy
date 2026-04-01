# ===== USERBOT — МОНИТОРИНГ + АВТООТВЕТ + WTB ПОТОК =====
import asyncio
import time
import logging
from pyrogram import Client, filters
from pyrogram.types import Message
from pyrogram.errors import UserIsBlocked, PeerIdInvalid, FloodWait

from config import API_ID, API_HASH, MONITOR_CHATS
from parser_engine import parse_message, parse_pricelist
from database import (
    save_listing, update_stats, get_all_active_snipers,
    log_auto_reply, get_active_wtb_streams
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Client(
    "my_userbot",
    api_id=API_ID,
    api_hash=API_HASH,
    workdir="/root/sellbuybot",
)

_reply_cache = {}
REPLY_COOLDOWN = 300


def match_sniper(sniper: dict, listing: dict) -> bool:
    if sniper.get("msg_type") and sniper["msg_type"] != listing.get("msg_type"):
        return False
    if sniper.get("brand") and sniper["brand"] != listing.get("brand"):
        return False
    if sniper.get("product") and sniper["product"] != listing.get("product"):
        return False
    if sniper.get("model") and sniper["model"] and listing.get("model"):
        if sniper["model"] != listing["model"]:
            return False
    if sniper.get("region") and listing.get("region"):
        if sniper["region"] != listing["region"]:
            return False
    if sniper.get("max_price") and listing.get("price"):
        if listing["price"] > sniper["max_price"]:
            return False
    return True


def match_wtb_stream(stream: dict, listing: dict) -> bool:
    if listing.get("msg_type") != "wtb":
        return False
    mode = stream.get("mode", "all")
    if mode == "only":
        cats = stream.get("categories", [])
        brands = stream.get("brands", [])
        if cats and listing.get("category") not in cats:
            return False
        if brands and listing.get("brand") not in brands:
            return False
    elif mode == "exclude":
        exc_cats = stream.get("exclude_categories", [])
        exc_brands = stream.get("exclude_brands", [])
        if listing.get("category") in exc_cats:
            return False
        if listing.get("brand") in exc_brands:
            return False
    return True


def format_wtb_alert(listing: dict) -> str:
    region = listing.get('region', '') or ''
    price_str = f"\n💰 {listing['price']:,}₽" if listing.get('price') else ""
    storage_str = f" {listing['storage']}" if listing.get('storage') else ""
    user_link = ""
    if listing.get("username"):
        user_link = f"\n👤 @{listing['username']}"
    elif listing.get("user_id"):
        user_link = f"\n👤 ID: {listing['user_id']}"
    return (
        f"🔵 <b>WTB запрос</b>\n\n"
        f"📦 <b>{listing.get('brand', '')} {listing.get('product', '')} "
        f"{listing.get('model', '') or ''}</b>{storage_str}\n"
        f"🌍 {region}{price_str}{user_link}\n"
        f"💬 {listing.get('chat_name', '')}\n"
        f"🕐 Только что"
    )


def format_sniper_alert(listing: dict) -> str:
    region = listing.get('region', '') or ''
    price_str = f"\n💰 {listing['price']:,}₽" if listing.get('price') else "\n💰 Цена не указана"
    storage_str = f" {listing['storage']}" if listing.get('storage') else ""
    user_link = ""
    if listing.get("username"):
        user_link = f"\n👤 @{listing['username']}"
    elif listing.get("user_id"):
        user_link = f"\n👤 ID: {listing['user_id']}"
    return (
        f"🎯 <b>СНАЙПЕР СРАБОТАЛ!</b>\n\n"
        f"📦 <b>{listing.get('brand', '')} {listing.get('product', '')} "
        f"{listing.get('model', '') or ''}</b>{storage_str}\n"
        f"🌍 {region}{price_str}{user_link}\n"
        f"💬 {listing.get('chat_name', '')}\n"
        f"🕐 Только что"
    )


async def send_auto_reply(buyer_user_id: int, sniper: dict, listing: dict):
    cache_key = f"{buyer_user_id}_{sniper['id']}"
    now = time.time()
    if cache_key in _reply_cache and now - _reply_cache[cache_key] < REPLY_COOLDOWN:
        return False
    reply_text = sniper.get("reply_text")
    if not reply_text:
        product_name = f"{listing.get('brand', '')} {listing.get('product', '')} {listing.get('model', '') or ''}".strip()
        region = listing.get('region', '') or ''
        reply_text = f"Здравствуйте! {product_name} {region} — в наличии. Напишите для деталей."
    try:
        await app.send_message(buyer_user_id, reply_text)
        _reply_cache[cache_key] = now
        await log_auto_reply({
            "sniper_id": sniper["id"],
            "buyer_user_id": buyer_user_id,
            "buyer_username": listing.get("username", ""),
            "product_text": listing.get("normalized", ""),
            "reply_text": reply_text,
            "chat_id": listing.get("chat_id"),
            "chat_name": listing.get("chat_name", ""),
        })
        logger.info(f"📩 Auto-reply to {buyer_user_id} for sniper #{sniper['id']}")
        return True
    except UserIsBlocked:
        logger.warning(f"Blocked by {buyer_user_id}")
    except PeerIdInvalid:
        logger.warning(f"Cannot reach {buyer_user_id}")
    except FloodWait as e:
        logger.warning(f"FloodWait {e.value}s")
        await asyncio.sleep(e.value)
    except Exception as e:
        logger.error(f"Auto-reply error: {e}")
    return False


async def process_listing(listing: dict):
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    try:
        from bot import bot
    except Exception:
        logger.error("Cannot import bot")
        return
    try:
        snipers = await get_all_active_snipers()
        for sniper in snipers:
            if not match_sniper(sniper, listing):
                continue
            try:
                alert_text = format_sniper_alert(listing)
                buttons = []
                if listing.get("username"):
                    buttons.append([InlineKeyboardButton(
                        text="📩 Написать", url=f"https://t.me/{listing['username']}")])
                buttons.append([InlineKeyboardButton(text="✅ Ок", callback_data="sniper_ack")])
                kb = InlineKeyboardMarkup(inline_keyboard=buttons)
                await bot.send_message(sniper["user_id"], alert_text, reply_markup=kb)
                logger.info(f"🎯 Sniper #{sniper['id']} alert sent to {sniper['user_id']}")
            except Exception as e:
                logger.error(f"Sniper alert error: {e}")
            if sniper.get("auto_reply") and listing.get("user_id"):
                await send_auto_reply(listing["user_id"], sniper, listing)
    except Exception as e:
        logger.error(f"Snipers processing error: {e}")
    if listing.get("msg_type") == "wtb":
        try:
            streams = await get_active_wtb_streams()
            for stream in streams:
                if not match_wtb_stream(stream, listing):
                    continue
                try:
                    alert_text = format_wtb_alert(listing)
                    buttons = []
                    if listing.get("username"):
                        buttons.append([InlineKeyboardButton(
                            text="📩 Написать покупателю",
                            url=f"https://t.me/{listing['username']}")])
                    buttons.append([InlineKeyboardButton(
                        text="⚙️ Настройки потока", callback_data="wtb_settings")])
                    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
                    await bot.send_message(stream["user_id"], alert_text, reply_markup=kb)
                    logger.info(f"🔵 WTB stream alert sent to {stream['user_id']}")
                except Exception as e:
                    logger.error(f"WTB stream send error: {e}")
        except Exception as e:
            logger.error(f"WTB stream processing error: {e}")


async def on_chat_message(client: Client, message: Message):
    try:
        text = message.text or message.caption or ""
        if not text or len(text) < 3:
            return
        chat_name = ""
        if message.chat:
            chat_name = message.chat.title or message.chat.username or str(message.chat.id)
        logger.info(f"📨 MSG from [{chat_name}]: {text[:100].replace(chr(10), ' ')}...")
        await update_stats("messages_total")
        parsed = parse_message(text)
        logger.info(
            f"🔍 PARSED: type={parsed['msg_type']} brand={parsed.get('brand')} "
            f"product={parsed.get('product')} model={parsed.get('model')} "
            f"price={parsed.get('price')}"
        )
        if parsed["msg_type"] == "spam":
            await update_stats("spam_count")
            logger.info("🚫 -> spam, skipped")
            return
        if parsed["msg_type"] == "other":
            await update_stats("unknown_count")
            logger.info("❓ -> unknown, skipped")
            return
        username = message.from_user.username or "" if message.from_user else ""
        user_id = message.from_user.id if message.from_user else 0
        lines = text.strip().split('\n')
        if len(lines) >= 3 and parsed["msg_type"] == "wts":
            pricelist = parse_pricelist(text)
            if len(pricelist) >= 2:
                saved_count = 0
                for item in pricelist:
                    item.update({
                        "raw_text": text, "chat_id": message.chat.id,
                        "chat_name": chat_name, "user_id": user_id,
                        "username": username, "message_id": message.id,
                        "message_date": message.date,
                    })
                    lid = await save_listing(item)
                    if lid:
                        saved_count += 1
                        await update_stats("wts_count")
                        await update_stats("messages_parsed")
                        await process_listing(item)
                logger.info(f"📋 Pricelist: {len(pricelist)} items, {saved_count} saved from [{chat_name}]")
                return
        listing_data = {
            **parsed,
            "raw_text": text, "chat_id": message.chat.id,
            "chat_name": chat_name, "user_id": user_id,
            "username": username, "message_id": message.id,
            "message_date": message.date,
        }
        lid = await save_listing(listing_data)
        if lid:
            stat_field = f"{parsed['msg_type']}_count"
            await update_stats(stat_field)
            await update_stats("messages_parsed")
            emoji = {"wts": "🟢", "wtb": "🔵", "service": "🟡"}.get(parsed["msg_type"], "⚪")
            logger.info(
                f"{emoji} SAVED #{lid}: {parsed['msg_type'].upper()} "
                f"{parsed.get('brand', '?')} {parsed.get('product', '?')} "
                f"{parsed.get('model', '')} price={parsed.get('price')} "
                f"from [{chat_name}]"
            )
            await process_listing(listing_data)
        else:
            logger.info(f"⏭ Duplicate or not saved, skipped")
    except Exception as e:
        logger.error(f"❌ Message processing error: {e}", exc_info=True)
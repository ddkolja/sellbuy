"""
request_monitor.py — Воркер мониторинга входящих личных сообщений
после отправки запроса в чаты.

Логика:
- При создании активной request_session запускается временный мониторинг
- Каждые 15 секунд проверяем входящие DM user's Telethon клиента
- Любое новое личное сообщение после sent_at → форвардим в бот
- Через 10 минут (expires_at) — отправляем итоговую сводку и закрываем сессию
"""

import asyncio
import re
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

# Хранилище активных задач: user_id → asyncio.Task
_active_monitors: dict[int, asyncio.Task] = {}


def _extract_price(text: str) -> float:
    """Извлекаем числовую цену из текста сообщения."""
    # Паттерны: 89000, 89 000, 89.000, 89,000 + опциональные рубли/р
    patterns = [
        r'(\d[\d\s]{2,9})\s*(?:руб|₽|р\.?|rub)',
        r'(\d[\d\s]{2,9})\s*(?:тыс|к|k)\b',  # 89к, 89тыс
        r'\b(\d{4,6})\b',  # просто 5-6 значное число
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            raw = m.group(1).replace(' ', '').replace('\xa0', '')
            try:
                val = float(raw)
                if 'тыс' in m.group(0).lower() or 'к' in m.group(0).lower() or 'k' in m.group(0).lower():
                    val *= 1000
                if 1000 <= val <= 10_000_000:
                    return val
            except ValueError:
                pass
    return 0.0


def _format_price(price: float) -> str:
    if price <= 0:
        return ''
    return f"{price:,.0f}".replace(',', ' ') + ' ₽'


def _sender_display(username: str, name: str) -> str:
    if username:
        return f"@{username}"
    return name or 'Неизвестный'


async def _send_response_to_bot(bot, user_id: int, session: dict,
                                 sender_id: int, sender_username: str,
                                 sender_name: str, text: str,
                                 price: float, response_id: int):
    """Отправляем уведомление об ответе в бот-чат пользователю."""
    try:
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

        price_line = f"\n💰 <b>{_format_price(price)}</b>" if price > 0 else ""
        sender = _sender_display(sender_username, sender_name)
        preview = text[:300] + ('...' if len(text) > 300 else '')

        msg_text = (
            f"📩 <b>Ответ на запрос «{session.get('name', '...')}»</b>\n"
            f"━━━━━━━━━━━━━━\n"
            f"👤 {sender}{price_line}\n\n"
            f"{preview}"
        )

        buttons = []
        if sender_username:
            buttons.append(
                InlineKeyboardButton(
                    text=f"📩 Ответить @{sender_username}",
                    callback_data=f"req_reply_pm:{sender_id}:{sender_username}"
                )
            )
        buttons.append(
            InlineKeyboardButton(
                text="📊 Все ответы",
                callback_data=f"req_summary:{session['id']}"
            )
        )

        kb = InlineKeyboardMarkup(inline_keyboard=[buttons])
        await bot.send_message(user_id, msg_text, reply_markup=kb)
    except Exception as e:
        logger.error(f"[REQ MONITOR] Failed to send response notification: {e}")


async def _send_summary(bot, user_id: int, session: dict):
    """Итоговая сводка по завершении сессии."""
    try:
        from database import get_session_responses
        responses = await get_session_responses(session['id'])

        if not responses:
            await bot.send_message(
                user_id,
                f"📊 <b>Запрос «{session.get('name', '...')}» завершён</b>\n\n"
                f"Ответов не поступило за 10 минут.",
            )
            return

        # Разделяем на с ценой и без
        with_price = [r for r in responses if r['price'] > 0]
        without_price = [r for r in responses if r['price'] <= 0]

        lines = [f"📊 <b>Итоги запроса «{session.get('name', '...')}»</b>"]
        lines.append(f"Всего ответов: {len(responses)}\n")

        if with_price:
            lines.append("💰 <b>По цене (от меньшего):</b>")
            for i, r in enumerate(with_price, 1):
                sender = _sender_display(r['sender_username'], r['sender_name'])
                lines.append(f"{i}. {_format_price(r['price'])} • {sender}")

        if without_price:
            lines.append("\n📝 <b>Без цены:</b>")
            for r in without_price:
                sender = _sender_display(r['sender_username'], r['sender_name'])
                preview = r['text'][:60].replace('\n', ' ')
                lines.append(f"• {sender}: «{preview}»")

        await bot.send_message(user_id, '\n'.join(lines))

    except Exception as e:
        logger.error(f"[REQ MONITOR] Failed to send summary: {e}")


async def _monitor_session(bot, user_id: int, session_id: int):
    """Основной воркер мониторинга для одной сессии пользователя."""
    from database import (
        get_request_session, get_all_active_sessions,
        has_response_from_sender, save_request_response,
        close_request_session
    )
    import sessions as user_sessions

    logger.info(f"[REQ MONITOR] Starting session {session_id} for user {user_id}")

    session = await get_request_session(session_id)
    if not session:
        return

    sent_at = datetime.fromisoformat(session['sent_at'])
    # Помним ID уже виденных сообщений в этой сессии
    seen_msg_ids: set[int] = set()
    # Небольшая задержка чтобы не поймать само отправленное сообщение
    await asyncio.sleep(5)

    try:
        while True:
            # Перезагружаем сессию (вдруг закрыли вручную)
            session = await get_request_session(session_id)
            if not session or session['status'] != 'active':
                logger.info(f"[REQ MONITOR] Session {session_id} closed/expired.")
                break

            expires_at = datetime.fromisoformat(session['expires_at'])
            now = datetime.now()
            if now >= expires_at:
                logger.info(f"[REQ MONITOR] Session {session_id} time expired, sending summary.")
                await _send_summary(bot, user_id, session)
                await close_request_session(session_id)
                break

            # Получаем Telethon клиент
            client = await user_sessions.get_client(user_id)
            if not client:
                await asyncio.sleep(15)
                continue

            try:
                # Получаем последние личные сообщения (входящие диалоги)
                async for dialog in client.iter_dialogs(limit=30):
                    entity = dialog.entity
                    # Только личные чаты (не группы)
                    from telethon.tl.types import User
                    if not isinstance(entity, User):
                        continue
                    if entity.bot or entity.is_self:
                        continue

                    # Последние сообщения за последние 11 минут
                    async for msg in client.iter_messages(entity, limit=5):
                        if msg.id in seen_msg_ids:
                            continue
                        if not msg.date:
                            continue

                        # Конвертируем timezone-aware дату в naive
                        msg_dt = msg.date.replace(tzinfo=None)
                        if msg_dt <= sent_at:
                            continue  # Сообщение до запроса — пропускаем

                        # Не наше сообщение
                        if msg.out:
                            seen_msg_ids.add(msg.id)
                            continue

                        # Проверяем — не обрабатывали ли уже
                        already_saved = await has_response_from_sender(
                            session_id, entity.id, msg.id
                        )
                        if already_saved:
                            seen_msg_ids.add(msg.id)
                            continue

                        # Новое входящее сообщение после отправки запроса!
                        text = msg.text or msg.message or ''
                        if not text:
                            seen_msg_ids.add(msg.id)
                            continue

                        price = _extract_price(text)
                        username = entity.username or ''
                        name = ' '.join(filter(None, [
                            getattr(entity, 'first_name', ''),
                            getattr(entity, 'last_name', '')
                        ])).strip()

                        # Сохраняем ответ
                        resp_id = await save_request_response(
                            session_id=session_id,
                            sender_id=entity.id,
                            sender_username=username,
                            sender_name=name,
                            text=text,
                            price=price,
                            tg_message_id=msg.id,
                        )

                        # Форвардим в бот
                        await _send_response_to_bot(
                            bot, user_id, session,
                            entity.id, username, name,
                            text, price, resp_id
                        )
                        seen_msg_ids.add(msg.id)
                        logger.info(
                            f"[REQ MONITOR] session={session_id} "
                            f"from={username or entity.id} price={price}"
                        )
            except Exception as e:
                logger.warning(f"[REQ MONITOR] Dialog scan error: {e}")
            finally:
                try:
                    await client.disconnect()
                except Exception:
                    pass

            await asyncio.sleep(15)

    except asyncio.CancelledError:
        logger.info(f"[REQ MONITOR] Session {session_id} monitor cancelled.")
    except Exception as e:
        logger.error(f"[REQ MONITOR] Worker error for session {session_id}: {e}")
    finally:
        _active_monitors.pop(user_id, None)


def start_session_monitor(bot, user_id: int, session_id: int):
    """Запускает фоновый воркер мониторинга сессии."""
    # Если уже запущен — cancel и запускаем новый
    if user_id in _active_monitors:
        old = _active_monitors[user_id]
        if not old.done():
            old.cancel()

    task = asyncio.create_task(
        _monitor_session(bot, user_id, session_id),
        name=f"req_monitor_{user_id}_{session_id}"
    )
    _active_monitors[user_id] = task
    logger.info(f"[REQ MONITOR] Task created for user={user_id} session={session_id}")
    return task


def stop_session_monitor(user_id: int):
    """Останавливает мониторинг для пользователя."""
    task = _active_monitors.pop(user_id, None)
    if task and not task.done():
        task.cancel()

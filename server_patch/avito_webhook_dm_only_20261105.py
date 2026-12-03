"""Приём вебхуков Авито (FastAPI). Должен отвечать 200 OK за ≤2 секунды."""
from __future__ import annotations

import asyncio
import logging
import re as _re

from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi import Depends, FastAPI, Request

from .admin import create_admin_router
from .services import Services
from .telegram_bot import send_incoming_notification

log = logging.getLogger("webhook")

# Подписи для не-текстовых сообщений (когда в content нет text).
_TYPE_LABELS = {
    "image": "📷 Фото",
    "images": "📷 Фото",
    "link": "🔗 Ссылка",
    "item": "📦 Объявление",
    "location": "📍 Геопозиция",
    "call": "📞 Звонок",
    "voice": "🎤 Голосовое сообщение",
    "video": "🎬 Видео",
    "file": "📎 Файл",
}


def _body_text(value: dict) -> str:
    """Текст сообщения, либо подпись по типу для вложений."""
    content = value.get("content") or {}
    text = content.get("text")
    if text:
        return text
    return _TYPE_LABELS.get(value.get("type", ""), "📎 Вложение")


async def _fetch_context(services: Services, chat_id: str, author_id: int | None) -> dict:
    """Тянет инфо о чате: имя покупателя, объявление, цена, ссылка. Без падений."""
    ctx = {"buyer_name": None, "item_title": None, "item_price": None,
           "item_url": None, "item_id": None}
    try:
        chat = await services.avito.get_chat(chat_id)
    except Exception:  # noqa: BLE001
        log.exception("Не удалось получить инфо о чате %s", chat_id)
        return ctx
    item = (chat.get("context") or {}).get("value") or {}
    ctx["item_id"] = item.get("id")
    ctx["item_title"] = item.get("title")
    ctx["item_price"] = item.get("price_string")
    ctx["item_url"] = item.get("url")
    for u in chat.get("users") or []:
        uid = u.get("id")
        if uid == author_id or (author_id is None and uid != services.settings.avito_user_id):
            ctx["buyer_name"] = u.get("name")
            break
    return ctx


def create_webhook_app(services: Services) -> FastAPI:
    # Своя автодокументация наружу не нужна: без пароля она показывает всем
    # карту API — какие есть пути и какие поля принимают.
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.post("/avito/webhook")
    async def avito_webhook(request: Request) -> dict:
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return {"ok": True}
        # Тяжёлую обработку выносим в фон, чтобы быстро вернуть 200.
        asyncio.create_task(_process(services, body))
        return {"ok": True}

    # Приём уведомлений со второго аккаунта (Android-форвардинг, read-only).
    # Принимает: query-параметры, JSON, form, ИЛИ просто текст в теле POST.
    @app.api_route("/android/notify", methods=["GET", "POST"])
    async def android_notify(request: Request):
        import json as _json
        from urllib.parse import parse_qs

        from fastapi.responses import JSONResponse

        qp = request.query_params
        data: dict = {}
        raw_text = ""
        if request.method == "POST":
            body = await request.body()
            ct = request.headers.get("content-type", "").lower()
            if "application/json" in ct:
                try:
                    data = _json.loads(body or b"{}")
                except Exception:  # noqa: BLE001
                    data = {}
            elif "form-urlencoded" in ct:
                data = {k: v[0] for k, v in parse_qs(body.decode("utf-8", "ignore")).items()}
            else:
                raw_text = body.decode("utf-8", "ignore").strip()

        def get(key: str) -> str:
            return str(data.get(key) or qp.get(key) or "").strip()

        token = get("token") or request.headers.get("x-token", "")
        # токен из панели (любое подключение) ИЛИ старый из .env
        conn = await services.db.android_conn_by_token(token) if token else None
        env_ok = bool(token) and services.settings.android_token and token == services.settings.android_token
        if not conn and not env_ok:
            return JSONResponse({"ok": False, "error": "forbidden"}, status_code=403)

        account = get("account") or (conn["label"] if conn else services.settings.android_label)
        title, text = get("title"), (get("text") or raw_text)
        if not (title or text):
            return {"ok": True, "skipped": "empty"}

        # Всегда логируем содержимое — чтобы видеть, что реально шлёт телефон.
        log.info("ANDROID уведомление | account=%s | title=%r | text=%r", account, title, text[:300])

        # Защита от дублей ОТКЛЮЧЕНА по просьбе: пересылаем всё подряд,
        # включая повторы, чтобы ничего не терялось (в т.ч. пачки уведомлений).

        # Тестовая отправка из MacroDroid (нераскрытые шаблоны / "test body").
        # Реальный текст подставляется только при настоящем уведомлении.
        if _looks_like_test(title, text):
            log.info("ANDROID тестовая отправка (шаблон не раскрыт)")
            asyncio.create_task(_android_test_reply(services, account))
            return {"ok": True, "test": True}

        # Android пересылает и сообщения покупателей, и рекламные/системные пуши.
        # Здесь действует белый список личных сообщений независимо от старого
        # переключателя в панели. Неизвестный формат не отправляем в Telegram.
        if not _is_personal_avito_message(title, text):
            log.info("ANDROID пропущено: не личное сообщение Авито")
            return {"ok": True, "skipped": "not_personal_message"}

        asyncio.create_task(_android_notify(services, account, title, text))
        return {"ok": True}

    # Веб-панель управления (на том же домене).
    admin_router = create_admin_router(services)
    # один заслон на все адреса панели: чужой аккаунт не откроет запись по номеру
    app.include_router(admin_router,
                       dependencies=[Depends(admin_router.own_guard)])
    return app


# MacroDroid передаёт уведомление как «заголовок: текст», иногда целиком
# в поле text. Зафиксированный формат личного чата Авито:
# «Новое сообщение 📩: Имя покупателя: сообщение».
_PERSONAL_MESSAGE = _re.compile(
    r"^новое сообщение(?:\s*📩)?\s*:\s*([^:\n]{2,80})\s*:\s*(\S[\s\S]*)$",
    _re.IGNORECASE,
)


def _is_personal_avito_message(title: str, text: str) -> bool:
    title, text = (title or "").strip(), (text or "").strip()
    # В теле иногда уже находится заголовок уведомления.
    if _PERSONAL_MESSAGE.match(text):
        return True
    if title and _PERSONAL_MESSAGE.match(f"{title}: {text}"):
        return True
    return False


# Плейсхолдеры MacroDroid, которые приходят, когда переменная не раскрылась
# (жали «Тест»/запускали триггер вручную — реального уведомления нет).
_TEST_TOKENS = (
    "{notification_title}", "{notification}", "{not_title}", "{not_ticker}",
    "{not_channel}", "{not_timestamp}", "[notification_text]", "[notification]",
    "%7bnotification%7d", "test body", "magic-text",
)


def _looks_like_test(title: str, text: str) -> bool:
    """True ТОЛЬКО если тело — чистый нераскрытый шаблон без живого текста.
    Если рядом с плейсхолдерами есть хоть какой-то реальный текст — это НЕ тест,
    пересылаем как настоящее сообщение, чтобы ничего живое не потерять."""
    blob = f"{title} {text}".strip().lower()
    if not blob:
        return False
    cleaned = blob
    for tok in _TEST_TOKENS:
        cleaned = cleaned.replace(tok, " ")
    # убираем оставшиеся скобки/пунктуацию/пробелы — если ничего не осталось,
    # значит в теле были ТОЛЬКО плейсхолдеры → это тест.
    cleaned = _re.sub(r"[\s{}\[\]:;,.\-—··]+", "", cleaned)
    return cleaned == ""


async def _android_test_reply(services: Services, account: str) -> None:
    """Ответ на тестовую отправку: связь есть, но текст подставится только вживую."""
    try:
        await services.bot.send_message(
            services.settings.telegram_chat_id,
            "🧪 <b>Тест принят — связь телефон → Telegram работает ✅</b>\n\n"
            f"Подключение: <b>{account}</b>\n\n"
            "Это тестовая отправка: настоящий текст сообщения подставится "
            "<b>сам</b>, когда покупатель напишет на Авито. "
            "Кнопку «Тест» больше жать не нужно — просто дождись реального сообщения.",
            parse_mode="HTML",
        )
    except Exception:  # noqa: BLE001
        log.exception("Не удалось отправить ответ на тест")


async def _android_notify(services: Services, account: str, title: str, text: str) -> None:
    import html as _html

    parts = [f"📱 <b>Авито · {_html.escape(account)}</b>"]
    if title and title != text:
        parts.append(f"<b>{_html.escape(title)}</b>")
    if text:
        parts.append(_html.escape(text))
    parts.append("<i>уведомление с телефона · ответить через приложение</i>")
    body = "\n".join(parts)

    # Отправка с повторами: транзиентный сбой Telegram (Connection reset, таймаут)
    # НЕ должен молча терять живое сообщение покупателя. 4 попытки с нарастающей паузой.
    delays = (0, 1, 3, 6)
    for attempt, pause in enumerate(delays, 1):
        if pause:
            await asyncio.sleep(pause)
        try:
            await services.bot.send_message(
                services.settings.telegram_chat_id, body, parse_mode="HTML",
            )
            await services.db.log_event("android_incoming")
            if attempt > 1:
                log.info("android-уведомление доставлено с %d-й попытки", attempt)
            return
        except Exception:  # noqa: BLE001
            log.warning("Отправка android-уведомления не удалась (попытка %d/%d)",
                        attempt, len(delays))
    # все попытки исчерпаны — фиксируем как ошибку (это уже реальная потеря на нашей стороне)
    log.error("НЕ ДОСТАВЛЕНО android-уведомление после %d попыток | account=%s | text=%r",
              len(delays), account, text[:200])


async def _process(services: Services, body: dict) -> None:
    try:
        payload = body.get("payload", {})
        _v = payload.get("value", {}) or {}
        # ЗАХВАТ: фиксируем всё, что реально прислал Авито по вебхуку.
        log.info(
            "WEBHOOK ЗАХВАТ | type=%s author=%s наш_id=%s свой=%s chat=%s text=%r",
            payload.get("type"), _v.get("author_id"),
            services.settings.avito_user_id,
            _v.get("author_id") == services.settings.avito_user_id,
            _v.get("chat_id"), (_v.get("content") or {}).get("text"),
        )
        if payload.get("type") != "message":
            return
        value = payload.get("value", {})

        message_id = str(value.get("id", ""))
        if message_id:
            if await services.db.is_seen(message_id):
                return
            await services.db.mark_seen(message_id)

        author_id = value.get("author_id")
        # Игнорируем собственные сообщения, иначе бот зациклится.
        if author_id is not None and author_id == services.settings.avito_user_id:
            return

        chat_id = str(value.get("chat_id", ""))
        if not chat_id:
            return
        content = value.get("content") or {}
        text = content.get("text") or ""
        body = _body_text(value)

        await services.db.log_event("incoming")

        # Обогащаем: кто пишет, какое объявление (item_id), цена, ссылка.
        ctx = await _fetch_context(services, chat_id, author_id)

        # Авто-ответ из ЧАВО (по тексту, с учётом объявления; если включён в настройках).
        auto_reply = None
        if await services.db.setting_get("auto_reply_enabled", "1") == "1":
            auto_reply = await services.faq.match(text, ctx["item_id"])
            if auto_reply:
                try:
                    await services.avito.send_message(chat_id, auto_reply)
                    await services.db.log_event("auto_reply")
                except Exception:  # noqa: BLE001
                    log.exception("Не удалось отправить авто-ответ")
                    auto_reply = None

        await send_incoming_notification(
            services,
            avito_chat_id=chat_id,
            author_id=author_id,
            text=body,
            buyer_name=ctx["buyer_name"],
            item_title=ctx["item_title"],
            item_price=ctx["item_price"],
            item_url=ctx["item_url"],
            item_id=ctx["item_id"],
            auto_reply=auto_reply,
        )
    except Exception:  # noqa: BLE001
        log.exception("Ошибка обработки вебхука")

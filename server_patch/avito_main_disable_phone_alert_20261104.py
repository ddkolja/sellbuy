"""Точка входа: поднимает FastAPI (вебхук Авито) и Telegram-бота в одном процессе."""
from __future__ import annotations

import asyncio
import logging

import uvicorn
from aiogram import Bot

from . import automation
from . import smm
from .avito import AvitoClient
from .config import load_settings
from .db import Database
from .services import Services
from .telegram_bot import build_dispatcher
from .templates_engine import Faq, seed_from_yaml
from .webhook import create_webhook_app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("main")


async def main() -> None:
    settings = load_settings()

    db = Database(settings.db_path)
    await db.init()

    avito = AvitoClient(settings, db)
    settings.avito_user_id = await avito.get_self_id()
    log.info("Аккаунт Авито (user_id): %s", settings.avito_user_id)

    await seed_from_yaml(db, settings.templates_path)
    faq = Faq(db)

    # SaaS: тенант №1 для исходного владельца + бэкофилл старых данных.
    owner_tg = settings.telegram_chat_id
    tid = await db.tenant_ensure_default(owner_tg, settings.account_label or "Мой аккаунт")
    # CRM: фирма по умолчанию и владелец в рамках тенанта №1.
    default_fid = await db.firm_ensure_default(settings.account_label or "Моя фирма", tid)
    await db.backfill_firmless(default_fid)   # старые данные без фирмы -> дефолтная фирма
    await db.user_ensure_owner(owner_tg, "Владелец", tid)

    bot = Bot(token=settings.telegram_token)
    try:
        me = await bot.get_me()
        settings.bot_username = me.username
        log.info("Telegram-бот: @%s", settings.bot_username)
    except Exception:  # noqa: BLE001
        log.exception("Не удалось получить username бота (Login Widget может не работать)")
    services = Services(settings, db, avito, faq, bot)

    dp = build_dispatcher(services)
    webhook_app = create_webhook_app(services)

    # Подписываем вебхук Авито на наш публичный URL.
    try:
        await avito.subscribe_webhook(settings.webhook_url)
    except Exception:  # noqa: BLE001
        log.exception("Не удалось подписать вебхук — проверь PUBLIC_URL и доступность по HTTPS")

    # Стартовое сообщение в Telegram отключено — раздражало при частых перезапусках.

    config = uvicorn.Config(
        # только локально — наружу приложение доступно только через nginx (HTTPS-домен)
        webhook_app, host="127.0.0.1", port=settings.port, log_level="info"
    )
    server = uvicorn.Server(config)

    log.info("Запускаю вебхук-сервер (порт %s), Telegram-бота и планировщик поводов…", settings.port)
    try:
        await asyncio.gather(
            server.serve(),
            dp.start_polling(bot, handle_signals=False),
            smm.daily_reminder_loop(services),
            # Silence from Android is not proof of a MacroDroid failure.
            # The owner opted out of these phone inactivity alerts.
            automation.robots_loop(services),
        )
    finally:
        await avito.close()
        await bot.session.close()
        await db.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        log.info("Остановлено")

import asyncio

from bot import bot, main_menu_kb_for


USER_ID = 5740007734


async def main() -> None:
    await bot.send_message(
        USER_ID,
        "Меню обновлено. Кнопка «💰 Наши цены» теперь сразу открывает авторизованную панель.",
        reply_markup=main_menu_kb_for(USER_ID),
    )
    await bot.session.close()


asyncio.run(main())

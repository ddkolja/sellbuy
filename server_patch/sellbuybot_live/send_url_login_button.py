import asyncio

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot import bot, _wa_url


USER_ID = 297946910


async def main() -> None:
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="Открыть панель в браузере",
            url=_wa_url("prices.html", USER_ID),
        )
    ]])
    await bot.send_message(
        USER_ID,
        "Панель администратора. Нажмите кнопку ниже — она откроется в браузере:",
        reply_markup=keyboard,
    )
    await bot.session.close()


asyncio.run(main())

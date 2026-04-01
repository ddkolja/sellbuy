import asyncio
from pyrogram import Client
from config import API_ID, API_HASH, MONITOR_CHATS

app = Client(
    "my_userbot",
    api_id=API_ID,
    api_hash=API_HASH,
    workdir="/root/sellbuybot",
)

async def test():
    async with app:
        me = await app.get_me()
        print(f"Userbot OK: {me.first_name} (@{me.username}), ID: {me.id}")
        print(f"Чаты для мониторинга: {MONITOR_CHATS}")
        print(f"Количество чатов: {len(MONITOR_CHATS)}")

        # Проверяем доступ к первому чату
        if MONITOR_CHATS:
            try:
                chat = await app.get_chat(MONITOR_CHATS[0])
                print(f"Первый чат OK: {chat.title}")
            except Exception as e:
                print(f"Первый чат ОШИБКА: {e}")

asyncio.run(test())
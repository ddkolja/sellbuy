
import asyncio
from pyrogram import Client
from config import API_ID, API_HASH

async def main():
    # Используем существующую сессию
    async with Client("/root/sellbuybot/userbot", api_id=API_ID, api_hash=API_HASH) as app:
        chat_id = -1001291236326
        msg_id = 12252
        msg = await app.get_messages(chat_id, msg_id)
        if msg:
            text = msg.text or msg.caption or ""
            print("---START---")
            print(text)
            print("---END---")
        else:
            print("Message not found")

if __name__ == "__main__":
    asyncio.run(main())

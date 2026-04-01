import asyncio
import logging
from pyrogram import Client, filters
from config import API_ID, API_HASH, MONITOR_CHATS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Client(
    "my_userbot",
    api_id=API_ID,
    api_hash=API_HASH,
    workdir="/root/sellbuybot",
)

@app.on_message(filters.all)
async def test_handler(client, message):
    text = message.text or message.caption or "(no text)"
    chat = message.chat.title or str(message.chat.id)
    logger.info(f"GOT: [{chat}] {text[:80]}")

async def main():
    await app.start()
    logger.info(f"Listening... handlers={len(app.dispatcher.groups)}")
    await asyncio.Event().wait()

asyncio.run(main())

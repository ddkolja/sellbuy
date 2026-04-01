from pyrogram import Client
from config import API_ID, API_HASH
import asyncio

app = Client('my_userbot', api_id=API_ID, api_hash=API_HASH, workdir='/root/sellbuybot')

async def run():
    await app.start()
    print("STARTED")
    
    @app.on_message()
    async def catch_all(client, message):
        print(f"MSG from {message.chat.id}: {(message.text or '')[:80]}")
    
    from pyrogram import idle
    await idle()

asyncio.run(run())

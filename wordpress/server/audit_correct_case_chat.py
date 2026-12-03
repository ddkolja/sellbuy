"""Inspect the user-specified Telegram case posts without changing bot data."""
import asyncio
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, '/root/sellbuybot')
from config import API_ID, API_HASH
from telethon import TelegramClient

CHAT = -1001751022775
IDS = (6103, 6111)
SOURCE = '/root/sellbuybot/sessions/user_5740007734.session'


async def main():
    fd, session = tempfile.mkstemp(prefix='case_chat_audit_', suffix='.session')
    os.close(fd)
    with sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True) as source:
        with sqlite3.connect(session) as target:
            source.backup(target)
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        entity = await client.get_entity(CHAT)
        print('CHAT', CHAT, getattr(entity, 'title', ''))
        for mid in IDS:
            message = await client.get_messages(entity, ids=mid)
            if message:
                print('MESSAGE', mid, message.date, repr((message.text or '')[:500]),
                      'file=', getattr(getattr(message, 'file', None), 'name', None),
                      'grouped=', message.grouped_id)
            else:
                print('MISSING', mid)
        print('RECENT')
        async for message in client.iter_messages(entity, limit=35):
            print(message.id, message.date,
                  repr((message.text or '')[:120]),
                  'file=', getattr(getattr(message, 'file', None), 'name', None),
                  'grouped=', message.grouped_id)
    finally:
        await client.disconnect()
        for suffix in ('', '-journal', '-shm'):
            try:
                os.unlink(session + suffix)
            except FileNotFoundError:
                pass


asyncio.run(main())

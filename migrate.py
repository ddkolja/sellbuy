import asyncio
import aiosqlite
from database import DB

async def main():
    async with aiosqlite.connect(DB) as db:
        # get all user chats
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM user_chats")
        rows = await cursor.fetchall()
        for r in rows:
            uid = r['user_id']
            uname = r['username']
            title = r['title']
            
            # check if exists in parser_sources
            c2 = await db.execute("SELECT id FROM parser_sources WHERE chat_username=? AND added_by=?", (uname, uid))
            if not await c2.fetchone():
                await db.execute("INSERT INTO parser_sources (chat_title, chat_username, source_type, added_by, is_global) VALUES (?, ?, ?, ?, ?)", (title, uname, 'radar', uid, 0))
        await db.commit()
        print(f"Migrated {len(rows)} chats.")

asyncio.run(main())

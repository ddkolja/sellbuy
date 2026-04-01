import asyncio
import asyncpg
from config import DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASS

async def check():
    try:
        conn = await asyncpg.connect(host=DB_HOST, port=DB_PORT, database=DB_NAME, user=DB_USER, password=DB_PASS)
        print("BD OK")
        tables = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public'")
        print("Tables:", [t['tablename'] for t in tables])
        try:
            count = await conn.fetchval("SELECT COUNT(*) FROM listings")
            print("Listings count:", count)
        except Exception as e:
            print("NO listings table:", e)
        await conn.close()
    except Exception as e:
        print("DB ERROR:", e)

asyncio.run(check())
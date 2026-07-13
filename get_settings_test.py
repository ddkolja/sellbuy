import asyncio
from database import get_export_settings

async def main():
    s = await get_export_settings('markup')
    print("Settings:", s)

asyncio.run(main())

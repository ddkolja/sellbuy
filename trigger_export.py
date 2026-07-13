import asyncio
from parser_module import run_export

async def main():
    success, msg = await run_export('markup')
    print("Success:", success)
    print("Message:", msg)

if __name__ == '__main__':
    asyncio.run(main())

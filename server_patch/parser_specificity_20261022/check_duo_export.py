"""Read-only check of today's Duo quotes through the production markup filter."""

import asyncio

from database import get_parser_items
from parser_module import _prepare_markup_items


async def main():
    items = [row for row in await get_parser_items()
             if 'iphone duo' in (row.get('full_name') or '').casefold()]
    clean, suspicious = await _prepare_markup_items(items, collect_suspicious=True)
    print('clean:', [(r['full_name'], r['supplier_price']) for r in clean])
    print('suspicious:', [(r['full_name'], r['reason']) for r in suspicious])


if __name__ == '__main__':
    asyncio.run(main())

import asyncio
import sys

sys.path.insert(0, "/root/sellbuybot")

from database import get_parser_items
from parser_module import _prepare_markup_items


async def main() -> None:
    items = await get_parser_items()
    clean, suspicious = await _prepare_markup_items(items, collect_suspicious=True)
    iphone18 = [x for x in clean if "iphone 18" in x.get("full_name", "").lower()]
    rejected18 = [x for x in suspicious if "iphone 18" in x.get("full_name", "").lower()]
    print("clean", len(iphone18), "suspicious", len(rejected18))
    for item in sorted(iphone18, key=lambda x: (x.get("our_price", 0), x.get("full_name", ""))):
        print(item.get("full_name"), "|", item.get("supplier_price"), "|", item.get("our_price"))
    for item in rejected18:
        print("REJECT", item)


asyncio.run(main())

import asyncio
from database import get_parser_items
from parser_module import _prepare_markup_items, _product_base


async def main():
    terms = ('Nintendo Switch 2 Black', 'JBL PartyBox 330 (Black)',
             'Marshall Emberton III sage', 'DJI Mic Mini 2 (1TX + 1RX)')
    items = await get_parser_items()
    for term in terms:
        subset = [dict(item) for item in items if item.get('full_name') == term]
        clean, bad = await _prepare_markup_items(subset, collect_suspicious=True)
        print(term, 'source=', [(x['category'], x['brand'], x['updated_at']) for x in subset[:2]],
              'base=', _product_base(term, subset[0]['brand']) if subset else '',
              'clean=', [(x['category'], x['full_name'], x['our_price']) for x in clean],
              'bad=', [(x.get('reason'), x.get('full_name')) for x in bad])


asyncio.run(main())

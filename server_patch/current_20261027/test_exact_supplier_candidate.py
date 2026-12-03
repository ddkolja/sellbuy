import asyncio
import importlib.util
import sys

sys.path.insert(0, '/root/sellbuybot')
from database import get_parser_items

spec = importlib.util.spec_from_file_location('candidate_parser', '/tmp/parser_module_new_candidate.py')
parser = importlib.util.module_from_spec(spec)
spec.loader.exec_module(parser)


async def main():
    items = await get_parser_items()
    terms = (
        'Nintendo Switch 2 Black',
        'JBL PartyBox 330 (Black)',
        'Marshall Emberton III sage',
        'DJI Mic Mini 2 (1TX + 1RX)',
    )
    for term in terms:
        subset = [dict(item) for item in items if item.get('full_name') == term]
        clean, bad = await parser._prepare_markup_items(subset, collect_suspicious=True)
        print(term, 'source=', [(x['category'], x['brand'], x['updated_at']) for x in subset[:2]],
              'clean=', [(x['category'], x['full_name'], x['our_price']) for x in clean],
              'bad=', [(x.get('reason'), x.get('full_name')) for x in bad])


asyncio.run(main())

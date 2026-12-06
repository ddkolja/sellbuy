import asyncio

from database import add_markup_rule, get_parser_markup_rules


async def main():
    rules = await get_parser_markup_rules()
    matching = [r for r in rules if r['rule_type'] == 'price_range'
                and r['price_min'] <= 250001 and r['price_max'] >= 1000000]
    if matching:
        print('Existing high-price rule:', matching[0]['id'])
        return
    rule_id = await add_markup_rule('price_range', 'price_range', 6000, 250001, 1000000)
    print('Created high-price rule:', rule_id)


if __name__ == '__main__':
    asyncio.run(main())

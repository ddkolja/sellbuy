"""Спрос с рынка, сведённый с нашим прайсом.

Запрос в чате — это покупатель, который стоит у прилавка: продавец ищет ему
товар. Поэтому считаем по позициям и сразу смотрим, можем ли мы продать.

Две группы:
  • спрашивают и у нас есть цена — об этом можно писать и это можно продавать;
  • спрашивают, а цены нет — её надо подтянуть у поставщиков.
"""
import html
import json
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, '/root/pricebot')

from sheets import get_catalog_positions
from variant_catalog import get_variants, normalize_variant, variant_key

DB = '/root/sellbuybot/database.db'
RANK = Path('/opt/veranda-api/price-rank.json')
ENV = Path('/home/ubuntu/crm/.env')
SENT = Path('/opt/veranda-api/demand-sent.json')
OUT = Path('/opt/veranda-api/demand.json')

DAYS = 3
MIN_REQUESTS = 15     # ниже — это не спрос, а случайность
TOP = 40

TRASH = re.compile(r'(?i)(б/у|бу\b|неактив|вскрыт|реф\b|refurb)')
INCOMPLETE_MODEL = re.compile(
    r'(?i)\b(?:Apple\s+)?iPad\s+\d+(?:GB|TB)\b|'
    r'\b(?:Samsung\s+)?Galaxy\s+[AS]\s+\d+(?:GB|TB)\b|'
    r'\b(?:Apple\s+)?iPhone\s+\d+(?:GB|TB)\b'
)


def tidy(text: str) -> str:
    text = re.sub(r'\s+', ' ', text or '').strip()
    return re.sub(r'(?i)\s+(eac|eu|рст|global|оригинал)\b', '', text)


def demand(db) -> list:
    """Сколько раз за последние дни искали каждую позицию."""
    rows = db.execute(
        "SELECT brand, product, model, COUNT(*) FROM listings "
        "WHERE msg_type='wtb' AND is_spam=0 AND model <> '' "
        "AND created_at >= datetime('now', ?) "
        "GROUP BY brand, product, model", (f'-{DAYS} days',))
    tally = Counter()
    for brand, product, model, count in rows:
        name = tidy(' '.join(x for x in (brand, product, model) if x))
        if len(name) < 8 or TRASH.search(name) or INCOMPLETE_MODEL.search(name):
            continue
        tally[name] += count
    return [{'name': name, 'requests': count}
            for name, count in tally.most_common(TOP) if count >= MIN_REQUESTS]


def our_prices() -> dict:
    """Наши цены по ключу позиции: что мы реально можем продать."""
    try:
        return json.loads(RANK.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def match_to_catalog(name: str, catalog: list, prices: dict) -> tuple:
    """Найти позицию в нашем каталоге и её цену."""
    for category, brand, model in catalog:
        if model.casefold() not in name.casefold():
            continue
        tail = name[name.casefold().index(model.casefold()):]
        variant = normalize_variant(category, brand, model, tail)
        if not variant:
            continue
        price = prices.get(variant_key(variant))
        return variant, price
    return None, None


def main() -> None:
    catalog = get_catalog_positions()
    prices = our_prices()
    with sqlite3.connect(f'file:{DB}?mode=ro', uri=True, timeout=30) as db:
        rows = demand(db)

    have, missing = [], []
    for row in rows:
        variant, price = match_to_catalog(row['name'], catalog, prices)
        row['variant'] = variant
        row['price'] = price
        (have if price else missing).append(row)

    OUT.write_text(json.dumps({'at': datetime.now().isoformat(timespec='seconds'),
                               'days': DAYS, 'have': have, 'missing': missing},
                              ensure_ascii=False, indent=1), encoding='utf-8')

    print(f'позиций в спросе за {DAYS} дн.: {len(rows)}')
    print(f'из них с нашей ценой: {len(have)} | без цены: {len(missing)}')
    print('\nможем продать прямо сейчас:')
    for row in have[:10]:
        print(f"   {row['requests']:>4} запросов · {row['price']:>7} ₽ · {row['variant']}")
    print('\nспрашивают, а цены нет:')
    for row in missing[:12]:
        print(f"   {row['requests']:>4} запросов · {row['name'][:60]}")

    announce(have, missing)


def send(text: str) -> None:
    try:
        values = {}
        for line in ENV.read_text().splitlines():
            if line and not line.lstrip().startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
        body = urlencode({'chat_id': int(values['TELEGRAM_CHAT_ID']), 'text': text,
                          'parse_mode': 'HTML', 'disable_web_page_preview': 'true'}).encode()
        request = Request(f"https://api.telegram.org/bot{values['TELEGRAM_TOKEN']}/sendMessage",
                          data=body)
        with urlopen(request, timeout=25) as response:
            response.read()
    except Exception as error:
        print(f'не отправлено: {error}')


def announce(have: list, missing: list) -> None:
    try:
        seen = set(json.loads(SENT.read_text(encoding='utf-8')))
    except (OSError, ValueError):
        seen = set()

    new_have = [x for x in have if x['variant'] not in seen][:8]
    new_missing = [x for x in missing if x['name'] not in seen][:8]
    if not (new_have or new_missing):
        print('нового нет, не отправляю')
        return

    def money(value: int) -> str:
        return f'{value:,}'.replace(',', ' ') + ' ₽'

    blocks = [f'<b>Спрос за {DAYS} дня</b> — по запросам «куплю» из чатов.']
    if new_have:
        blocks.append('✅ <b>Спрашивают, и у нас есть</b>\n' + '\n'.join(
            f"• {html.escape(x['variant'])} — {x['requests']} запросов, {money(x['price'])}"
            for x in new_have) + '\nОб этом стоит написать.')
    if new_missing:
        blocks.append('🔍 <b>Спрашивают, а цены у нас нет</b>\n' + '\n'.join(
            f"• {html.escape(x['name'])} — {x['requests']} запросов"
            for x in new_missing) + '\nНадо подтянуть у поставщиков.')

    text = '\n\n'.join(blocks)
    if len(text) > 3800:
        text = text[:3800].rsplit('\n', 1)[0]
    send(text)

    seen |= {x['variant'] for x in new_have} | {x['name'] for x in new_missing}
    try:
        SENT.write_text(json.dumps(sorted(seen)[-3000:], ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass
    print(f'отправлено: есть {len(new_have)}, нет цены {len(new_missing)}')


if __name__ == '__main__':
    main()

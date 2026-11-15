"""О чём сейчас говорить: что спрашивают и что появилось на рынке.

Считаем по объявлениям «куплю» из чатов. Цены тут ни при чём — важно,
какой товар ищут и какой только что возник. Пишем в тот же чат, куда
приходят остальные подсказки, и не повторяем уже сказанное.
"""
import html
import json
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, '/root/pricebot')
from sheets import get_catalog_positions
from variant_catalog import get_variants, normalize_variant

DB = '/root/sellbuybot/database.db'
ENV = Path('/home/ubuntu/crm/.env')
SENT = Path('/opt/veranda-api/market-pulse-sent.json')
OUT = Path('/opt/veranda-api/market-pulse.json')

RECENT_DAYS = 3        # что считаем «сейчас»
BASE_DAYS = 6          # сравниваем с таким же трёхдневным окном
MIN_RECENT = 12        # меньше — это случайность, а не спрос
GROWTH = 1.8           # во сколько раз должно вырасти

# Служебные слова из названия убираем, но точную комплектацию сохраняем.
NOISE = re.compile(r'(?i)\b(б/у|бу|новый|новая|рст|global|eac|eu|ростест|'
                   r'оригинал|запечатан|гарантия|наличие|в\s+наличии)\b')


@lru_cache(maxsize=1)
def registered_positions() -> tuple:
    return tuple(get_catalog_positions())


def core(brand: str, product: str, model: str) -> str:
    """Название позиции: память и цвет оставляем, они её и определяют."""
    name = ' '.join(x for x in (product, model) if x)
    name = NOISE.sub(' ', name)
    name = re.sub(r'[^\w\s+./-]', ' ', name)
    name = re.sub(r'\s+', ' ', name).strip(' -.')
    words = name.split()
    # «Galaxy S S26 FE» — бренд и товар частично повторяют друг друга.
    deduped = [w for i, w in enumerate(words)
               if i == 0 or not words[i].lower().startswith(words[i - 1].lower())]
    name = ' '.join(deduped[:8])
    if brand and not name.lower().startswith(brand.lower()):
        name = f'{brand} {name}'.strip()
    return name.strip()


@lru_cache(maxsize=8192)
def verified_name(brand: str, product: str, model: str) -> str | None:
    """Only a complete, registered variant can become an automatic post idea."""
    name = core(brand, product, model)
    raw = name[len(brand):].strip() if brand and name.casefold().startswith(brand.casefold()) else name
    for category, catalog_brand, catalog_model in registered_positions():
        if catalog_brand.casefold() != brand.casefold():
            continue
        if catalog_model.casefold() not in raw.casefold():
            continue
        variant = normalize_variant(category, catalog_brand, catalog_model, raw)
        if variant and variant in get_variants(category, catalog_brand, catalog_model):
            return f'{catalog_brand} {variant}'
    return None


COLOUR = re.compile(r'(?i)\b(obsidian|porcelain|hazel|peony|jade|iris|lemongrass|'
                    r'black|white|silver|gold|blue|green|purple|burgundy|midnight|'
                    r'starlight|gray|grey|orange|pink|red|natural|desert|teal|'
                    r'lavender|cream|sage|graphite|mint|lilac|charcoal|sand|bronze|'
                    r'slate|ivory|titanium|cobalt|violet|navy|olive|khaki)\b')


def colours(db, days: int) -> dict:
    """Какой цвет спрашивают чаще у каждой модели."""
    rows = db.execute(
        "SELECT brand, product, model, COUNT(*) FROM listings "
        "WHERE msg_type='wtb' AND is_spam=0 AND created_at >= datetime('now', ?) "
        "GROUP BY brand, product, model", (f'-{days} days',))
    tally: dict = {}
    for brand, product, model, count in rows:
        name = verified_name(brand or '', product or '', model or '')
        if not name:
            continue
        found = COLOUR.search(model or '')
        if not found:
            continue
        shade = found.group(1).capitalize()
        tally.setdefault(name, Counter())[shade] += count
    return {name: counter.most_common(1)[0] for name, counter in tally.items() if counter}


def counts(db, days_from: int, days_to: int) -> Counter:
    """Сколько раз просили купить за окно между двумя отметками в днях."""
    rows = db.execute(
        "SELECT brand, product, model, COUNT(*) FROM listings "
        "WHERE msg_type='wtb' AND is_spam=0 "
        "AND created_at >= datetime('now', ?) AND created_at < datetime('now', ?) "
        "GROUP BY brand, product, model",
        (f'-{days_from} days', f'-{days_to} days'))
    totals = Counter()
    for brand, product, model, count in rows:
        name = verified_name(brand or '', product or '', model or '')
        if not name:
            continue
        totals[name] += count
    return totals


def main() -> None:
    with sqlite3.connect(f'file:{DB}?mode=ro', uri=True, timeout=30) as db:
        now = counts(db, RECENT_DAYS, 0)
        before = counts(db, BASE_DAYS, RECENT_DAYS)


    base_days = BASE_DAYS - RECENT_DAYS
    rising, fresh = [], []
    for name, recent in now.items():
        if recent < MIN_RECENT:
            continue
        earlier = before.get(name, 0)
        if earlier == 0:
            fresh.append({'name': name, 'recent': recent})
            continue
        per_day_now = recent / RECENT_DAYS
        per_day_before = earlier / base_days
        if recent > earlier and per_day_before > 0 and per_day_now / per_day_before >= GROWTH:
            rising.append({'name': name, 'recent': recent, 'earlier': earlier,
                           'times': round(per_day_now / per_day_before, 1)})

    rising.sort(key=lambda x: -x['times'])
    fresh.sort(key=lambda x: -x['recent'])
    OUT.write_text(json.dumps({'at': datetime.now().isoformat(timespec='seconds'),
                               'rising': rising, 'fresh': fresh},
                              ensure_ascii=False, indent=1), encoding='utf-8')

    print(f'моделей в спросе за {RECENT_DAYS} дн.: {len(now)}')
    print(f'набирают обороты: {len(rising)} | впервые в запросах: {len(fresh)}')
    for row in rising[:10]:
        print(f"   ↑ {row['name']:<46} {row['earlier']} → {row['recent']} (×{row['times']})")
    for row in fresh[:10]:
        print(f"   ✦ {row['name']:<46} {row['recent']} запросов")

    announce(rising, fresh)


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
        print(f'подсказка не отправлена: {error}')


def announce(rising: list, fresh: list) -> None:
    try:
        seen = set(json.loads(SENT.read_text(encoding='utf-8')))
    except (OSError, ValueError):
        seen = set()

    new_rising = [x for x in rising if x['name'] not in seen][:6]
    new_fresh = [x for x in fresh if x['name'] not in seen][:6]
    if not (new_rising or new_fresh):
        print('нового нет, не отправляю')
        return

    blocks = []
    if new_fresh:
        blocks.append('✦ <b>Впервые встретилось в запросах</b>\n' + '\n'.join(
            f"• {html.escape(x['name'])} — уже {x['recent']} запросов"
            for x in new_fresh))
    if new_rising:
        blocks.append('📈 <b>Спрашивают заметно чаще</b>\n' + '\n'.join(
            f"• {html.escape(x['name'])} — {x['earlier']} за предыдущие 3 дня → "
            f"{x['recent']} за последние 3 дня (×{x['times']})" for x in new_rising))
    blocks.append('<i>По объявлениям «куплю» из чатов за два равных трёхдневных периода.</i>')

    text = '\n\n'.join(blocks)
    if len(text) > 3800:
        text = text[:3800].rsplit('\n', 1)[0]
    send(text)

    seen |= {x['name'] for x in new_rising} | {x['name'] for x in new_fresh}
    try:
        SENT.write_text(json.dumps(sorted(seen)[-3000:], ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass
    print(f'отправлено: новых {len(new_fresh)}, растущих {len(new_rising)}')


if __name__ == '__main__':
    main()

"""Подсказки: что появилось и где цена заметно двинулась.

Каждый запуск сохраняет сегодняшние цены и сравнивает их с тем, что было
раньше. Новинка — комплектация, которой в истории ещё не было. Движение —
цена ушла от прежней больше чем на порог. Это для своих, не для витрины.
"""
import json
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

sys.path.insert(0, '/root/pricebot')

import sheets
from config import COL_BRAND, COL_PRICE, COL_PRODUCT, COL_SECTION
from sheets import COL_POSITION, get_catalog_positions
from variant_catalog import normalize_variant, variant_key

import html
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DB = '/root/sellbuybot/database.db'
ENV = Path('/home/ubuntu/crm/.env')
SENT = Path('/opt/veranda-api/highlights-sent.json')
OUT = Path('/opt/veranda-api/highlights.json')
MOVE = 0.15          # уведомляем только о резком движении цены
HISTORY_DAYS = 30
MIN_ALERT_HOUR = 15  # утренний неполный прайс не доказывает движение рынка


def market_confirmed(db, item: dict, today: str) -> bool:
    """Require two independent, close quotes for the same exact configuration."""
    quotes = {}
    rows = db.execute(
        "SELECT pi.full_name, pi.supplier_price, pi.updated_at, pi.supplier "
        "FROM parser_items pi JOIN parser_sources ps ON ps.chat_title=pi.supplier "
        "WHERE pi.brand=? AND pi.category=? AND pi.supplier_price>0 "
        "AND ps.is_active=1 AND ps.source_type IN ('new','updated')",
        (item['brand'], item['category']))
    for raw, cost, stamp, supplier in rows:
        try:
            quote_day = datetime.fromisoformat(stamp).astimezone(
                ZoneInfo('Europe/Moscow')).date().isoformat()
        except (TypeError, ValueError):
            continue
        if quote_day != today:
            continue
        if normalize_variant(item['category'], item['brand'], item['position'], raw) != item['variant']:
            continue
        quotes[supplier] = min(int(cost), quotes.get(supplier, int(cost)))
    if len(quotes) < 2:
        return False
    costs = sorted(quotes.values())
    # Один дешёвый/дорогой выброс не подтверждает движение рынка.
    if costs[-1] > costs[0] * 1.10:
        return False
    return costs[0] <= item['price'] <= costs[0] * 1.30


def today_prices() -> dict:
    data = sheets._get_cached('price_data')
    if data is None:
        client = sheets._get_client()
        data = client.open_by_key(sheets.SHEET_ID).worksheet(sheets.SHEET_PRICES).get_all_values()
    data = sheets._fresh_price_rows(data)
    if not data:
        return {}, {}
    header = data[0]
    cols = [sheets._find_col(header, n) for n in
            (COL_SECTION, COL_BRAND, COL_POSITION, COL_PRODUCT, COL_PRICE)]
    approved = set(get_catalog_positions())
    prices = {}
    names = {}
    for row in data[1:]:
        if any(c >= len(row) for c in cols):
            continue
        category, brand, model, product = (row[c].strip() for c in cols[:4])
        if (category, brand, model) not in approved:
            continue
        try:
            price = int(float(row[cols[4]].replace(' ', '').replace(',', '.')))
        except (ValueError, TypeError):
            continue
        if price <= 0:
            continue
        name = normalize_variant(category, brand, model, product)
        if not name:
            continue
        key = variant_key(name)
        if key not in prices or price < prices[key]:
            prices[key] = price
            names[key] = (category, brand, model, name)
    return prices, names


def send(text: str) -> None:
    """Сообщение в тот же чат, куда приходят остальные подсказки."""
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


def already_sent() -> set:
    try:
        return {tuple(x) for x in json.loads(SENT.read_text(encoding='utf-8'))}
    except (OSError, ValueError):
        return set()


def remember(keys: set) -> None:
    try:
        rows = sorted([list(k) for k in keys])[-4000:]
        SENT.write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass


def announce(fresh: list, cheaper: list, dearer: list) -> None:
    """Пишем только о том, о чём ещё не писали."""
    seen = already_sent()
    new_fresh = []  # о появлении товара рассказывает отдельная подсказка по рынку
    new_cheaper = [x for x in cheaper if ('down', x['variant'], x['price']) not in seen][:6]
    new_dearer = [x for x in dearer if ('up', x['variant'], x['price']) not in seen][:4]
    if not (new_fresh or new_cheaper or new_dearer):
        return

    def money(value: int) -> str:
        return f'{value:,}'.replace(',', ' ') + ' ₽'

    blocks = []
    if new_cheaper:
        blocks.append('📉 <b>Резко подешевело</b>\n' + '\n'.join(
            f"• {html.escape(x['variant'])} — {money(x['price'])} "
            f"(было {money(x['was'])}, {x['percent']}%)" for x in new_cheaper))
    if new_fresh:
        blocks.append('🆕 <b>Появилось в прайсе</b>\n' + '\n'.join(
            f"• {html.escape(x['variant'])} — {money(x['price'])}" for x in new_fresh))
    if new_dearer:
        blocks.append('📈 <b>Резко подорожало</b>\n' + '\n'.join(
            f"• {html.escape(x['variant'])} — {money(x['price'])} "
            f"(было {money(x['was'])}, +{x['percent']}%)" for x in new_dearer))

    text = '\n\n'.join(blocks)
    if len(text) > 3800:
        text = text[:3800].rsplit('\n', 1)[0]
    send(text)
    seen |= {('new', x['variant']) for x in new_fresh}
    seen |= {('down', x['variant'], x['price']) for x in new_cheaper}
    seen |= {('up', x['variant'], x['price']) for x in new_dearer}
    remember(seen)
    print(f'отправлено: новинок {len(new_fresh)}, '
          f'подешевело {len(new_cheaper)}, подорожало {len(new_dearer)}')


def main() -> None:
    prices, names = today_prices()
    now = datetime.now(ZoneInfo('Europe/Moscow'))
    stamp = now.isoformat(timespec='seconds')

    with sqlite3.connect(DB, timeout=30) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS price_log (
                variant_key TEXT NOT NULL,
                price       INTEGER NOT NULL,
                at          TEXT NOT NULL
            )""")
        db.execute('CREATE INDEX IF NOT EXISTS price_log_key ON price_log(variant_key, at)')

        previous = defaultdict(list)
        cutoff = (now - timedelta(days=HISTORY_DAYS)).isoformat(timespec='seconds')
        for key, price, at in db.execute(
                'SELECT variant_key, price, at FROM price_log WHERE at >= ?', (cutoff,)):
            previous[key].append((at, price))

        fresh = []
        moved = []
        for key, price in prices.items():
            category, brand, model, name = names[key]
            history = sorted(previous.get(key, []))
            if not history:
                fresh.append({'category': category, 'brand': brand, 'position': model,
                              'variant': name, 'price': price})
                continue
            # Сравниваем с предыдущим торговым днём, а не с первым утренним
            # предложением сегодня. Несопоставимые дни не дают сигнала.
            yesterday = (now.date() - timedelta(days=1)).isoformat()
            prior = [old for at, old in history if at[:10] == yesterday]
            if not prior:
                continue
            was = int(median(prior))
            if (now.hour >= MIN_ALERT_HOUR and was
                    and abs(price - was) / was >= MOVE):
                moved.append({'category': category, 'brand': brand, 'position': model,
                              'variant': name, 'price': price, 'was': was,
                              'delta': price - was,
                              'percent': round((price - was) / was * 100, 1),
                              'since': yesterday})

        moved = [item for item in moved if market_confirmed(db, item, now.date().isoformat())]

        db.executemany('INSERT INTO price_log (variant_key, price, at) VALUES (?,?,?)',
                       [(k, v, stamp) for k, v in prices.items()])
        db.execute('DELETE FROM price_log WHERE at < ?',
                   ((now - timedelta(days=90)).isoformat(timespec='seconds'),))
        db.commit()

    moved.sort(key=lambda x: x['percent'])
    fresh.sort(key=lambda x: -x['price'])
    OUT.write_text(json.dumps({
        'at': stamp,
        'fresh': fresh, 'fresh_total': len(fresh),
        'cheaper': [m for m in moved if m['delta'] < 0],
        'dearer': [m for m in moved if m['delta'] > 0],
    }, ensure_ascii=False, indent=1), encoding='utf-8')

    print(f'комплектаций с ценой: {len(prices)}')
    print(f'впервые в истории: {len(fresh)}')
    print(f'подешевело: {sum(1 for m in moved if m["delta"] < 0)} | '
          f'подорожало: {sum(1 for m in moved if m["delta"] > 0)}')

    # Первый запуск записывает всё как новое — рассылать это бессмысленно.
    if SENT.exists():
        announce(fresh, [m for m in moved if m['delta'] < 0],
                 [m for m in moved if m['delta'] > 0])
    else:
        remember({('new', x['variant']) for x in fresh})
        print('первый запуск: запомнил состав, рассылку не делал')


if __name__ == '__main__':
    main()

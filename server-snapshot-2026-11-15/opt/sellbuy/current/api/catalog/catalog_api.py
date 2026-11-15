"""Единая точка данных для сайта, Telegram-бота и приложения iOS.

Правила магазина живут здесь и только здесь. Клиент ничего не решает сам:
вне рабочего окна сервер не отдаёт цены и не принимает заявки, поэтому
спрятанная кнопка в интерфейсе ничего не значит и обойти её нечем.

Каталог (названия, характеристики, фото) и цены разделены сознательно:
каталог публичен и кэшируется, цены существуют только внутри рабочих часов.
"""
import hashlib
import hmac
import os
import html
import json
import re
import sqlite3
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlencode, urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

# Модули прайс-бота (config, sheets, variant_catalog) лежат рядом в репозитории;
# на старом сервере — в /root/pricebot. Путь можно переопределить переменной окружения.
PRICE_DIR = os.environ.get('SELLBUY_PRICE_DIR') or str(Path(__file__).resolve().parents[2] / 'bots' / 'price')
if not Path(PRICE_DIR, 'config.py').exists():
    PRICE_DIR = '/root/pricebot'
sys.path.insert(0, PRICE_DIR)

from business_hours import closed_message, customer_window_open
from config import BOT_TOKEN
from sheets import get_catalog_positions, get_variant_price, get_price_data
from variant_catalog import COLORS, get_variants, normalize_variant, variant_key
from case_catalog import case_price
from config import COL_SECTION, COL_BRAND, COL_PRODUCT, COL_PRICE

from slugs import brand_slug, model_slug, section_slug, variant_slug

MOSCOW = ZoneInfo('Europe/Moscow')
HOST = os.environ.get('VERANDA_API_HOST', '127.0.0.1')
PORT = int(os.environ.get('VERANDA_API_PORT', '9502'))     # стенд поднимает копию на другом порту

BRIDGE_URL = 'http://127.0.0.1:9501/order'
BRIDGE_KEY_FILE = Path('/etc/veranda-shop/bridge-key')
# Стенд подставляет свои пути, чтобы не писать в боевой журнал заявок.
JOURNAL = Path(os.environ.get('VERANDA_API_JOURNAL', '/var/lib/veranda-api/orders.sqlite3'))

# Общий склад фото: наполняется и панелью вручную, и сборщиками официальных
# галерей. Ключ — бренд + позиция + цвет: память внешний вид не меняет.
PHOTO_DB = Path(os.environ.get('SELLBUY_PHOTO_DB', '/root/sellbuybot/database.db'))
PHOTO_BASE_URL = 'https://sellbuybot.dieza.net/photos/'

# Номера заявок из приложения не должны столкнуться с номерами заказов WooCommerce.
ORDER_NUMBER_BASE = 900000

CATALOG_TTL = 300  # секунд: состав каталога меняется редко
PRICE_TTL = 60  # секунд: цена меняется несколько раз в день, но не чаще минуты
PRICE_MAX_STALE = 180  # краткий запас, пока Google Sheets обновляется в фоне
MAX_ITEMS = 50
MAX_BODY = 32768

_STORAGE = re.compile(r'\b(?:(\d+)\s*/\s*)?(\d+)\s?(GB|TB)\b', re.I)
_SIM_LABELS = ('SIM + eSIM', 'Sim+eSim', 'Dual eSIM', 'Dual SIM', 'eSIM', 'SIM')
_LINK_LABELS = ('Cellular', 'Wi-Fi')

# Снимок цен — только для порядка выдачи. Цена из него наружу не уходит:
# вне рабочего окна по нему лишь понятно, что дороже, а что дешевле.
RANK_FILE = Path('/opt/veranda-api/price-rank.json')
# Что каталог отбросил и почему: чтобы это можно было посмотреть и поправить.
DROPPED_FILE = Path('/opt/veranda-api/dropped-report.json')
# Аккаунты покупателей лежат рядом с заказами: один журнал — одна история.
ACCOUNTS = JOURNAL

_lock = threading.Lock()
_catalog_cache: dict = {'at': 0.0, 'tree': None, 'index': None}
_price_cache: dict = {'at': 0.0, 'prices': None, 'refreshing': False}
_rank_cache: dict = {'at': 0.0, 'rank': None}


def _now() -> datetime:
    return datetime.now(MOSCOW)


def _attributes(name: str) -> dict:
    """Характеристики из названия варианта. Единственное место такого разбора.

    Нужны для фильтров: фильтровать можно по полям, а не по строке названия.
    """
    attributes = {'storage': None, 'ram': None, 'color': None,
                  'sim': None, 'connectivity': None}
    found = _STORAGE.search(name)
    if found:
        ram, size, unit = found.groups()
        attributes['storage'] = f'{size}{unit.upper()}'
        if ram:
            attributes['ram'] = f'{ram}GB'
    lowered = name.casefold()
    for label in _SIM_LABELS:
        if label.casefold() in lowered:
            attributes['sim'] = label
            break
    for label in _LINK_LABELS:
        if label.casefold() in lowered:
            attributes['connectivity'] = label
            break
    # COLORS — множество, поэтому порядок обхода разный в каждом процессе.
    # Раньше при двух цветах одинаковой длины выбор был случайным: сервер
    # отдавал то «Black», то «Синий» для одного и того же товара. Теперь
    # правило жёсткое: длиннее — точнее, при равной длине побеждает тот, что
    # назван позже (цвет обычно в конце названия), при полном равенстве —
    # по алфавиту. От этого зависит только показ цвета.
    best = None
    best_rank = None
    for color in COLORS:
        match = re.search(rf'\b{re.escape(color)}\b', name, re.I)
        if not match:
            continue
        rank = (-len(color), -match.start(), color)
        if best_rank is None or rank < best_rank:
            best, best_rank = color, rank
    attributes['color'] = best
    return attributes


def _photo_store() -> dict:
    """Фото со склада: {(бренд, позиция, цвет): файл}. Пустой склад — не ошибка."""
    try:
        with sqlite3.connect(f'file:{PHOTO_DB}?mode=ro', uri=True) as db:
            rows = db.execute('SELECT brand, position, color, filename '
                              'FROM product_photos').fetchall()
        return {(brand, position, color or ''): filename
                for brand, position, color, filename in rows}
    except sqlite3.Error:
        return {}


def _variant_photo_store() -> dict:
    """Фото, привязанные к конкретному варианту: {ключ: [файлы]}.

    Нужны там, где «позиция + цвет» не различает товар — у чехлов внутри одной
    позиции десятки разных моделей.
    """
    try:
        with sqlite3.connect(f'file:{PHOTO_DB}?mode=ro', uri=True) as db:
            rows = db.execute('SELECT variant_key, files FROM variant_photos').fetchall()
        store = {}
        for key, raw in rows:
            try:
                files = json.loads(raw)
            except (TypeError, ValueError):
                continue
            if files:
                store[key] = files
        return store
    except sqlite3.Error:
        return {}


def _photos_for(by_variant: dict, by_color: dict, key: str,
                brand: str, model: str, color: str | None) -> list:
    """Сначала фото самого варианта, иначе ручное фото позиции нужного цвета.

    Точное всегда важнее общего, и чужой цвет не подставляем.
    """
    files = by_variant.get(key)
    if not files:
        single = by_color.get((brand, model, color or '')) or by_color.get((brand, model, ''))
        files = [single] if single else []
    return [PHOTO_BASE_URL + name for name in files]


def _telegram_user(init_data: str) -> dict | None:
    """Кто открыл витрину внутри Telegram.

    Данные подписаны токеном бота, поэтому представиться чужим именем нельзя.
    Снаружи Telegram подписи нет — возвращаем None, и заявка идёт как с сайта.
    """
    if not init_data:
        return None
    try:
        fields = dict(parse_qsl(init_data, strict_parsing=True))
        given = fields.pop('hash', '')
        if not given:
            return None
        check = '\n'.join(f'{key}={fields[key]}' for key in sorted(fields))
        secret = hmac.new(b'WebAppData', BOT_TOKEN.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, given):
            return None
        # Окно живёт сутки: старую подпись переиспользовать не дадим.
        if _now().timestamp() - int(fields.get('auth_date', '0')) > 86400:
            return None
        user = json.loads(fields.get('user') or '{}')
        return user if user.get('id') else None
    except (ValueError, KeyError, TypeError):
        return None


def _accounts_db() -> sqlite3.Connection:
    db = sqlite3.connect(ACCOUNTS)
    db.execute("""
        CREATE TABLE IF NOT EXISTS customers (
            telegram_id INTEGER PRIMARY KEY,
            username    TEXT,
            name        TEXT,
            phone       TEXT,
            created_at  TEXT,
            updated_at  TEXT
        )""")
    db.execute("""
        CREATE TABLE IF NOT EXISTS addresses (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL,
            address     TEXT NOT NULL,
            created_at  TEXT
        )""")
    db.execute('CREATE INDEX IF NOT EXISTS addresses_owner ON addresses(telegram_id)')
    return db


def _remember_customer(user: dict) -> None:
    """Аккаунт заводится сам при первом заходе — анкету заполнять не нужно."""
    now = _now().isoformat(timespec='seconds')
    name = ' '.join(x for x in (user.get('first_name'), user.get('last_name')) if x)
    with _accounts_db() as db:
        db.execute("""
            INSERT INTO customers (telegram_id, username, name, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                username = excluded.username,
                name = COALESCE(NULLIF(customers.name, ''), excluded.name),
                updated_at = excluded.updated_at
        """, (user['id'], user.get('username') or '', name, now, now))
        db.commit()


def _account(user_id: int) -> dict:
    with _accounts_db() as db:
        row = db.execute(
            'SELECT telegram_id, username, name, phone FROM customers WHERE telegram_id=?',
            (user_id,)).fetchone()
        addresses = [a for (a,) in db.execute(
            'SELECT address FROM addresses WHERE telegram_id=? ORDER BY id DESC', (user_id,))]
        searches = [q for (q,) in db.execute(
            'SELECT DISTINCT query FROM searches WHERE telegram_id=? '
            'ORDER BY id DESC LIMIT 12', (user_id,))] if _has_searches(db) else []
    return {
        'telegram_id': user_id,
        'username': row[1] if row else '',
        'name': row[2] if row else '',
        'phone': row[3] if row else '',
        'addresses': addresses,
        'searches': searches,
    }


def _has_searches(db) -> bool:
    return bool(db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='searches'").fetchone())


def _save_account(user_id: int, data: dict) -> dict:
    now = _now().isoformat(timespec='seconds')
    name = str(data.get('name') or '').strip()[:80]
    phone = re.sub(r'[^\d+]', '', str(data.get('phone') or ''))[:20]
    address = str(data.get('address') or '').strip()[:200]
    with _accounts_db() as db:
        if name or phone:
            db.execute("""
                UPDATE customers SET
                    name = CASE WHEN ?1 <> '' THEN ?1 ELSE name END,
                    phone = CASE WHEN ?2 <> '' THEN ?2 ELSE phone END,
                    updated_at = ?3
                WHERE telegram_id = ?4
            """, (name, phone, now, user_id))
        if address:
            known = {a for (a,) in db.execute(
                'SELECT address FROM addresses WHERE telegram_id=?', (user_id,))}
            if address not in known:
                db.execute('INSERT INTO addresses (telegram_id, address, created_at) '
                           'VALUES (?, ?, ?)', (user_id, address, now))
        db.commit()
    return _account(user_id)


def _notify_customer(user_id: int, text: str) -> None:
    """Сообщение покупателю в чат бота. Молча пропускаем, если бот ему недоступен."""
    body = urlencode({'chat_id': user_id, 'text': text, 'parse_mode': 'HTML',
                      'disable_web_page_preview': 'true'}).encode()
    request = Request(f'https://api.telegram.org/bot{BOT_TOKEN}/sendMessage', body)
    try:
        with urlopen(request, timeout=8) as response:
            json.load(response)
    except (HTTPError, URLError, OSError, ValueError) as error:
        print(f'Покупателю {user_id} сообщение не доставлено: '
              f'{type(error).__name__}: {error}', flush=True)


def _build_catalog() -> tuple[list, dict]:
    """Дерево раздел → бренд → позиция → вариант и указатель по ключу варианта."""
    sections: dict = {}
    index: dict = {}
    dropped: list = []
    by_color = _photo_store()
    by_variant = _variant_photo_store()
    for category, brand, model in get_catalog_positions():
        variants = get_variants(category, brand, model)
        if not variants:
            continue
        section = sections.setdefault(category, {
            'name': category, 'slug': section_slug(category), 'brands': {}})
        brand_node = section['brands'].setdefault(brand, {
            'name': brand, 'slug': brand_slug(brand), 'positions': []})
        position = {'model': model, 'slug': model_slug(model), 'variants': []}
        # Набор вариантов — тоже set: без сортировки API отдавал комплектации
        # в случайном порядке, разном после каждого перезапуска.
        for name in sorted(variants):
            key = variant_key(name)
            attributes = _attributes(name)
            gallery = _photos_for(by_variant, by_color, key, brand, model, attributes['color'])
            # Товар показываем и без снимка — его добавят вручную из панели.
            # В отчёт он всё равно попадает, чтобы было видно, чего не хватает.
            if not gallery:
                dropped.append({'category': category, 'brand': brand, 'position': model,
                                'variant': name, 'reason': 'нет фотографии'})
            position['variants'].append({
                'key': key,
                'slug': variant_slug(name),
                'name': name,
                'attributes': attributes,
                'photo': gallery[0] if gallery else None,
                'photos': gallery,
            })
            index[key] = (category, brand, model, name)
        if not position['variants']:
            dropped.append({'category': category, 'brand': brand, 'position': model,
                            'variant': '', 'reason': 'не осталось ни одной комплектации'})
            continue
        brand_node['positions'].append(position)

    _save_dropped(dropped)

    tree = []
    for section in sections.values():
        brands = [b for b in section['brands'].values() if b['positions']]
        if not brands:
            continue
        section['brands'] = brands
        tree.append(section)
    return tree, index


def _dearest_first(tree: list, rank: dict) -> list:
    """Дорогое выше дешёвого — и разделы, и модели, и комплектации.

    Без цены товар уходит в конец своего уровня: его место определить нечем.
    """
    def order(values):
        known = [v for v in values if v is not None]
        return max(known) if known else None

    def rising(nodes, price_of):
        return sorted(nodes, key=lambda n: (price_of(n) is None, -(price_of(n) or 0)))

    sorted_tree = []
    for section in tree:
        brands = []
        for brand in section['brands']:
            positions = []
            for position in brand['positions']:
                variants = rising(position['variants'], lambda v: rank.get(v['key']))
                positions.append({**position, 'variants': variants})
            positions = rising(positions,
                               lambda p: order([rank.get(v['key']) for v in p['variants']]))
            brands.append({**brand, 'positions': positions})
        brands = rising(brands, lambda b: order([rank.get(v['key'])
                                                 for p in b['positions']
                                                 for v in p['variants']]))
        sorted_tree.append({**section, 'brands': brands})
    return rising(sorted_tree, lambda s: order([rank.get(v['key'])
                                                for b in s['brands']
                                                for p in b['positions']
                                                for v in p['variants']]))


def _save_dropped(dropped: list) -> None:
    now = _now().isoformat(timespec='seconds')
    try:
        DROPPED_FILE.write_text(json.dumps(
            {'at': now, 'total': len(dropped), 'items': dropped},
            ensure_ascii=False, indent=1), encoding='utf-8')
    except OSError as error:
        print(f'Отчёт об отсеве не сохранён: {error}', flush=True)
    # Карантин переживает перезапуск: из него товар возвращают, когда причина уйдёт.
    try:
        with sqlite3.connect(PHOTO_DB, timeout=10) as db:
            db.execute('''
                CREATE TABLE IF NOT EXISTS catalog_quarantine (
                    category TEXT NOT NULL,
                    brand    TEXT NOT NULL,
                    position TEXT NOT NULL,
                    variant  TEXT NOT NULL,
                    reason   TEXT NOT NULL,
                    seen_at  TEXT,
                    PRIMARY KEY (category, brand, position, variant)
                )''')
            db.execute('DELETE FROM catalog_quarantine')
            db.executemany(
                'INSERT OR REPLACE INTO catalog_quarantine '
                '(category, brand, position, variant, reason, seen_at) VALUES (?,?,?,?,?,?)',
                [(x['category'], x['brand'], x['position'], x['variant'], x['reason'], now)
                 for x in dropped])
            db.commit()
    except sqlite3.Error as error:
        print(f'Карантин не записан: {error}', flush=True)


def _catalog() -> tuple[list, dict]:
    with _lock:
        age = _now().timestamp() - _catalog_cache['at']
        if _catalog_cache['tree'] is None or age > CATALOG_TTL:
            tree, index = _build_catalog()
            _catalog_cache.update(at=_now().timestamp(), tree=tree, index=index)
        return _catalog_cache['tree'], _catalog_cache['index']


def _prices() -> dict:
    """Отдавать проверенные цены сразу, обновляя истёкший кеш в фоне."""
    now = _now()
    start_refresh = False
    with _lock:
        age = now.timestamp() - _price_cache['at']
        same_day = (_price_cache['at'] > 0 and
                    datetime.fromtimestamp(_price_cache['at'], MOSCOW).date() == now.date())
        cached = _price_cache['prices'] if same_day else None
        if cached is not None and age <= PRICE_TTL:
            return cached
        if cached is not None and age <= PRICE_MAX_STALE:
            if not _price_cache['refreshing']:
                _price_cache['refreshing'] = True
                start_refresh = True
        else:
            cached = None
    if cached is not None:
        if start_refresh:
            threading.Thread(target=_refresh_prices, daemon=True).start()
        return cached
    return _refresh_prices()


def _refresh_prices() -> dict:
    """Пересчитать цены; старые не переживают торговый день или сбой обновления."""
    try:
        return _load_prices()
    finally:
        with _lock:
            _price_cache['refreshing'] = False


def _load_prices() -> dict:
    _, index = _catalog()
    prices = {}
    data = get_price_data()
    if data:
        headers = [str(value).strip() for value in data[0]]
        names = (COL_SECTION, COL_BRAND, 'Позиция', COL_PRODUCT, COL_PRICE)
        if all(name in headers for name in names):
            col_section, col_brand, col_model, col_name, col_price = (
                headers.index(name) for name in names)
            for row in data[1:]:
                if len(row) <= max(col_section, col_brand, col_model, col_name, col_price):
                    continue
                category, brand, model, raw_name = (
                    row[col_section].strip(), row[col_brand].strip(),
                    row[col_model].strip(), row[col_name].strip())
                name = normalize_variant(category, brand, model, raw_name)
                if not name:
                    continue
                key = variant_key(name)
                if index.get(key) != (category, brand, model, name):
                    continue
                try:
                    price = int(float(row[col_price].replace(' ', '').replace(',', '.')))
                except (ValueError, TypeError):
                    continue
                if price > 0:
                    prices[key] = min(price, prices.get(key, price))
    for key, (category, brand, model, name) in index.items():
        if category == 'Чехлы':
            price = case_price(brand, model, name)
            if price is not None:
                prices[key] = price
    with _lock:
        _price_cache.update(at=_now().timestamp(), prices=prices)
    if prices:
        _remember_rank(prices)
    return prices


def _remember_rank(prices: dict) -> None:
    """Запомнить, что дороже. Ночью прайса нет, а порядок выдачи нужен всегда."""
    try:
        temporary = RANK_FILE.with_suffix('.tmp')
        temporary.write_text(json.dumps(prices), encoding='utf-8')
        temporary.replace(RANK_FILE)
        with _lock:
            _rank_cache.update(at=_now().timestamp(), rank=dict(prices))
    except OSError as error:
        print(f'Снимок порядка цен не сохранён: {error}', flush=True)


def _rank() -> dict:
    """Цены для сортировки: свежие, если окно открыто, иначе последние известные."""
    with _lock:
        if _rank_cache['rank'] is not None and _now().timestamp() - _rank_cache['at'] <= CATALOG_TTL:
            return _rank_cache['rank']
    rank = {}
    try:
        rank = json.loads(RANK_FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    with _lock:
        _rank_cache.update(at=_now().timestamp(), rank=rank)
    return rank


def _window() -> dict:
    now = _now()
    return {
        'open': customer_window_open(now),
        'timezone': 'Europe/Moscow',
        'now': now.isoformat(timespec='seconds'),
        'message': None if customer_window_open(now) else closed_message(now),
    }


def _order_number() -> int:
    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(JOURNAL) as db:
        db.execute('CREATE TABLE IF NOT EXISTS orders ('
                   'id INTEGER PRIMARY KEY AUTOINCREMENT, number INTEGER, '
                   'created_at TEXT DEFAULT CURRENT_TIMESTAMP, payload TEXT)')
        cursor = db.execute('INSERT INTO orders(number) VALUES (0)')
        number = ORDER_NUMBER_BASE + int(cursor.lastrowid)
        db.execute('UPDATE orders SET number=? WHERE id=?', (number, cursor.lastrowid))
        db.commit()
    return number


def _remember(number: int, payload: dict) -> None:
    with sqlite3.connect(JOURNAL) as db:
        db.execute('UPDATE orders SET payload=? WHERE number=?',
                   (json.dumps(payload, ensure_ascii=False), number))
        db.commit()


def _forward(order: dict) -> None:
    """Заявку рассылает тот же мост, что и заказы с сайта: один журнал, одни правила."""
    body = json.dumps(order, ensure_ascii=False).encode()
    request = Request(BRIDGE_URL, body, method='POST')
    request.add_header('Content-Type', 'application/json')
    request.add_header('X-Veranda-Key', BRIDGE_KEY_FILE.read_text().strip())
    with urlopen(request, timeout=10) as response:
        response.read()


def _browse_page(path: str, query: str) -> tuple[int, str]:
    """Small HTML catalogue that works even when client-side scripts never start.

    The server checks the business window on every request. A cached HTML page
    must never keep yesterday's or closed-hours prices visible.
    """
    tree, _ = _catalog()
    parts = [part for part in path.removeprefix('/shop/browse').split('/') if part]
    esc = html.escape
    base = '/shop/browse/'
    status = 200
    title = 'Каталог'
    trail = f'<a href="{base}">Каталог</a>'
    content = ''
    if len(parts) > 2:
        status, content = 404, '<p>Страница не найдена.</p>'
    elif not parts:
        term = dict(parse_qsl(query)).get('q', '').strip()[:80]
        if term:
            title = f'Поиск: {term}'
            matches = []
            for section in tree:
                for brand in section['brands']:
                    for position in brand['positions']:
                        names = ' '.join(v['name'] for v in position['variants'])
                        if term.casefold() in (position['model'] + ' ' + names).casefold():
                            href = base + quote(section['slug']) + '/' + quote(position['slug']) + '/'
                            matches.append(f'<a class="row" href="{href}"><b>{esc(position["model"])}</b>'
                                           f'<span>{esc(brand["name"])} · комплектаций: {len(position["variants"])}</span></a>')
            content = ''.join(matches[:100]) or '<p>Ничего не найдено.</p>'
        else:
            links = []
            for section in tree:
                count = sum(len(b['positions']) for b in section['brands'])
                href = base + quote(section['slug']) + '/'
                links.append(f'<a class="tile" href="{href}"><b>{esc(section["name"])}</b>'
                             f'<span>Моделей: {count}</span></a>')
            content = '<div class="tiles">' + ''.join(links) + '</div>'
    else:
        section = next((s for s in tree if s['slug'] == parts[0]), None)
        if section is None:
            status, content = 404, '<p>Раздел не найден.</p>'
        elif len(parts) == 1:
            title = section['name']
            rows = []
            for brand in section['brands']:
                for position in brand['positions']:
                    href = base + quote(section['slug']) + '/' + quote(position['slug']) + '/'
                    rows.append(f'<a class="row" href="{href}"><b>{esc(position["model"])}</b>'
                                f'<span>{esc(brand["name"])} · комплектаций: {len(position["variants"])}</span></a>')
            content = ''.join(rows)
        else:
            found = next(((b, p) for b in section['brands'] for p in b['positions']
                          if p['slug'] == parts[1]), None)
            if found is None:
                status, content = 404, '<p>Модель не найдена.</p>'
            else:
                brand, position = found
                title = position['model']
                trail += (f' <span>›</span> <a href="{base}{quote(section["slug"])}/">'
                          f'{esc(section["name"])}</a>')
                window = _window()
                prices = _prices() if window['open'] else {}
                if not window['open']:
                    content = f'<p class="notice">{esc(window["message"] or "Возвращайтесь позже.")}</p>'
                for variant in position['variants']:
                    price = prices.get(variant['key'])
                    label = (f'{price:,} ₽'.replace(',', ' ') if price is not None
                             else 'Узнать цену')
                    state = 'В наличии' if price is not None else ''
                    content += (f'<div class="row variant"><div><b>{esc(variant["name"])}</b>'
                                f'<span>{esc(state)}</span></div><strong>{label}</strong></div>')
                content += ('<p class="contact">Цена и наличие подтверждаются перед покупкой. '
                            '<a href="https://t.me/verandaby_bot">Написать в Telegram</a> · '
                            '<a href="tel:+79030002848">Позвонить</a></p>')

    form = (f'<form action="{base}" method="get"><input type="search" name="q" '
            f'placeholder="Найти товар" value="{esc(dict(parse_qsl(query)).get("q", "")[:80], quote=True)}">'
            '<button type="submit">Найти</button></form>')
    css = '''<style>
      *{box-sizing:border-box}html{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
      body{margin:0;background:#fff;color:#17181a;font-size:16px;line-height:1.45}
      header{border-bottom:1px solid #e7e8ea;padding:16px 20px;font-weight:750;font-size:20px}
      header a{color:inherit;text-decoration:none}main{max-width:960px;margin:auto;padding:22px 18px 70px}
      h1{font-size:clamp(27px,5vw,42px);letter-spacing:-.045em;margin:16px 0 24px}
      a{color:#176d5c}nav{font-size:14px;color:#777}nav span{padding:0 6px}
      form{display:flex;gap:8px;margin:0 0 24px}input{min-width:0;flex:1;border:1px solid #d7d9db;
      border-radius:12px;padding:13px;font:inherit}button{border:0;border-radius:12px;padding:0 17px;
      background:#1d5d50;color:#fff;font:inherit;font-weight:650}
      .tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px}
      .tile,.row{display:flex;flex-direction:column;gap:3px;padding:18px;border:1px solid #e3e5e6;
      border-radius:14px;color:inherit;text-decoration:none;background:#fff;margin-bottom:9px}
      .tile{min-height:105px;justify-content:center}.tile b,.row b{font-size:17px}
      .tile span,.row span{color:#6b7176;font-size:13px}.row.variant{flex-direction:row;
      justify-content:space-between;align-items:center;gap:12px}.variant strong{white-space:nowrap}
      .notice{background:#f4f5f5;padding:14px;border-radius:12px}.contact{margin-top:24px}
      @media(max-width:520px){.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}
      .row.variant{align-items:flex-start;flex-direction:column}.tile{padding:14px}}
    </style>'''
    document = (f'<!doctype html><html lang="ru"><head><meta charset="utf-8">'
                f'<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<meta name="robots" content="noindex"><title>{esc(title)} — Veranda BY</title>'
                f'{css}</head><body><header><a href="{base}">VERANDA BY</a></header>'
                f'<main><nav>{trail}</nav><h1>{esc(title)}</h1>{form}{content}</main></body></html>')
    return status, document


class Handler(BaseHTTPRequestHandler):
    server_version = 'VerandaAPI/1'

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _send_html(self, status: int, document: str) -> None:
        body = document.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path.rstrip('/') or '/'
        try:
            if path == '/api/v1/health':
                self._send(200, {'ok': True})
            elif path == '/shop/browse' or path.startswith('/shop/browse/'):
                status, document = _browse_page(path, urlparse(self.path).query)
                self._send_html(status, document)
            elif path == '/api/v1/meta':
                self._send(200, {'ok': True, 'window': _window()})
            elif path == '/api/v1/catalog':
                tree, index = _catalog()
                tree = _dearest_first(tree, _rank())
                self._send(200, {'ok': True, 'window': _window(),
                                 'positions': sum(len(b['positions'])
                                                  for s in tree for b in s['brands']),
                                 'variants': len(index), 'sections': tree})
            elif path == '/api/v1/prices':
                window = _window()
                if not window['open']:
                    self._send(403, {'ok': False, 'reason': 'closed',
                                     'message': window['message'], 'window': window})
                    return
                prices = _prices()
                self._send(200, {'ok': True, 'window': window,
                                 'in_stock': len(prices), 'prices': prices})
            else:
                self._send(404, {'ok': False, 'reason': 'unknown_endpoint'})
        except Exception as error:
            print(f'API error on {path}: {type(error).__name__}: {error}', flush=True)
            self._send(502, {'ok': False, 'reason': 'internal'})

    def do_POST(self):
        path = urlparse(self.path).path.rstrip('/') or '/'
        if path == '/api/v1/search':
            self.remember_search()
            return
        if path == '/api/v1/me':
            self.account_profile()
            return
        if path == '/api/v1/orders':
            self.own_orders()
            return
        if path != '/api/v1/order':
            self._send(404, {'ok': False, 'reason': 'unknown_endpoint'})
            return

        window = _window()
        if not window['open']:
            self._send(403, {'ok': False, 'reason': 'closed',
                             'message': window['message'], 'window': window})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length <= 0 or length > MAX_BODY:
                raise ValueError('Пустая или слишком большая заявка')
            data = json.loads(self.rfile.read(length))
            items = data.get('items')
            if not isinstance(items, list) or not items:
                raise ValueError('Корзина пуста')
            if len(items) > MAX_ITEMS:
                raise ValueError('Слишком много позиций')
            phone = str(data.get('phone') or '').strip()
            if len(phone) < 6:
                raise ValueError('Нужен телефон для связи')
        except (ValueError, KeyError, TypeError) as error:
            self._send(400, {'ok': False, 'reason': 'invalid', 'message': str(error)})
            return

        _, index = _catalog()
        resolved, unknown, gone = [], [], []
        for item in items:
            key = str((item or {}).get('key') or '')
            quantity = (item or {}).get('quantity') or 1
            try:
                quantity = max(1, min(99, int(quantity)))
            except (TypeError, ValueError):
                quantity = 1
            if key not in index:
                unknown.append(key)
                continue
            category, brand, model, name = index[key]
            price = get_variant_price(category, brand, model, name)
            if price is None:
                gone.append(name)
                continue
            resolved.append({'category': category, 'brand': brand, 'model': model,
                             'name': name, 'price': price, 'quantity': quantity,
                             'key': key})

        if unknown:
            self._send(400, {'ok': False, 'reason': 'unknown_items', 'items': unknown})
            return
        if gone:
            # Цена могла уйти, пока корзина лежала: продавать по старой нельзя.
            self._send(409, {'ok': False, 'reason': 'out_of_stock', 'items': gone,
                             'message': 'Эти позиции сейчас не в наличии, '
                                        'цена изменилась или снята'})
            return

        number = _order_number()
        # Сотруднику важно видеть, откуда пришла заявка: отвечать он будет по-разному.
        source = {'bot': 'из бота', 'app': 'из приложения'}.get(
            str(data.get('channel') or ''), 'с сайта')
        customer = _telegram_user(str(data.get('tg_init_data') or ''))
        name = str(data.get('name') or '').strip()
        telegram = str(data.get('telegram') or '').strip()
        if customer:
            _remember_customer(customer)
            source = 'из витрины Telegram'
            name = name or ' '.join(
                x for x in (customer.get('first_name'), customer.get('last_name')) if x)
            telegram = (f"@{customer['username']}" if customer.get('username')
                        else f"ID {customer['id']}")
        order = {
            'order_id': number,
            'source': source,
            # По нему человек увидит свои заказы в боте.
            'telegram_id': customer['id'] if customer else None,
            'name': name,
            'phone': phone,
            'telegram': telegram,
            'delivery_method': str(data.get('delivery_method') or '').strip(),
            'delivery_address': str(data.get('delivery_address') or '').strip(),
            'customer_comment': str(data.get('comment') or '').strip(),
            'items': resolved,
        }
        _remember(number, order)
        try:
            _forward(order)
        except (HTTPError, URLError, OSError) as error:
            print(f'Заявка {number} не ушла сотрудникам: '
                  f'{type(error).__name__}: {error}', flush=True)
            self._send(502, {'ok': False, 'reason': 'not_delivered', 'order_id': number,
                             'message': 'Заявка сохранена, но не доставлена. '
                                        'Позвоните нам, пожалуйста.'})
            return

        total = sum(x['price'] * x['quantity'] for x in resolved)
        if customer:
            _notify_customer(customer['id'],
                             f"✅ <b>Заказ №{number} принят</b>\n\n"
                             f"Итого: {total:,} ₽\n".replace(',', ' ') +
                             "Менеджер свяжется с вами, подтвердит наличие и "
                             "окончательную сумму. Оплата при получении, наличными.")
        self._send(200, {'ok': True, 'order_id': number, 'total': total,
                         'items': len(resolved),
                         'message': 'Заявка принята. Цены предварительные, '
                                    'менеджер подтвердит наличие и итог.'})

    def account_profile(self):
        """Профиль покупателя: кто он, телефон, адреса, что искал."""
        try:
            length = int(self.headers.get('Content-Length', '0'))
            data = json.loads(self.rfile.read(length)) if 0 < length <= 8192 else {}
        except (ValueError, TypeError):
            data = {}
        customer = _telegram_user(str(data.get('tg_init_data') or ''))
        if not customer:
            self._send(401, {'ok': False, 'reason': 'no_identity'})
            return
        try:
            _remember_customer(customer)
            account = (_save_account(customer['id'], data)
                       if data.get('save') else _account(customer['id']))
        except sqlite3.Error as error:
            print(f'Профиль не прочитан: {error}', flush=True)
            self._send(502, {'ok': False, 'reason': 'internal'})
            return
        self._send(200, {'ok': True, 'account': account})

    def own_orders(self):
        """Заказы того, кто спрашивает. Подпись Telegram — единственное основание."""
        try:
            length = int(self.headers.get('Content-Length', '0'))
            data = json.loads(self.rfile.read(length)) if 0 < length <= 8192 else {}
        except (ValueError, TypeError):
            data = {}
        customer = _telegram_user(str(data.get('tg_init_data') or ''))
        if not customer:
            self._send(403, {'ok': False, 'reason': 'unknown_customer'})
            return
        mine = []
        try:
            with sqlite3.connect(f'file:{JOURNAL}?mode=ro', uri=True, timeout=5) as db:
                rows = db.execute('SELECT number, created_at, payload FROM orders '
                                  'WHERE payload IS NOT NULL '
                                  'ORDER BY number DESC LIMIT 400').fetchall()
        except sqlite3.Error:
            rows = []
        for number, created_at, payload in rows:
            try:
                order = json.loads(payload)
            except (ValueError, TypeError):
                continue
            if order.get('telegram_id') != customer['id']:
                continue
            items = order.get('items', [])
            mine.append({
                'number': number, 'at': created_at,
                'total': sum(int(x.get('price', 0)) * int(x.get('quantity', 1)) for x in items),
                'items': [{'name': x.get('name'), 'quantity': x.get('quantity'),
                           'price': x.get('price')} for x in items],
            })
            if len(mine) >= 20:
                break
        self._send(200, {'ok': True, 'orders': mine,
                         'customer': {'id': customer['id'],
                                      'name': ' '.join(x for x in (customer.get('first_name'),
                                                                   customer.get('last_name')) if x),
                                      'username': customer.get('username') or ''}})

    def remember_search(self):
        """Что люди ищут. По этим словам видно, чего в ассортименте не хватает."""
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length <= 0 or length > 4096:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            query = str(data.get('query') or '').strip()[:100]
            if len(query) < 3:
                raise ValueError
        except (ValueError, TypeError):
            self._send(400, {'ok': False})
            return
        customer = _telegram_user(str(data.get('tg_init_data') or ''))
        try:
            JOURNAL.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(JOURNAL, timeout=5) as db:
                db.execute('CREATE TABLE IF NOT EXISTS searches ('
                           'id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, '
                           'query TEXT NOT NULL, lang TEXT, telegram_id INTEGER)')
                db.execute('INSERT INTO searches (at, query, lang, telegram_id) '
                           'VALUES (?, ?, ?, ?)',
                           (_now().isoformat(timespec='seconds'), query,
                            str(data.get('lang') or '')[:5],
                            customer['id'] if customer else None))
                db.commit()
        except sqlite3.Error as error:
            print(f'Поиск не записан: {error}', flush=True)
        self._send(200, {'ok': True})

    def log_message(self, format, *args):
        pass


if __name__ == '__main__':
    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    if customer_window_open(_now()):
        threading.Thread(target=_refresh_prices, daemon=True).start()
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()

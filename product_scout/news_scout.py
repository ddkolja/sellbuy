"""Independent, opt-in technology news watch for Veranda; no seller or request chats."""
from __future__ import annotations

import argparse
import asyncio
import html
import json
import os
import re
import sqlite3
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from telethon import TelegramClient

from scout import load_env, send_avitka
from market_stats import Offer, MOSCOW, fresh_offers, stats_footer

SOURCES_PATH = Path('/opt/veranda-product-scout/sources.json')
STATE_PATH = Path('/var/lib/veranda-product-scout/news-state.json')
SESSION_PATH = Path('/root/sellbuybot/sessions/user_5740007734.session')

# Explicit device names and families sold by Veranda. General company news is not a product idea.
MODEL_PATTERNS = (
    ('MacBook Pro M6', r'\bMacBook\s+Pro\b.{0,18}\bM6\b|\bM6\b.{0,18}\bMacBook\s+Pro\b'),
    ('MacBook Air M6', r'\bMacBook\s+Air\b.{0,18}\bM6\b|\bM6\b.{0,18}\bMacBook\s+Air\b'),
    ('iPhone Duo', r'\biPhone\s+Duo\b'),
    ('iPhone 18 Pro Max', r'\biPhone\s+18\s+Pro\s+Max\b'),
    ('iPhone 18 Pro', r'\biPhone\s+18\s+Pro\b(?!\s+Max)'),
    ('AirPods 5', r'\bAirPods\s+5\b'),
    ('AirPods Pro 3', r'\bAirPods\s+Pro\s+3\b'),
    ('Apple Watch Ultra 4', r'\b(?:Apple\s+)?Watch\s+Ultra\s+4\b'),
    ('DJI Mic Mini 2', r'\bDJI\s+Mic\s+Mini\s+2\b'),
    ('GoPro Hero 14', r'\bGoPro\s+Hero\s+14\b'),
    ('HUAWEI MateBook Fold S', r'\b(?:HUAWEI\s+)?MateBook\s+Fold\s+S\b'),
)
MODEL_EXTRACTORS = (
    (re.compile(r'\b(?:Samsung\s+)?Galaxy\s+S(\d{2})\s*(Ultra|Plus|\+)?\b', re.I),
     lambda m: f'Galaxy S{m.group(1)}' + (f' {m.group(2)}' if m.group(2) else '')),
    (re.compile(r'\b(?:Samsung\s+)?Galaxy\s+Z\s+(Fold|Flip)\s*(\d{1,2})\b', re.I),
     lambda m: f'Galaxy Z {m.group(1).title()}{m.group(2)}'),
    (re.compile(r'\b(?:Google\s+)?Pixel\s+(\d{1,2})\s*(Pro\s*XL|Pro|a)?\b', re.I),
     lambda m: f'Pixel {m.group(1)}' + (f' {m.group(2)}' if m.group(2) else '')),
    (re.compile(r'\b(?:DJI\s+)?(Osmo\s+Pocket|Mic|Mavic|Mini)\s*(\d{1,2})\b', re.I),
     lambda m: f'DJI {m.group(1).title()} {m.group(2)}'),
    (re.compile(r'\bGoPro\s+Hero\s*(\d{1,2})\b', re.I),
     lambda m: f'GoPro Hero {m.group(1)}'),
    (re.compile(r'\bЯндекс\s+Станци[яиюей]\s+(Мини|Макс|Миди|Лайт)\s*(\d{1,2})\b', re.I),
     lambda m: f'Яндекс Станция {m.group(1).title()} {m.group(2)}'),
)
VERIFIED_NEWS = {
    'MacBook Pro M6': (
        'Apple представила 14-дюймовый MacBook Pro с M6: до 24 часов работы, Wi-Fi 7. Продажи стартуют 6 ноября.',
        'https://www.apple.com/newsroom/2026/10/apple-introduces-the-new-14-inch-macbook-pro-with-m6/',
        date(2026, 11, 6),
    ),
}
LAUNCH_RE = re.compile(r'анонсир|представил[аи]?|выпустил[аи]?|вышел|вышла|начал[аи]?\s+прода|старт(?:овали|уют)?\s+продаж|запустил[аи]?|обновлени[еяи]', re.I)
EXCLUDE_RE = re.compile(r'фильм|кино|сериал|трейлер|дюна|подписк|проморолик|реклам|промокод|подарочн|скидк|розыгрыш|видеообзор|краш.?тест|слух|инсайд|утечк|ожидает|может\s+выйти|предполож', re.I)


def news_model(body: str) -> str | None:
    text = re.sub(r'\s+', ' ', body)
    if not text or EXCLUDE_RE.search(text) or not LAUNCH_RE.search(text):
        return None
    found = {name for name, pattern in MODEL_PATTERNS if re.search(pattern, text, re.I)}
    for pattern, normalize in MODEL_EXTRACTORS:
        match = pattern.search(text)
        if match:
            found.add(normalize(match))
    # Static and extracted spellings of a model may overlap.
    if len(found) > 1 and any(name.lower().replace(' ', '') == other.lower().replace(' ', '')
                              for name in found for other in found if name != other):
        found = {sorted(found, key=len)[0]}
    return next(iter(found)) if len(found) == 1 else None


def load_news_sources(path: Path = SOURCES_PATH) -> list[dict]:
    data = json.loads(path.read_text())
    sellers = {int(item['id']) for item in data['seller_groups']}
    news = [item for item in data['news_channels'] if item.get('enabled', True)]
    ids = [int(item['id']) for item in news]
    if len(ids) != len(set(ids)) or sellers.intersection(ids):
        raise ValueError('News and seller source lists must be separate')
    if any(not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{4,31}', item['username']) for item in news):
        raise ValueError('News sources require public channel usernames')
    return news


async def collect(sources: list[dict], state: dict, api_id: int, api_hash: str) -> tuple[list[dict], dict, dict]:
    fd, session = tempfile.mkstemp(prefix='veranda_news_', suffix='.session')
    os.close(fd)
    src = sqlite3.connect(f'file:{SESSION_PATH}?mode=ro', uri=True)
    dst = sqlite3.connect(session)
    src.backup(dst)
    src.close(); dst.close()
    client = TelegramClient(session, api_id, api_hash)
    candidates = []
    new_state = dict(state)
    stats = {'news_sources': [], 'readable': 0, 'posts': 0, 'candidates': 0, 'errors': []}
    cutoff = datetime.now(timezone.utc) - timedelta(hours=30)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            raise RuntimeError('Telegram session is not authorized')
        for item in sources:
            username = item['username']
            try:
                entity = await client.get_entity(username)
                if not getattr(entity, 'broadcast', False) or entity.id != abs(int(item['id'])) % 10**10:
                    raise ValueError('Configured source is not the expected broadcast channel')
                stats['news_sources'].append(username)
                previous = int(state.get(username, 0))
                newest = previous
                async for msg in client.iter_messages(entity, limit=100, min_id=previous):
                    newest = max(newest, msg.id)
                    if msg.date < cutoff:
                        break
                    stats['posts'] += 1
                    model = news_model(msg.message or '')
                    if model:
                        candidates.append({'model': model, 'username': username, 'id': msg.id,
                                           'url': f'https://t.me/{username}/{msg.id}',
                                           'date': msg.date,
                                           'excerpt': (msg.message or '').splitlines()[0][:180]})
                stats['readable'] += 1
                if newest:
                    new_state[username] = newest
            except Exception as exc:
                stats['errors'].append(f'{username}: {type(exc).__name__}: {str(exc)[:100]}')
        stats['candidates'] = len(candidates)
        return candidates, new_state, stats
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try: os.unlink(session + suffix)
            except FileNotFoundError: pass


def select_news(candidates: list[dict], reported: set[str]) -> list[tuple[str, list[dict]]]:
    grouped = defaultdict(list)
    for item in candidates:
        grouped[item['model']].append(item)
    # These channels were explicitly selected for news. Requiring both to cover the
    # same device silently discarded almost every relevant launch.
    return [(model, posts) for model, posts in grouped.items()
            if model not in reported]


def render_news_alert(model: str, posts: list[dict], offers: list[Offer],
                      now: datetime | None = None) -> str:
    now = now or datetime.now(MOSCOW)
    verified = VERIFIED_NEWS.get(model)
    headline = verified[0] if verified else posts[0].get('excerpt', model)
    links = [f'<a href="{verified[1]}">Apple</a>'] if verified else []
    links += [f'<a href="{p["url"]}">{html.escape(p["username"])}</a>' for p in posts[:2]]
    post_type = ('Анонс' if verified and now.astimezone(MOSCOW).date() < verified[2] else
                 'Товар на рынке' if offers else 'Новость')
    return (f'<b>{post_type} · {html.escape(model)}</b>\n'
            f'{html.escape(headline)}\n' + ' · '.join(links) + '\n\n' + stats_footer(offers, now))


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    import sys
    sys.path.insert(0, '/root/sellbuybot')
    from config import API_ID, API_HASH
    state = json.loads(STATE_PATH.read_text()) if STATE_PATH.exists() else {}
    sources = load_news_sources()
    candidates, new_state, stats = await collect(sources, state, API_ID, API_HASH)
    selected = select_news(candidates, set(state.get('_reported_models', [])))
    reported = set(state.get('_reported_models', []))
    watched = reported | {model for model, _ in selected}
    offers_by_model = {model: fresh_offers(model) for model in watched}
    notified_available = set(state.get('_availability_notified', []))
    today_moscow = datetime.now(MOSCOW).date()
    newly_available = [model for model in sorted(reported)
                       if offers_by_model[model] and model not in notified_available
                       and (model not in VERIFIED_NEWS or today_moscow >= VERIFIED_NEWS[model][2])]
    print(json.dumps({**stats, 'selected': [model for model, _ in selected],
                      'fresh_offers': {model: len(offers) for model, offers in offers_by_model.items()},
                      'newly_available': newly_available}, ensure_ascii=False))
    if args.dry_run:
        return
    if selected or newly_available:
        sections = []
        for model, posts in selected[:2]:
            sections.append(render_news_alert(model, posts, offers_by_model[model]))
        for model in newly_available[:2]:
            sections.append(f'<b>Товар на рынке · {html.escape(model)}</b>\n'
                            f'Появился в свежих прайсах.\n\n{stats_footer(offers_by_model[model])}')
        env = load_env(Path('/home/ubuntu/crm/.env'))
        send_avitka(env['TELEGRAM_TOKEN'], int(env['TELEGRAM_CHAT_ID']), '\n\n'.join(sections))
    new_state['_reported_models'] = sorted(set(state.get('_reported_models', [])) | {model for model, _ in selected})
    new_state['_availability_notified'] = sorted(notified_available | set(newly_available) |
                                                {model for model, _ in selected if offers_by_model[model]
                                                 and (model not in VERIFIED_NEWS or today_moscow >= VERIFIED_NEWS[model][2])})
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp = STATE_PATH.with_suffix('.tmp')
    temp.write_text(json.dumps(new_state, ensure_ascii=False))
    temp.replace(STATE_PATH)


if __name__ == '__main__':
    asyncio.run(main())

"""Read supplier Telegram groups and send evidence-based post ideas to Avitka.

This is a separate, read-only Telegram client. It never posts to supplier groups,
changes the price catalogue, or publishes marketing posts.
"""
from __future__ import annotations

import asyncio
import html
import json
import os
import re
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from telethon import TelegramClient
from market_stats import Offer, fresh_offers, stats_footer


TARGET_GROUP = -1001826611558  # M.S.; user-provided t.me/c/1826611558/1382
OWN_CHANNEL = -1003263387081  # @veranda_by_shop — compare recommendations with posts already published
CATALOG_PATH = Path('/opt/veranda-shop/private/veranda-catalog.json')
MODEL_PATTERNS = (
    ('Dyson Corrale CoolShine', r'dyson\s+corrale\s+cool\s*shine'),
    ('JBL PartyBox 330', r'jbl\s+partybox\s+330'),
    ('DJI Mic Mini 2', r'dji\s+mic\s+mini\s+2(?!s)'),
    ('Apple Watch Ultra 4', r'(?:apple\s+)?watch\s+ultra\s+4'),
    ('Nintendo Switch 2', r'nintendo\s+switch\s+2'),
    ('iPad mini A17 Pro', r'ipad\s+mini\s+a17\s*pro'),
    ('Marshall Emberton III', r'marshall\s+emberton\s+(?:iii|3)\b'),
    ('Dyson V15 Detect', r'dyson\s+v15\s+detect'),
    ('Dyson Airwrap', r'dyson\s+airwrap'),
    ('Dyson Supersonic', r'dyson\s+supersonic'),
    ('iPhone Duo', r'iphone\s+duo'),
    ('iPhone 18 Pro Max', r'iphone\s+18\s+pro\s+max'),
    ('iPhone 18 Pro', r'iphone\s+18\s+pro(?!\s+max)'),
    ('iPhone 17 Pro Max', r'iphone\s+17\s+pro\s+max'),
    ('AirPods Max 2', r'airpods\s+max\s+2'),
    ('AirPods 5', r'airpods\s+5\b(?!\s+(?:pro|max))'),
    ('Benks Knight Air C1', r'benks\s+knight\s+air\s+c1'),
)


def model_mentions(body: str) -> set[str]:
    return {model for model, pattern in MODEL_PATTERNS if re.search(pattern, body, re.I)}


def catalog_has_mention(mention: str, models: set[str]) -> bool:
    """A generic channel post is covered when an exact retail variant exists."""
    families = {
        'Dyson V15 Detect': 'Dyson V15 Detect ',
        'Dyson Airwrap': 'Dyson Airwrap ',
        'Dyson Supersonic': 'Dyson Supersonic ',
    }
    prefix = families.get(mention)
    return mention in models or bool(prefix and any(model.startswith(prefix) for model in models))


def load_catalog_models(path: Path = CATALOG_PATH) -> set[str]:
    """Fail closed if the catalogue is unavailable instead of reporting every post missing."""
    catalog = json.loads(path.read_text())
    models = catalog['models']
    if not isinstance(models, list) or not models:
        raise ValueError(f'Catalogue is empty or invalid: {path}')
    return {item['model'] for item in models}
ACCESSORY_GROUPS = {
    -1001698787631, -1001866960846, -1001745576526,
    -1001197587058, -1002420121778, -1001239016379,
    -1002067861814, -1001387478588, -1002135929019,
    -1003673233240, -1001679543495,
}
OTHER_PRODUCT_GROUPS = {
    -1003913817706,  # Best Buy
    -1001575499454,  # MobileCity Store
    -1001827267880,  # KLICKNET
    -1001736125774,  # PhoneMix
    -1001839030829,  # Mobile-center A80
    -1001939532819,  # i-Lavka
    -1002234296443,  # Jupiter wholesale
    -1002100858423,  # Sined_store
    -1001291236326,  # BSA Store
    -1002516370524,  # Ништяки
    -1002785439206,  # VilTech
    -1002921078020,  # The Deal Boss
    -1003818617703,  # K1_006A
    -1001561197447,  # BIGBAG OPT PRICE
}
PRODUCT_RE = re.compile(
    r"iphone|ipad|macbook|airpods|apple watch|dyson|samsung|galaxy|"
    r"pixel|gopro|dji|mavic|osmo|garmin|яндекс станци|алис[аы]|"
    r"чехол|чехлы|чехла|case|magsafe|pitaka|uag|momax|joyroom|"
    r"наушник|колонк|ремешок|ремешки|powerbank|зарядк|кабел|"
    r"аксессуар|смартфон|телефон|планшет|ноутбук", re.I
)
AVAILABILITY_RE = re.compile(r"в наличии|наличие|поступил|поступлен|на складе", re.I)
CASE_RE = re.compile(r"чехол|чехлы|чехла|case|pitaka|uag|rimowa|magsafe", re.I)
MODEL_RE = re.compile(r"\b(?:iphone|galaxy|pixel|ipad|airpods|macbook|dyson|dji|gopro|watch)\s*[a-z0-9]{1,8}|\b[A-Z]{1,4}\d{2,4}[A-Z]?\b", re.I)

# A seller calling an old phone "new" is not a product launch. Only manufacturer-
# confirmed models with a recent retail release can generate a new-product idea.
RECENT_RELEASES = {
    'iPhone 18 Pro': (date(2026, 9, 18), 'https://www.apple.com/newsroom/2026/09/apple-debuts-iphone-18-pro-and-iphone-18-pro-max/'),
    'iPhone 18 Pro Max': (date(2026, 9, 18), 'https://www.apple.com/newsroom/2026/09/apple-debuts-iphone-18-pro-and-iphone-18-pro-max/'),
    'iPhone Duo': (date(2026, 10, 23), 'https://www.apple.com/newsroom/2026/09/apple-unveils-iphone-duo/'),
    'Apple Watch Ultra 4': (date(2026, 9, 18), 'https://www.apple.com/newsroom/2026/09/apple-unveils-apple-watch-ultra-4/'),
    'AirPods 5': (date(2026, 9, 18), 'https://www.apple.com/newsroom/2026/09/get-ready-to-experience-iphone-18-pro-the-new-apple-watch-lineup-and-airpods-5/'),
}
NEW_PRODUCT_WINDOW_DAYS = 45


def is_recent_release(model: str, today: date) -> bool:
    release = RECENT_RELEASES.get(model)
    return bool(release and 0 <= (today - release[0]).days <= NEW_PRODUCT_WINDOW_DAYS)


@dataclass(frozen=True)
class Idea:
    chat_id: int
    message_id: int
    source: str
    text: str
    date: datetime
    score: int
    is_case: bool

    @property
    def link(self) -> str:
        return f"https://t.me/c/{str(self.chat_id).removeprefix('-100')}/{self.message_id}"


SOURCES_PATH = Path('/opt/veranda-product-scout/sources.json')


def load_seller_ids(path: Path = SOURCES_PATH) -> set[int]:
    """Notifications use a reviewed seller allowlist, never parser/customer chats."""
    data = json.loads(path.read_text())
    return {int(item['id']) for item in data['seller_groups'] if item.get('enabled', True)}


def source_is_product(chat_id: int, title: str, seller_ids: set[int]) -> bool:
    return chat_id in seller_ids


def score_message(text: str, chat_id: int) -> int:
    body = re.sub(r"\s+", " ", text).strip()
    # Своё сообщество ведём сами: там посты длиннее и со списками.
    own = chat_id == TARGET_GROUP
    max_len = 2500 if own else 600
    max_lines = 40 if own else 8
    if (len(body) < 18 or len(body) > max_len or text.count('\n') > max_lines
            or not PRODUCT_RE.search(body)):
        return 0
    score = 1
    if AVAILABILITY_RE.search(body): score += 2
    if MODEL_RE.search(body): score += 3
    if CASE_RE.search(body): score += 2
    if chat_id == TARGET_GROUP: score += 5
    if len(body) > 1200: score -= 3  # bulk price lists make poor post prompts
    if body.count("\n") > 35: score -= 3
    return max(score, 0)


def select_ideas(ideas: list[Idea], published: set[str] | None = None,
                 limit: int = 2, today: date | None = None) -> list[Idea]:
    ordered = sorted(ideas, key=lambda i: (i.score, i.date), reverse=True)
    chosen: list[Idea] = []
    seen_models: set[str] = set()
    seen_texts: set[str] = set()
    published = published or set()
    today = today or datetime.now(timezone(timedelta(hours=3))).date()
    for idea in ordered:
        models = model_mentions(idea.text[:220]) - published
        fingerprint = re.sub(r"\W+", "", idea.text.lower())[:240]
        if (idea.score < 6 or len(models) != 1 or models & seen_models
                or fingerprint in seen_texts or idea.is_case or CASE_RE.search(idea.text)
                or not AVAILABILITY_RE.search(idea.text)
                or not is_recent_release(next(iter(models)), today)):
            continue
        chosen.append(idea)
        seen_models.update(models)
        seen_texts.add(fingerprint)
        if len(chosen) >= limit:
            break
    return chosen


def render_idea(idea: Idea, offers: list[Offer] | None = None) -> str:
    model = next(iter(sorted(model_mentions(idea.text[:220]))), 'Устройство')
    official = RECENT_RELEASES[model][1]
    offers = offers or []
    post_type = 'Товар на рынке' if offers else 'Новость'
    return (
        f"<b>{post_type} · {html.escape(model)}</b>\n"
        f"<a href=\"{official}\">Анонс производителя</a> · "
        f"<a href=\"{idea.link}\">Источник: {html.escape(idea.source)}</a>\n\n"
        f"{stats_footer(offers)}"
    )


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if not line or line.lstrip().startswith('#') or '=' not in line: continue
        key, value = line.split('=', 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def send_avitka(token: str, chat_id: int, message: str) -> None:
    body = urlencode({"chat_id": chat_id, "text": message, "parse_mode": "HTML", "disable_web_page_preview": "true"}).encode()
    request = Request(f"https://api.telegram.org/bot{token}/sendMessage", data=body)
    with urlopen(request, timeout=25) as response:
        result = json.load(response)
    if not result.get("ok"):
        raise RuntimeError("Avitka rejected message")


async def collect(session_path: Path, api_id: int, api_hash: str, state: dict, source_ids: set[int]) -> tuple[list[Idea], dict, dict, list[tuple[int, str]]]:
    # SQLite backup provides a consistent snapshot without touching the live bot's session.
    handle, tmp_name = tempfile.mkstemp(prefix="veranda_scout_", suffix=".session")
    os.close(handle)
    source = sqlite3.connect(f"file:{session_path}?mode=ro", uri=True)
    target = sqlite3.connect(tmp_name)
    source.backup(target)
    source.close(); target.close()
    client = TelegramClient(tmp_name, api_id, api_hash)
    ideas: list[Idea] = []
    own_posts: list[tuple[int, str]] = []
    stats = {"sources": 0, "readable": 0, "errors": [], "messages": 0}
    last_run = state.get('_last_run')
    cutoff = datetime.fromisoformat(last_run) if last_run else datetime.now(timezone.utc) - timedelta(hours=27)
    cutoff = max(cutoff - timedelta(minutes=10), datetime.now(timezone.utc) - timedelta(hours=36))
    new_state = dict(state)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            raise RuntimeError("Parser Telegram session is not authorized")
        dialogs = await client.get_dialogs(limit=None)
        for dialog in dialogs:
            if not (dialog.is_group or dialog.is_channel): continue
            if dialog.id == OWN_CHANNEL:
                async for msg in client.iter_messages(dialog.entity, limit=120):
                    if msg.message:
                        own_posts.append((msg.id, msg.message))
                continue
            if not source_is_product(dialog.id, dialog.name, source_ids): continue
            stats["sources"] += 1
            previous = int(state.get(str(dialog.id), 0))
            newest = previous
            try:
                async for msg in client.iter_messages(dialog.entity, limit=200, min_id=previous):
                    newest = max(newest, msg.id)
                    if msg.date < cutoff: break
                    body = msg.message or ''
                    score = score_message(body, dialog.id)
                    stats["messages"] += 1
                    stats.setdefault("scores", {})
                    stats["scores"][str(score)] = stats["scores"].get(str(score), 0) + 1
                    if dialog.id == TARGET_GROUP:
                        stats.setdefault("own", {"messages": 0, "scored": 0, "samples": []})
                        stats["own"]["messages"] += 1
                        if score:
                            stats["own"]["scored"] += 1
                        if len(stats["own"]["samples"]) < 4:
                            stats["own"]["samples"].append(
                                {"score": score, "len": len(body),
                                 "lines": body.count("\n"), "text": body[:90]})
                    # Порог 5 достижим только с бонусом своего сообщества, а оно
                    # постит не каждый день. Из групп поставщиков потолок — 4.
                    if score >= 4:
                        ideas.append(Idea(dialog.id, msg.id, dialog.name, body, msg.date, score, bool(CASE_RE.search(body) or dialog.id in ACCESSORY_GROUPS)))
                stats["readable"] += 1
                if newest: new_state[str(dialog.id)] = newest
            except Exception as exc:
                stats["errors"].append(f"{dialog.id}: {type(exc).__name__}")
        stats['community_posts'] = len(own_posts)
        return ideas, new_state, stats, own_posts
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try: os.unlink(tmp_name + suffix)
            except FileNotFoundError: pass


async def main() -> None:
    import argparse
    import sys
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    sys.path.insert(0, '/root/sellbuybot')
    from config import API_ID, API_HASH
    state_path = Path('/var/lib/veranda-product-scout/state.json')
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    ideas, new_state, stats, own_posts = await collect(
        Path('/root/sellbuybot/sessions/user_5740007734.session'),
        API_ID, API_HASH, state, load_seller_ids(),
    )
    published = set().union(*(model_mentions(body) for _, body in own_posts)) if own_posts else set()
    selected = select_ideas(ideas, published)
    selected_offers = {model: fresh_offers(model)
                       for idea in selected for model in model_mentions(idea.text[:220])}
    available_models = load_catalog_models()
    missing = [(model, msg_id) for msg_id, body in own_posts
               for model in model_mentions(body) if not catalog_has_mention(model, available_models)]
    reported = set(state.get('_reported_missing_models', []))
    current_missing = {model for model, _ in missing}
    resolved = sorted(reported - current_missing)
    new_missing = []
    seen_missing = set(reported)
    for model, msg_id in missing:
        if model not in seen_missing:
            new_missing.append((model, msg_id))
            seen_missing.add(model)
        if len(new_missing) == 8:
            break
    print(json.dumps({**stats, 'candidates': len(ideas), 'selected': [i.link for i in selected],
                      'community_missing': new_missing, 'community_resolved': resolved}, ensure_ascii=False))
    if args.dry_run:
        for idea in selected:
            model = next(iter(model_mentions(idea.text[:220])))
            print(render_idea(idea, selected_offers[model]))
        return
    if selected or new_missing or resolved:
        env = load_env(Path('/home/ubuntu/crm/.env'))
        sections = []
        if new_missing:
            lines = [f"• {html.escape(model)} — <a href=\"https://t.me/veranda_by_shop/{msg_id}\">пост #{msg_id}</a>"
                     for model, msg_id in new_missing]
            sections.append("🔎 <b>В сообществе есть пост, а в каталоге нет модели</b>\n" + "\n".join(lines)
                            + "\nНужны точные варианты и проверка наличия; цену из старого поста не переносить.")
        if resolved:
            sections.append("✅ <b>Модели из сообщества добавлены в каталог</b>\n"
                            + "\n".join(f"• {html.escape(model)}" for model in resolved)
                            + "\nЦену показываем только по свежему прайсу.")
        if selected:
            sections.append("💡 <b>Темы, которых ещё нет в сообществе</b>\n\n"
                            + "\n\n".join(render_idea(i, selected_offers[next(iter(model_mentions(i.text[:220])))])
                                          for i in selected))
        text = "\n\n".join(sections)
        if len(text) > 3900: text = text[:3900].rsplit('\n\n', 1)[0]
        send_avitka(env['TELEGRAM_TOKEN'], int(env['TELEGRAM_CHAT_ID']), text)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    new_state['_last_run'] = datetime.now(timezone.utc).isoformat()
    new_state['_reported_missing_models'] = sorted(current_missing)
    tmp_state = state_path.with_suffix('.tmp')
    tmp_state.write_text(json.dumps(new_state, ensure_ascii=False))
    tmp_state.replace(state_path)


if __name__ == '__main__':
    asyncio.run(main())

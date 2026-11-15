"""Exact third-party case assortment from reviewed seller Excel sheets."""
import json
import re
import time
from pathlib import Path

CASE_FILE = Path(__file__).with_name('case_catalog.json')
_CACHE = (0.0, {})
_PRICE_CACHE = (0.0, {})


def _device(name: str) -> str:
    iphone = re.search(r'(?i)\b(?:iPhone|IP|IPH)\s*(\d{2})(?:\s*/\s*(\d{2}))?\s*(Pro\s*Max|Pro|Plus|Max|Mini|Air)?\b', name)
    if iphone:
        number = iphone.group(1) + ('/' + iphone.group(2) if iphone.group(2) else '')
        suffix = ' ' + re.sub(r'\s+', ' ', iphone.group(3)).title() if iphone.group(3) else ''
        return 'iPhone ' + number + suffix
    ipad = re.search(r'(?i)\biPad\s+(Air|Pro|mini|\d+)(?:\s+(\d{1,2})(?:["”]|\s|\b))?', name)
    if ipad:
        return 'iPad ' + ipad.group(1).title() + (' ' + ipad.group(2) if ipad.group(2) else '')
    galaxy = re.search(r'(?i)\b(?:Samsung\s*)?(?:Galaxy\s*)?([SAZ]\d{1,2})(?:\s*(Ultra|Plus|FE))?\b', name)
    if galaxy:
        return 'Galaxy ' + galaxy.group(1).upper() + (' ' + galaxy.group(2).title() if galaxy.group(2) else '')
    airpods = re.search(r'(?i)\bAirPods\s+(Pro/Pro\s*\d+|Pro\s*\d+|Pro|Max\s*\d+|Max|\d+)', name)
    if airpods:
        return 'AirPods ' + re.sub(r'\s+', ' ', airpods.group(1)).title()
    return 'Другие устройства'


def _catalog():
    global _CACHE
    if time.monotonic() - _CACHE[0] < 60:
        return _CACHE[1]
    data = json.loads(CASE_FILE.read_text(encoding='utf-8')) if CASE_FILE.exists() else {'groups': []}
    groups = {(g['brand'], g['model']): [v['name'] for v in g['variants']]
              for g in data.get('groups', [])} if data.get('source_chat_id') == -1001751022775 else {}
    _CACHE = (time.monotonic(), groups)
    return groups


def case_groups() -> list[tuple[str, str, str]]:
    return [('Чехлы', brand, model) for brand, model in _catalog()]


def case_variants(brand: str, model: str) -> list[str]:
    return _catalog().get((brand, model), [])


def case_price(brand: str, model: str, variant: str) -> int | None:
    """Price from the latest workbook for this family, until its replacement."""
    global _PRICE_CACHE
    if time.monotonic() - _PRICE_CACHE[0] >= 60:
        data = json.loads(CASE_FILE.read_text(encoding='utf-8')) if CASE_FILE.exists() else {}
        prices = {}
        if data.get('source_chat_id') == -1001751022775 and data.get('valid_until_new_file'):
            for group in data.get('groups', []):
                for item in group.get('variants', []):
                    amount = item.get('price')
                    if isinstance(amount, int) and amount > 0:
                        prices[(group['brand'], group['model'], item['name'])] = amount
        _PRICE_CACHE = (time.monotonic(), prices)
    return _PRICE_CACHE[1].get((brand, model, variant))

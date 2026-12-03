"""Fetch color-exact Apple Store product images for supported launch models."""
import json
import re
from pathlib import Path
from urllib.parse import unquote

import requests

ROOT = Path(__file__).resolve().parents[1] / 'assets' / 'official'
ROOT.mkdir(parents=True, exist_ok=True)
PAGES = {
    'duo': 'https://www.apple.com/shop/buy-iphone/iphone-duo/7.6-inch-display-256gb-night-sky-unlocked',
    'pro': 'https://www.apple.com/shop/buy-iphone/iphone-18-pro/6.9-inch-display-256gb-burgundy-unlocked',
}
MODELS = {
    'iPhone Duo': ('iphone-duo-finish-select-', ['night-sky', 'star-white']),
    'iPhone 18 Pro': ('iphone-18-pro-finish-select-', ['black', 'silver', 'glacier', 'burgundy']),
    'iPhone 18 Pro Max': ('iphone-18-pro-max-finish-select-', ['black', 'silver', 'glacier', 'burgundy']),
}
PATTERN = re.compile(r'"srcSet":"(https://store\.storeimages\.cdn-apple\.com/[^\"]+)".{0,1000}?"imageName":"([^\"]+)"', re.S)
found = {}
for page in PAGES.values():
    response = requests.get(page, timeout=25, headers={'User-Agent': 'Mozilla/5.0'})
    response.raise_for_status()
    for url, image_name in PATTERN.findall(response.text):
        found.setdefault(image_name, url.replace('\\/', '/'))

mapping = {}
for model, (prefix, colors) in MODELS.items():
    mapping[model] = {}
    for color in colors:
        matches = [(name, url) for name, url in found.items()
                   if name == prefix + color + '-202609']
        if len(matches) != 1:
            raise RuntimeError(f'Expected one verified image for {model} {color}; got {len(matches)}')
        filename = (model.lower().replace(' ', '-') + '-' + color + '.png')
        path = ROOT / filename
        if not path.exists():
            r = requests.get(matches[0][1], timeout=30)
            r.raise_for_status()
            if not r.headers.get('Content-Type', '').startswith('image/') or len(r.content) < 10000:
                raise RuntimeError(f'Invalid image response for {model} {color}')
            path.write_bytes(r.content)
        mapping[model][color] = {'file': filename, 'source': matches[0][1]}
        print(model, color, len(path.read_bytes()))
(ROOT / 'mapping.json').write_text(json.dumps(mapping, ensure_ascii=False, indent=2))

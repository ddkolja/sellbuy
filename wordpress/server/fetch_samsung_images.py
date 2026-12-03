"""Import color-exact, real device photos found on Samsung's own product pages."""
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

root = Path('/opt/veranda-shop/images')
mapping_file = root / 'mapping.json'
mapping = json.loads(mapping_file.read_text())
models = {
    'Galaxy S26': 'galaxy-s26',
    'Galaxy S26 Plus': 'galaxy-s26-plus',
    'Galaxy S26 Ultra': 'galaxy-s26-ultra',
    'Z Fold 8': 'galaxy-z-fold8',
    'Z Flip 8': 'galaxy-z-flip8',
}
headers = {'User-Agent': 'Mozilla/5.0'}
for model, slug in models.items():
    page = ('https://www.samsung.com/uk/smartphones/galaxy-s26/'
            if model == 'Galaxy S26 Plus' else f'https://www.samsung.com/nz/smartphones/{slug}/')
    source = urllib.request.urlopen(urllib.request.Request(page, headers=headers), timeout=20).read().decode('utf-8', 'ignore')
    # Only color names present in the current supplier catalogue.
    palette = {
        'Galaxy S26': ('black', 'cobalt-violet', 'pink-gold', 'silver-shadow', 'sky-blue', 'white'),
        'Galaxy S26 Plus': ('black', 'cobalt-violet', 'pink-gold', 'sky-blue', 'white'),
        'Galaxy S26 Ultra': ('black', 'cobalt-violet', 'sky-blue', 'white'),
        'Z Fold 8': ('cream', 'graphite', 'lavender', 'pistachio'),
        'Z Flip 8': ('cream', 'graphite', 'mint', 'pink'),
    }
    colors = palette[model]
    for color in colors:
        if model == 'Galaxy S26 Plus':
            url = f'https://images.samsung.com/uk/smartphones/galaxy-s26/images/galaxy-s26-plus-features-colors-viewer-initial-{color}.jpg'
        else:
            url = f'https://images.samsung.com/nz/smartphones/{slug}/images/{slug}-features-colors-{color}.jpg'
        if url.replace('https:', '') not in source:
            print('SKIP', model, color, 'not on official page')
            continue
        filename = f'{slug}-{color}.jpg'
        try:
            response = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20)
            content = response.read()
            if not content.startswith(b'\xff\xd8\xff') or len(content) < 7000:
                raise ValueError('Invalid JPEG')
            (root / filename).write_bytes(content)
            mapping.setdefault(model, {})[color] = {
                'file': filename, 'source': url,
                'match': [color.replace('-', ' ').title()],
            }
            print('OK', model, color, len(content))
        except (urllib.error.HTTPError, urllib.error.URLError, ValueError) as exc:
            print('SKIP', model, color, str(exc))
mapping_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))

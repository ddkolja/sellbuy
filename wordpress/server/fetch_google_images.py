"""Use only Google Store images whose alt text names the exact model and finish."""
import html.parser
import json
import urllib.request
from pathlib import Path

root = Path('/opt/veranda-shop/images')
mapping_file = root / 'mapping.json'
mapping = json.loads(mapping_file.read_text())
targets = {
    'Google Pixel 11': ('pixel_11', ('Frost', 'Hibiscus', 'Pistachio')),
    'Google Pixel 11 Pro': ('pixel_11_pro', ('Canyon', 'Fog', 'Obsidian', 'Olive')),
    'Google Pixel 11 Pro Fold': ('pixel_11_pro_fold', ('Obsidian',)),
    'Google Pixel 10a': ('pixel_10a', ('Lavender',)),
}

class Images(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []
    def handle_starttag(self, tag, attrs):
        if tag == 'img':
            d = dict(attrs)
            self.images.append(d)

for model, (slug, colors) in targets.items():
    page = 'https://store.google.com/us/product/' + slug + '?hl=en-US'
    source = urllib.request.urlopen(urllib.request.Request(page, headers={'User-Agent': 'Mozilla/5.0'}), timeout=25).read().decode('utf-8', 'ignore')
    parser = Images()
    parser.feed(source)
    for color in colors:
        exact = [d for d in parser.images
                 if model in d.get('alt', '') and color in d.get('alt', '')
                 and ('person holding' in d.get('alt', '').lower()
                      or 'photo showcasing' in d.get('alt', '').lower())]
        if not exact:
            print('SKIP', model, color, 'no exact official image')
            continue
        item = max(exact, key=lambda d: int(d.get('width', '0') or '0'))
        url = item['src']
        response = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=25)
        image = response.read()
        if response.headers.get_content_type() != 'image/webp' or not image.startswith(b'RIFF') or len(image) < 20000:
            print('SKIP', model, color, 'invalid image')
            continue
        filename = model.lower().replace(' ', '-') + '-' + color.lower() + '.webp'
        (root / filename).write_bytes(image)
        mapping.setdefault(model, {})[color.lower()] = {
            'file': filename, 'source': url, 'match': [color],
        }
        print('OK', model, color, len(image))
mapping_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))

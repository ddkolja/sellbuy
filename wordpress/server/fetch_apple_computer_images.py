"""Fetch exact model/finish Apple product photos from Apple's store CDN."""
import json
import urllib.error
import urllib.request
from pathlib import Path

root = Path('/opt/veranda-shop/images')
mapping_file = root / 'mapping.json'
mapping = json.loads(mapping_file.read_text())
base = 'https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/'

items = []
for size in (11, 13):
    model = f'iPad Air {size} M4'
    for color, asset_color in [('Blue', 'blue'), ('Purple', 'purple'),
                               ('Space Gray', 'spacegray'), ('Starlight', 'starlight')]:
        for connection, asset_connection in [('Wi-Fi', 'wifi'), ('Cellular', 'cell')]:
            asset = f'ipad-air-select-{size}in-{asset_connection}-{asset_color}-202405'
            items.append((model, color, connection, asset))

for size in (11, 13):
    model = f'iPad Pro {size} M5'
    for color, asset_color in [('Silver', 'silver'), ('Space Black', 'spaceblack')]:
        for connection, asset_connection in [('Wi-Fi', 'wifi'), ('Cellular', 'wificell')]:
            items.append((model, color, connection,
                          f'ipad-pro-{size}-select-{asset_connection}-{asset_color}-202405'))

for size in (13, 15):
    model = f'MacBook Air {size} M5'
    for color, asset_color in [('Midnight', 'midnight'), ('Silver', 'silver'),
                               ('Sky Blue', 'skyblue'), ('Starlight', 'starlight')]:
        items.append((model, color, None, f'mba{size}-{asset_color}-select-202503'))

for color, asset_color in [('Silver', 'silver'), ('Space Black', 'spaceblack')]:
    items.append(('MacBook Pro 14 M5', color, None,
                  f'mbp14-{asset_color}-cto-hero-202410'))

items.append(('AirPods Pro 3', None, None, 'airpods-pro-3-hero-select-202509'))
for color in ('Blue', 'Midnight', 'Orange', 'Purple', 'Starlight'):
    items.append(('AirPods Max 2', color, None,
                  f'airpods-max-select-202409-{color.lower()}_FV1'))
items.append(('AirPods 5', None, 'ANC Wireless', 'airpods-5-wcc-select-202609_FV1'))
items.append(('AirPods 5', None, 'Charging Case', 'airpods-5-select-202609_FV1'))
items.append(('AirPods 5', None, 'Wireless', 'airpods-5-wcc-select-202609_FV1'))

for model, color, connection, asset in items:
    parts = [model.lower().replace(' ', '-'),
             (color or 'standard').lower().replace(' ', '-'),
             (connection or '').lower().replace('-', '').replace(' ', '')]
    filename = '-'.join(x for x in parts if x) + '.png'
    url = base + asset + '?wid=940&hei=1112&fmt=png-alpha'
    path = root / filename
    try:
        if not path.exists():
            response = urllib.request.urlopen(
                urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20)
            content = response.read()
            if response.headers.get_content_type() != 'image/png' or not content.startswith(b'\x89PNG\r\n\x1a\n') or len(content) < 20000:
                raise ValueError('Invalid image')
            path.write_bytes(content)
        key = '-'.join(x for x in [(color or 'standard').lower().replace(' ', '-'),
                                   (connection or '').lower().replace('-', '').replace(' ', '')] if x)
        mapping.setdefault(model, {})[key] = {
            'file': filename, 'source': url,
            'match': [x for x in (color, connection) if x],
        }
        print('OK', model, color or '', connection or '', path.stat().st_size)
    except (urllib.error.HTTPError, urllib.error.URLError, ValueError) as exc:
        print('SKIP', model, color or '', connection or '', str(exc))

mapping_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))

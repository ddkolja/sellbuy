"""Download color-exact Apple product photos for published iPhone models."""
import json
import urllib.request
from pathlib import Path

ROOT = Path('/opt/veranda-shop/images')
ROOT.mkdir(parents=True, exist_ok=True)
MAPPING = ROOT / 'mapping.json'
mapping = json.loads(MAPPING.read_text())

MODELS = {
    'iPhone 16': ('iphone-16-{color}-select-202409',
                  {'black': 'black', 'pink': 'pink', 'teal': 'teal',
                   'ultramarine': 'ultramarine', 'white': 'white'}),
    'iPhone 17': ('iphone-17-finish-select-{color}-202509',
                  {'black': 'black', 'lavender': 'lavender', 'mist-blue': 'mistblue',
                   'sage': 'sage', 'white': 'white'}),
    'iPhone 17 Pro': ('iphone-17-pro-finish-select-{color}-202509',
                      {'cosmic-orange': 'cosmicorange', 'deep-blue': 'deepblue',
                       'silver': 'silver'}),
    'iPhone 17 Pro Max': ('iphone-17-pro-max-finish-select-{color}-202509',
                          {'cosmic-orange': 'cosmicorange', 'deep-blue': 'deepblue',
                           'silver': 'silver'}),
    'iPhone 17e': ('iphone-17e-finish-select-{color}-202603',
                   {'black': 'black', 'soft-pink': 'softpink', 'white': 'white'}),
    'iPhone Air': ('iphone-air-finish-select-{color}-202509',
                   {'cloud-white': 'cloudwhite', 'light-gold': 'lightgold',
                    'sky-blue': 'skyblue', 'space-black': 'spaceblack'}),
}

for model, (pattern, colors) in MODELS.items():
    mapping.setdefault(model, {})
    for color, asset_color in colors.items():
        asset = pattern.format(color=asset_color)
        url = ('https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/'
               + asset + '?wid=940&hei=1112&fmt=png-alpha')
        filename = model.lower().replace(' ', '-') + '-' + color + '.png'
        path = ROOT / filename
        if not path.exists():
            request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(request, timeout=25) as response:
                content = response.read()
                if response.headers.get_content_type() != 'image/png' or not content.startswith(b'\x89PNG\r\n\x1a\n') or len(content) < 20000:
                    raise ValueError(f'Invalid official image: {model} {color}')
                path.write_bytes(content)
        mapping[model][color] = {'file': filename, 'source': url}
        print(model, color, path.stat().st_size)

MAPPING.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))

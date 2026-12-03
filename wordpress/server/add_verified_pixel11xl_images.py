"""Register visually checked, color-exact Pixel 11 Pro XL product photos."""
import json
import shutil
from pathlib import Path

root = Path('/opt/veranda-shop/images')
mapping_file = root / 'mapping.json'
mapping = json.loads(mapping_file.read_text())
photos = [
    ('canyon', '/tmp/pixel11xl-canyon.png', 'pixel-11-pro-xl-canyon.png',
     'https://www.three.co.uk/content/dam/live-asset/web/device-images/phones/google/pixel-11-series/620x620-left-nopadding-google-pixel-11-pro-xl-canyon.png'),
    ('fog', '/tmp/pixel11xl-fog.jpg', 'pixel-11-pro-xl-fog.jpg',
     'https://cdn.idealo.com/folder/Product/213163/5/213163538/s1_produktbild_max_1/google-pixel-11-pro-xl-256gb-fog.jpg'),
    ('olive', '/tmp/pixel11xl-olive-full.jpg', 'pixel-11-pro-xl-olive.jpg',
     'https://cdn.idealo.com/folder/Product/213163/5/213163544/s1_produktbild_max_3/google-pixel-11-pro-xl-256gb-olive.jpg'),
    ('obsidian', '/tmp/pixel11xl-obsidian.jpg', 'pixel-11-pro-xl-obsidian.jpg',
     'https://image.vandenborre.be/WEB/images/products/superzoom/google_pixel-11-pro-xl-512gb-obs_7604904_1.jpg'),
]
for color, source_path, filename, url in photos:
    data = Path(source_path).read_bytes()
    if len(data) < 40000 or not (data.startswith(b'\xff\xd8') or data.startswith(b'\x89PNG')):
        raise RuntimeError('Invalid photo: ' + filename)
    shutil.copyfile(source_path, root / filename)
    mapping.setdefault('Google Pixel 11 Pro XL', {})[color] = {
        'file': filename, 'source': url, 'match': [color.title()],
    }
    print('OK', color, len(data))
mapping_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))

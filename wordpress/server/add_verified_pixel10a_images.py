"""Register visually checked, full-device Pixel 10a product photos."""
import json
import shutil
from pathlib import Path

root = Path('/opt/veranda-shop/images')
mapping_file = root / 'mapping.json'
mapping = json.loads(mapping_file.read_text())
photos = [
    ('berry', '/tmp/pixel10a-berry.jpg', 'pixel-10a-berry.jpg',
     'https://multimedia.bbycastatic.ca/multimedia/products/1500x1500/196/19682/19682873.jpg'),
    ('fog', '/tmp/pixel10a-fog.jpg', 'pixel-10a-fog.jpg',
     'https://i5.walmartimages.com/seo/Google-Pixel-10a-Unlocked-Android-phone-Gemini-Live-Fog-128-GB-2026_fdc530d4-3e0f-4307-a073-27b80e7791cb.b2b8e5a3d031ad93a755944a66b5584c.jpeg?odnBg=FFFFFF&odnHeight=640&odnWidth=640'),
    ('obsidian', '/tmp/pixel10a-obsidian.jpg', 'pixel-10a-obsidian.jpg',
     'https://pisces.bbystatic.com/image2/BestBuy_US/images/products/38aaab2c-9070-4f86-8b03-b5f3a09a1f2e.jpg'),
]
for color, source_path, filename, url in photos:
    data = Path(source_path).read_bytes()
    if len(data) < 20000 or not data.startswith(b'\xff\xd8'):
        raise RuntimeError('Invalid photo: ' + filename)
    shutil.copyfile(source_path, root / filename)
    mapping.setdefault('Google Pixel 10a', {})[color] = {
        'file': filename, 'source': url, 'match': [color.title()],
    }
    print('OK', color, len(data))
mapping_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))

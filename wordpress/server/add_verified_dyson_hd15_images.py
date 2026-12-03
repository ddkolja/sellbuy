"""Register visually checked HD15 colour photos from Dyson product assets."""
import json
import shutil
from pathlib import Path

root = Path('/opt/veranda-shop/images')
photos = [
    ('black-nickel', '/tmp/dyson-316456-01.jpg', 'dyson-hd15-black-nickel.jpg',
     'https://www.dyson.co.th/en-TH/products/hair-care/dyson-supersonic-hair-dryer-black-nickel-605j', 'Black/Nickel'),
    ('iron-fuchsia', '/tmp/dyson-386727-01.jpg', 'dyson-hd15-iron-fuchsia.jpg',
     'https://www.dyson.my/dyson-supersonic-hair-dryer-iron-fuchsia-605j', 'Iron/Fuchsia'),
    ('ceramic-pink-case', '/tmp/dyson-hd15-ceramic-case.jpg', 'dyson-hd15-ceramic-pink-case.jpg',
     'https://www.dyson.com.au/dyson-supersonic-hair-dryer-453963-01-ceramic-pink-rose-gold',
     'Ceramic Pink/Rose Gold'),
]
path = root / 'mapping.json'
mapping = json.loads(path.read_text())
for key, source, filename, page, colour in photos:
    payload = Path(source).read_bytes()
    if len(payload) < 20000 or not payload.startswith(b'\xff\xd8'):
        raise RuntimeError('Invalid Dyson photo: ' + filename)
    shutil.copyfile(source, root / filename)
    mapping.setdefault('Dyson Supersonic HD15', {})[key] = {
        'file': filename, 'source': page, 'match': [colour],
    }
    print('OK', filename, len(payload))
path.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))

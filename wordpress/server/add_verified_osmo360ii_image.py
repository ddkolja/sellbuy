"""Register visually verified full DJI Osmo 360 II Standard Combo photo."""
import json
import shutil
from pathlib import Path

root = Path('/opt/veranda-shop/images')
source = Path('/tmp/osmo360ii-djiars.webp')
data = source.read_bytes()
if len(data) < 40000 or not data.startswith(b'RIFF') or data[8:12] != b'WEBP':
    raise RuntimeError('Invalid Osmo 360 II photo')
filename = 'dji-osmo-360-ii-standard.webp'
shutil.copyfile(source, root / filename)
path = root / 'mapping.json'
mapping = json.loads(path.read_text())
mapping.setdefault('DJI Osmo 360 II', {})['standard'] = {
    'file': filename,
    'source': 'https://dji-ars.pl/hpeciai/1d9859cb4e847f13d03cfd8c6288859f/pol_pl_Kamera-sportowa-DJI-Osmo-360-II-Standard-Combo-64765_1.webp',
    'match': ['Standard Combo'],
}
path.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))
print('OK', filename, len(data))

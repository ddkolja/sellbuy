"""Register complete, visually checked Osmo Pocket 4P kit photos."""
import json
import shutil
from pathlib import Path

root = Path('/opt/veranda-shop/images')
mapping_file = root / 'mapping.json'
mapping = json.loads(mapping_file.read_text())
photos = [
    ('standard', '/tmp/osmo4p-standard.jpg', 'dji-osmo-pocket-4p-standard.jpg',
     'https://urbangadgets.ph/cdn/shop/files/ALT_PH_-_Osmo_Pocket_4P_Standard_Combo_ecd1a20e-03fe-4e78-9a57-e8b43cf7ee57.jpg?v=1782744325&width=1300',
     'Standard Combo'),
    ('vlog', '/tmp/osmo4p-vlog.jpg', 'dji-osmo-pocket-4p-vlog.jpg',
     'https://urbangadgets.ph/cdn/shop/files/ALT_PH_-_Osmo_Pocket_4P_Vlog_Combo.jpg?v=1782744340&width=1300',
     'Vlog Combo'),
]
for key, source_path, filename, url, token in photos:
    data = Path(source_path).read_bytes()
    if len(data) < 40000 or not data.startswith(b'\xff\xd8'):
        raise RuntimeError('Invalid photo: ' + filename)
    shutil.copyfile(source_path, root / filename)
    mapping.setdefault('DJI Osmo Pocket 4P', {})[key] = {
        'file': filename, 'source': url, 'match': [token],
    }
    print('OK', key, len(data))
mapping_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))

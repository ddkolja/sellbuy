"""Register the visually checked Pixel 11 Obsidian product photo."""
import json
import shutil
from pathlib import Path

root = Path('/opt/veranda-shop/images')
source_path = Path('/tmp/pixel11-obsidian.jpg')
data = source_path.read_bytes()
if len(data) < 40000 or not data.startswith(b'\xff\xd8'):
    raise RuntimeError('Invalid Pixel 11 photo')
filename = 'pixel-11-obsidian.jpg'
shutil.copyfile(source_path, root / filename)
mapping_file = root / 'mapping.json'
mapping = json.loads(mapping_file.read_text())
mapping.setdefault('Google Pixel 11', {})['obsidian'] = {
    'file': filename,
    'source': 'https://cdn.idealo.com/folder/Product/213163/2/213163218/s3_produktbild_max/google-pixel-11-512gb-obsidian.jpg',
    'match': ['Obsidian'],
}
mapping_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))
print('OK', len(data))

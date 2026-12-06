"""Add a real, SKU-verified Dyson Airwrap i.d. Patina/Topaz photo."""
import json
import urllib.request
from pathlib import Path

root = Path('/opt/veranda-shop/images')
sku = '533598-01'
url = f'https://dyson-h.assetsadobe2.com/is/image/content/dam/dyson/images/products/primary/{sku}.png?wid=1200&fit=constrain'
request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36'})
data = urllib.request.urlopen(request, timeout=25).read()
if not data.startswith(b'\xff\xd8') or len(data) < 15000:
    raise RuntimeError('Official primary photo missing or invalid')
filename = 'dyson-airwrap-id-ceramic-patina-topaz.jpg'
(root / filename).write_bytes(data)
mapping_file = root / 'mapping.json'
mapping = json.loads(mapping_file.read_text())
mapping.pop('Dyson Airwrap i.d. HS08', None)
mapping.setdefault('Dyson Airwrap i.d. HS08 Straight+Wavy', {})['ceramic-patina-topaz'] = {
    'file': filename,
    'source': url,
    'match': ['Ceramic Patina/Topaz'],
}
mapping_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))
print('OK', len(data))

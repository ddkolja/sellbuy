"""Register visually checked photos of exact DJI microphone bundles."""
import json
import shutil
from pathlib import Path

root = Path('/opt/veranda-shop/images')
mapping_file = root / 'mapping.json'
mapping = json.loads(mapping_file.read_text())
items = [
    ('DJI Mic 3', '1tx-1rx', '/tmp/dji-mic3-1tx-1rx-clean.jpg',
     'dji-mic3-1tx-1rx.jpg',
     'https://cdn.djitelink.cz/images/0/56c3a63b8c370225/2/dji-mic-3-1-tx-1-rx.jpg?hash=626570750',
     ['1TX+1RX']),
    ('DJI Mic Mini', '1tx-1rx', '/tmp/dji-mic-mini-1tx-1rx.jpg',
     'dji-mic-mini-1tx-1rx.jpg',
     'https://content.abt.com/image.php/c66955f55b7555a8eeceaaf52237d800?canvas=&ck=1&height=750&image=%2Fimages%2Fproducts%2FBDP_Images%2Fdji-mic-mini-CPRN0000043201.jpg&width=750',
     ['1TX+1RX']),
    ('DJI Mic 3', '2tx-1rx-case', '/tmp/mic3-2-case.jpg',
     'dji-mic3-2tx-1rx-case.jpg',
     'https://djinyc.com/cdn/shop/files/776784.jpg?v=1757628225&width=1280',
     ['2TX+1RX', 'зарядный кейс']),
    ('DJI Mic Mini 2', '1tx-1rx', '/tmp/micmini2-1-alt.jpg',
     'dji-mic-mini-2-1tx-1rx.jpg',
     'https://www.reddotphoto.com.sg/cdn/shop/files/DJIMicMini2_1TX_1RX.jpg?v=1777385170',
     ['1TX+1RX']),
    ('DJI Mic Mini 2', '2tx-1rx-case', '/tmp/micmini2-2-gadget.webp',
     'dji-mic-mini-2-2tx-1rx-case.jpg',
     'https://www.gadgetsonline.co.nz/cdn/shop/files/01-dji-mic-mini-2-2tx-1rx-charging-case-main.webp?v=1780905125&width=1254',
     ['2TX+1RX', 'Charging Case']),
]
for model, key, source_file, filename, source_url, match in items:
    data = Path(source_file).read_bytes()
    if not data.startswith(b'\xff\xd8') or len(data) < 15000:
        raise RuntimeError('Invalid photo: ' + filename)
    shutil.copyfile(source_file, root / filename)
    mapping.setdefault(model, {})[key] = {
        'file': filename, 'source': source_url, 'match': match,
    }
    print('OK', filename, len(data))
mapping_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))

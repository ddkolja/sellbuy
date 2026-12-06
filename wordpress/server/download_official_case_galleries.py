"""Download only exact-SKU official case gallery images from approved brand domains."""
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

import requests

SOURCE = Path('/opt/veranda-shop/official-case-galleries.json')
DEST = Path('/opt/veranda-shop/official-case-images')
MANIFEST = DEST / 'manifest.json'
ALLOWED_HOSTS = {'cdn.shopify.com', 'ipitaka.ru'}


def extension(payload):
    if payload.startswith(b'\xff\xd8\xff'):
        return '.jpg'
    if payload.startswith(b'\x89PNG\r\n\x1a\n'):
        return '.png'
    if payload.startswith(b'RIFF') and payload[8:12] == b'WEBP':
        return '.webp'
    return None


def main():
    data = json.loads(SOURCE.read_text())
    if data.get('schema_version') != 1 or len(data.get('items', {})) < 100:
        raise RuntimeError('Unexpected official SKU discovery result')
    DEST.mkdir(parents=True, exist_ok=True)
    output = {}
    errors = []
    cached = {}
    if MANIFEST.exists():
        previous = json.loads(MANIFEST.read_text())
        for old in previous.get('items', {}).values():
            for image in old.get('images', []):
                if (DEST / image['file']).is_file():
                    cached[image['source_image_url']] = image['file']
    with requests.Session() as session:
        session.headers.update({'User-Agent': 'Mozilla/5.0 (compatible; VerandaCatalog/1.0)'})
        for sku, item in data['items'].items():
            files = []
            for url in item['images'][:5]:
                if url in cached:
                    files.append({'file': cached[url], 'source_image_url': url})
                    continue
                parsed = urlparse(url)
                if parsed.scheme != 'https' or parsed.hostname not in ALLOWED_HOSTS:
                    errors.append((sku, 'unapproved host'))
                    continue
                try:
                    response = session.get(url, timeout=30)
                    response.raise_for_status()
                    raw = response.content
                except requests.RequestException as exc:
                    errors.append((sku, str(exc)[:100]))
                    continue
                ext = extension(raw)
                if ext is None or not (5000 <= len(raw) <= 12_000_000):
                    errors.append((sku, 'invalid image'))
                    continue
                name = hashlib.sha256(raw).hexdigest()[:24] + ext
                target = DEST / name
                if not target.exists():
                    fd, temp = tempfile.mkstemp(prefix='.image-', dir=DEST)
                    try:
                        with os.fdopen(fd, 'wb') as stream:
                            stream.write(raw)
                        os.chmod(temp, 0o644)
                        os.replace(temp, target)
                    finally:
                        if os.path.exists(temp):
                            os.unlink(temp)
                cached[url] = name
                files.append({'file': name, 'source_image_url': url})
            if files:
                output[sku] = {k: v for k, v in item.items() if k != 'images'} | {'images': files}
    if len(output) < 100:
        raise RuntimeError(f'Too few safe official galleries: {len(output)}')
    fd, temp = tempfile.mkstemp(prefix='.manifest-', dir=DEST)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump({'schema_version': 1, 'items': output}, stream, ensure_ascii=False, indent=2)
        os.chmod(temp, 0o644)
        os.replace(temp, MANIFEST)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    counts = Counter(item['brand'] for item in output.values())
    print('downloaded_galleries', len(output), 'multi_image', sum(len(x['images']) > 1 for x in output.values()),
          'assets', sum(len(x['images']) for x in output.values()), 'brands', dict(counts), 'errors', len(errors))
    for error in errors[:10]:
        print('ERROR', *error)


if __name__ == '__main__':
    main()

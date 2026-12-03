"""Find exact supplier SKUs on the manufacturer's own product catalog.

This only writes a reviewable manifest. It never guesses a product from a name.
"""
import json
import html
import re
import time
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse, unquote

import requests

CATALOG = Path('/root/pricebot/case_catalog.json')
OUTPUT = Path('/opt/veranda-shop/official-case-galleries.json')
STORES = {
    'Benks': 'www.benks.com',
    'Uniq': 'www.uniqcreation.com',
    'Vaja': 'www.vajacases.com',
    'UAG': 'uagthailand.com',
}


def normalized_sku(value):
    value = re.sub(r'\s*\(\d{10,14}\)\s*$', '', value or '').strip()
    return re.sub(r'^UNIQ-', '', value, flags=re.I).upper()


def get_products(session, domain):
    page = 1
    while True:
        response = session.get(f'https://{domain}/products.json',
                               params={'limit': 250, 'page': page}, timeout=30)
        response.raise_for_status()
        products = response.json().get('products', [])
        if not products:
            break
        for product in products:
            yield product
        page += 1
        if page > 100:
            raise RuntimeError(f'Excessive pagination for {domain}')
        if len(products) < 250:
            break
        time.sleep(0.3)


def gallery(product, variant, brand):
    variant_id = variant['id']
    images = product.get('images') or []
    only_variant = [im for im in images if variant_id in (im.get('variant_ids') or [])]
    if len(product.get('variants') or []) == 1:
        chosen = images
    elif only_variant:
        chosen = only_variant
    else:
        chosen = []  # Shared product gallery could show another color.
    featured = variant.get('featured_image')
    # Uniq's Shopify gallery tags only the first photo to a variant. Other
    # angles carry the exact same model-and-color ProductImage filename prefix.
    if brand == 'Uniq' and featured and featured.get('src'):
        filename = unquote(urlparse(featured['src']).path.rsplit('/', 1)[-1])
        match = re.match(r'(.+?)_ProductImage_\d+', filename, re.I)
        if match:
            prefix = match.group(1).casefold()
            for image in images:
                other = unquote(urlparse(image.get('src', '')).path.rsplit('/', 1)[-1])
                other_match = re.match(r'(.+?)_ProductImage_\d+', other, re.I)
                if other_match and other_match.group(1).casefold() == prefix and image not in chosen:
                    chosen.append(image)
    # Vaja photographs the same variant from several angles. The basename
    # contains the color; never borrow unlabeled or another-color images.
    if brand == 'Vaja' and featured and featured.get('src'):
        colors = {'black', 'indigo', 'brown', 'tan', 'red', 'blue', 'green', 'jean'}
        title_colors = colors & set(re.findall(r'[a-z]+', (variant.get('title') or '').casefold()))
        if len(title_colors) == 1:
            color = next(iter(title_colors))
            for image in images:
                basename = unquote(urlparse(image.get('src', '')).path.rsplit('/', 1)[-1]).casefold()
                if color in basename and image not in chosen and not (image.get('variant_ids') or []):
                    chosen.append(image)
    if featured and featured.get('src') and featured not in chosen:
        chosen.insert(0, featured)
    # Keep the source order and deduplicate URLs.
    return list(dict.fromkeys(im['src'] for im in chosen if im.get('src')))


def pitaka_russia(session, wanted):
    """The official RU store exposes exact SKUs and per-SKU image folders."""
    results = {}
    for sku, item in wanted.items():
        response = session.get('https://ipitaka.ru/index.php',
                               params={'route': 'product/search', 'search': sku}, timeout=25)
        response.raise_for_status()
        links = re.findall(r'<a class="lazy"[^>]*?href="([^"]+)"', response.text, re.S)
        for link in list(dict.fromkeys(html.unescape(x).split('?search=')[0] for x in links))[:5]:
            if not link.startswith('https://ipitaka.ru/'):
                continue
            page = session.get(link, timeout=25)
            page.raise_for_status()
            match = re.search(r'<strong>Артикул:</strong>\s*<span>([^<]+)</span>', page.text)
            if not match or normalized_sku(match.group(1)) != sku:
                continue
            urls = re.findall(r'https://ipitaka\.ru/image/cache/catalog/[^\s"\'<>]+', page.text)
            images = list(dict.fromkeys(html.unescape(url) for url in urls
                       if f'/catalog/{sku}/' in url and '-720x720.' in url))
            if images:
                results[item['sku']] = {**item, 'source_product_url': link,
                                        'source_variant_sku': match.group(1),
                                        'source_variant_title': item['name'],
                                        'images': images}
                break
        time.sleep(0.1)
    return results


def main():
    data = json.loads(CATALOG.read_text())
    if data.get('source_chat_id') != -1001751022775:
        raise RuntimeError('Case catalog is not from the approved source')
    wanted = defaultdict(dict)
    for group in data['groups']:
        brand = group['brand']
        if brand not in STORES:
            continue
        for item in group['variants']:
            sku = item['supplier_sku']
            wanted[brand][normalized_sku(sku)] = {'sku': sku, 'name': item['name'],
                                                   'model': group['model'], 'brand': brand}
    results = {}
    stats = Counter()
    with requests.Session() as session:
        session.headers.update({'User-Agent': 'Mozilla/5.0 (compatible; VerandaCatalog/1.0)'})
        for brand, domain in STORES.items():
            found_products = 0
            for product in get_products(session, domain):
                found_products += 1
                for variant in product.get('variants') or []:
                    key = normalized_sku(variant.get('sku'))
                    if key not in wanted[brand]:
                        continue
                    item = wanted[brand][key]
                    urls = gallery(product, variant, brand)
                    if not urls:
                        stats[f'{brand}_matched_without_safe_image'] += 1
                        continue
                    existing = results.get(item['sku'])
                    candidate = {**item, 'source_product_url': f'https://{domain}/products/{product["handle"]}',
                                 'source_variant_sku': variant.get('sku'),
                                 'source_variant_title': variant.get('title'),
                                 'images': urls}
                    if existing is None or len(urls) > len(existing['images']):
                        results[item['sku']] = candidate
            stats[f'{brand}_products_scanned'] = found_products
            stats[f'{brand}_exact_skus'] = sum(x['brand'] == brand for x in results.values())
        pitaka = {normalized_sku(sku): {'sku': variant['supplier_sku'], 'name': variant['name'],
                  'model': group['model'], 'brand': 'Pitaka'}
                  for group in data['groups'] if group['brand'] == 'Pitaka'
                  for variant in group['variants'] for sku in [variant['supplier_sku']]}
        results.update(pitaka_russia(session, pitaka))
        stats['Pitaka_exact_skus'] = sum(x['brand'] == 'Pitaka' for x in results.values())
    OUTPUT.write_text(json.dumps({'schema_version': 1, 'items': results,
                                  'stats': dict(stats)}, ensure_ascii=False, indent=2))
    print('STATS', json.dumps(stats, ensure_ascii=False))
    print('GALLERIES', len(results), 'MULTI', sum(len(x['images']) >= 2 for x in results.values()))
    for sku, item in list(results.items())[:10]:
        print(sku, len(item['images']), item['source_product_url'])


if __name__ == '__main__':
    main()

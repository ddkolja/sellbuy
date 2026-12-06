"""One explicit integration smoke test; creates an order marked as a test."""
import os
import re
import requests

base = 'http://137.74.113.227:8092'
s = requests.Session()
s.auth = (os.environ['PREVIEW_USER'], os.environ['PREVIEW_PASSWORD'])
added = s.get(base + '/?add-to-cart=409', timeout=20)
cart = s.get(base + '/request/', timeout=20)
match = re.search(r'name="_wpnonce" value="([a-f0-9]+)"', cart.text)
print('add_status=', added.status_code, 'cart_status=', cart.status_code,
      'cart_has_product=', 'iPhone Duo 512GB Night Sky eSIM' in cart.text,
      'nonce_found=', bool(match))
if not match:
    raise SystemExit(1)
result = s.post(base + '/request/', data={
    '_wpnonce': match.group(1), 'veranda_quote_submit': '1',
    'customer_name': 'ТЕСТ ИНТЕГРАЦИИ — НЕ КЛИЕНТ',
    'customer_phone': '+79990000000',
    'customer_telegram': '@test',
}, timeout=20)
order = re.search(r'Заявка №(\d+) отправлена', result.text)
print('submit_status=', result.status_code, 'order=', order.group(1) if order else None,
      'error=', 'woocommerce-error' in result.text)
if not order:
    print(re.sub('<[^>]+>', ' ', result.text[-3000:])[:1000])
    raise SystemExit(2)

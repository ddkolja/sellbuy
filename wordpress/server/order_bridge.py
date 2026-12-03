"""Local-only WooCommerce order notifier using the existing price bot and routing rules."""
import html
import json
import sqlite3
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, '/root/pricebot')
from config import BOT_TOKEN
from request_routing import recipients_for

KEY = Path('/etc/veranda-shop/bridge-key').read_text().strip()
DB = '/var/lib/veranda-shop/order_bridge.sqlite3'


def request_recipients(items):
    recipients = set()
    for item in items:
        recipients.update(recipients_for(item['category'], item['brand'], item['model']))
    return sorted(recipients)


def message(order):
    e = lambda value: html.escape(str(value or ''))
    lines = [f"🛒 <b>Заявка с сайта №{int(order['order_id'])}</b>",
             f"Клиент: {e(order['name'])}", f"Телефон: {e(order['phone'])}"]
    if order.get('telegram'):
        lines.append(f"Telegram: {e(order['telegram'])}")
    if order.get('delivery_method'):
        lines.append(f"Получение: {e(order['delivery_method'])}")
    if order.get('delivery_address'):
        lines.append(f"Адрес: {e(order['delivery_address'])}")
    if order.get('customer_comment'):
        lines.append(f"Комментарий: {e(order['customer_comment'])}")
    lines.append('')
    for index, item in enumerate(order['items'], 1):
        price = f"{int(item['price']):,} ₽".replace(',', ' ') if item.get('price') else 'Цена уточняется'
        lines.append(f"{index}. <b>{e(item['name'])}</b> × {int(item['quantity'])}\n   {e(price)}")
    lines.append('')
    lines.append('⚠️ Все цены предварительные. Проверьте наличие и окончательную цену перед ответом клиенту.')
    return '\n'.join(lines)


def send(chat_id, text):
    body = urlencode({'chat_id': chat_id, 'text': text, 'parse_mode': 'HTML',
                      'disable_web_page_preview': 'true'}).encode()
    req = Request(f'https://api.telegram.org/bot{BOT_TOKEN}/sendMessage', body)
    with urlopen(req, timeout=8) as response:
        result = json.load(response)
    if not result.get('ok'):
        raise RuntimeError('Telegram rejected notification')


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != '/order' or self.headers.get('X-Veranda-Key') != KEY:
            self.send_error(403)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length <= 0 or length > 32768:
                raise ValueError('Invalid body length')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data.get('order_id'), int) or not isinstance(data.get('items'), list) or not data['items']:
                raise ValueError('Invalid order')
            if len(data['items']) > 50:
                raise ValueError('Too many items')
            text = message(data)
            recipients = request_recipients(data['items'])
            if not recipients:
                raise ValueError('No matching recipients')
            with sqlite3.connect(DB) as db:
                db.execute('CREATE TABLE IF NOT EXISTS sent (order_id INTEGER, recipient_id INTEGER, sent_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(order_id,recipient_id))')
                for recipient in recipients:
                    exists = db.execute('SELECT 1 FROM sent WHERE order_id=? AND recipient_id=?',
                                        (data['order_id'], recipient)).fetchone()
                    if exists:
                        continue
                    send(recipient, text)
                    db.execute('INSERT INTO sent(order_id,recipient_id) VALUES (?,?)',
                               (data['order_id'], recipient))
                    db.commit()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok":true}')
        except (ValueError, KeyError, TypeError) as error:
            self.send_error(400, str(error))
        except Exception as error:
            print(f'Order bridge error: {type(error).__name__}: {error}', flush=True)
            self.send_error(502, 'Delivery failed')

    def log_message(self, format, *args):
        pass


if __name__ == '__main__':
    Path(DB).parent.mkdir(parents=True, exist_ok=True)
    ThreadingHTTPServer(('127.0.0.1', 9501), Handler).serve_forever()

from pathlib import Path
from datetime import datetime, timezone
import sqlite3
import tempfile

from news_scout import fresh_offers, load_news_sources, news_model, render_news_alert, select_news
from market_stats import Offer, stats_footer
from scout import load_seller_ids, source_is_product

config = Path(__file__).with_name('sources.json')
sellers = load_seller_ids(config)
news = load_news_sources(config)
assert len(sellers) == 26
assert {x['username'] for x in news} == {'Wylsared', 'naebnet'}
assert not sellers.intersection({x['id'] for x in news})
assert source_is_product(-1001826611558, 'M.S.', sellers)
assert not source_is_product(-1001103688715, 'Wylsared', sellers)
assert not source_is_product(-1002814695489, 'Клиентский запрос iPhone', sellers)
assert not source_is_product(-1001355404085, 'Горбушка запросы', sellers)
assert news_model('Вышел трейлер фильма Дюна 3') is None
assert news_model('Apple: подписки, карты App Store') is None
assert news_model('Claude Mythos атаковал разработчиков') is None
assert news_model('Новый обзор MacBook Pro M6 на YouTube') is None
assert news_model('Apple выпустили новый MacBook Pro на чипе M6') == 'MacBook Pro M6'
assert news_model('Основной акцент в обновлении MacBook Pro 14 M6 — железо') == 'MacBook Pro M6'
assert news_model('Вышел iPhone 17 Pro Max') is None
assert news_model('Samsung представила Galaxy S27 Ultra') == 'Galaxy S27 Ultra'
assert news_model('Google выпустила Pixel 11 Pro XL') == 'Pixel 11 Pro XL'
assert news_model('DJI представила Osmo Pocket 5') == 'DJI Osmo Pocket 5'
assert news_model('HUAWEI анонсировала MateBook Fold S') == 'HUAWEI MateBook Fold S'
posts = [{'model': 'MacBook Pro M6', 'username': 'Wylsared'},
         {'model': 'MacBook Pro M6', 'username': 'naebnet'}]
assert len(select_news(posts, set())) == 1
assert len(select_news(posts[:1], set())) == 1
assert select_news(posts, {'MacBook Pro M6'}) == []
alert = render_news_alert('MacBook Pro M6', [
    {'url': 'https://t.me/Wylsared/36811', 'username': 'Wylsared'},
    {'url': 'https://t.me/naebnet/17694', 'username': 'naebnet'}], [],
    datetime(2026, 10, 28, 12, tzinfo=timezone.utc))
assert '14-дюймовый MacBook Pro' in alert
assert '<b>Анонс · MacBook Pro M6</b>' in alert
assert '0 вариантов · 0 поставщиков' in alert
assert 'тема для поста' not in alert and 'предложение о продаже' not in alert
with tempfile.TemporaryDirectory() as folder:
    db_path = Path(folder) / 'prices.db'
    db = sqlite3.connect(db_path)
    db.execute('CREATE TABLE parser_items (full_name TEXT, supplier TEXT, supplier_price INTEGER, updated_at TEXT)')
    db.executemany('INSERT INTO parser_items VALUES (?,?,?,?)', [
        ('MacBook Pro M6 16/1TB', 'Поставщик A', 200000, '2026-10-28T08:00:00+00:00'),
        ('MacBook Pro M6 32/1TB', 'Поставщик B', 240000, '2026-10-27T08:00:00+00:00'),
        ('MacBook Pro M5 16/1TB', 'Поставщик A', 160000, '2026-10-28T08:00:00+00:00'),
        ('MacBook Pro M60 16/1TB', 'Поставщик A', 250000, '2026-10-28T08:00:00+00:00'),
    ])
    db.commit(); db.close()
    offers = fresh_offers('MacBook Pro M6', db_path,
                          datetime(2026, 10, 28, 12, tzinfo=timezone.utc))
    assert len(offers) == 1 and offers[0].price == 200000
    assert '200 000 ₽' in stats_footer(offers, datetime(2026, 10, 28, 12, tzinfo=timezone.utc))
    market_alert = render_news_alert('MacBook Pro M6', [
        {'url': 'https://t.me/Wylsared/36811', 'username': 'Wylsared'},
        {'url': 'https://t.me/naebnet/17694', 'username': 'naebnet'}], offers,
        datetime(2026, 10, 28, 12, tzinfo=timezone.utc))
    assert '<b>Анонс · MacBook Pro M6</b>' in market_alert
    launched_alert = render_news_alert('MacBook Pro M6', [
        {'url': 'https://t.me/Wylsared/36811', 'username': 'Wylsared'},
        {'url': 'https://t.me/naebnet/17694', 'username': 'naebnet'}], offers,
        datetime(2026, 11, 7, 12, tzinfo=timezone.utc))
    assert '<b>Товар на рынке · MacBook Pro M6</b>' in launched_alert
print('news scout tests passed')

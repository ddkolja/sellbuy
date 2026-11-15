"""Отчёт о том, что каталог отбросил и чего ему не хватает."""
import json
import sqlite3
import sys
import urllib.request
from collections import Counter, defaultdict

DROPPED = '/opt/veranda-api/dropped-report.json'
OUT = '/tmp/catalog-report.md'

dropped = json.load(open(DROPPED, encoding='utf-8'))

with urllib.request.urlopen('http://127.0.0.1:9502/api/v1/catalog', timeout=20) as r:
    catalog = json.load(r)

lines = []
add = lines.append
add('# Что не попало в каталог')
add('')
add(f"Проверено: {dropped['at'].replace('T', ' ')}")
add('')

add('## Сейчас в каталоге')
add('')
add('| Раздел | Позиций | Комплектаций | С фото |')
add('|---|---:|---:|---:|')
for section in catalog['sections']:
    positions = sum(len(b['positions']) for b in section['brands'])
    variants = [v for b in section['brands'] for p in b['positions'] for v in p['variants']]
    with_photo = sum(1 for v in variants if v.get('photo'))
    add(f"| {section['name']} | {positions} | {len(variants)} | {with_photo} |")
add('')

add('## Отсеяно')
add('')
add(f"Всего отброшено комплектаций: **{dropped['total']}**.")
add('')
by_reason = Counter(x['reason'] for x in dropped['items'])
for reason, count in by_reason.most_common():
    add(f'- {reason} — {count}')
add('')

add('### Чехлы без фотографии — по позициям')
add('')
by_position = defaultdict(list)
for item in dropped['items']:
    if item['reason'] == 'нет фотографии':
        by_position[f"{item['brand']} · {item['position']}"].append(item['variant'])
add('| Позиция | Сколько | Примеры |')
add('|---|---:|---|')
for position, variants in sorted(by_position.items(), key=lambda x: -len(x[1])):
    sample = '; '.join(v.replace('|', '/')[:48] for v in sorted(variants)[:2])
    add(f'| {position} | {len(variants)} | {sample} |')
add('')

gone = [x for x in dropped['items'] if x['reason'] == 'не осталось ни одной комплектации']
if gone:
    add('### Позиции, пропавшие из каталога целиком')
    add('')
    for item in sorted(gone, key=lambda x: (x['brand'], x['position'])):
        add(f"- {item['brand']} · {item['position']}")
    add('')

add('## Нет фотографии, но товар показывается')
add('')
missing = [(s['name'], b['name'], p['model'], v['name'])
           for s in catalog['sections'] for b in s['brands']
           for p in b['positions'] for v in p['variants'] if not v.get('photo')]
if missing:
    for section, brand, model, name in missing:
        add(f'- {section} · {brand} · {name}')
else:
    add('Таких нет.')
add('')

open(OUT, 'w', encoding='utf-8').write('\n'.join(lines))
print(f'отчёт: {OUT}, строк: {len(lines)}')

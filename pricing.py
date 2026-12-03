"""Offline site-price preview. Never writes to SellBuy or Tilda."""
import argparse
import html
import json
from decimal import Decimal, ROUND_CEILING
from pathlib import Path


def money(value):
    result = Decimal(str(value))
    if not result.is_finite() or result < 0:
        raise ValueError('Сумма должна быть конечной и неотрицательной')
    return result


def calculate(buy, bot_price, extra, tax='0.06', bank='0.01', rounding=100):
    buy, bot_price, extra = map(money, (buy, bot_price, extra))
    tax, bank, step = map(money, (tax, bank, rounding))
    if buy <= 0 or bot_price < buy or tax + bank >= 1 or step <= 0:
        raise ValueError('Неверная закупка, цена бота, удержания или округление')
    target = bot_price - buy + extra
    price = ((buy + target) / (1-tax-bank) / step).to_integral_value(rounding=ROUND_CEILING) * step
    return {'site_price': float(price), 'bot_markup': float(bot_price-buy),
            'site_extra': float(extra), 'tax_reserve': float(price*tax),
            'bank_fee': float(price*bank), 'remaining': float(price*(1-tax-bank)-buy)}


def calculate_site(buy, site_markup, tax='0.06', bank='0.01', rounding=100):
    """Independent site markup: never add it on top of the bot markup."""
    result = calculate(buy, buy, site_markup, tax, bank, rounding)
    return {key: value for key, value in result.items()
            if key not in ('bot_markup', 'site_extra')} | {'site_markup': float(money(site_markup))}


def build_preview(source):
    rows, rejected = [], []
    for product in source['catalog']:
        for variant in product['variants']:
            row = {k: product[k] for k in ('category', 'brand', 'product')}
            row.update({k: variant.get(k) for k in ('full_name', 'supplier_price', 'our_price')})
            try:
                row['scenarios'] = {str(extra): calculate(row['supplier_price'], row['our_price'], extra)
                                    for extra in (1000, 2000, 3000)}
                rows.append(row)
            except (ValueError, ArithmeticError) as error:
                rejected.append({'name': row['full_name'], 'reason': str(error)})
    return {'snapshot_at': source.get('snapshot_at'), 'mode': 'preview_only',
            'tax_assumption': '6% задано владельцем; режим не подтверждён',
            'bank_assumption': '1% задано владельцем',
            'source_rejected': source.get('suspicious'), 'rows': rows, 'rejected': rejected}


def render(data):
    esc = lambda v: html.escape(str(v))
    fmt = lambda v: f'{v:,.0f}'.replace(',', ' ')
    body = []
    for row in data['rows']:
        cells = [esc(row['category']), esc(row['full_name']), fmt(row['supplier_price']), fmt(row['our_price'])]
        for result in row['scenarios'].values():
            cells.append(f"{fmt(result['site_price'])} ₽<small>Остаётся {fmt(result['remaining'])} ₽</small>")
        body.append('<tr>' + ''.join('<td>'+v+'</td>' for v in cells) + '</tr>')
    return '''<!doctype html><html lang="ru"><meta charset="utf-8"><title>Veranda BY — сравнение цен</title>
<style>body{font:15px system-ui;margin:32px;color:#182a23;background:#f6f8f5}h1{font-size:28px}table{border-collapse:collapse;width:100%;background:white}th,td{text-align:left;padding:12px;border-bottom:1px solid #ddd}th{position:sticky;top:0;background:#dfece3}small{display:block;color:#53645c;margin-top:4px}p{max-width:950px;line-height:1.5}</style>
<h1>Veranda BY · Предварительный расчёт цен сайта</h1>
<p>Это внутренний расчёт, не выгрузка в Tilda. Прибавки +1 000 / +2 000 / +3 000 ₽ — варианты для сравнения, не утверждённые настройки. Цена = (цена бота + прибавка) / 0,93, округление вверх до 100 ₽.</p>
<p>6% — резерв на налог по указанию владельца, 1% — комиссия банка. «Остаётся» — после закупки и этих удержаний, до доставки, возвратов и других расходов. Снимок не подтверждает складской остаток.</p>
<p>Дата снимка: ''' + esc(data['snapshot_at']) + '. Вариантов: ' + str(len(data['rows'])) + '''</p>
<table><thead><tr><th>Категория</th><th>Товар</th><th>Закупка, ₽</th><th>Бот, ₽</th><th>Сайт: +1 000 ₽</th><th>Сайт: +2 000 ₽</th><th>Сайт: +3 000 ₽</th></tr></thead><tbody>''' + ''.join(body) + '</tbody></table></html>'


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, default=Path('output'))
    args = parser.parse_args()
    data = build_preview(json.loads(args.source.read_text()))
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output/'preview.json').write_text(json.dumps(data, ensure_ascii=False, indent=2))
    (args.output/'preview.html').write_text(render(data))
    print(json.dumps({'variants':len(data['rows']), 'rejected':len(data['rejected']), 'snapshot_at':data['snapshot_at']}))

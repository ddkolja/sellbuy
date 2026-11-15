"""Утренняя очистка цен: в 9:00 по Москве день начинается с чистого листа.

Вчерашние цены к утру не годятся, но смотреть на пустую таблицу весь вечер
тоже незачем — поэтому они держатся до утра и стираются разом. Сами позиции
остаются на месте: пропадают только входная цена, наша цена и дата.
"""
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, '/root/pricebot')

import sheets
from config import COL_COST, COL_PRICE

DATE_COLUMN = 'Дата цены'
TZ = ZoneInfo('Europe/Moscow')


def main() -> None:
    client = sheets._get_client()
    worksheet = client.open_by_key(sheets.SHEET_ID).worksheet(sheets.SHEET_PRICES)
    data = worksheet.get_all_values()
    if len(data) < 2:
        print('прайс пуст, стирать нечего')
        return

    header = data[0]
    columns = [sheets._find_col(header, name) for name in (COL_COST, COL_PRICE, DATE_COLUMN)]
    if -1 in columns:
        raise SystemExit('в прайсе нет колонок с ценой или датой')

    rows = len(data) - 1
    blanks = [[''] * len(columns)] * rows
    # Колонки идут подряд не всегда, поэтому чистим каждую своим диапазоном.
    for position, column in enumerate(columns):
        letter = chr(ord('A') + column) if column < 26 else \
            chr(ord('A') + column // 26 - 1) + chr(ord('A') + column % 26)
        worksheet.update(f'{letter}2:{letter}{rows + 1}',
                         [[''] for _ in range(rows)], value_input_option='RAW')

    sheets._cache.pop('price_data', None)
    print(f'{datetime.now(TZ):%d.%m %H:%M} — цены стёрты в {rows} строках, позиции на месте')


if __name__ == '__main__':
    main()

from io import BytesIO

from openpyxl import Workbook
from veranda_parser_module_candidate import parse_excel_bytes


def parse_book(build):
    workbook = Workbook()
    build(workbook)
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return parse_excel_bytes(output, supplier='Supplier')


def build_cases(workbook):
    sheet = workbook.active
    sheet.append(['Контакты 8 999 999 99 99'])
    sheet.append(['Фото', 'Код', 'Наименование', 'Цена', 'Заказ'])
    sheet.append(['', 'CASE17PB', 'Benks Armor Air iPhone 17 Pro Black', 2300, ''])
    sheet.append(['', 'NO-PRICE', 'Benks Armor Air iPhone 17 Pro Blue', None, ''])
    other = workbook.create_sheet('Other cases')
    other.append(['Picture', 'Package', 'Series', 'Model', 'Цена', 'Заказ'])
    other.append(['', '', 'CASE18PR', 'Benks ArmorGrid iPhone 18 Pro Red', 2700, ''])


items = parse_book(build_cases)
assert len(items) == 2, items
assert [(item['sku'], item['full_name'], item['our_price']) for item in items] == [
    ('CASE17PB', 'Benks Armor Air iPhone 17 Pro Black', 2300),
    ('CASE18PR', 'Benks ArmorGrid iPhone 18 Pro Red', 2700),
]
print('case Excel parser tests passed')

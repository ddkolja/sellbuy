from io import BytesIO

from openpyxl import Workbook

from case_excel import parse_case_excel_bytes

wb = Workbook()
ws = wb.active
ws.append(['Фото', 'Код', 'Наименование', 'Цена', 'Заказ'])
ws.append(['', 'KDMN18PB', 'Kzdoo Mag Noble Collection IP 17 Pro/18 Pro (6.3) Black', 1150, ''])
ws.append(['', 'BAD1', 'Kzdoo Mag Noble Collection IP 18 Pro', 1150, ''])
ws.append(['', 'BAD2', 'Kzdoo replica IP 18 Pro Black', 1150, ''])
ws2 = wb.create_sheet('Benks')
ws2.append(['Picture', 'Package', 'Series', 'Model', 'Цена', 'Заказ'])
ws2.append(['', '', 'BAG18PMBL', 'Benks ArmorGrid Air C1 Phone Case For IP 18 Pro Max Blue', 2700, ''])
ws3 = wb.create_sheet('Mosbros')
ws3.append(['', '', '', 'ЦЕНА'])
ws3.append(['Mosbros Premium Series Samsung S26 Ultra', 'MPM094S26U', 'Mosbros Premium Series Samsung S26 Ultra M094 Black', 650])
buf = BytesIO()
wb.save(buf)
items = parse_case_excel_bytes(buf.getvalue(), 'cases.xlsx', 'Поставщик')
assert {x['sku'] for x in items} == {'KDMN18PB', 'BAG18PMBL', 'MPM094S26U'}, items
assert all(x['category'] == 'Чехлы' and x['supplier_price'] > 0 for x in items)
print('case Excel tests passed')

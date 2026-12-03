import ast
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

source = Path(__file__).with_name('main.py').read_text()
tree = ast.parse(source)
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
             and node.name in {'_case_excel_filename', '_prepare_case_excel_items'}]
namespace = {'re': re, 'datetime': datetime}
exec(compile(ast.Module(body=functions, type_ignores=[]), '<case-policy>', 'exec'), namespace)
accept = namespace['_case_excel_filename']
prepare = namespace['_prepare_case_excel_items']
today = datetime.now(ZoneInfo('Europe/Moscow')).strftime('%d.%m.%Y')
assert accept(f'BENKS ЧЕХЛЫ {today}.xlsx')
assert not accept('BENKS ЧЕХЛЫ 20.10.2026.xlsx')
assert not accept(f'Apple Original Case {today}.xlsx')
assert not accept(f'MACBOOK IPad {today}.xlsx')
assert not accept('BENKS ЧЕХЛЫ 20.10.2026.xls')
items = prepare([
    {'sku': 'BAG18PB', 'full_name': 'Benks ArmorGrid Air C1 Case for iPhone 18 Pro Black', 'our_price': 2700},
    {'sku': 'CC17PBL', 'full_name': 'Clear Case iPhone 17 Pro Blue (1:1)', 'our_price': 400},
    {'sku': '', 'full_name': 'BENKS', 'our_price': 0},
])
assert len(items) == 1, items
assert items[0]['category'] == 'Чехлы' and items[0]['brand'] == 'Benks'
print('case source policy tests passed')

"""Read exact, identifiable case SKUs from supplier Excel workbooks."""
from __future__ import annotations

import re
from io import BytesIO

from openpyxl import load_workbook

BRANDS = ('Benks', 'Kzdoo', 'K-Doo', 'Momax', 'Hoco', 'Mosbros', 'Airity',
          'Baseus', 'Maxco', 'Pitaka', 'UAG', 'Vaja', 'Uniq')
COLORS = re.compile(r'\b(?:black|white|blue|red|green|pink|orange|purple|gold|silver|'
                    r'glacier|burgundy|brown|transparent|clear|translucent|grey|gray|'
                    r'midnight|cream|yellow|beige|titanium)\b|'
                    r'\b(?:черн\w*|бел\w*|син\w*|красн\w*|зел[её]н\w*|розов\w*|'
                    r'прозрачн\w*|сер\w*)\b', re.I)
DEVICE = re.compile(r'\b(?:i(?:phone|ph|p)\s*\d{2}|galaxy\s+[saz]\d{1,2}|'
                    r'samsung\s+[saz]\d{1,2}|ipad\s+\w+|airpods\s+\w+)\b', re.I)
REPLICA = re.compile(r'1\s*:\s*1|реплик|копи[яи]|replica|fake', re.I)


def _price(value) -> int:
    if isinstance(value, (int, float)):
        return int(value) if 0 < value < 1_000_000 else 0
    text = re.sub(r'[^\d,.]', '', str(value or '')).replace(',', '.')
    try:
        result = int(float(text))
        return result if 0 < result < 1_000_000 else 0
    except ValueError:
        return 0


def _columns(row: list[str]) -> tuple[int, int, int] | None:
    lowered = [x.casefold().strip() for x in row]
    code = next((i for i, x in enumerate(lowered) if x in ('код', 'артикул', 'sku', 'series')), None)
    name = next((i for i, x in enumerate(lowered) if x in ('наименование', 'model', 'товар', 'название')), None)
    price = next((i for i, x in enumerate(lowered) if 'цена' in x or x.startswith('price')), None)
    if code is not None and name is not None and price is not None:
        return code, name, price
    return None


def parse_case_excel_bytes(data: bytes | BytesIO, filename: str = '', supplier: str = '') -> list[dict]:
    """Skip rows missing a SKU, device model, colour or a valid supplier price."""
    workbook = load_workbook(BytesIO(data) if isinstance(data, bytes) else data,
                             read_only=True, data_only=True)
    items: list[dict] = []
    try:
        for sheet in workbook.worksheets:
            cols = None
            for row_no, values in enumerate(sheet.iter_rows(values_only=True)):
                row = [re.sub(r'\s+', ' ', str(v or '')).strip() for v in values]
                if row_no < 25:
                    found = _columns(row)
                    if found:
                        cols = found
                        continue
                if cols is None:
                    # Mosbros sheets have only a price-column header.
                    if len(row) > 3 and re.fullmatch(r'[A-Za-z0-9.-]{5,35}', row[1]) and _price(row[3]):
                        cols = (1, 2, 3)
                    else:
                        continue
                code_i, name_i, price_i = cols
                if max(cols) >= len(row):
                    continue
                sku, name, price = row[code_i], row[name_i], _price(row[price_i])
                if (not re.fullmatch(r'[A-Za-z0-9._()/-]{4,60}', sku) or not name or not price
                        or not DEVICE.search(name) or not COLORS.search(name) or REPLICA.search(name)):
                    continue
                if not re.search(r'(?i)чехол|накладк|обложк|\bcase\b|\bcover\b|\bwallet\b', name):
                    continue
                brand = next((brand for brand in BRANDS if re.search(rf'\b{re.escape(brand)}\b', name, re.I)), None)
                if brand is None:
                    continue
                items.append({'sku': sku, 'brand': brand, 'full_name': name,
                              'category': 'Чехлы', 'flags': '', 'supplier_price': price,
                              'our_price': 0, 'supplier': supplier})
    finally:
        workbook.close()
    # One workbook can repeat a row across sheets; SKU is the supplier identity.
    return list({item['sku']: item for item in items}.values())

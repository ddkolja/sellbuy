from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

from sheets import SHEET_ID, SHEET_PRICES, _find_col, _fresh_price_rows, _get_client

raw = _get_client().open_by_key(SHEET_ID).worksheet(SHEET_PRICES).get_all_values()
now = datetime.now(ZoneInfo('Europe/Moscow'))
inside = now.replace(hour=18, minute=30, second=0, microsecond=0)
for label, stamp, window in (
    ('public now', now, True),
    ('public simulated 18:30', inside, True),
    ('site now', now, False),
):
    data = _fresh_price_rows(raw, now=stamp, require_customer_window=window)
    if not data:
        print(label, 'no prices')
        continue
    model_col = _find_col(data[0], 'Позиция')
    counts = Counter(row[model_col] for row in data[1:] if row[model_col].startswith('iPhone'))
    print(label, 'all', len(data)-1, 'iPhone', sum(counts.values()), dict(sorted(counts.items())))

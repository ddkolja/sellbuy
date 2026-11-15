"""Use current Excel case prices while preserving the bot's customer-hours gate."""
from pathlib import Path
import shutil
import subprocess

path = Path('/root/pricebot/sheets.py')
original = path.read_text()
backup = path.with_name('sheets.py.bak-20261029-cases')
if not backup.exists():
    shutil.copy2(path, backup)

imports = 'from variant_catalog import get_variants, normalize_variant\n'
if 'from case_catalog import case_price\n' not in original:
    assert original.count(imports) == 1
    original = original.replace(imports, imports + 'from case_catalog import case_price\n')

anchor = 'def get_variant_price(category: str, brand: str, model: str, variant: str) -> int | None:\n    """Fresh price for exactly one validated configuration; never a model minimum."""\n'
replacement = anchor + "    if category == 'Чехлы':\n        return case_price(brand, model, variant) if customer_window_open() else None\n"
if replacement not in original:
    assert original.count(anchor) == 1
    original = original.replace(anchor, replacement)

anchor = 'def get_prices_by_model(category: str, brand: str, model: str) -> list[str]:\n'
replacement = anchor + '''    if category == 'Чехлы':
        if not customer_window_open():
            return []
        return [f"▪️ {name} — {_fmt_price(price)} руб."
                for name in get_variants(category, brand, model)
                if (price := case_price(brand, model, name)) is not None]
'''
if replacement not in original:
    assert original.count(anchor) == 1
    original = original.replace(anchor, replacement)

path.write_text(original)
corrected = path.read_text().replace('_fmt_price(price)} руб.', '_fmt_price(str(price))} руб.')
path.write_text(corrected)
subprocess.run(['/root/pricebot/venv/bin/python', '-m', 'py_compile', str(path)], check=True)
print('patched', path)

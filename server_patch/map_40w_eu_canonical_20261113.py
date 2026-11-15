"""Handle the parser's canonical display title for the owner-confirmed EU quote."""

from pathlib import Path


raw = 'Adapter Dynamic Power 40–60W (2026)'
canonical = 'Зарядка Dynamic Power 40–60W 2026'
for path, old_line, new_line in (
    (
        Path('/root/pricebot/variant_catalog.py'),
        "        if raw.strip() == 'Adapter Dynamic Power 40–60W (2026)':",
        "        if raw.strip() in ('Adapter Dynamic Power 40–60W (2026)', 'Зарядка Dynamic Power 40–60W 2026'):",
    ),
    (
        Path('/root/sellbuybot/parser_module.py'),
        "    if brand.casefold() == 'apple' and (full_name or '').strip() == 'Adapter Dynamic Power 40–60W (2026)':",
        "    if brand.casefold() == 'apple' and (full_name or '').strip() in ('Adapter Dynamic Power 40–60W (2026)', 'Зарядка Dynamic Power 40–60W 2026'):",
    ),
):
    old = path.read_text()
    if old.count(old_line) != 1:
        raise SystemExit(f'Expected one alias clause in {path}')
    path.with_name(path.name + '.before-40w-eu-canonical-20261113').write_text(old)
    path.write_text(old.replace(old_line, new_line, 1))
print('Mapped canonical EU adapter title')

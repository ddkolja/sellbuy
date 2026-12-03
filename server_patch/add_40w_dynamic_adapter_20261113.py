"""Add the verified US-plug 40W Dynamic adapter as an unpriced catalog SKU."""

from pathlib import Path


model = "40W Dynamic Power Adapter with 60W Max"
variants_path = Path('/root/pricebot/variant_catalog.py')
launch_path = Path('/root/pricebot/launch_catalog.json')
variants = variants_path.read_text()
launch = launch_path.read_text()

normalize_anchor = "    if not (raw.casefold() == model.casefold() or raw.casefold().startswith(model.casefold() + ' ')):"
normalize_code = '''    if category == 'Аксессуары' and brand == 'Apple' and model == '40W Dynamic Power Adapter with 60W Max':
        # The plug type is part of this SKU. An unqualified supplier title is
        # insufficient evidence for a customer-facing variant or price.
        if re.fullmatch(r'(?:Apple )?40W Dynamic Power Adapter with 60W Max (?:US(?: Plug)?|MGKN4AM/A)', raw, re.I):
            return model + ' US Plug'
        return None
'''
variant_anchor = "    if model == 'iPhone Duo':\n        variants.update("
variant_code = "    if model == '40W Dynamic Power Adapter with 60W Max':\n        variants.add(f'{model} US Plug')\n    elif model == 'iPhone Duo':\n        variants.update("
launch_anchor = '''    [
      "Аксессуары",
      "Apple",
      "Power Adapter 25W"
    ],'''
launch_code = '''    [
      "Аксессуары",
      "Apple",
      "40W Dynamic Power Adapter with 60W Max"
    ],
''' + launch_anchor

for content, anchor in ((variants, normalize_anchor), (variants, variant_anchor), (launch, launch_anchor)):
    if content.count(anchor) != 1:
        raise SystemExit(f'Expected exactly one anchor: {anchor[:60]}')
if model in launch:
    raise SystemExit('Model already in launch catalog')

variants_new = variants.replace(normalize_anchor, normalize_code + normalize_anchor)
variants_new = variants_new.replace(variant_anchor, variant_code)
launch_new = launch.replace(launch_anchor, launch_code)

for path, old, new in ((variants_path, variants, variants_new), (launch_path, launch, launch_new)):
    backup = path.with_name(path.name + '.before-40w-dynamic-20261113')
    backup.write_text(old)
    path.write_text(new)
print('Added exact US-plug adapter without a price')

"""Map the owner-confirmed Big Sale Apple alias to the exact EU adapter."""

from pathlib import Path


model = '40W Dynamic Power Adapter with 60W Max'
raw = 'Adapter Dynamic Power 40–60W (2026)'
variant_path = Path('/root/pricebot/variant_catalog.py')
parser_path = Path('/root/sellbuybot/parser_module.py')

variants = variant_path.read_text()
normal_anchor = "    if category == 'Аксессуары' and brand == 'Apple' and model == '40W Dynamic Power Adapter with 60W Max':\n"
normal_patch = """    if category == 'Аксессуары' and brand == 'Apple' and model == '40W Dynamic Power Adapter with 60W Max':
        # Veranda BY confirmed this exact Big Sale Apple title is the EU unit.
        if raw.strip() == 'Adapter Dynamic Power 40–60W (2026)':
            return model + ' EU Plug'
"""
if variants.count(normal_anchor) != 1:
    raise SystemExit('Expected one adapter normalization clause')
variants_new = variants.replace(normal_anchor, normal_patch, 1)

parser = parser_path.read_text()
base_anchor = "    # NotePin S is its own device; the generic token reducer drops \"Pin\" and\n"
base_patch = """    if brand.casefold() == 'apple' and (full_name or '').strip() == 'Adapter Dynamic Power 40–60W (2026)':
        # Veranda BY confirmed this exact Big Sale Apple title is the EU unit.
        return '40W Dynamic Power Adapter with 60W Max'
"""
if parser.count(base_anchor) != 1:
    raise SystemExit('Expected one product-base anchor')
parser_new = parser.replace(base_anchor, base_patch + base_anchor, 1)

for path, old, new in ((variant_path, variants, variants_new), (parser_path, parser, parser_new)):
    path.with_name(path.name + '.before-40w-eu-alias-20261113').write_text(old)
    path.write_text(new)
print('Mapped owner-confirmed Big Sale Apple alias to EU adapter')

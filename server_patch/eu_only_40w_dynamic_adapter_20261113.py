"""Keep only the EU plug variant of Apple's 40W Dynamic adapter."""

from pathlib import Path


path = Path('/root/pricebot/variant_catalog.py')
old = path.read_text()
old_normalize = """        if re.fullmatch(r'(?:Apple )?40W Dynamic Power Adapter with 60W Max (?:US(?: Plug)?|MGKN4AM/A)', raw, re.I):
            return model + ' US Plug'
"""
new_normalize = """        if re.fullmatch(r'(?:Apple )?40W Dynamic Power Adapter with 60W Max (?:EU(?: Plug)?|MGTU4ZM/A)', raw, re.I):
            return model + ' EU Plug'
"""
old_variant = "variants.add(f'{model} US Plug')"
new_variant = "variants.add(f'{model} EU Plug')"
if old.count(old_normalize) != 1 or old.count(old_variant) != 1:
    raise SystemExit('Expected one US variant and one US normalization clause')
path.with_name(path.name + '.before-eu-only-40w-20261113').write_text(old)
path.write_text(old.replace(old_normalize, new_normalize).replace(old_variant, new_variant))
print('Changed 40W Dynamic adapter to EU Plug only; no price added')

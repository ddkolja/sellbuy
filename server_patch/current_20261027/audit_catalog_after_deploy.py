from sheets import get_catalog_positions
from variant_catalog import get_variants

positions = get_catalog_positions()
print('models', len(positions))
for category, brand, model in positions:
    if model.startswith('Dyson') or model == 'iPhone Duo':
        print(category, brand, model, get_variants(category, brand, model))

import importlib.util

spec = importlib.util.spec_from_file_location('candidate_variants', '/tmp/variant_catalog_new_candidate.py')
variants = importlib.util.module_from_spec(spec)
spec.loader.exec_module(variants)
model = 'Benks Knight Air C1'
name = f'{model} Black Knight for iPhone 17 Pro / 18 Pro (C.K.FL.AP.GD.X072)'
assert variants.normalize_variant('Аксессуары', 'Benks', model, name) == name
assert variants.get_variants('Аксессуары', 'Benks', model) == [name]
assert variants.normalize_variant('Аксессуары', 'Benks', model, model) is None
print('PASS', name)

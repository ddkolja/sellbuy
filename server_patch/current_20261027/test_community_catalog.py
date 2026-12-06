import sys

sys.path.insert(0, '/tmp')
sys.path.insert(1, '/root/sellbuybot')
from parser_module_new_candidate import _product_base
from variant_catalog_new_candidate import get_variants, normalize_variant

cases = [
    ('Красота', 'Dyson', 'Dyson Corrale CoolShine', 'Dyson Corrale CoolShine Ceramic Pink', 'Dyson Corrale CoolShine Ceramic Pink'),
    ('Акустика', 'JBL', 'JBL PartyBox 330', 'JBL PartyBox 330 (Black)', 'JBL PartyBox 330 Black'),
    ('Акустика', 'Marshall', 'Marshall Emberton III', 'Marshall Emberton III sage', 'Marshall Emberton III Sage'),
    ('Фототехника', 'DJI', 'DJI Mic Mini 2', 'DJI Mic Mini 2 (1TX + 1RX)', 'DJI Mic Mini 2 1TX+1RX'),
    ('Фототехника', 'DJI', 'DJI Mic Mini 2', 'DJI Mic Mini 2 (2 TX + 1 RX + Charging Case)', 'DJI Mic Mini 2 2TX+1RX + Charging Case'),
    ('Консоли', 'Nintendo', 'Nintendo Switch 2', 'Nintendo Switch 2 Black', 'Nintendo Switch 2 Black'),
]
for category, brand, model, raw, expected in cases:
    assert _product_base(raw, brand) == model, (raw, _product_base(raw, brand))
    assert normalize_variant(category, brand, model, raw) == expected, raw
    assert expected in get_variants(category, brand, model), expected
for raw in ('Dyson Corrale CoolShine', 'Dyson Corrale CoolShine Red'):
    assert normalize_variant('Красота', 'Dyson', 'Dyson Corrale CoolShine', raw) is None
for raw in ('DJI Mic Mini 2S (1TX+1RX)', 'DJI Mic Mini 2 (2TX+1RX)'):
    assert normalize_variant('Фототехника', 'DJI', 'DJI Mic Mini 2', raw) is None
print('community catalog tests passed')

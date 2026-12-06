from variant_catalog import get_variants, normalize_variant


speaker = get_variants('Умные колонки', 'Google', 'Google Home Speaker')
assert len(speaker) == 4
assert 'Google Home Speaker Jade' in speaker
assert normalize_variant('Умные колонки', 'Google', 'Google Home Speaker',
                         'Google Home Speaker Berry') == 'Google Home Speaker Berry'
assert normalize_variant('Умные колонки', 'Google', 'Google Home Speaker',
                         'Google Home Speaker') is None
assert normalize_variant('Умные колонки', 'Google', 'Google Home Speaker',
                         'Google Home Speaker Red') is None

edge = get_variants('Часы', 'Google', 'Google Fitbit Edge')
assert len(edge) == 5
assert ('Google Fitbit Edge Satin Pyrite Aluminum / Stephen Curry Special Edition Band'
        in edge)
assert normalize_variant('Часы', 'Google', 'Google Fitbit Edge',
                         'Google Fitbit Edge Matte Black Aluminum / Obsidian Active Band') in edge
assert normalize_variant('Часы', 'Google', 'Google Fitbit Edge',
                         'Google Fitbit Edge') is None
assert normalize_variant('Часы', 'Google', 'Google Fitbit Edge',
                         'Google Fitbit Edge Black') is None
print('Google device variants passed')

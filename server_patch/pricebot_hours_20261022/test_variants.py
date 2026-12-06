from variant_catalog import get_variants, normalize_variant, variant_key, find_variant


def test_no_model_only_sku():
    assert normalize_variant('Телефоны', 'Apple', 'iPhone Duo', 'iPhone Duo') is None
    assert normalize_variant('Телефоны', 'Apple', 'iPhone Duo', 'iPhone Duo 256GB Star White') is None
    assert normalize_variant('Телефоны', 'Apple', 'iPhone Duo', 'iPhone Duo 256GB Star White SIM + eSIM') is None
    assert normalize_variant('Телефоны', 'Apple', 'iPhone 18 Pro Max', 'iPhone 18 Pro Max') is None
    assert normalize_variant('Телефоны', 'Apple', 'iPhone 18 Pro Max', 'iPhone 18 Pro Max 256GB Black') is None
    assert normalize_variant('Телефоны', 'Apple', 'iPhone 18 Pro Max', 'iPhone 18 Pro Max 256GB Blue eSIM') is None
    assert normalize_variant('Наушники', 'Apple', 'AirPods Max 2', 'AirPods Max 2') is None
    assert normalize_variant('Умные колонки', 'Яндекс', 'Яндекс Станция Стрит', 'Яндекс Станция Стрит') is None


def test_exact_variants():
    duo = get_variants('Телефоны', 'Apple', 'iPhone Duo')
    assert len(duo) == 8
    assert 'iPhone Duo 512GB Night Sky eSIM' in duo
    assert find_variant('Телефоны', 'Apple', 'iPhone Duo', variant_key('iPhone Duo 512GB Night Sky eSIM')) == 'iPhone Duo 512GB Night Sky eSIM'
    assert normalize_variant('Телефоны', 'Apple', 'iPhone Duo', 'iPhone Duo 1TB White eSIM') == 'iPhone Duo 1TB Star White eSIM'
    model = 'iPhone 18 Pro Max'
    variants = get_variants('Телефоны', 'Apple', model)
    assert len(variants) == 32
    assert variants[0].startswith(f'{model} 256GB')
    variant = f'{model} 256GB Black eSIM'
    assert variant in variants
    assert find_variant('Телефоны', 'Apple', model, variant_key(variant)) == variant
    assert normalize_variant('Телефоны', 'Apple', model, variant) == variant
    assert normalize_variant('Наушники', 'Apple', 'AirPods 5', 'AirPods 5') is None
    assert normalize_variant('Наушники', 'Apple', 'AirPods 5', 'AirPods 5 Charging Case') == 'AirPods 5 Charging Case'
    assert normalize_variant('Наушники', 'Apple', 'AirPods 5', 'AirPods 5 Wireless Charging') == 'AirPods 5 Wireless'
    assert normalize_variant('Наушники', 'Apple', 'AirPods 5', 'AirPods 5 с футляром для беспроводной зарядки') == 'AirPods 5 Wireless'
    assert normalize_variant('Наушники', 'Apple', 'AirPods 5', 'AirPods 5 ANC wireless') == 'AirPods 5 ANC Wireless'
    assert normalize_variant('Наушники', 'Apple', 'AirPods 5', 'AirPods 5 (2026) Wireless Charging Case (с шумодавом)') == 'AirPods 5 ANC Wireless'
    assert find_variant('Наушники', 'Apple', 'AirPods 5', variant_key('AirPods 5 с футляром для беспроводной зарядки')) == 'AirPods 5 Wireless'
    assert normalize_variant('Наушники', 'Apple', 'AirPods 5', 'AirPods 5 (с шумодавом)') is None
    assert normalize_variant('Телефоны', 'Apple', 'iPhone 17', 'iPhone 17 128GB Blue eSIM') is None
    assert normalize_variant('Телефоны', 'Apple', 'iPhone 17', 'iPhone 17 256GB Blue eSIM') == 'iPhone 17 256GB Mist Blue eSIM'
    assert normalize_variant('Телефоны', 'Apple', 'iPhone 17 Pro', 'iPhone 17 Pro 256GB Orange eSIM') == 'iPhone 17 Pro 256GB Cosmic Orange eSIM'
    assert normalize_variant('Телефоны', 'Apple', 'iPhone Air', 'iPhone Air 256GB Black SIM + eSIM') is None
    assert normalize_variant('Телефоны', 'Apple', 'iPhone Air', 'iPhone Air 256GB Black eSIM') == 'iPhone Air 256GB Space Black eSIM'
    assert normalize_variant('Телефоны', 'Google', 'Google Pixel 10a', 'Google Pixel 10a 12/128GB Obsidian') is None
    assert normalize_variant('Телефоны', 'Samsung', 'Galaxy S26', 'Galaxy S26 12/128GB Black') is None
    assert normalize_variant('Телефоны', 'Samsung', 'Z Fold 8', 'Z Fold 8 12/256GB Violet') is None
    assert normalize_variant('Планшеты', 'Apple', 'iPad Air 11 M4', 'iPad Air 11 M4 128GB Gray Wi-Fi') == 'iPad Air 11 M4 128GB Space Gray Wi-Fi'
    assert normalize_variant('Планшеты', 'Apple', 'iPad Pro 11 M5', 'iPad Pro 11 M5 256GB Black Wi-Fi') == 'iPad Pro 11 M5 256GB Space Black Wi-Fi'
    assert normalize_variant('Ноутбуки', 'Apple', 'MacBook Air 13 M5', 'MacBook Air 13 M5 16GB / 512GB Midnight') is None
    assert normalize_variant('Ноутбуки', 'Apple', 'MacBook Air 13 M5', 'MacBook Air 13 M5 10/10 16GB / 512GB Midnight') == 'MacBook Air 13 M5 10/10 16GB RAM / 512GB Midnight'


if __name__ == '__main__':
    test_no_model_only_sku()
    test_exact_variants()
    print('variant catalog tests passed')

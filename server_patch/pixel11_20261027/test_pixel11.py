from pathlib import Path

from catalog_engine import catalog_positions
from variant_catalog import get_variants, normalize_variant, variant_key, find_variant


MODELS = {
    'Google Pixel 11': 'Google Pixel 11 12/256GB Frost',
    'Google Pixel 11 Pro': 'Google Pixel 11 Pro 16/512GB Fog',
    'Google Pixel 11 Pro XL': 'Google Pixel 11 Pro XL 16/512GB Obsidian',
    'Google Pixel 11 Pro Fold': 'Google Pixel 11 Pro Fold 16/512GB Obsidian',
}


def test_exact_pixel11_variants_from_supplier_database():
    for model, variant in MODELS.items():
        assert normalize_variant('Телефоны', 'Google', model, variant) == variant
        assert variant in get_variants('Телефоны', 'Google', model)
        assert find_variant('Телефоны', 'Google', model, variant_key(variant)) == variant
        assert ('Телефоны', 'Google', model) in catalog_positions('/root/pricebot/launch_catalog.json')


def test_incomplete_and_impossible_pixel11_variants_are_rejected():
    assert normalize_variant('Телефоны', 'Google', 'Google Pixel 11', 'Google Pixel 11') is None
    assert normalize_variant('Телефоны', 'Google', 'Google Pixel 11', 'Google Pixel 11 12/256GB') is None
    assert normalize_variant('Телефоны', 'Google', 'Google Pixel 11', 'Google Pixel 11 16/256GB Frost') is None
    assert normalize_variant('Телефоны', 'Google', 'Google Pixel 11 Pro', 'Google Pixel 11 Pro 12/512GB Fog') is None
    assert normalize_variant('Телефоны', 'Google', 'Google Pixel 11 Pro Fold', 'Google Pixel 11 Pro Fold 16/512GB Canyon') is None


def test_dji_pocket_4p_only_verified_combos():
    model = 'DJI Osmo Pocket 4P'
    variants = get_variants('Фототехника', 'DJI', model)
    assert variants == [f'{model} Standard Combo', f'{model} Vlog Combo']
    assert normalize_variant('Фототехника', 'DJI', model, 'Osmo Pocket 4P Standard combo') == f'{model} Standard Combo'
    assert normalize_variant('Фототехника', 'DJI', model, 'DJI Osmo Pocket 4P') is None
    assert normalize_variant('Фототехника', 'DJI', model, 'DJI Osmo Pocket 4P Pro White') is None
    assert ('Фототехника', 'DJI', model) in catalog_positions(Path(__file__).with_name('launch_catalog.json'))

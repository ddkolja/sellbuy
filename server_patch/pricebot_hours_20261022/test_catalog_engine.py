import json
import tempfile
from pathlib import Path

from catalog_engine import catalog_positions
from variant_catalog import get_variants


def test_new_model_appears_without_editing_launch_list():
    launch = Path(__file__).with_name('launch_catalog.json')
    base = [tuple(row) for row in json.loads(launch.read_text())['positions']]
    positions = catalog_positions(launch)
    assert positions[:len(base)] == base  # old Telegram button indexes stay valid
    assert positions.count(('Телефоны', 'Apple', 'iPhone Duo')) == 1
    assert ('Телефоны', 'Apple', 'iPhone Duo') not in base
    assert len(get_variants('Телефоны', 'Apple', 'iPhone Duo')) == 8


def test_unvalidated_supplier_text_cannot_enter_menu():
    with tempfile.TemporaryDirectory() as folder:
        policy = Path(folder) / 'launch_catalog.json'
        policy.write_text(json.dumps({'positions': [['Телефоны', 'Apple', 'iPhone 17']]}))
        positions = catalog_positions(policy)
        assert ('Телефоны', 'Apple', 'iPhone 17') == positions[0]
        assert all(model != 'iPhone Imaginary' for _, _, model in positions)


if __name__ == '__main__':
    test_new_model_appears_without_editing_launch_list()
    test_unvalidated_supplier_text_cannot_enter_menu()
    print('catalog discovery tests passed')

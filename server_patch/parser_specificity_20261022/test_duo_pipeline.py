from parser_module import _canon_iphone, _quality_verdict


def test_supplier_names_reach_exact_variants():
    cases = {
        'iphone duo white 1tb esim': 'iPhone Duo 1TB Star White eSIM',
        'iphone duo night sky 512gb esim': 'iPhone Duo 512GB Night Sky eSIM',
        'iphone duo 256gb белый': 'iPhone Duo 256GB Star White eSIM',
    }
    for raw, expected in cases.items():
        canonical, reason = _canon_iphone(raw)
        assert reason is None, (raw, reason)
        assert canonical == expected, (raw, canonical)
        verdict, reason = _quality_verdict('Apple', 'Телефоны', canonical, 250000)
        assert verdict == 'clean', (canonical, reason)


def test_incomplete_or_wrong_color_stays_hidden():
    for raw in ('iphone duo 512gb esim', 'iphone duo 512gb blue esim', 'iphone duo night sky esim'):
        canonical, reason = _canon_iphone(raw)
        assert canonical is None and reason, raw


if __name__ == '__main__':
    test_supplier_names_reach_exact_variants()
    test_incomplete_or_wrong_color_stays_hidden()
    print('iPhone Duo parsing tests passed')

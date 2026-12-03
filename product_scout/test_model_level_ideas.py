from datetime import datetime, timezone

from market_stats import Offer
from scout import Idea, render_idea, select_ideas


def test_supplier_sku_is_not_copied_into_post_idea():
    now = datetime(2026, 11, 11, 12, tzinfo=timezone.utc)
    idea = Idea(
        -1001826611558, 1382, 'Поставщик',
        'iPhone Duo 512GB Night Sky eSIM в наличии — 284 500 ₽',
        now, 9, False,
    )
    assert select_ideas([idea], today=now.date()) == [idea]
    rendered = render_idea(idea, [
        Offer('iPhone Duo 512GB Night Sky eSIM', 'Поставщик', 284500, now)
    ])
    assert '<b>Товар на рынке · iPhone Duo</b>' in rendered
    assert '512GB' not in rendered
    assert 'Night Sky' not in rendered
    assert 'eSIM' not in rendered
    assert '284 500 ₽' in rendered  # Internal statistics stay at the bottom.


def test_published_model_is_not_suggested_again():
    now = datetime(2026, 11, 11, 12, tzinfo=timezone.utc)
    idea = Idea(-1001826611558, 1382, 'Поставщик',
                'iPhone Duo 512GB Night Sky eSIM в наличии', now, 9, False)
    assert select_ideas([idea], published={'iPhone Duo'}, today=now.date()) == []

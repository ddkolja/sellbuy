from datetime import datetime, timezone

from scout import Idea, score_message, select_ideas, source_is_product


def test_user_source_and_case_groups_are_selected():
    assert source_is_product(-1001826611558, 'M.S.', set())
    assert source_is_product(-1001197587058, 'Аксессуары П7 оптом', set())
    assert not source_is_product(-1001270447450, 'ЖК Горки Парк', set())


def test_new_exact_product_beats_generic_price_list():
    assert score_message('Dyson HT03-A (Ceramic Pink) 🇬🇧-29500 NEW', -1001826611558) >= 10
    assert score_message('Акции Акции 💥', -1001745576526) == 0


def test_case_idea_included():
    now = datetime.now(timezone.utc)
    ideas = [Idea(-1001826611558, 1382, 'M.S.', 'Dyson HT03-A Ceramic Pink NEW', now, 13, False)]
    ideas += [Idea(-1001197587058, 2694, 'Аксессуары', 'Чехлы для iPhone 17 Pro Max NEW', now, 8, True)]
    assert len(select_ideas(ideas)) == 2


def test_crossposted_supplier_message_is_sent_once():
    now = datetime.now(timezone.utc)
    text = 'Продам аксессуары PITAKA. Новинки для iPhone 18 Pro в наличии.'
    ideas = [
        Idea(-1003989975253, 1, 'Горбушка', text, now, 10, True),
        Idea(-1003779344006, 2, 'Другой чат', text, now, 10, True),
    ]
    assert len(select_ideas(ideas)) == 1

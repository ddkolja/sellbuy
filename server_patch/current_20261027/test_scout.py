from datetime import date, datetime, timezone

from scout import Idea, catalog_has_mention, model_mentions, render_idea, select_ideas


def idea(text, message_id):
    return Idea(-1001826611558, message_id, 'Поставщик', text,
                datetime.now(timezone.utc), 10, False)


assert model_mentions('Новая колонка JBL PartyBox 330') == {'JBL PartyBox 330'}
assert model_mentions('DJI Mic Mini 2S') == set()
assert catalog_has_mention('Dyson Airwrap', {'Dyson Airwrap i.d. HS08 Straight+Wavy'})
assert catalog_has_mention('Dyson V15 Detect', {'Dyson V15 Detect Absolute SV47'})
assert catalog_has_mention('Dyson Supersonic', {'Dyson Supersonic HD15'})
assert not catalog_has_mention('Benks Knight Air C1', {'Dyson Supersonic HD15'})
today = date(2026, 10, 28)
offers = [idea('Новинка! iPhone 17 Pro Max 256GB в наличии', 1),
          idea('iPhone Duo 512GB Night Sky поступил в наличии', 2),
          idea('iPhone 18 Pro Max 256GB Black в наличии', 3)]
selected = select_ideas(offers, today=today)
assert {i.message_id for i in selected} == {2, 3}, selected
assert 'Анонс производителя' in render_idea(selected[0])
assert select_ideas([offers[0]], today=today) == []
assert select_ideas([offers[2]], today=date(2026, 11, 10)) == []
assert select_ideas([offers[1]], published={'iPhone Duo'}, today=today) == []
assert select_ideas([idea('iPhone Duo и iPhone 18 Pro Max в наличии', 4)], today=today) == []
assert select_ideas([idea('iPhone Duo скоро поступит', 5)], today=today) == []
assert select_ideas([idea('Новый чехол iPhone Duo в наличии', 6)], today=today) == []
assert select_ideas([idea('New iPhone Duo', 7)], today=today) == []
print('scout tests passed')

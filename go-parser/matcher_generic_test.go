package main

import "testing"

// Сопоставление семейств без канонизации: поставщик пишет эмодзи, бренд и
// маркетинговые пометки, каталог — короче. Ключ без ведущего бренда принимается,
// только если вариант каталога единственный.
func TestGenericKeyBridgesSupplierNoise(t *testing.T) {
	m := &Matcher{
		byName:  map[string][]matchedVariant{},
		byGen:   map[string][]matchedVariant{},
		byAlias: map[int64]map[string][]matchedVariant{},
	}
	add := func(id int64, name string) {
		m.byName[normalizedName(name)] = append(m.byName[normalizedName(name)], matchedVariant{id, name})
		for _, g := range genericKeys(name) {
			m.byGen[g] = append(m.byGen[g], matchedVariant{id, name})
		}
	}
	add(1, "Galaxy Watch 8 44 mm Silver")
	add(2, `Galaxy Tab S10 Lite 10.9" 6/128GB Gray`)
	add(3, "Xiaomi Book Pro 14 Ultra 5-325 24GB /1TB White JYU4750CN")

	cases := []struct {
		name string
		want int64
	}{
		{"⌚️ Samsung Galaxy Watch 8 44 mm Silver 🇮🇳", 1},
		{`Samsung Galaxy Tab S10 Lite 10.9" 5G 6/128Gb Gray 🇷🇺`, 2},
		{"Xiaomi Book Pro 14 Ultra 5-325 24GB/1TB White JYU4750CN", 3},
	}
	for _, c := range cases {
		cs := []Candidate{{Name: c.name}}
		m.match(cs, 0)
		if cs[0].MatchStatus != "exact" || cs[0].VariantID != c.want {
			t.Errorf("%q: получено %s #%d, ожидался #%d", c.name, cs[0].MatchStatus, cs[0].VariantID, c.want)
		}
	}
}

// Совпадение по ключу без бренда не должно выбирать один из двух вариантов.
func TestGenericKeyStripsBrandOnlyWhenUnique(t *testing.T) {
	m := &Matcher{byName: map[string][]matchedVariant{}, byGen: map[string][]matchedVariant{}, byAlias: map[int64]map[string][]matchedVariant{}}
	for i, name := range []string{"Samsung Galaxy S24 8/256GB Black", "Galaxy S24 8/256GB Black"} {
		id := int64(i + 1)
		m.byName[normalizedName(name)] = []matchedVariant{{id, name}}
		for _, g := range genericKeys(name) {
			m.byGen[g] = append(m.byGen[g], matchedVariant{id, name})
		}
	}
	cs := []Candidate{{Name: "Galaxy S24 8/256GB Black 5G"}}
	m.match(cs, 0)
	if cs[0].MatchStatus != "ambiguous" {
		t.Fatalf("два варианта после снятия бренда — угадывать нельзя: %+v", cs[0])
	}
}

func TestGenericKeysPrefix(t *testing.T) {
	keys := genericKeys("Samsung Galaxy Watch 8 44 mm Silver")
	if len(keys) != 2 || keys[0] != "samsung galaxy watch 8 44 mm silver" || keys[1] != "galaxy watch 8 44 mm silver" {
		t.Fatalf("ключи: %q", keys)
	}
	if got := genericKeys("iPhone 17 256GB Black"); len(got) != 1 {
		t.Fatalf("бренд в середине не снимается: %q", got)
	}
}

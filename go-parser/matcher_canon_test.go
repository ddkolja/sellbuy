package main

import "testing"

func TestMatchUsesCanonicalName(t *testing.T) {
	m := &Matcher{
		byName: map[string][]matchedVariant{
			normalizedName("iPhone 17 Pro Max 256GB Cosmic Orange eSIM"): {{ID: 7, Key: "k7"}},
		},
		byAlias: map[int64]map[string][]matchedVariant{},
	}
	cs := []Candidate{
		{Name: "iPhone 17 pro max 256 cosmic orange esim"},     // канон → exact
		{Name: "iPhone 17 Pro Max 256 Cosmic Orange eSIM CPO"}, // CPO → карантин
		{Name: "Samsung Galaxy S26 256"},                       // семейство не портировано → unmatched
		{Name: "iPhone 17 Pro Max 256GB Cosmic Orange eSIM"},   // точный матч, как раньше
	}
	m.match(cs, 1)
	want := []string{"exact", "unmatched", "unmatched", "exact"}
	for i, w := range want {
		if cs[i].MatchStatus != w {
			t.Errorf("%q: %s, want %s", cs[i].Name, cs[i].MatchStatus, w)
		}
	}
	if cs[0].VariantID != 7 || cs[1].VariantID != 0 {
		t.Errorf("variant ids: %d %d", cs[0].VariantID, cs[1].VariantID)
	}
}

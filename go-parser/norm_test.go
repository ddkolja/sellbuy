package main

import "testing"

func TestNormalizedName(t *testing.T) {
	cases := map[string]string{
		"Redmi Note 17 Pro Max 5G 8/512Gb Black 🇪🇺": "redmi note 17 pro max 5g 8/512gb black",
		"Air Pods Pro 3":         "airpods pro 3",
		"🎮Dualsense Edge white":  "dualsense edge white",
		"iPhone 17 256 Gb White": "iphone 17 256gb white",
		"Яндекс Станция Стрит Black (Черный) 🇷🇺": "яндекс станция стрит black черный",
	}
	for in, want := range cases {
		if got := normalizedName(in); got != want {
			t.Errorf("normalizedName(%q) = %q, want %q", in, got, want)
		}
	}
}

func TestQuantityRE(t *testing.T) {
	yes := []string{"от 10 шт", "от 10шт", "от 5 шт.", "from 10 pcs"}
	no := []string{"iPhone 17 256GB", "AirPods Pro 3", "от поставщика"}
	for _, s := range yes {
		if !quantityRE.MatchString(s) {
			t.Errorf("quantityRE should match %q", s)
		}
	}
	for _, s := range no {
		if quantityRE.MatchString(s) {
			t.Errorf("quantityRE should not match %q", s)
		}
	}
}

func TestDraftPhonesRequireSIM(t *testing.T) {
	if _, why := deriveDraft("Samsung Galaxy S25 12/256GB Black"); why == "" {
		t.Fatal("телефон без SIM не должен становиться черновиком")
	}
	if _, why := deriveDraft("Samsung Galaxy S25 12/256GB Black eSIM"); why != "" {
		t.Fatalf("телефон с eSIM должен проходить: %s", why)
	}
	if _, why := deriveDraft("Samsung Galaxy Tab S10 6/128GB Gray"); why != "" {
		t.Fatalf("планшет без SIM должен проходить: %s", why)
	}
}

func TestMatchWithout5GUnique(t *testing.T) {
	m := &Matcher{
		byName:  map[string][]matchedVariant{},
		byGen:   map[string][]matchedVariant{},
		byAlias: map[int64]map[string][]matchedVariant{},
		byNo5G:  map[string][]matchedVariant{},
	}
	v := matchedVariant{ID: 7, Key: "k7"}
	m.byNo5G["redmi note 17 pro max 8/512gb black"] = []matchedVariant{v}
	cs := []Candidate{{Name: "Redmi Note 17 Pro Max 5G 8/512Gb Black 🇪🇺"}}
	m.match(cs, 0)
	if cs[0].MatchStatus != "exact" || cs[0].VariantID != 7 {
		t.Fatalf("ожидался exact #7, получено %+v", cs[0])
	}

	m.byNo5G["redmi note 17 pro max 8/512gb black"] = []matchedVariant{v, {ID: 8, Key: "k8"}}
	cs = []Candidate{{Name: "Redmi Note 17 Pro Max 5G 8/512Gb Black 🇪🇺"}}
	m.match(cs, 0)
	if cs[0].MatchStatus != "unmatched" {
		t.Fatalf("два варианта без 5G — угадывать нельзя: %+v", cs[0])
	}
}

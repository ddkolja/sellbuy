package main

import "testing"

func TestNormalizedName(t *testing.T) {
	cases := map[string]string{
		"Redmi Note 17 Pro Max 5G 8/512Gb Black 🇪🇺": "redmi note 17 pro max 5g 8/512gb black",
		"Air Pods Pro 3":         "airpods pro 3",
		"🎮Dualsense Edge white":  "dualsense edge white",
		"iPhone 17 256 Gb White": "iphone 17 256gb white",
		"Яндекс Станция Стрит Black (Черный) 🇷🇺": "яндекс стрит black",
		"Яндекс Миди Оранжевый":                  "яндекс миди оранжевый",
		"Яндекс Лайт 2 без часы Коралл":          "яндекс лайт 2 без часов коралловый",
		"Яндекс Станция Мини 3 Про Серый":        "яндекс мини 3 про серый",
		"Яндекс Станция Стрит Green (Зелёная)":   "яндекс стрит green",
		"iPhone 17 Pro (Max) 256GB":              "iphone 17 pro max 256gb",
		"Mi 17 Ultra 16/1024Gb Black 🇪🇺":         "xiaomi 17 ultra 16/1tb black",
		"Xiaomi 17 Ultra 16/1024GB Starlit Green": "xiaomi 17 ultra 16/1tb starlit green",
		"Mi 15 12/512GB Green":                   "xiaomi 15 12/512gb green",
		"Xiaomi 17 Ultra 16/1TB Black":           "xiaomi 17 ultra 16/1tb black",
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

func TestAudioDraft(t *testing.T) {
	cases := []struct {
		name, brand, model, category string
	}{
		{"🎧Air Pods 4", "Apple", "AirPods 4", "Наушники"},
		{"🎧 Air Pods Pro 3", "Apple", "AirPods Pro 3", "Наушники"},
		{"Samsung Galaxy Buds 4 Black/EU/PA 🇦🇪", "Samsung", "Galaxy Buds 4", "Наушники"},
		{"Sony WH-1000XM6 Black", "Sony", "WH-1000XM6", "Наушники"},
		{"Marshall Emberton III Cream", "Marshall", "Emberton III", "Акустика"},
	}
	for _, c := range cases {
		d, why := deriveAudioDraft(c.name)
		if why != "" {
			t.Errorf("%q: отказ: %s", c.name, why)
			continue
		}
		if d.Brand != c.brand || d.Model != c.model || d.Category != c.category {
			t.Errorf("%q: получили %+v", c.name, d)
		}
	}
	if _, why := deriveAudioDraft("Чехол для AirPods 4"); why == "" {
		t.Error("чехол не должен становиться товаром")
	}
}

func TestAccessoryDraft(t *testing.T) {
	cases := []struct {
		name, brand, model string
	}{
		{"🔌Samsung 25W Type-C Black+cable (ОРИГ)", "Samsung", "25W Type-C Adapter"},
		{"🔌Apple USB Type-C 20W Power Adapter MUVV3ZM/A", "Apple", "Power Adapter 20W"},
		{"🔌Google Charger 45W USB-C White", "Google", "Charger 45W USB-C"},
		{"🔌OnePlus SUPERVOOC 120w Dual Ports GaN с кабелем Белый", "OnePlus", "SUPERVOOC 120W GaN"},
	}
	for _, c := range cases {
		d, why := deriveAccessoryDraft(c.name)
		if why != "" {
			t.Errorf("%q: отказ: %s", c.name, why)
			continue
		}
		if d.Brand != c.brand || d.Model != c.model || d.Category != "Аксессуары" {
			t.Errorf("%q: получили %+v", c.name, d)
		}
	}
	for _, n := range []string{
		"OnePlus 15 5G 12/256Gb CPH2747 Infinite Blackбез зарядки 🇪🇺",
		"⛽️Зарядная станция (Оригинал)",
		"Xiaomi Power Bank 3 10000 2USB Silver PB100DZM",
	} {
		if _, why := deriveAccessoryDraft(n); why == "" {
			t.Errorf("%q не должен становиться адаптером", n)
		}
	}
}

func TestYandexDraft(t *testing.T) {
	cases := []struct {
		name, model, category string
	}{
		{"🇷🇺Яндекс Эмби-лампа", "Яндекс Эмби-лампа", "Аксессуары"},
		{"Яндекс Станция Макс Чёрный", "Яндекс Станция Макс", "Умные колонки"},
		{"Яндекс Пульт", "Яндекс Пульт", "Аксессуары"},
	}
	for _, c := range cases {
		d, why := deriveYandexDraft(c.name)
		if why != "" {
			t.Errorf("%q: отказ: %s", c.name, why)
			continue
		}
		if d.Brand != "Яндекс" || d.Model != c.model || d.Category != c.category {
			t.Errorf("%q: получили %+v", c.name, d)
		}
	}
	if _, why := deriveYandexDraft("Яндекс Станция Миди Чёрный"); why == "" {
		t.Error("существующая колонка не должна становиться новым товаром")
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

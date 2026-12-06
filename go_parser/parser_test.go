package main

import "testing"

func TestPriceCandidates(t *testing.T) {
	cases := []struct {
		text  string
		price int
	}{
		{"Poco F9 Ultra 12/256Gb Black 🇪🇺 - 61300₽", 61300},
		{"iPhone Duo 2 TB White - 370000 🇭🇰", 370000},
		{"18 Pro 256 Gb Silver - 104500 🇺🇸 (e-sim)", 104500},
		{"iPhone 18 Pro 256GB Black - 114 700", 114700},
		{"AirPods Pro 3 полный комплект — 17 900 ₽", 17900},
		{"SSD Extreme Pro 4TB 2000 Mb/s - 60000 ₽", 60000},
		{"SSD Extreme 4TB 1050Mb/s - 56000 ₽", 56000},
		{"HONOR MagicBook Pro 14 2025 FMB-5211T - 134000 ₽", 134000},
	}
	for _, tc := range cases {
		got := parseCandidates(tc.text)
		if len(got) != 1 || got[0].PriceRUB != tc.price {
			t.Errorf("%q => %+v, want %d", tc.text, got, tc.price)
		}
	}
}

func TestRejectNonQuotes(t *testing.T) {
	for _, text := range []string{
		"iPhone 18 Pro 256GB Black",
		"iPhone 18 Pro 256GB Black в пути - 104500 ₽",
		"Куплю iPhone 18 Pro 256GB Black - 104500 ₽",
		"iPhone 18 Pro 256GB Black дефект коробки - 104500 ₽",
		"Скидки до 2026 года",
	} {
		if got := parseCandidates(text); len(got) != 0 {
			t.Errorf("non-quote %q parsed: %+v", text, got)
		}
	}
}

func TestAmbiguousPricesStayOutOfQuotes(t *testing.T) {
	for _, text := range []string{
		"AirPods Pro 3 — 17 900 ₽ → 9 500 ₽",
		"iPhone 18 Pro 256GB Black — 114700 ₽ / 105000 ₽",
	} {
		if got := parseCandidates(text); len(got) != 0 {
			t.Errorf("ambiguous prices must be reviewed, got %+v", got)
		}
	}
}

func TestPriceComparison(t *testing.T) {
	e := Event{ChatID: 1, MessageID: 2, Text: "Poco F9 Ultra 12/256Gb Black - 61300₽", PythonItems: []LegacyItem{{Price: 61300, Name: "Poco F9 Ultra 12/256Gb Black"}}}
	result, err := compare(e)
	if err != nil || !result.SamePriceMultiset || !result.SameVariantMultiset {
		t.Fatal("same price should match")
	}
	e.PythonItems[0].Name = "Poco F9 Ultra 16/512Gb Black"
	result, err = compare(e)
	if err != nil || !result.SamePriceMultiset || result.SameVariantMultiset {
		t.Fatal("same price on a different variant should not match")
	}
	e.PythonItems[0].Price = 71300
	result, err = compare(e)
	if err != nil || result.SamePriceMultiset {
		t.Fatal("different price should be flagged")
	}
}

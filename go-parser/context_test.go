package main

import "testing"

// Фрагмент реального прайса (источник 2, сообщение 8636 на проде).
const realPriceFragment = `🎧Air Pods 4 - 8500 🇮🇳
🎧Air Pods Pro 3 - 16900 🇮🇳


✏️ Pencil Pro - 9500 🇪🇺


              📱iPhone📱


18 Pro 256 Gb Black - 108000 🇺🇸(e-sim)
18 Pro 256 Gb Glacier - 115500 🇭🇰
18 Pro 256 Gb Glacier - 115600 🇪🇺
18 Pro Max 1 TB Black - 174500 🇯🇵(e-sim)

Air 256 Gb Blue - 71200 🇪🇺

⌚️ Apple Watch
18 Pro 256 Gb Black - 1000 🇪🇺
`

func TestSectionContextAndRegionSIM(t *testing.T) {
	cs := parseCandidates(realPriceFragment)
	byLine := map[string]Candidate{}
	for _, c := range cs {
		byLine[c.Name+"|"+c.Region] = c
	}
	for _, name := range []string{"iPhone 18 Pro 256 Gb Black", "iPhone 18 Pro 256 Gb Glacier", "iPhone 18 Pro Max 1 TB Black", "iPhone Air 256 Gb Blue"} {
		found := false
		for _, c := range cs {
			if c.Name == name {
				found = true
			}
		}
		if !found {
			t.Errorf("нет кандидата %q; получено %+v", name, cs)
		}
	}
	// после другого заголовка (⌚️ Apple Watch) контекст сброшен
	for _, c := range cs {
		if c.PriceRUB == 1000 && c.Name != "18 Pro 256 Gb Black" {
			t.Errorf("контекст не сброшен: %q", c.Name)
		}
	}
	_ = byLine
}

func TestIPhoneSimForRegion(t *testing.T) {
	cases := []struct{ model, region, want string }{
		{"17 pro max 256gb", "US", "eSIM"},
		{"18 pro 256gb", "US", "eSIM"}, // eSIM-страны: 14+ (расширение эталона)
		{"18 pro 256gb", "JP", "eSIM"},
		{"18 pro 256gb", "EU", "SIM + eSIM"},
		{"18 pro 256gb", "KR", "SIM + eSIM"},
		{"17 pro 256gb", "HK", "SIM + eSIM"},
		{"16 pro 256gb", "HK", "2 SIM"},
		{"18 pro 256gb", "HK", "SIM + eSIM"}, // решение владельца 2026-12-04
		{"18 pro 256gb", "CN", ""},
		{"17 256gb", "CN", "2 SIM"},
		{"air 256gb", "CN", "eSIM"},
		{"17e 256gb", "US", "SIM + eSIM"},
		{"se 64gb", "US", "SIM + eSIM"},
		{"17 pro 256gb", "", ""},
	}
	for _, c := range cases {
		if got := iphoneSimForRegion(c.model, c.region); got != c.want {
			t.Errorf("%q %q: got %q, want %q", c.model, c.region, got, c.want)
		}
	}
	if got := flagISO("🇭🇰"); got != "HK" {
		t.Errorf("flagISO: %q", got)
	}
	if got := withRegionSIM("iPhone 17 Pro 256GB Black eSIM", "🇭🇰"); got != "iPhone 17 Pro 256GB Black eSIM" {
		t.Errorf("SIM из строки должен быть главнее региона: %q", got)
	}
	if got := withRegionSIM("iPhone 18 Pro 256GB Black", "🇭🇰"); got != "iPhone 18 Pro 256GB Black SIM + eSIM" {
		t.Errorf("HK+18 → SIM + eSIM: %q", got)
	}
}

func TestGalaxySectionContext(t *testing.T) {
	txt := "Прайс Galaxy S\n\n➖➖➖➖➖➖➖➖➖➖➖➖\n• S25 12/256Gb (SM-S931B) Mint 🇮🇳 - 49000₽\n• S26 Ultra 12/256Gb Black 🇷🇺 - 99000₽\n➖➖➖➖➖➖➖➖➖➖➖➖\nПрайс Прочее\n• Xiaomi Power Bank 3 10000 2USB Silver PB100DZM  - 1700₽\n• A57 5G 8/256Gb Black - 30000₽\n"
	cs := parseCandidates(txt)
	var names []string
	for _, c := range cs {
		names = append(names, c.Name)
	}
	want := []string{"Galaxy S25 12/256Gb (SM-S931B) Mint 🇮🇳", "Galaxy S26 Ultra 12/256Gb Black 🇷🇺", "Xiaomi Power Bank 3 10000 2USB Silver PB100DZM", "A57 5G 8/256Gb Black"}
	if len(names) != len(want) {
		t.Fatalf("got %q", names)
	}
	for i := range want {
		if names[i] != want[i] {
			t.Errorf("%d: got %q want %q", i, names[i], want[i])
		}
	}
}

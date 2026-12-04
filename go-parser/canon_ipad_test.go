package main

import "testing"

// Ожидания сняты с реального вывода Python _canon_ipad (parser_module.py).
func TestCanonIPadParity(t *testing.T) {
	cases := []struct{ in, want, reject string }{
		{"ipad pro 13 m5 1tb silver wi-fi", "iPad Pro 13 M5 · 1TB · Silver · Wi-Fi", ""},
		{"ipad pro 11 (m4) 256gb space black lte", "iPad Pro 11 M4 · 256GB · Space Black · Cellular", ""},
		{"ipad air 11 m3 128gb blue wifi", "iPad Air 11 M3 · 128GB · Blue · Wi-Fi", ""},
		{"ipad air 13 m2 512gb starlight cellular nano", "iPad Air 13 M2 · 512GB · Starlight · Cellular · Nano", ""},
		{"ipad mini 7 128gb purple wi-fi", "iPad mini 7 · 128GB · Purple · Wi-Fi", ""},
		{"ipad mini 7 256 gray esim", "iPad mini 7 · Grey · Cellular", ""}, // «256» без gb — как в эталоне
		{"ipad 10 64gb pink wifi", "iPad 10 · 64GB · Pink · Wi-Fi", ""},
		{"ipad 11 128gb yellow wi-fi 2025", "iPad 11 · 128GB · Yellow · Wi-Fi", ""},
		{"ipad pro 13 М5 512gb black", "iPad Pro 13 M5 · 512GB · Black", ""}, // кириллическая М
		{"magic keyboard ipad pro 13", "", "iPad: аксессуар (клавиатура/чехол/перо)"},
		{"ipad pro 11 256gb", "iPad Pro 11 · 256GB", ""},
		{"ipad mini", "", "iPad mini без поколения"},
		{"ipad 256gb silver", "", "iPad без модели/поколения"},
		{"ipad pro m4 11 2tb", "iPad Pro 11 M4 · 2TB", ""},
		{"ipro 13 m5 1tb", "iPad Pro 13 M5 · 1TB", ""},
		{"ipad air 2025 m3 13 256 grey sim", "iPad Air 13 M3 · Grey · Cellular", ""},
	}
	for _, c := range cases {
		got, rej := canonIPad(c.in)
		if got != c.want || rej != c.reject {
			t.Errorf("%q: got (%q, %q), want (%q, %q)", c.in, got, rej, c.want, c.reject)
		}
	}
}

func TestCanonicalizeNameDispatchIPad(t *testing.T) {
	if got, _ := canonicalizeName("Apple iPad Air 11\" M3 128GB Blue Wi-Fi"); got == "" {
		t.Errorf("iPad не канонизирован")
	}
	if got, rej := canonicalizeName("Чехол для iPad Pro 13"); got != "" || rej != "" {
		t.Errorf("чехол не должен канонизироваться: %q %q", got, rej)
	}
}

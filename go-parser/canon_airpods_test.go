package main

import "testing"

// Ожидания сняты с Python-эталона (AirPods) и с каталога прода (Air, Duo).
func TestCanonicalizeAirPodsAirDuo(t *testing.T) {
	cases := []struct{ in, want, reject string }{
		{"🎧Air Pods Max 2 Orange", "AirPods Max 2 Orange", ""},
		{"🎧 Apple AirPods Max 2 Purple", "AirPods Max 2 Purple", ""},
		{"AirPods Max 2026 Starlight", "AirPods Max 2 Starlight", ""},
		{"AirPods Max USB-C Blue", "AirPods Max 2024 USB-C Blue", ""},
		{"AirPods Pro 3", "AirPods Pro 3", ""},
		{"AirPods Pro 2 USB-C", "AirPods Pro 2 USB-C", ""},
		{"Air Pods 4 ANC", "AirPods 4 ANC", ""},
		{"AirPods Pro", "", "AirPods Pro без поколения (2/3?)"},
		{"AirPods", "", "AirPods без поколения"},
		{"EarPods USB-C", "EarPods USB-C", ""},
		{"Чехол Uniq для AirPods Pro 3", "", ""},
		{"Apple iPhone 17 Air 256Gb eSIM Gold", "iPhone Air 256GB Light Gold eSIM", ""},
		{"Apple iPhone 17 Air 512Gb eSIM Blue", "iPhone Air 512GB Sky Blue eSIM", ""},
		{"iPhone Air 1 TB black", "iPhone Air 1TB Space Black eSIM", ""},
		{"iPhone Duo 2 TB Night Sky", "iPhone Duo 2TB Night Sky eSIM", ""},
		{"iPhone Duo 256 Gb White", "iPhone Duo 256GB Star White eSIM", ""},
	}
	for _, c := range cases {
		got, rej := canonicalizeName(c.in)
		if got != c.want || rej != c.reject {
			t.Errorf("%q: got (%q, %q), want (%q, %q)", c.in, got, rej, c.want, c.reject)
		}
	}
}

func TestGenericKey(t *testing.T) {
	same := [][2]string{
		{"Redmi Note 17 Pro Max 5G 8/256Gb Green 🇪🇺", "Redmi Note 17 Pro Max 8/256GB Green"},
		{"Poco F8 Pro 12/512 GB NFC Black", "Poco F8 Pro 12/512GB Black"},
	}
	for _, p := range same {
		if a, b := genericKey(p[0]), genericKey(p[1]); a != b {
			t.Errorf("ключи различаются: %q vs %q", a, b)
		}
	}
	if genericKey("Redmi Note 17 4G 6/256Gb Purple") == genericKey("Redmi Note 17 6/256Gb Purple") {
		t.Error("4G не должен совпадать с базовой моделью")
	}
}

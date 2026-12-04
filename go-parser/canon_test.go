package main

import "testing"

// Ожидания сняты с Python-эталона (_canonicalize_name / _canon_iphone),
// кроме поколений 18+, которые эталон не знал.
func TestCanonicalizeNameIPhone(t *testing.T) {
	cases := []struct{ in, want, reject string }{
		{"iPhone 17 Pro Max 256GB Cosmic Orange eSIM", "iPhone 17 Pro Max 256GB Cosmic Orange eSIM", ""},
		{"iPHONE 18 PRO 512 black 2 sim", "iPhone 18 Pro 512GB Black 2 SIM", ""},
		{"Apple iPhone 16 Pro 256gb Black Titanium nano sim", "iPhone 16 Pro 256GB Black Titanium SIM", ""},
		{"iPhone 17 Air 256 Sky Blue esim", "iPhone Air 256GB Sky Blue eSIM", ""},
		{"iPhone 17e 128 white", "iPhone 17e 128GB White", ""},
		{"iPhone 15 Plus 128 blak", "iPhone 15 Plus 128GB Black", ""},
		{"iPhone 16 Pro Max 1TB Desert Titanium", "iPhone 16 Pro Max 1TB Desert Titanium", ""},
		{"iPhone 17 256 Lavemder sim + esim", "iPhone 17 256GB Lavender SIM + eSIM", ""},
		{"iPhone SE 64 black", "iPhone SE 64GB Black", ""},
		{"iPhone 12 128 black", "", "устаревшая модель iPhone 12 — не продаём"},
		{"iPhone 17 Pro 256 CPO", "", "CPO/восстановленный — не новый товар"},
		{"iPhone 17 Pro Cosmic Orange", "", "iPhone без объёма памяти"},
		{"iPhone Pro 256 black", "", "iPhone без модели (какой именно?)"},
		{"iPhone 17 Pro 256 под заказ", "", "под заказ — не в наличии"},
		{"iPhone 17 Pro 256 black white silver", "", "перечисление нескольких цветов в одной строке"},
		{"iPhone 17 Pro 256 уценка", "", "уценка/нестандартная комплектация — на ручную проверку"},
		// форматы из реального прайса (выгрузка с прода)
		{"Apple iPhone 17 Pro 256Gb SIM+eSIM Blue", "iPhone 17 Pro 256GB Blue SIM + eSIM", ""},
		{"Apple iPhone 18 Pro Max 256Gb eSIM Burgundy", "iPhone 18 Pro Max 256GB Burgundy eSIM", ""},
		{"iPhone 18 Pro 256 Gb Glacier sim+e-sim", "iPhone 18 Pro 256GB Glacier SIM + eSIM", ""},
		{"iPhone 18 Pro 1 TB Black e-sim", "iPhone 18 Pro 1TB Black eSIM", ""},
		{"чехол iphone 17 pro", "", ""},
		{"Samsung Galaxy S26 256", "", ""},
	}
	for _, c := range cases {
		got, rej := canonicalizeName(c.in)
		if got != c.want || rej != c.reject {
			t.Errorf("%q: got (%q, %q), want (%q, %q)", c.in, got, rej, c.want, c.reject)
		}
	}
}

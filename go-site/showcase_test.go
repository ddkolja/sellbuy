package main

import "testing"

func TestShowcaseCategory(t *testing.T) {
	cases := []struct{ category, brand, model, want string }{
		{"Телефоны", "Apple", "iPhone 17", "Телефоны"},
		{"Планшеты", "Apple", "iPad mini 7", "Планшеты"},
		{"Часы", "Apple", "Apple Watch Ultra 3", "Смарт-часы"},
		{"Умные колонки", "Яндекс", "Алиса", "Акустика"},
		{"Акустика", "JBL", "JBL PartyBox 330", "Акустика"},
		{"Наушники", "Apple", "AirPods Pro 3", "Акустика"},
		{"Консоли", "Nintendo", "Nintendo Switch 2", "Консоли"},
		{"Игры", "Rockstar Games", "Grand Theft Auto VI", "Консоли"},
		{"Аксессуары", "Sony", "DualSense", "Консоли"},
		{"Аксессуары", "Apple", "Magic Keyboard", "Аксессуары"},
		{"Чехлы", "UAG", "Чехлы для iPhone 17", "Аксессуары"},
		{"Чехлы", "Pitaka", "Чехлы для iPhone 17", ""},
		{"Чехлы", "PITAKA ", "Чехлы для iPhone 17", ""},
		{"Ноутбуки", "Apple", "MacBook Air", ""},
		{"Красота", "Dyson", "Airwrap", ""},
	}
	for _, c := range cases {
		if got := showcaseCategory(c.category, c.brand, c.model); got != c.want {
			t.Errorf("showcaseCategory(%q,%q,%q) = %q, want %q", c.category, c.brand, c.model, got, c.want)
		}
	}
}

func TestCatalogRubric(t *testing.T) {
	cases := []struct{ category, brand, model, want string }{
		{"Часы", "Apple", "Apple Watch SE 3", "Apple Watch SE"},
		{"Часы", "Apple", "Apple Watch Ultra 3", "Apple Watch Ultra"},
		{"Часы", "Apple", "Apple Watch Series 11", "Apple Watch Series"},
		{"Часы", "Samsung", "Galaxy Watch 8", "Galaxy Watch"},
		{"Часы", "Google", "Google Fitbit Edge", "Google"},
		{"Планшеты", "Apple", "iPad mini 7", "iPad mini"},
		{"Планшеты", "Apple", "iPad 11", "iPad"},
		{"Планшеты", "Apple", "iPad Air 13 M4", "iPad Air"},
		{"Аксессуары", "Sony", "DualSense", "Геймпады"},
		{"Аксессуары", "Apple", "Pencil Pro", "Стилусы"},
		{"Аксессуары", "Apple", "Magic Mouse", "Клавиатуры и мыши"},
		{"Аксессуары", "Apple", "MagSafe Charger", "Зарядки"},
		{"Аксессуары", "PLAUD", "Plaud NotePin S", "Диктофоны"},
		{"Чехлы", "UAG", "Чехлы для iPhone 18/17 Pro", "Чехлы для iPhone"},
		{"Чехлы", "UAG", "Чехлы для Galaxy S26 Ultra", "Чехлы для Galaxy"},
		{"Чехлы", "UAG", "Чехлы для AirPods Pro 3", "Чехлы для AirPods"},
		{"Акустика", "JBL", "JBL PartyBox 330", "Портативные колонки"},
	}
	for _, c := range cases {
		if got := catalogRubric(c.category, c.brand, c.model); got != c.want {
			t.Errorf("catalogRubric(%q,%q,%q) = %q, want %q", c.category, c.brand, c.model, got, c.want)
		}
	}
}

func TestOldCategoryNames(t *testing.T) {
	for in, want := range map[string]string{"Часы": "Смарт-часы", "Чехлы": "Аксессуары", "Наушники": "Акустика", "Телефоны": "Телефоны", "": ""} {
		if got := oldCategoryNames(in); got != want {
			t.Errorf("oldCategoryNames(%q) = %q, want %q", in, got, want)
		}
	}
}

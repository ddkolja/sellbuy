package main

import (
	"strings"
	"testing"
)

func TestGroupThousands(t *testing.T) {
	cases := map[int]string{0: "0", 651: "651", 1729: "1\u00a0729", 1000000: "1\u00a0000\u00a0000"}
	for in, want := range cases {
		if got := groupThousands(in); got != want {
			t.Fatalf("groupThousands(%d) = %q, want %q", in, got, want)
		}
	}
}

func TestBuildHomeCategoriesOrderAndSkipsUnknown(t *testing.T) {
	counts := map[string]int{"Смарт-часы": 169, "Телефоны": 447, "Аксессуары": 94, "Ноутбуки": 0}
	got := buildHomeCategories(counts, map[string]string{"Смарт-часы": "/db/watch.jpg"})
	if len(got) != 3 || got[0].Name != "Телефоны" || got[1].Name != "Смарт-часы" || got[2].Name != "Аксессуары" {
		t.Fatalf("categories = %+v, want Телефоны, Смарт-часы, Аксессуары", got)
	}
	if got[1].Photo != "/db/watch.jpg" {
		t.Fatalf("Смарт-часы photo = %q, want DB photo", got[1].Photo)
	}
}

func TestHomePhotoPrefersTheme(t *testing.T) {
	if got := homePhoto("Телефоны", "/db.png"); got != themeAssets+"iphone-18-pro-silver.png" {
		t.Fatalf("Телефоны photo = %q", got)
	}
	if got := homePhoto("Часы", "/db.png"); got != "/db.png" {
		t.Fatalf("Часы photo = %q, want DB photo", got)
	}
}

func TestHomeFromRowsUsesRealProducts(t *testing.T) {
	counts := map[string]int{"Телефоны": 447, "Планшеты": 187, "Смарт-часы": 169}
	featured := map[string]homeFeatured{
		"Телефоны": {Title: "Google Pixel 11", Category: "Телефоны", URL: "/product/google-pixel-11/", Photo: "/db/pixel.png"},
		"Планшеты": {Title: "iPad Pro 13", Category: "Планшеты", URL: "/product/ipad-pro-13/", Photo: "/db/ipad.png"},
	}
	d := homeFromRows(counts, featured)
	if d.TotalText != "803" || d.CategoryCount != 3 {
		t.Fatalf("totals = %q/%d", d.TotalText, d.CategoryCount)
	}
	if len(d.Featured) != 2 || d.Featured[0].Title != "Google Pixel 11" || d.Featured[1].Title != "iPad Pro 13" {
		t.Fatalf("featured = %+v", d.Featured)
	}
	if d.Featured[1].Photo != "/db/ipad.png" {
		t.Fatalf("featured photo = %q, want own product photo", d.Featured[1].Photo)
	}
}

func TestNormalizePhoto(t *testing.T) {
	cases := map[string]string{
		"https://verandaby.ru/wp-content/uploads/2026/10/x.jpg":   "/wp-content/uploads/2026/10/x.jpg",
		"https://verandaby.shop/wp-content/uploads/2026/10/x.jpg": "/wp-content/uploads/2026/10/x.jpg",
		"/wp-content/uploads/2026/10/x.jpg":                       "/wp-content/uploads/2026/10/x.jpg",
		"":                                                        "",
	}
	for in, want := range cases {
		if got := normalizePhoto(in); got != want {
			t.Fatalf("normalizePhoto(%q) = %q, want %q", in, got, want)
		}
	}
}

func TestHomeRendersNumbersAndLinks(t *testing.T) {
	out, err := renderHomeHTML(homeData{
		TotalText:     "1\u00a0729",
		CategoryCount: 15,
		Categories:    []homeCategory{{Name: "Телефоны", URL: "/catalog/?cat=%D0%A2", Count: 447, Photo: "/p.png"}},
		Featured:      []homeFeatured{{Title: "Google Pixel 11", Category: "Телефоны", URL: "/product/google-pixel-11/", Photo: "/x.png"}},
	})
	if err != nil {
		t.Fatal(err)
	}
	s := string(out)
	for _, want := range []string{"1\u00a0729", "позиций в 15 категориях", "447 позиций", "/catalog/?cat=", "/product/google-pixel-11/", "Телефоны"} {
		if !strings.Contains(s, want) {
			t.Fatalf("главная не содержит %q", want)
		}
	}
	for _, bad := range []string{"verandaby.ru", "Фото:", "Смартфоны", "iPhone Duo", "AirPods Pro 3"} {
		if strings.Contains(s, bad) {
			t.Fatalf("главная содержит %q", bad)
		}
	}
}

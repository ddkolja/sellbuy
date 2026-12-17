package main

import (
	"html/template"
	"strings"
	"testing"
)

func TestExactChoice(t *testing.T) {
	var products []product
	for i, name := range []string{"256GB Black SIM + eSIM", "256GB Black eSIM", "256GB White eSIM", "512GB Black eSIM", "512GB Sage eSIM"} {
		products = append(products, product{ID: int64(i + 1), Title: "iPhone 17 " + name, Category: "Телефоны", Model: "iPhone 17", URL: template.URL("/product/" + string(rune('a'+i)) + "/")})
	}
	c := choices(products[1], products)
	if len(c) != 3 || len(c[0].Options) != 2 || len(c[1].Options) != 2 || len(c[2].Options) != 2 {
		t.Fatalf("incorrect options %+v", c)
	}
	if c[0].Options[1].Product.ID != 3 || c[1].Options[1].Product.ID != 4 {
		t.Fatal("Wrong SKU")
	}
	var b strings.Builder
	if err := productTmpl.Execute(&b, detailsData{product: products[1], Gallery: []string{"/1.png", "/2.png"}, Variants: products, Choices: c}); err != nil {
		t.Fatal(err)
	}
	for _, s := range []string{`data-id="2"`, "/2.png", "/product/e/", "Цена по запросу", "/product/c/"} {
		if !strings.Contains(b.String(), s) {
			t.Fatal(s)
		}
	}
}

func TestStartingVariant(t *testing.T) {
	g := modelGroup{Products: []product{{ID: 1, Photo: "/1"}, {ID: 2, Price: 100}, {ID: 3, Price: 100, Photo: "/3"}}, Starting: 100}
	if g.Landing().ID != 3 {
		t.Fatal("starting price must target same price")
	}
}
func TestCatalogAttributes(t *testing.T) {
	for _, c := range []struct {
		category, model, tail string
		want                  [4]string
	}{
		{"Планшеты", "iPad Pro 11 M5", "512GB Space Black Wi-Fi", [4]string{"Space Black", "512GB", "Wi-Fi"}},
		{"Ноутбуки", "MacBook Pro 14 M5", "Max 18/32 36GB RAM / 2TB Space Black", [4]string{"Space Black", "2TB", "36GB", "Max 18/32"}},
		{"Часы", "Apple Watch SE 3", "40mm Midnight M/L", [4]string{"40mm", "Midnight M/L"}},
	} {
		if got := fields(product{Category: c.category, Model: c.model, Title: c.model + " " + c.tail}); got != c.want {
			t.Fatalf("%v", got)
		}
	}
}

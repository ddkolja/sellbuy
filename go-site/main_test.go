package main

import (
	"testing"
	"time"
)

func TestMoscowPriceFreshness(t *testing.T) {
	msk, _ := time.LoadLocation("Europe/Moscow")
	day := time.Date(2026, 11, 26, 12, 0, 0, 0, msk)
	p := product{RegularPrice: 10000, PriceKnown: true, PriceAt: day.Unix()}
	if got := moscowPrice(p, day); got != 10000 {
		t.Fatalf("fresh price = %d", got)
	}
	if got := moscowPrice(p, day.Add(24*time.Hour)); got != 0 {
		t.Fatalf("stale price = %d", got)
	}
	if got := moscowPrice(p, day.Add(-4*time.Hour)); got != 0 {
		t.Fatalf("outside sales hours = %d", got)
	}
	current := int64(12000)
	p.LivePrice = &current
	if got := moscowPrice(p, day); got != current {
		t.Fatalf("live price = %d", got)
	}
}

func TestValidOrder(t *testing.T) {
	b := orderRequest{RequestID: "a-valid-unique-request-id", Name: "Иван", Phone: "+7 999 123 45 67", Delivery: "pickup"}
	b.Items = append(b.Items, struct {
		ID       int64 `json:"id"`
		Quantity int   `json:"quantity"`
	}{ID: 1, Quantity: 1})
	if !validOrder(b) {
		t.Fatal("valid quote rejected")
	}
	b.Delivery = "cdek"
	if validOrder(b) {
		t.Fatal("delivery without address accepted")
	}
}

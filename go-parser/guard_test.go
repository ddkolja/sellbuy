package main

import "testing"

func TestOutsideCorridor(t *testing.T) {
	cases := []struct {
		price  int
		median float64
		want   bool
	}{
		{1915100, 186500, true}, // реальная опечатка из прайса: 191510 → 1915100
		{186500, 186500, false},
		{187300, 186500, false},
		{299000, 186500, true},  // > 1.6×
		{90000, 186500, true},   // < 0.5×
		{120000, 186500, false}, // распродажа в пределах коридора
		{100, 0, false},         // нет медианы
	}
	for _, c := range cases {
		if got := outsideCorridor(c.price, c.median); got != c.want {
			t.Errorf("%d vs %.0f: got %v, want %v", c.price, c.median, got, c.want)
		}
	}
}

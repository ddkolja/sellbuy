package main

import "testing"

func TestVariantsWord(t *testing.T) {
	cases := map[int]string{
		1:   "вариант",
		2:   "варианта",
		4:   "варианта",
		5:   "вариантов",
		11:  "вариантов",
		12:  "вариантов",
		21:  "вариант",
		22:  "варианта",
		111: "вариантов",
		112: "вариантов",
		121: "вариант",
	}
	for n, want := range cases {
		if got := variantsWord(n); got != want {
			t.Fatalf("variantsWord(%d) = %q, want %q", n, got, want)
		}
	}
}

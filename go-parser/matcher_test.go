package main

import "testing"

func TestExactVariantMatcher(t *testing.T) {
	m := &Matcher{byName: map[string][]matchedVariant{
		normalizedName("Poco F9 Ultra 12/256GB Black"): {{ID: 42, Key: "real-key"}},
		normalizedName("iPhone Test 256GB Black eSIM"): {{ID: 1, Key: "a"}, {ID: 2, Key: "b"}},
	}}
	candidates := []Candidate{
		{Name: "Poco F9 Ultra 12/256Gb Black 🇪🇺", PriceRUB: 61300},
		{Name: "iPhone Test 256GB Black eSIM", PriceRUB: 100000},
		{Name: "iPhone Test 512GB Black eSIM", PriceRUB: 110000},
	}
	m.match(candidates, 4)
	if candidates[0].VariantID != 42 || candidates[0].MatchStatus != "exact" {
		t.Fatalf("exact: %+v", candidates[0])
	}
	if candidates[1].VariantID != 0 || candidates[1].MatchStatus != "ambiguous" {
		t.Fatalf("ambiguous: %+v", candidates[1])
	}
	if candidates[2].VariantID != 0 || candidates[2].MatchStatus != "unmatched" {
		t.Fatalf("unmatched: %+v", candidates[2])
	}
}

func TestSourceScopedApprovedAlias(t *testing.T) {
	m := &Matcher{byAlias: map[int64]map[string][]matchedVariant{
		4: {normalizedName("Poco F9 256Gb Black"): {{ID: 42, Key: "poco"}}},
	}}
	first := []Candidate{{Name: "Poco F9 256GB Black"}}
	m.match(first, 4)
	if first[0].VariantID != 42 || first[0].MatchStatus != "exact" {
		t.Fatalf("confirmed alias: %+v", first[0])
	}
	second := []Candidate{{Name: "Poco F9 256GB Black"}}
	m.match(second, 5)
	if second[0].MatchStatus != "unmatched" {
		t.Fatalf("alias leaked across sources: %+v", second[0])
	}
}

func TestConfirmedIPhone17ProColourAliases(t *testing.T) {
	if normalizedName("iPhone 17 Pro Max 512GB blue SIM + eSIM") !=
		normalizedName("iPhone 17 Pro Max 512GB Deep Blue SIM + eSIM") {
		t.Fatal("confirmed Deep Blue alias did not match")
	}
	if normalizedName("iPhone 17 Pro 256GB orange SIM + eSIM") !=
		normalizedName("iPhone 17 Pro 256GB Cosmic Orange SIM + eSIM") {
		t.Fatal("confirmed Cosmic Orange alias did not match")
	}
}

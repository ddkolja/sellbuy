package main

import "testing"

func TestMatchNoSIMUnique(t *testing.T) {
	mk := func(names ...string) *Matcher {
		m := &Matcher{byName: map[string][]matchedVariant{}, byNoSIM: map[string][]matchedVariant{}, byAlias: map[int64]map[string][]matchedVariant{}}
		for i, n := range names {
			v := matchedVariant{int64(i + 1), n}
			m.byName[normalizedName(n)] = append(m.byName[normalizedName(n)], v)
			m.byNoSIM[stripSIM(normalizedName(n))] = append(m.byNoSIM[stripSIM(normalizedName(n))], v)
		}
		return m
	}
	// один SIM-вариант → сопоставляем
	cs := []Candidate{{Name: "iPhone 17 256 Gb Black"}}
	mk("iPhone 17 256GB Black SIM + eSIM").match(cs, 0)
	if cs[0].MatchStatus != "exact" {
		t.Errorf("один вариант должен сопоставиться: %+v", cs[0])
	}
	// два SIM-варианта → не угадываем
	cs = []Candidate{{Name: "iPhone 17 256 Gb Black"}}
	mk("iPhone 17 256GB Black SIM + eSIM", "iPhone 17 256GB Black eSIM").match(cs, 0)
	if cs[0].MatchStatus == "exact" {
		t.Errorf("два варианта — угадывать нельзя: %+v", cs[0])
	}
	// флаг есть → правило региона, а не «единственный»
	cs = []Candidate{{Name: "iPhone 18 Pro 256 Gb Black", Region: "🇭🇰"}}
	mk("iPhone 18 Pro 256GB Black SIM + eSIM").match(cs, 0)
	if cs[0].MatchStatus != "exact" {
		t.Errorf("HK iPhone 18 → SIM + eSIM: %+v", cs[0])
	}
}

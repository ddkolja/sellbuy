package main

import (
	"encoding/json"
	"os"
	"regexp"
	"strings"
	"time"
)

type matchedVariant struct {
	ID  int64
	Key string
}

type Matcher struct {
	path    string
	modTime time.Time
	byName  map[string][]matchedVariant
}

var storageSpaceRE = regexp.MustCompile(`(?i)(\d+)\s+(gb|tb|гб|тб)\b`)
var trimPunctRE = regexp.MustCompile(`[•*.,:;()\[\]{}]`)

func normalizedName(name string) string {
	name = regionRE.ReplaceAllString(name, "")
	name = strings.ToLower(strings.TrimSpace(name))
	name = strings.NewReplacer("ё", "е", "гб", "gb", "тб", "tb").Replace(name)
	name = storageSpaceRE.ReplaceAllString(name, "$1$2")
	name = trimPunctRE.ReplaceAllString(name, " ")
	// These two seller colour shorthands are explicitly recorded for the
	// iPhone 17 Pro family in the curated variant catalog.
	if strings.Contains(name, "iphone 17 pro") {
		padded := " " + name + " "
		if !strings.Contains(padded, " deep blue ") {
			padded = strings.ReplaceAll(padded, " blue ", " deep blue ")
		}
		if !strings.Contains(padded, " cosmic orange ") {
			padded = strings.ReplaceAll(padded, " orange ", " cosmic orange ")
		}
		name = strings.TrimSpace(padded)
	}
	return strings.Join(strings.Fields(name), " ")
}

func (m *Matcher) load() error {
	stat, err := os.Stat(m.path)
	if err != nil {
		return err
	}
	if m.byName != nil && !stat.ModTime().After(m.modTime) {
		return nil
	}
	raw, err := os.ReadFile(m.path)
	if err != nil {
		return err
	}
	var snapshot struct {
		Models []struct {
			Variants []struct {
				ID   int64  `json:"id"`
				Name string `json:"name"`
				Key  string `json:"key"`
			} `json:"variants"`
		} `json:"models"`
	}
	if err := json.Unmarshal(raw, &snapshot); err != nil {
		return err
	}
	byName := make(map[string][]matchedVariant)
	for _, model := range snapshot.Models {
		for _, v := range model.Variants {
			if v.ID <= 0 || v.Key == "" {
				continue
			}
			key := normalizedName(v.Name)
			if key != "" {
				byName[key] = append(byName[key], matchedVariant{v.ID, v.Key})
			}
		}
	}
	m.byName, m.modTime = byName, stat.ModTime()
	return nil
}

func (m *Matcher) match(candidates []Candidate) {
	for i := range candidates {
		matches := m.byName[normalizedName(candidates[i].Name)]
		switch len(matches) {
		case 0:
			candidates[i].MatchStatus = "unmatched"
		case 1:
			candidates[i].MatchStatus = "exact"
			candidates[i].VariantID = matches[0].ID
			candidates[i].VariantKey = matches[0].Key
		default:
			candidates[i].MatchStatus = "ambiguous"
		}
	}
}

package main

import (
	"regexp"
	"strings"
)

type detailsData struct {
	product
	Gallery  []string
	Variants []product
	Choices  []choice
}
type choice struct {
	Label   string
	Options []option
}
type option struct {
	Value   string
	Product product
	Current bool
}

var phoneAttributes = regexp.MustCompile(`(?i)^((?:[0-9]+/)?[0-9]+(?:GB|TB)) (.+?)(?: (SIM \+ eSIM|eSIM|Dual SIM|2 SIM|SIM|Wi-Fi|Cellular))?$`)

var laptopAttributes = regexp.MustCompile(`^(.*?)([0-9]+GB) RAM / ([0-9]+(?:GB|TB)) (.+)$`)
var watchAttributes = regexp.MustCompile(`^([0-9]+mm) (.+)$`)

// Only split unambiguous titles. An exact SKU link remains available for
// every product, even if a model mixes naming conventions or options.
func fields(p product) [4]string {
	if p.Model == "" || !strings.HasPrefix(p.Title, p.Model+" ") {
		return [4]string{}
	}
	tail := strings.TrimPrefix(p.Title, p.Model+" ")
	switch p.rawCategory() {
	case "Ноутбуки":
		if a := laptopAttributes.FindStringSubmatch(tail); a != nil {
			return [4]string{a[4], a[3], a[2], strings.TrimSpace(a[1])}
		}
	case "Часы":
		if a := watchAttributes.FindStringSubmatch(tail); a != nil {
			return [4]string{a[1], a[2]}
		}
	case "Телефоны", "Планшеты":
		a := phoneAttributes.FindStringSubmatch(tail)
		if a == nil || strings.ContainsAny(a[2], "()/,") || strings.Contains(strings.ToLower(a[2]), "sim") {
			return [4]string{}
		}
		return [4]string{a[2], a[1], a[3]}
	}
	return [4]string{}
}
func choices(p product, variants []product) []choice {
	current := fields(p)
	if current[0] == "" {
		return nil
	}
	var result []choice
	labels := []string{"Цвет", "Память", "SIM"}
	switch p.rawCategory() {
	case "Планшеты":
		labels[2] = "Связь"
	case "Часы":
		labels = []string{"Размер корпуса", "Исполнение"}
	case "Ноутбуки":
		labels = []string{"Цвет", "Накопитель", "Оперативная память", "Исполнение"}
	}
	for i, label := range labels {
		if current[i] == "" {
			continue
		}
		group := choice{Label: label}
		seen := map[string]bool{}
		for _, q := range variants {
			key := fields(q)
			value := key[i]
			if value == "" || seen[value] {
				continue
			}
			key[i] = current[i]
			if key != current {
				continue
			}
			seen[value] = true
			group.Options = append(group.Options, option{value, q, current[i] == value})
		}
		if len(group.Options) > 1 {
			result = append(result, group)
		}
	}
	return result
}

// Prefer an exact photo when prices tie. Keep the list of configurations in
// its original order, and never link a starting price to a different price.
func (g modelGroup) Landing() product {
	var best product
	for _, p := range g.Products {
		if p.Price != g.Starting {
			continue
		}
		if best.ID == 0 {
			best = p
		}
		if p.Photo != "" {
			return p
		}
	}
	return best
}

// rawCategory — категория из базы (Category в карточке уже рубрика витрины).
func (p product) rawCategory() string {
	if p.Raw != "" {
		return p.Raw
	}
	return p.Category
}

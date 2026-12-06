package main

import (
	"regexp"
	"sort"
	"strings"
)

// Порт _canonicalize_name для AirPods/EarPods (parser_module.py:2520–2575).
var (
	airpodsColors = map[string]string{
		"midnight": "Midnight", "starlight": "Starlight", "blue": "Blue", "orange": "Orange",
		"purple": "Purple", "pink": "Pink", "white": "White", "black": "Black", "silver": "Silver",
		"green": "Green", "red": "Red", "gold": "Gold", "graphite": "Graphite", "lavender": "Lavender",
		"yellow": "Yellow", "teal": "Teal", "ultramarine": "Ultramarine", "desert": "Desert",
		"natural": "Natural", "jet": "Jet",
		"синий": "Blue", "чёрный": "Black", "черный": "Black", "белый": "White",
		"фиолетовый": "Purple", "оранжевый": "Orange", "розовый": "Pink",
		"зелёный": "Green", "зеленый": "Green", "красный": "Red",
	}
	airpodsNoise = setOf("deppo", "whoop", "age-r", "ager", "booster", "neo", "peak",
		"case", "чехол", "кейс", "light", "frost", "tan")
	airpodsSkip = setOf("usb", "usb-c", "usbc", "type-c", "anc", "lightning", "магсейф",
		"2024", "2025", "2026", "gen", "new", "оригинал", "original")
	airpodsKnown   = setOf("airpods", "earpods", "apple", "max", "pro", "2", "3", "4")
	airpodsUSBToks = setOf("usb", "usb-c", "usbc", "type-c")
	airpodsMax2026 = regexp.MustCompile(`(airpods?\s+max)\s+2026\b`)
)

func canonAirPods(low string) (string, string) {
	low = airpodsMax2026.ReplaceAllString(low, "$1 2")
	var color string
	var rest []string
	for _, t := range strings.Fields(low) {
		if c, ok := airpodsColors[t]; ok && color == "" {
			color = c
		} else {
			rest = append(rest, t)
		}
	}
	tok := setOf(rest...)
	var noise []string
	for t := range tok {
		if airpodsNoise[t] {
			noise = append(noise, t)
		}
	}
	if len(noise) > 0 {
		sort.Strings(noise)
		return "", "нечёткое название (довесок: " + strings.Join(noise, ", ") + ")"
	}
	anyOf := func(set map[string]bool) bool {
		for t := range tok {
			if set[t] {
				return true
			}
		}
		return false
	}
	var canon string
	switch {
	case tok["earpods"]:
		switch {
		case tok["lightning"]:
			canon = "EarPods Lightning"
		case anyOf(airpodsUSBToks):
			canon = "EarPods USB-C"
		case strings.Contains(low, "3.5") || strings.Contains(low, "jack"):
			canon = "EarPods 3.5mm"
		default:
			return "", "EarPods без разъёма (Lightning/USB-C?)"
		}
	case tok["max"]:
		switch {
		case tok["2"] || tok["2026"]:
			canon = "AirPods Max 2"
		case tok["2024"] || anyOf(airpodsUSBToks):
			canon = "AirPods Max 2024 USB-C"
		default:
			canon = "AirPods Max Lightning"
		}
	case tok["pro"]:
		switch {
		case tok["3"]:
			canon = "AirPods Pro 3"
		case tok["2"]:
			if anyOf(airpodsUSBToks) || tok["2024"] {
				canon = "AirPods Pro 2 USB-C"
			} else {
				canon = "AirPods Pro 2"
			}
		default:
			return "", "AirPods Pro без поколения (2/3?)"
		}
	case tok["5"]:
		canon = "AirPods 5"
		if tok["anc"] {
			canon = "AirPods 5 ANC"
		}
		if tok["wireless"] {
			canon += " Wireless"
		}
	case tok["4"]:
		canon = "AirPods 4"
		if tok["anc"] {
			canon = "AirPods 4 ANC"
		}
	case tok["3"]:
		canon = "AirPods 3"
	case tok["2"]:
		canon = "AirPods 2"
	default:
		return "", "AirPods без поколения"
	}
	var extra []string
	for t := range tok {
		if !airpodsKnown[t] && !airpodsSkip[t] && !(tok["5"] && t == "5") && !(t == "wireless" && tok["5"]) {
			extra = append(extra, t)
		}
	}
	if len(extra) > 0 {
		sort.Strings(extra)
		return "", "неизвестные слова в названии: " + strings.Join(extra, ", ")
	}
	if color != "" {
		return canon + " " + color, ""
	}
	return canon, ""
}

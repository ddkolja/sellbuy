package main

import (
	"regexp"
	"strings"
)

// Порт _canon_ipad из parser_module.py: «iPad Pro 13 M5 · 1TB · Silver · Wi-Fi · Nano».

var (
	ipadAccessoryRE = regexp.MustCompile(`magic|keyboard|клавиатур|чехол|\bcase\b|folio|pencil|\bперо\b|стилус`)
	ipadYearRE      = regexp.MustCompile(`\(?20\d\d\)?`)
	ipadProRE       = regexp.MustCompile(`\bpro\b`)
	ipadChipRE      = regexp.MustCompile(`\bm\s*([2-5])\b`)
	ipadSizeAdjRE   = regexp.MustCompile(`(1[13])\s*\(?\s*m[2-5]`)
	ipadSizeLineRE  = regexp.MustCompile(`(?:pro|air|ipro).*?\b(1[13])\b`)
	ipadMiniGenRE   = regexp.MustCompile(`mini\s*(\d)`)
	ipadGenRE       = regexp.MustCompile(`ipad\s+(\d{1,2})\b`)
	ipadGBRE        = regexp.MustCompile(`\b(64|128|256|512)\s*gb\b`)
	ipadTBRE        = regexp.MustCompile(`\b([12])\s*tb\b`)
	ipadCellularRE  = regexp.MustCompile(`\blte\b|cellular|\besim\b|\bsim\b`)
	ipadWifiRE      = regexp.MustCompile(`wi-?fi|wifi`)
)

// Кириллические двойники латиницы (М5 → M5).
var cyr2lat = strings.NewReplacer(
	"М", "M", "С", "C", "А", "A", "Е", "E", "О", "O", "Р", "P", "Т", "T", "Н", "H", "К", "K", "В", "B", "Х", "X",
	"м", "m", "с", "c", "а", "a", "е", "e", "о", "o", "р", "p", "т", "t", "н", "h", "к", "k", "в", "b", "х", "x",
)

var ipadColors = [][2]string{
	{"space black", "Space Black"}, {"space gray", "Space Gray"}, {"space grey", "Space Gray"},
	{"starlight", "Starlight"}, {"silver", "Silver"}, {"grey", "Grey"}, {"gray", "Grey"},
	{"black", "Black"}, {"blue", "Blue"}, {"pink", "Pink"}, {"purple", "Purple"},
	{"yellow", "Yellow"}, {"white", "White"},
}

func canonIPad(low string) (string, string) {
	low = strings.ToLower(cyr2lat.Replace(low))
	if ipadAccessoryRE.MatchString(low) {
		return "", "iPad: аксессуар (клавиатура/чехол/перо)"
	}
	low = ipadYearRE.ReplaceAllString(low, " ")

	line := ""
	switch {
	case ipadProRE.MatchString(low) || strings.Contains(low, "ipro"):
		line = "Pro"
	case strings.Contains(low, "air"):
		line = "Air"
	case strings.Contains(low, "mini"):
		line = "mini"
	}

	chip := ""
	if m := ipadChipRE.FindStringSubmatch(low); m != nil {
		chip = "M" + m[1]
	}

	size := ""
	if line == "Pro" || line == "Air" {
		if m := ipadSizeAdjRE.FindStringSubmatch(low); m != nil {
			size = m[1]
		} else if m := ipadSizeLineRE.FindStringSubmatch(low); m != nil {
			size = m[1]
		}
	}

	gen := ""
	if line == "mini" || line == "" {
		re := ipadGenRE
		if line == "mini" {
			re = ipadMiniGenRE
		}
		if m := re.FindStringSubmatch(low); m != nil {
			gen = m[1]
		}
	}

	storage := ""
	if m := ipadGBRE.FindStringSubmatch(low); m != nil {
		storage = m[1] + "GB"
	} else if m := ipadTBRE.FindStringSubmatch(low); m != nil {
		storage = m[1] + "TB"
	}

	color := ""
	for _, c := range ipadColors {
		if strings.Contains(low, c[0]) {
			color = c[1]
			break
		}
	}
	conn := ""
	if ipadCellularRE.MatchString(low) {
		conn = "Cellular"
	} else if ipadWifiRE.MatchString(low) {
		conn = "Wi-Fi"
	}
	nano := ""
	if strings.Contains(low, "nano") {
		nano = "Nano"
	}

	var core string
	switch line {
	case "Pro":
		core = "iPad Pro " + size + " " + chip
	case "Air":
		core = "iPad Air " + size + " " + chip
	case "mini":
		if gen == "" {
			return "", "iPad mini без поколения"
		}
		core = "iPad mini " + gen
	default:
		if gen == "" {
			return "", "iPad без модели/поколения"
		}
		core = "iPad " + gen
	}
	core = strings.Join(strings.Fields(core), " ")

	var tail []string
	for _, p := range []string{storage, color, conn, nano} {
		if p != "" {
			tail = append(tail, p)
		}
	}
	if len(tail) == 0 {
		return core, ""
	}
	return core + " · " + strings.Join(tail, " · "), ""
}

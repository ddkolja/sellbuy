package main

import (
	"crypto/sha256"
	"encoding/hex"
	"regexp"
	"strings"
)

// Авто-черновики для наушников и акустики: у этих товаров нет SIM/памяти,
// поэтому deriveDraft их не разбирает. Берём только узнаваемые семейства,
// остальное остаётся unmatched.

var (
	audioAirpodsRE  = regexp.MustCompile(`(?i)\bair\s*pods?\s*(pro\s*)?(\d+)\b`)
	audioBudsRE     = regexp.MustCompile(`(?i)\bbuds\s*(\d+)\s*(pro)?\b`)
	audioFreeclipRE = regexp.MustCompile(`(?i)\bfreeclip\s*(\d+)\b`)
	audioSonyWHRE   = regexp.MustCompile(`(?i)\bwh-?1000xm(\d)\b`)
	audioSonyWFRE   = regexp.MustCompile(`(?i)\bwf-?1000xm(\d)\b`)
	audioMajorRE    = regexp.MustCompile(`(?i)\bmajor\s*(\d+)\b`)
	audioEmbertonRE = regexp.MustCompile(`(?i)\bemberton\s*(iii|ii|i)\b`)
	audioBadRE      = regexp.MustCompile(`(?i)чехол|case|кабел|адаптер|пленк|плёнк|стекл|ремеш|сумк|подставк|переходник|накладк|запасн`)
	audioColorRE    = regexp.MustCompile(`(?i)\b(black|white|silver|grey|gray|blue|green|yellow|cream|graphite|titanium|purple|orange|gold|midnight|starlight|pink|red|bronze|navy|sand|beige)\b`)
)

func deriveAudioDraft(name string) (draftSpec, string) {
	clean := draftRegionRE.ReplaceAllString(gkEmojiRE.ReplaceAllString(smCodeRE.ReplaceAllString(name, " "), " "), " ")
	clean = draftInchRE.ReplaceAllString(clean, `"`)
	clean = strings.Join(strings.Fields(clean), " ")
	if clean == "" || len([]rune(clean)) > 100 {
		return draftSpec{}, "пустое или слишком длинное имя"
	}
	if audioBadRE.MatchString(clean) {
		return draftSpec{}, "аксессуар — не авто-товар"
	}
	low := strings.ToLower(clean)
	var brand, model, category string
	switch {
	case audioAirpodsRE.MatchString(low):
		m := audioAirpodsRE.FindStringSubmatch(low)
		brand, category = "Apple", "Наушники"
		model = "AirPods " + m[2]
		if strings.TrimSpace(m[1]) != "" {
			model = "AirPods Pro " + m[2]
		}
	case audioBudsRE.MatchString(low):
		m := audioBudsRE.FindStringSubmatch(low)
		brand, category = "Samsung", "Наушники"
		model = "Galaxy Buds " + m[1]
		if strings.TrimSpace(m[2]) != "" {
			model += " Pro"
		}
	case audioFreeclipRE.MatchString(low):
		m := audioFreeclipRE.FindStringSubmatch(low)
		brand, category = "Huawei", "Наушники"
		model = "FreeClip " + m[1]
	case audioSonyWHRE.MatchString(low):
		m := audioSonyWHRE.FindStringSubmatch(low)
		brand, category = "Sony", "Наушники"
		model = "WH-1000XM" + m[1]
	case audioSonyWFRE.MatchString(low):
		m := audioSonyWFRE.FindStringSubmatch(low)
		brand, category = "Sony", "Наушники"
		model = "WF-1000XM" + m[1]
	case audioEmbertonRE.MatchString(low):
		m := audioEmbertonRE.FindStringSubmatch(low)
		brand, category = "Marshall", "Акустика"
		model = "Emberton " + strings.ToUpper(m[1])
	case audioMajorRE.MatchString(low):
		m := audioMajorRE.FindStringSubmatch(low)
		brand, category = "Marshall", "Наушники"
		model = "Major " + m[1]
	default:
		return draftSpec{}, "не узнан аудиотовар"
	}

	display := model
	if strings.Contains(low, "anc") && !strings.Contains(display, "ANC") {
		display += " ANC"
	}
	if colors := audioColorRE.FindAllString(clean, -1); len(colors) > 0 {
		display += " " + colors[len(colors)-1]
	}
	sum := sha256.Sum256([]byte(genericKey(display)))
	return draftSpec{
		Category: category, Brand: brand, Model: model, Display: display,
		Key: "auto-" + hex.EncodeToString(sum[:8]),
	}, ""
}

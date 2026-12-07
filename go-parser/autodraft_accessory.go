package main

import (
	"crypto/sha256"
	"encoding/hex"
	"regexp"
	"strings"
)

// Авто-черновики зарядных адаптеров. Берём только узнаваемые брендовые
// зарядки, чтобы не затащить в каталог кабели, чехлы и «зарядные станции».

var (
	accAppleRE   = regexp.MustCompile(`(?i)\bapple\b.*?\b(\d{2,3})\s*w\b`)
	accSamsungRE = regexp.MustCompile(`(?i)\bsamsung\b.*?\b(\d{2,3})\s*w\b`)
	accGoogleRE  = regexp.MustCompile(`(?i)\bgoogle\b.*?\b(\d{2,3})\s*w\b`)
	accOnePlusRE = regexp.MustCompile(`(?i)\bsupervooc\b.*?\b(\d{2,3})\s*w\b`)
	accColorRE   = regexp.MustCompile(`(?i)\b(black|white|silver|grey|gray|blue|green|purple|orange|gold|pink|red)\b`)
	accWattRE    = regexp.MustCompile(`(?i)\b(\d{2,3})\s*w\b`)
)

func deriveAccessoryDraft(name string) (draftSpec, string) {
	clean := draftRegionRE.ReplaceAllString(gkEmojiRE.ReplaceAllString(smCodeRE.ReplaceAllString(name, " "), " "), " ")
	clean = draftInchRE.ReplaceAllString(clean, `"`)
	clean = strings.Join(strings.Fields(clean), " ")
	if clean == "" || len([]rune(clean)) > 110 {
		return draftSpec{}, "пустое или слишком длинное имя"
	}
	low := strings.ToLower(clean)
	// «без зарядки» — это телефон, а не зарядка; станции и кабели не товар.
	if draftMemRE.MatchString(clean) || strings.Contains(low, "без зарядки") ||
		strings.Contains(low, "зарядная станция") || strings.Contains(low, "док станция") ||
		strings.Contains(low, "повербанк") || strings.Contains(low, "power bank") ||
		strings.Contains(low, "пауэрбанк") {
		return draftSpec{}, "не адаптер"
	}
	if !strings.Contains(low, "adapter") && !strings.Contains(low, "charger") &&
		!strings.Contains(low, "адаптер") && !strings.Contains(low, "заряд") &&
		!accWattRE.MatchString(low) {
		return draftSpec{}, "не адаптер"
	}

	var brand, model string
	switch {
	case accAppleRE.MatchString(low):
		brand = "Apple"
		model = "Power Adapter " + accAppleRE.FindStringSubmatch(low)[1] + "W"
	case accSamsungRE.MatchString(low):
		brand = "Samsung"
		model = accSamsungRE.FindStringSubmatch(low)[1] + "W Type-C Adapter"
	case accGoogleRE.MatchString(low):
		brand = "Google"
		model = "Charger " + accGoogleRE.FindStringSubmatch(low)[1] + "W USB-C"
	case accOnePlusRE.MatchString(low):
		brand = "OnePlus"
		model = "SUPERVOOC " + accOnePlusRE.FindStringSubmatch(low)[1] + "W GaN"
	default:
		return draftSpec{}, "не узнан адаптер"
	}

	display := model
	if strings.Contains(low, "белое") || strings.Contains(low, "белый") {
		display += " White"
	} else if strings.Contains(low, "черное") || strings.Contains(low, "черный") {
		display += " Black"
	} else if colors := accColorRE.FindAllString(clean, -1); len(colors) > 0 {
		display += " " + colors[len(colors)-1]
	}
	sum := sha256.Sum256([]byte(genericKey(display)))
	return draftSpec{
		Category: "Аксессуары", Brand: brand, Model: model, Display: display,
		Key: "auto-" + hex.EncodeToString(sum[:8]),
	}, ""
}

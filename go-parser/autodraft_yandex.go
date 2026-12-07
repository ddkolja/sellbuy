package main

import (
	"crypto/sha256"
	"encoding/hex"
	"regexp"
	"strings"
)

// Товары Яндекса, которых нет в каталоге: Эмби-лампа, Станция Макс без Zigbee,
// пульты и модули. Колонки уже есть в каталоге и матчатся нормализацией.

var (
	yandexEmbiRE   = regexp.MustCompile(`(?i)эмби[\s-]*лампа`)
	yandexMaxRE    = regexp.MustCompile(`(?i)станция\s*макс`)
	yandexRemoteRE = regexp.MustCompile(`(?i)яндекс.*пульт`)
	yandexModuleRE = regexp.MustCompile(`(?i)яндекс.*модуль`)
)

func deriveYandexDraft(name string) (draftSpec, string) {
	clean := draftRegionRE.ReplaceAllString(gkEmojiRE.ReplaceAllString(smCodeRE.ReplaceAllString(name, " "), " "), " ")
	clean = strings.Join(strings.Fields(clean), " ")
	if clean == "" || len([]rune(clean)) > 100 {
		return draftSpec{}, "пустое или слишком длинное имя"
	}
	low := strings.ToLower(clean)
	if !strings.Contains(low, "яндекс") && !strings.Contains(low, "алиса") && !strings.Contains(low, "эмби") {
		return draftSpec{}, "не Яндекс"
	}
	var model, category string
	switch {
	case yandexEmbiRE.MatchString(low):
		model, category = "Яндекс Эмби-лампа", "Аксессуары"
	case yandexRemoteRE.MatchString(low):
		model, category = "Яндекс Пульт", "Аксессуары"
	case yandexModuleRE.MatchString(low):
		model, category = "Яндекс Модуль", "Аксессуары"
	case yandexMaxRE.MatchString(low) && !strings.Contains(low, "zigbee"):
		model, category = "Яндекс Станция Макс", "Умные колонки"
	default:
		return draftSpec{}, "не новый товар Яндекса"
	}
	display := model
	if strings.Contains(low, "чёрн") || strings.Contains(low, "черн") {
		display += " Чёрный"
	} else if strings.Contains(low, "бел") {
		display += " Белый"
	}
	sum := sha256.Sum256([]byte(genericKey(display)))
	return draftSpec{
		Category: category, Brand: "Яндекс", Model: model, Display: display,
		Key: "auto-" + hex.EncodeToString(sum[:8]),
	}, ""
}

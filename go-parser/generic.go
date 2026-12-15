package main

import (
	"regexp"
	"strings"
)

// genericKey — симметричный ключ сопоставления для семейств без собственной
// канонизации (Redmi/Poco/Xiaomi/Samsung/Honor/Huawei/OnePlus/Nothing/планшеты…).
// Применяется И к названиям вариантов каталога, И к строкам прайса, поэтому
// мелкие расхождения («5G», «NFC», «12/256Gb» против «12/256GB», флаги, регион)
// не мешают. Это не угадывание: ключ используется только когда ему соответствует
// ровно один вариант каталога, иначе строка остаётся неоднозначной.
var (
	gkEmojiRE   = regexp.MustCompile(`[\x{1F000}-\x{1FAFF}\x{2190}-\x{27BF}\x{2B00}-\x{2BFF}\x{FE0F}\x{200D}]`)
	gkSlashRE   = regexp.MustCompile(`\s*/\s*`)
	gkMemPairRE = regexp.MustCompile(`(\d{1,2})\s*/\s*(\d{2,4})\s*(?:gb|гб|tb|тб)?`)
	gkStorageRE = regexp.MustCompile(`\b(\d{1,4})\s*(gb|гб|tb|тб)\b`)
	gkInchRE    = regexp.MustCompile(`\d{1,2}(?:[.,]\d)?\s*(?:"|''|”|″|дюйм\w*|inch)`)
	gkPunctRE   = regexp.MustCompile("[+•·*.,:;()\\[\\]{}\"'\\\\-]")
	gkNoise     = map[string]bool{
		"5g": true, "nfc": true, "global": true, "dual": true, "sim": true, "ds": true,
		"smartphone": true, "смартфон": true, "новый": true, "new": true,
	}
	// Бренд, который поставщик пишет в начале строки, а каталог — не всегда
	// («Samsung Galaxy Tab» против «Galaxy Tab»). Убирается только из ключа,
	// и совпадение всё равно должно остаться единственным.
	gkBrandPrefix = setOf("samsung", "apple", "xiaomi", "huawei", "honor", "google",
		"oneplus", "oppo", "vivo", "realme", "nothing", "tecno", "infinix", "sony",
		"nokia", "motorola", "asus", "lenovo", "acer", "msi", "jbl", "garmin",
		"dyson", "meta", "nintendo", "playstation", "яндекс", "yandex", "galaxy")
)

// genericKeys возвращает ключ строки и его вариант без ведущего бренда.
// Оба индексируются в матчере; совпадение принимается только единственное.
func genericKeys(name string) []string {
	g := genericKey(name)
	if g == "" {
		return nil
	}
	keys := []string{g}
	if first, rest, ok := strings.Cut(g, " "); ok && rest != "" && gkBrandPrefix[first] {
		keys = append(keys, rest)
	}
	return keys
}

func genericKey(name string) string {
	s := strings.ToLower(smCodeRE.ReplaceAllString(name, " "))
	s = gkEmojiRE.ReplaceAllString(s, " ")
	s = draftRegionRE.ReplaceAllString(regionRE.ReplaceAllString(s, " "), " ")
	s = strings.NewReplacer("ё", "е", "’", "'", "×", "x").Replace(s)
	s = miPrefixRE.ReplaceAllString(s, "xiaomi $1")
	s = gkInchRE.ReplaceAllString(s, " ")
	s = gkSlashRE.ReplaceAllString(s, "/")
	s = gkMemPairRE.ReplaceAllString(s, "$1/$2 ")
	s = gkStorageRE.ReplaceAllStringFunc(s, func(m string) string {
		g := gkStorageRE.FindStringSubmatch(m)
		unit := "gb"
		if g[2] == "tb" || g[2] == "тб" {
			unit = "tb"
		}
		// 1024GB и 1TB — один объём: иначе один товар живёт под двумя ключами.
		if g[1] == "1024" && unit == "gb" {
			return "1tb"
		}
		return g[1] + unit
	})
	s = gkPunctRE.ReplaceAllString(s, " ")
	out := make([]string, 0, 8)
	for _, w := range strings.Fields(s) {
		if !gkNoise[w] {
			out = append(out, w)
		}
	}
	return strings.Join(out, " ")
}

package main

import (
	"regexp"
	"strings"
)

// SIM-тип iPhone по региону — порт get_iphone_sim_type (dictionaries.py).
// Пустая строка = «неизвестно»: позиция остаётся неразобранной, цена не
// угадывается. Отличия от эталона:
//   - eSIM-only страны (США, Япония, ЗАЛ…) → eSIM для всех поколений 14 и новее
//     (эталон перечислял 14–17, потому что новых не существовало);
//   - HK/MO для поколения 18+ → SIM + eSIM (решение владельца 2026-12-04, как у 17);
//   - CN для поколения 18+ остаётся «неизвестно» — правило не подтверждено.

var (
	esimOnlyCountries = setOf("US", "CA", "MX", "JP", "AE", "SA", "BH", "KW", "QA", "OM", "GU", "PR", "VI")
	hkMoCountries     = setOf("HK", "MO")
	genNumRE          = regexp.MustCompile(`\b(\d{2})(e?)\b`)
)

// flagISO переводит эмодзи-флаг в ISO-код ("🇭🇰" → "HK"); "" если это не флаг.
func flagISO(flag string) string {
	var code []rune
	for _, r := range flag {
		if r >= 0x1F1E6 && r <= 0x1F1FF {
			code = append(code, 'A'+(r-0x1F1E6))
		}
	}
	if len(code) != 2 {
		return ""
	}
	return string(code)
}

// iphoneSimForRegion: model — «17 pro max», «air», «se», «16e» (в нижнем регистре, без слова iPhone).
func iphoneSimForRegion(model, region string) string {
	region = strings.ToUpper(region)
	model = strings.ToLower(strings.TrimSpace(model))
	if region == "" || model == "" {
		return ""
	}
	if strings.Contains(model, "air") {
		return "eSIM"
	}
	if model == "se" || strings.HasPrefix(model, "se ") {
		return "SIM + eSIM"
	}
	m := genNumRE.FindStringSubmatch(model)
	gen, isE := 0, false
	if m != nil {
		for _, c := range m[1] {
			gen = gen*10 + int(c-'0')
		}
		isE = m[2] == "e"
	}
	if isE && (gen == 16 || gen == 17) {
		return "SIM + eSIM"
	}
	switch {
	case esimOnlyCountries[region]:
		if gen >= 14 {
			return "eSIM"
		}
		if gen >= 11 && gen <= 13 {
			return "SIM + eSIM"
		}
		return ""
	case region == "CN":
		if gen >= 11 && gen <= 17 {
			return "2 SIM"
		}
		return ""
	case hkMoCountries[region]:
		if gen >= 17 && !isE {
			return "SIM + eSIM"
		}
		if strings.Contains(model, "mini") && (gen == 12 || gen == 13) {
			return "SIM + eSIM"
		}
		if gen >= 11 && gen <= 16 {
			return "2 SIM"
		}
		return ""
	}
	return "SIM + eSIM"
}

var simSuffixes = []string{" SIM + eSIM", " eSIM", " 2 SIM", " SIM"}

// withRegionSIM дописывает SIM-тип к канону iPhone, если поставщик его не указал.
func withRegionSIM(canon, region string) string {
	if !strings.HasPrefix(canon, "iPhone") || region == "" {
		return canon
	}
	for _, s := range simSuffixes {
		if strings.HasSuffix(canon, s) {
			return canon // SIM указан в самой строке — он главнее региона
		}
	}
	model := strings.ToLower(strings.TrimPrefix(canon, "iPhone"))
	sim := iphoneSimForRegion(model, flagISO(region))
	if sim == "" {
		return ""
	}
	return canon + " " + sim
}

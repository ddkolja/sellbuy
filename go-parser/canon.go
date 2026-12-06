package main

import (
	"regexp"
	"strings"
	"unicode"
)

// Канонизация названий из прайсов — порт Python-эталона parser_module.py
// (_canonicalize_name + _canon_*). Функции возвращают (канон, "") либо
// ("", причина): причина идёт в карантин с объяснением, а не в цену.
// Порт идёт семействами; сейчас готово: iPhone.
//
// Отличие от Python: поколения iPhone 13–19 (эталон знал только 13–17,
// из-за чего «iPHONE 18 PRO» оставался неразобранным — см. ЗАДАЧИ.md).

var (
	emojiRE       = regexp.MustCompile(`[\x{1F000}-\x{1FAFF}\x{2190}-\x{27BF}\x{FE0F}\x{2B00}-\x{2BFF}]`)
	bracketsRE    = regexp.MustCompile(`[()\[\],]`)
	airPodsRE     = regexp.MustCompile(`\bair\s*pods\b`)
	usbTypeRE     = regexp.MustCompile(`(\d)-(usb|type)`)
	canonColorsRE = regexp.MustCompile(`\b(?:black|white|blue|silver|gold|grey|gray|green|red|pink|purple|orange|navy|chestnut|midnight|starlight|graphite|natural|desert|teal|tan|burgundy|forest|olive|cream|sand|violet|beige)\b`)
	defectRE      = regexp.MustCompile(`[дd]?ефект\p{L}*\s+коробк|повреждена?\s+упаковка|мятая\s+упаковка|вскрыт\p{L}*\s+упаковк|наша\s+вилка|уценк\p{L}*|витринн\p{L}*\s+образец`)
	multiItemRE   = regexp.MustCompile(`\d+\s*и\s*\d+\s*(?:мм|mm)|все\s+цвета|все\s+размеры`)
	digitSlashRE  = regexp.MustCompile(`\d\s*/\s*\d`)
	cpoRE         = regexp.MustCompile(`\bcpo\b|refurb|восстановл|(?:^|[^\p{L}\p{N}_])реф(?:[^\p{L}\p{N}_]|$)`)
	iphoneSlashRE = regexp.MustCompile(`\b1[1-9]e?(?:/\s*(?:1[1-9]e?|air|pro|max))+\b`)
	spacedUnitRE  = regexp.MustCompile(`(?i)\b(\d{1,4})\s+(gb|tb|гб|тб)\b`)
	simPlusESimRE = regexp.MustCompile(`\bsim\s*\+\s*esim\b|\besim\s*\+\s*sim\b`)
	simNumRE      = regexp.MustCompile(`\b([12])\s*sim\b`)
	dualSimRE     = regexp.MustCompile(`\bdual\s*sim\b`)
	nanoSimRE     = regexp.MustCompile(`\bnano\s*[- ]?\s*sim\b`)
	iphoneGenRE   = regexp.MustCompile(`^(1[1-9])(e)?$`)
	storageRE     = regexp.MustCompile(`^(\d{2,4})(?:gb|гб)?$`)
	storageTBRE   = regexp.MustCompile(`^[12](?:tb|тб)$`)
)

var iphoneColorWords = setOf(
	"black", "white", "blue", "green", "pink", "yellow", "purple", "red",
	"orange", "silver", "gold", "gray", "grey", "graphite", "midnight",
	"starlight", "titanium", "natural", "desert", "teal", "ultramarine",
	"sage", "lavender", "mist", "cloud", "sky", "light", "deep", "space",
	"cosmic", "coral", "sierra", "alpine",
	"burgundy", "glacier", // iPhone 18 Pro: цвета из каталога
)

var colorTypos = map[string]string{"lavemder": "lavender", "lavander": "lavender", "blak": "black", "wite": "white", "siver": "silver"}

func setOf(items ...string) map[string]bool {
	m := make(map[string]bool, len(items))
	for _, s := range items {
		m[s] = true
	}
	return m
}

// preCanon — общая подготовка и отсев строки (начало _canonicalize_name).
func preCanon(name string) (low, reject string) {
	low = airPodsRE.ReplaceAllString(strings.ToLower(name), "airpods")
	low = bracketsRE.ReplaceAllString(low, " ")
	low = usbTypeRE.ReplaceAllString(low, "$1 $2")
	low = emojiRE.ReplaceAllString(low, " ")
	low = strings.Join(strings.Fields(low), " ")
	if strings.Contains(low, "под заказ") || strings.Contains(low, "предзаказ") {
		return low, "под заказ — не в наличии"
	}
	if len(canonColorsRE.FindAllString(low, -1)) >= 3 {
		return low, "перечисление нескольких цветов в одной строке"
	}
	if defectRE.MatchString(low) {
		return low, "уценка/нестандартная комплектация — на ручную проверку"
	}
	if multiItemRE.MatchString(low) {
		return low, "в одной строке несколько товаров — разделить"
	}
	if strings.Count(low, "/") >= 3 && !digitSlashRE.MatchString(low) {
		return low, "перечисление нескольких цветов в одной строке"
	}
	return low, ""
}

// canonicalizeName выбирает семейство по названию. ("", "") — семейство ещё
// не портировано или это не наш товар: решает точный матч по каталогу.
func canonicalizeName(name string) (canon, reject string) {
	low, reject := preCanon(name)
	if reject != "" {
		return "", reject
	}
	// Порядок как в эталоне: iPad раньше iPhone, чехлы и ремешки — не канонизируем.
	if !strings.Contains(low, "case") && !strings.Contains(low, "чехол") &&
		!strings.Contains(low, "ремешок") && !strings.Contains(low, "ремешк") &&
		(strings.Contains(low, "ipad") || strings.Contains(low, "ipro")) {
		return canonIPad(low)
	}
	if strings.Contains(low, "iphone") && !strings.Contains(low, "case") && !strings.Contains(low, "чехол") {
		return canonIPhone(low)
	}
	if (strings.Contains(low, "airpods") || strings.Contains(low, "earpods")) &&
		!strings.Contains(low, "case") && !strings.Contains(low, "чехол") {
		return canonAirPods(low)
	}
	return "", ""
}

// canonIPhone — «iPhone 17 Pro Max 256GB Cosmic Orange eSIM».
func canonIPhone(low string) (string, string) {
	if cpoRE.MatchString(low) {
		return "", "CPO/восстановленный — не новый товар"
	}
	low = iphoneSlashRE.ReplaceAllString(low, " ")
	// Реальные форматы поставщиков (по выгрузке с прода): «256 Gb», «e-sim»,
	// «SIM+eSIM» слитно. Эталон Python их не знал и отправлял в «неизвестное слово».
	low = spacedUnitRE.ReplaceAllString(low, "$1$2")
	low = strings.ReplaceAll(low, "e-sim", "esim")
	low = simPlusESimRE.ReplaceAllString(low, "simesim")
	low = simNumRE.ReplaceAllString(low, "${1}sim")
	low = dualSimRE.ReplaceAllString(low, "dualsim")
	low = nanoSimRE.ReplaceAllString(low, "sim")

	var gen, storage, sim string
	var mods, colors []string
	hasMod := func(m string) bool {
		for _, x := range mods {
			if x == m {
				return true
			}
		}
		return false
	}
	for _, t := range strings.Fields(low) {
		if fix, ok := colorTypos[t]; ok {
			t = fix
		}
		switch t {
		case "apple", "iphone", "new", "оригинал", "original":
			continue
		}
		if m := iphoneGenRE.FindStringSubmatch(t); m != nil && gen == "" {
			if m[1] == "11" || m[1] == "12" {
				return "", "устаревшая модель iPhone " + m[1] + " — не продаём"
			}
			gen = m[1] + m[2]
			continue
		}
		if (t == "air" || t == "se" || t == "duo") && gen == "" {
			if t == "se" {
				gen = "SE"
			} else if t == "duo" {
				gen = "Duo"
			} else {
				gen = "Air"
			}
			continue
		}
		if (t == "pro" || t == "max" || t == "plus" || t == "mini" || t == "air") && !hasMod(t) {
			mods = append(mods, t)
			continue
		}
		if m := storageRE.FindStringSubmatch(t); m != nil && storage == "" {
			switch m[1] {
			case "64", "128", "256", "512":
				storage = m[1] + "GB"
				continue
			}
		}
		if storageTBRE.MatchString(t) && storage == "" {
			storage = t[:1] + "TB"
			continue
		}
		if iphoneColorWords[t] || t == "night" || t == "star" {
			colors = append(colors, upperFirst(t))
			continue
		}
		switch t {
		case "simesim":
			sim = "SIM + eSIM"
			continue
		case "esim", "еsim": // вторая — кириллическая «е»
			if sim == "SIM" || sim == "SIM + eSIM" {
				sim = "SIM + eSIM"
			} else {
				sim = "eSIM"
			}
			continue
		case "sim", "1sim", "nano", "физ", "physical":
			if sim == "eSIM" || sim == "SIM + eSIM" {
				sim = "SIM + eSIM"
			} else if sim == "" {
				sim = "SIM"
			}
			continue
		case "2sim", "dual", "dualsim":
			sim = "2 SIM"
			continue
		case "+":
			continue
		}
		return "", "iPhone: неизвестное слово «" + t + "»"
	}
	if gen == "" {
		return "", "iPhone без модели (какой именно?)"
	}
	if storage == "" && gen != "SE" {
		return "", "iPhone без объёма памяти"
	}
	var base string
	colorStr := strings.Join(colors, " ")
	if hasMod("air") || gen == "Air" {
		base = "iPhone Air"
		colorStr = airColor(colorStr)
		if sim == "" {
			sim = "eSIM" // у Air только eSIM
		}
	} else if gen == "Duo" {
		base = "iPhone Duo"
		if colorStr == "White" {
			colorStr = "Star White"
		}
		if sim == "" {
			sim = "eSIM"
		}
	} else {
		base = "iPhone " + gen
		for _, m := range []string{"pro", "max", "plus", "mini"} {
			if hasMod(m) {
				if m == "mini" {
					base += " mini"
				} else {
					base += " " + upperFirst(m)
				}
			}
		}
	}
	parts := []string{base}
	for _, p := range []string{storage, colorStr, sim} {
		if p != "" {
			parts = append(parts, p)
		}
	}
	return strings.Join(parts, " "), ""
}

func upperFirst(s string) string {
	for i, r := range s {
		return string(unicode.ToUpper(r)) + s[i+len(string(r)):]
	}
	return s
}

// airColor — поставщики пишут короткие цвета, в каталоге iPhone Air — полные.
func airColor(c string) string {
	switch c {
	case "Blue":
		return "Sky Blue"
	case "Gold":
		return "Light Gold"
	case "White":
		return "Cloud White"
	case "Black":
		return "Space Black"
	}
	return c
}

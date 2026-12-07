package main

import (
	"regexp"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"
)

type Candidate struct {
	Line        int    `json:"line"`
	Sheet       string `json:"sheet,omitempty"`
	SKU         string `json:"sku,omitempty"`
	Name        string `json:"name"`
	PriceRUB    int    `json:"price_rub"`
	Region      string `json:"region,omitempty"`
	Confidence  string `json:"confidence"`
	VariantID   int64  `json:"variant_id,omitempty"`
	VariantKey  string `json:"variant_key,omitempty"`
	MatchStatus string `json:"match_status,omitempty"`
}

var (
	priceRE     = regexp.MustCompile(`(?i)([-–—:]\s*|\s+)(\d{1,3}(?:[.\s\x{00a0}]\d{3}){1,2}|\d{4,7})(\s*(?:₽|руб(?:лей)?\.?|р\.?)?)`)
	thousandsRE = regexp.MustCompile(`(?i)[-–—]\s*(\d{2,3})\s*(?:[тtкk]\.?|тыс\.?)?\s*$`)
	regionRE    = regexp.MustCompile(`🇪🇺|🇭🇰|🇺🇸|🇯🇵|🇰🇷|🇦🇪|🇨🇳|🇬🇧|🇷🇺`)
	noiseRE     = regexp.MustCompile(`(?i)прайс|отзывы|ваканси|работа|доставка|под\s+заказ|предзаказ|в\s+пути|ожидает|нет\s+в\s+налич|дефект|скол|вмятин|уценка|восстановлен|\bASIS\b|\blocked\b|активирован|обменка|куплю`)
	quantityRE  = regexp.MustCompile(`(?i)^(от|from)\s*\d+\s*(шт\.?|pcs?\.?)?$`)
	spaceRE     = regexp.MustCompile(`\s+`)
)

// parseCandidates only extracts price candidates. It never creates catalog
// variants, infers missing SIM/colour, or publishes a price.
func parseCandidates(text string) []Candidate {
	out := make([]Candidate, 0)
	sectionCtx := "" // «iPhone», если выше стоял заголовок раздела без цены
	for i, raw := range strings.Split(text, "\n") {
		line := strings.TrimSpace(raw)
		if len(line) < 5 || len(line) > 200 || strings.Contains(line, "|") {
			continue
		}
		if !priceRE.MatchString(line) && !thousandsRE.MatchString(line) {
			// Заголовок раздела («Прайс Galaxy S») нередко содержит слово «прайс».
			sectionCtx = headerContext(line, sectionCtx)
			continue
		}
		if noiseRE.MatchString(line) {
			continue
		}
		if !priceRE.MatchString(line) && !thousandsRE.MatchString(line) {
			sectionCtx = headerContext(line, sectionCtx)
			continue
		}
		matches := priceRE.FindAllStringSubmatchIndex(line, -1)
		var chosen *Candidate
		explicitCount := 0
		for _, m := range matches {
			prefix := line[m[2]:m[3]]
			digits := line[m[4]:m[5]]
			suffix := line[m[6]:m[7]]
			// A bare generation/storage pair such as "iPhone 18 256" is not a price.
			if strings.TrimSpace(prefix) == "" && strings.TrimSpace(suffix) == "" && len(digits) <= 3 {
				continue
			}
			after := line[m[1]:]
			if next, _ := utf8.DecodeRuneInString(after); unicode.IsLetter(next) {
				continue // part number such as FMB-5211T, not a price
			}
			if strings.HasPrefix(strings.ToLower(strings.TrimSpace(after)), "gb") || strings.HasPrefix(strings.ToLower(strings.TrimSpace(after)), "гб") {
				continue
			}
			clean := strings.NewReplacer(" ", "", ".", "", "\u00a0", "").Replace(digits)
			price, err := strconv.Atoi(clean)
			if err != nil || price < 500 || price > 2_000_000 || (price >= 2020 && price <= 2030) {
				continue
			}
			name := cleanName(line[:m[0]])
			if name == "" || !containsLetter(name) || quantityRE.MatchString(name) {
				continue
			}
			confidence := "review"
			if strings.ContainsAny(prefix, "-–—:") || strings.Contains(suffix, "₽") || strings.Contains(strings.ToLower(suffix), "руб") {
				confidence = "explicit"
			}
			region := regionRE.FindString(line)
			candidate := Candidate{Line: i + 1, Name: name, PriceRUB: price, Region: region, Confidence: confidence}
			if confidence == "explicit" {
				explicitCount++
				if explicitCount == 1 {
					chosen = &candidate
				}
				// Multiple explicit prices in one line may be an old/new pair
				// or prices for different configurations. Never guess which
				// one belongs to this variant.
				continue
			}
			if chosen == nil {
				chosen = &candidate
			}
		}
		if explicitCount > 1 {
			continue
		}
		if chosen == nil {
			// Some approved sellers write "... - 63" for 63,000 RUB.
			if m := thousandsRE.FindStringSubmatchIndex(line); m != nil {
				value, _ := strconv.Atoi(line[m[2]:m[3]])
				name := cleanName(line[:m[0]])
				if value >= 10 && value <= 990 && containsLetter(name) && !quantityRE.MatchString(name) {
					out = append(out, Candidate{Line: i + 1, Name: applySectionContext(name, sectionCtx), PriceRUB: value * 1000, Region: regionRE.FindString(line), Confidence: "review"})
				}
			}
			continue
		}
		chosen.Name = applySectionContext(chosen.Name, sectionCtx)
		out = append(out, *chosen)
	}
	return out
}

func cleanName(name string) string {
	name = strings.TrimSpace(strings.TrimLeft(name, "•-* "))
	name = strings.Trim(name, "-–—: ")
	return spaceRE.ReplaceAllString(name, " ")
}

func containsLetter(s string) bool {
	for _, r := range s {
		if r >= 'A' && r <= 'Z' || r >= 'a' && r <= 'z' || r >= 'А' && r <= 'я' || r == 'ё' || r == 'Ё' {
			return true
		}
	}
	return false
}

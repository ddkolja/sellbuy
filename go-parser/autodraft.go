package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"log"
	"regexp"
	"strings"
	"sync/atomic"

	"github.com/jackc/pgx/v5"
)

// Автосоздание черновиков каталога из прайсов (решение владельца: каталог растёт
// из прайсов). Черновик НЕВИДИМ на сайте и в API: витрина показывает только
// status='active', а активация требует specs и verification_ref — вручную.
// Но цены по черновику копятся, поэтому после подтверждения история уже есть.
//
// Создаём только то, что опознано уверенно: известный бренд, категория, модель
// и объём памяти (или размер корпуса у часов). Всё прочее остаётся unmatched.

type draftSpec struct {
	Category string // catalog.categories.name
	Brand    string
	Model    string
	Display  string
	Key      string
}

var (
	draftBrands = map[string]string{
		"redmi": "Xiaomi", "poco": "Xiaomi", "xiaomi": "Xiaomi", "mi": "Xiaomi",
		"honor": "Honor", "huawei": "Huawei", "samsung": "Samsung", "galaxy": "Samsung",
		"oneplus": "OnePlus", "nothing": "Nothing", "google": "Google", "pixel": "Google",
		"realme": "Realme", "oppo": "Oppo", "vivo": "Vivo", "motorola": "Motorola",
		"tecno": "Tecno", "infinix": "Infinix", "zte": "ZTE", "nubia": "Nubia",
	}
	draftRegionRE = regexp.MustCompile(`[\x{1F1E6}-\x{1F1FF}]{2}`)
	draftMemRE    = regexp.MustCompile(`(?i)\b(\d{1,2})\s*/\s*(\d{2,4}|[124])\s*(gb|гб|tb|тб)?`)
	draftStorRE   = regexp.MustCompile(`(?i)\b(\d{2,4})\s*(gb|гб)\b|\b([124])\s*(tb|тб)\b`)
	draftMMRE     = regexp.MustCompile(`(?i)\b\d{2}\s*mm\b`)
	draftBadRE    = regexp.MustCompile(`(?i)чехол|case|кабел|заряд|пленк|плёнк|стекл|ремеш|адаптер|держател|сумк|кейс|подставк|переходник|комплект|аксессуар|\bbuds\b|\bkit\b|bundle|\bстрап`)
	draftSimRE    = regexp.MustCompile(`(?i)\b(?:e?sim|[12]\s*sim)\b`)
	draftNoise    = map[string]bool{"5g": true, "nfc": true, "global": true, "dual": true, "sim": true, "ds": true, "smartphone": true, "смартфон": true}
	draftInchRE   = regexp.MustCompile(`''|”|″`)
)

// deriveDraft возвращает спецификацию черновика или причину отказа.
func deriveDraft(name string) (draftSpec, string) {
	clean := draftRegionRE.ReplaceAllString(gkEmojiRE.ReplaceAllString(smCodeRE.ReplaceAllString(name, " "), " "), " ")
	clean = draftInchRE.ReplaceAllString(clean, `"`)
	clean = strings.Join(strings.Fields(clean), " ")
	if clean == "" || len([]rune(clean)) > 90 {
		return draftSpec{}, "пустое или слишком длинное имя"
	}
	if draftBadRE.MatchString(clean) {
		return draftSpec{}, "аксессуар/комплект — не авто-товар"
	}
	toks := strings.Fields(clean)
	brand, ok := draftBrands[strings.ToLower(toks[0])]
	if !ok {
		return draftSpec{}, "бренд не опознан"
	}
	low := strings.ToLower(clean)
	category := ""
	switch {
	case strings.Contains(low, "watch") || strings.Contains(low, " band"):
		category = "Часы"
	case regexp.MustCompile(`\b(tab|pad)\b|\bpad\d`).MatchString(low):
		category = "Планшеты"
	default:
		category = "Телефоны"
	}
	if category == "Телефоны" && !draftSimRE.MatchString(clean) {
		// Без явного SIM/eSIM телефон в каталог не заводим: владелец запретил
		// угадывать комплектацию.
		return draftSpec{}, "телефон без указания SIM"
	}

	// Граница «модель | остальное» — первая метка памяти или размера корпуса.
	cut, mem := -1, ""
	m := draftMemRE.FindStringSubmatchIndex(clean)
	if m != nil && len(clean[m[4]:m[5]]) == 1 && (m[6] < 0 || !strings.HasPrefix(strings.ToLower(clean[m[6]:m[7]]), "t")) {
		m = nil // «2/3» без TB — не память
	}
	if m != nil {
		cut = m[0]
		unit := "GB"
		if m[6] >= 0 && strings.HasPrefix(strings.ToLower(clean[m[6]:m[7]]), "t") {
			unit = "TB"
		}
		mem = clean[m[2]:m[3]] + "/" + clean[m[4]:m[5]] + unit
		clean = clean[:m[0]] + "\x00" + clean[m[1]:]
	} else if m := draftStorRE.FindStringSubmatchIndex(clean); m != nil && category != "Часы" {
		cut = m[0]
		if m[2] >= 0 {
			mem = clean[m[2]:m[3]] + "GB"
		} else {
			mem = clean[m[6]:m[7]] + "TB"
		}
		clean = clean[:m[0]] + "\x00" + clean[m[1]:]
	} else if m := draftMMRE.FindStringIndex(clean); m != nil && category == "Часы" {
		cut = m[0]
		clean = clean[:m[0]] + "\x00" + clean[m[0]:]
	}
	if cut < 0 {
		return draftSpec{}, "не найден объём памяти/размер"
	}
	parts := strings.SplitN(clean, "\x00", 2)
	model := cleanTokens(parts[0])
	rest := cleanTokens(parts[1])
	if strings.EqualFold(strings.Fields(model + " x")[0], "samsung") {
		model = strings.TrimSpace(model[len("samsung"):])
	}
	n := len(strings.Fields(model))
	if n < 2 || n > 8 {
		return draftSpec{}, "модель не выделена"
	}
	display := model
	if mem != "" {
		display += " " + mem
	}
	if rest != "" {
		display += " " + rest
	}
	sum := sha256.Sum256([]byte(genericKey(display)))
	return draftSpec{
		Category: category, Brand: brand, Model: model, Display: display,
		Key: "auto-" + hex.EncodeToString(sum[:8]),
	}, ""
}

func cleanTokens(s string) string {
	var out []string
	for _, w := range strings.Fields(s) {
		if draftNoise[strings.ToLower(strings.Trim(w, ",.;:()"))] {
			continue
		}
		out = append(out, strings.Trim(w, ",;:()"))
	}
	return strings.Join(out, " ")
}

var draftDisabled atomic.Bool

// ensureDraft заводит (идемпотентно) модель и вариант-черновик и возвращает id.
// Ошибки (нет прав и т.п.) не ломают разбор сообщения: работаем в savepoint.
func ensureDraft(ctx context.Context, tx pgx.Tx, d draftSpec) (int64, string, error) {
	sp, err := tx.Begin(ctx)
	if err != nil {
		return 0, "", err
	}
	id, key, err := func() (int64, string, error) {
		var catID int64
		if err := sp.QueryRow(ctx, `SELECT id FROM catalog.categories WHERE name=$1`, d.Category).Scan(&catID); err != nil {
			return 0, "", fmt.Errorf("категория %q: %w", d.Category, err)
		}
		if _, err := sp.Exec(ctx, `INSERT INTO catalog.models (category_id, brand, name, status)
			VALUES ($1,$2,$3,'draft') ON CONFLICT (category_id, brand, name) DO NOTHING`,
			catID, d.Brand, d.Model); err != nil {
			return 0, "", err
		}
		var modelID int64
		if err := sp.QueryRow(ctx, `SELECT id FROM catalog.models WHERE category_id=$1 AND brand=$2 AND name=$3`,
			catID, d.Brand, d.Model).Scan(&modelID); err != nil {
			return 0, "", err
		}
		if _, err := sp.Exec(ctx, `INSERT INTO catalog.variants (model_id, canonical_key, display_name, status)
			VALUES ($1,$2,$3,'draft') ON CONFLICT DO NOTHING`, modelID, d.Key, d.Display); err != nil {
			return 0, "", err
		}
		var id int64
		var key string
		err := sp.QueryRow(ctx, `SELECT id, canonical_key FROM catalog.variants
			WHERE canonical_key=$1 OR (model_id=$2 AND display_name=$3) ORDER BY (canonical_key=$1) DESC LIMIT 1`,
			d.Key, modelID, d.Display).Scan(&id, &key)
		return id, key, err
	}()
	if err != nil {
		_ = sp.Rollback(ctx)
		return 0, "", err
	}
	return id, key, sp.Commit(ctx)
}

// autoDraft пробует завести черновики для неразобранных кандидатов сообщения.
func autoDraft(ctx context.Context, tx pgx.Tx, cs []Candidate, stats *parseStats) {
	if draftDisabled.Load() {
		return
	}
	for i := range cs {
		c := &cs[i]
		if c.MatchStatus != "unmatched" || c.PriceRUB <= 0 || c.PriceRUB > 700000 {
			continue
		}
		d, why := deriveYandexDraft(c.Name)
		if why != "" {
			d, why = deriveAccessoryDraft(c.Name)
		}
		if why != "" {
			d, why = deriveAudioDraft(c.Name)
		}
		if why != "" {
			d, why = deriveDraft(c.Name)
		}
		if why != "" || (c.PriceRUB < 3000 && d.Category != "Аксессуары") {
			continue
		}
		id, key, err := ensureDraft(ctx, tx, d)
		if err != nil {
			if strings.Contains(err.Error(), "permission denied") {
				log.Printf("авточерновики отключены: нет прав (%v)", err)
				draftDisabled.Store(true)
				return
			}
			log.Printf("черновик %q: %v", d.Display, err)
			continue
		}
		c.VariantID, c.VariantKey, c.MatchStatus = id, key, "exact"
		stats.drafted++
	}
}

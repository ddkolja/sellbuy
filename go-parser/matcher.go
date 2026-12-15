package main

import (
	"context"
	"regexp"
	"strings"
	"sync"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
)

type matchedVariant struct {
	ID  int64
	Key string
}

// Matcher сопоставляет имена позиций из прайсов с каталогом.
// Каталог и подтверждённые псевдонимы перечитываются перед очередным пакетом.
type Matcher struct {
	db      *pgxpool.Pool
	loaded  time.Time
	byName  map[string][]matchedVariant
	byAlias map[int64]map[string][]matchedVariant
	byGen   map[string][]matchedVariant // genericKey → варианты
	byNoSIM map[string][]matchedVariant // iPhone без SIM-суффикса → варианты
	byNo5G  map[string][]matchedVariant // имя без «5G» → варианты
	mu      sync.RWMutex
}

var storageSpaceRE = regexp.MustCompile(`(?i)(\d+)\s+(gb|tb|гб|тб)\b`)
// «1024GB» и «1TB» — одна и та же память; поставщики пишут оба варианта.
var storage1024RE = regexp.MustCompile(`(?i)\b1024\s*(?:gb|гб)\b`)
// «Mi 17 Ultra» у части поставщиков и «Xiaomi 17 Ultra» в каталоге — одна модель.
var miPrefixRE = regexp.MustCompile(`^mi\s+(\d)`)
var trimPunctRE = regexp.MustCompile(`[•·*.,:;()\[\]{}]`) // «·» — разделитель канона iPad
var parenRE = regexp.MustCompile(`(?i)\([^)]*(?:оранж|черн|бел|зел|сер|син|красн|фиолет|желт|розов|голуб|бирюз|коралл|лайм|ориг|копия)[^)]*\)`)
var colorKorallRE = regexp.MustCompile(`(?i)коралл($|\s)`)
var colorFioletRE = regexp.MustCompile(`(?i)фиолет(\.|$|\s)`)
var wordChasyRE = regexp.MustCompile(`(?i)часы`)

func normalizedName(name string) string {
	name = regionRE.ReplaceAllString(name, "")
	name = gkEmojiRE.ReplaceAllString(name, " ")
	name = parenRE.ReplaceAllString(name, " ")
	name = strings.ToLower(strings.TrimSpace(name))
	name = strings.NewReplacer("ё", "е", "гб", "gb", "тб", "tb").Replace(name)
	// «Яндекс Станция Миди» и «Яндекс Миди» — одна модель; «часы»/«часов»
	// и короткие цвета продавца приводим к написанию каталога.
	name = strings.ReplaceAll(name, "яндекс станция", "яндекс")
	name = wordChasyRE.ReplaceAllString(name, "часов")
	name = colorKorallRE.ReplaceAllString(name, "коралловый$1")
	name = colorFioletRE.ReplaceAllString(name, "фиолетовый$1")
	name = airPodsRE.ReplaceAllString(name, "airpods")
	name = storageSpaceRE.ReplaceAllString(name, "$1$2")
	name = storage1024RE.ReplaceAllString(name, "1tb")
	name = miPrefixRE.ReplaceAllString(name, "xiaomi $1")
	name = trimPunctRE.ReplaceAllString(name, " ")
	// Эти два сокращения цветов продавцов зафиксированы в каталоге
	// для семейства iPhone 17 Pro.
	if strings.Contains(name, "iphone 17 pro") {
		padded := " " + name + " "
		if !strings.Contains(padded, " deep blue ") {
			padded = strings.ReplaceAll(padded, " blue ", " deep blue ")
		}
		if !strings.Contains(padded, " cosmic orange ") {
			padded = strings.ReplaceAll(padded, " orange ", " cosmic orange ")
		}
		name = strings.TrimSpace(padded)
	}
	return strings.Join(strings.Fields(name), " ")
}

// refresh перечитывает активные позиции из каталога не чаще раза в 5 минут.
func (m *Matcher) refresh(ctx context.Context) error {
	m.mu.RLock()
	fresh := time.Since(m.loaded) < 4*time.Second
	m.mu.RUnlock()
	if fresh {
		return nil
	}
	rows, err := m.db.Query(ctx, `
		SELECT v.id, v.canonical_key, v.display_name
		FROM catalog.variants v
		JOIN catalog.models m ON m.id = v.model_id
		WHERE v.status IN ('active','draft') AND m.status IN ('active','draft')`)
	if err != nil {
		return err
	}
	defer rows.Close()
	byName := make(map[string][]matchedVariant)
	byGen := make(map[string][]matchedVariant)
	byNoSIM := make(map[string][]matchedVariant)
	byNo5G := make(map[string][]matchedVariant)
	for rows.Next() {
		var id int64
		var key, name string
		if err := rows.Scan(&id, &key, &name); err != nil {
			return err
		}
		if id <= 0 || key == "" {
			continue
		}
		if norm := normalizedName(name); norm != "" {
			byName[norm] = append(byName[norm], matchedVariant{id, key})
			if s := strip5G(norm); s != norm {
				byNo5G[s] = append(byNo5G[s], matchedVariant{id, key})
			}
		}
		for _, g := range genericKeys(name) {
			byGen[g] = append(byGen[g], matchedVariant{id, key})
		}
		if strings.HasPrefix(strings.ToLower(name), "iphone") {
			if n := stripSIM(normalizedName(name)); n != "" {
				byNoSIM[n] = append(byNoSIM[n], matchedVariant{id, key})
			}
		}
	}
	if err := rows.Err(); err != nil {
		return err
	}
	aliasRows, err := m.db.Query(ctx, `SELECT a.source_id, a.raw_name, v.id, v.canonical_key
		FROM catalog.variant_aliases a JOIN catalog.variants v ON v.id=a.variant_id
		JOIN catalog.models m ON m.id=v.model_id
		WHERE v.status IN ('active','draft') AND m.status IN ('active','draft')`)
	if err != nil {
		return err
	}
	defer aliasRows.Close()
	byAlias := make(map[int64]map[string][]matchedVariant)
	for aliasRows.Next() {
		var sourceID, id int64
		var raw, key string
		if err := aliasRows.Scan(&sourceID, &raw, &id, &key); err != nil {
			return err
		}
		if byAlias[sourceID] == nil {
			byAlias[sourceID] = make(map[string][]matchedVariant)
		}
		norm := normalizedName(raw)
		byAlias[sourceID][norm] = append(byAlias[sourceID][norm], matchedVariant{id, key})
	}
	if err := aliasRows.Err(); err != nil {
		return err
	}
	m.mu.Lock()
	m.byName, m.byAlias, m.byGen, m.byNoSIM, m.byNo5G, m.loaded = byName, byAlias, byGen, byNoSIM, byNo5G, time.Now()
	m.mu.Unlock()
	return nil
}

func (m *Matcher) match(candidates []Candidate, sourceID int64) {
	m.mu.RLock()
	byName := m.byName
	byGen := m.byGen
	byNoSIM := m.byNoSIM
	byNo5G := m.byNo5G
	aliases := m.byAlias[sourceID]
	m.mu.RUnlock()
	for i := range candidates {
		norm := normalizedName(candidates[i].Name)
		matches := aliases[norm]
		if len(matches) == 0 {
			matches = byName[norm]
		}
		if len(matches) == 0 {
			// Канонизация (порт Python-эталона) — только когда точного матча нет.
			// Отказ канонизации (CPO, уценка, под заказ…) — не цена, а карантин.
			canon, reject := canonicalizeName(candidates[i].Name)
			if reject != "" {
				candidates[i].MatchStatus = "unmatched"
				continue
			}
			if canon != "" {
				// SIM-тип по флагу региона, если поставщик не написал его в строке.
				// Неизвестное сочетание (например HK + iPhone 18) — не угадываем.
				canon = withRegionSIM(canon, candidates[i].Region)
			}
			if canon != "" {
				cn := normalizedName(canon)
				if matches = aliases[cn]; len(matches) == 0 {
					matches = byName[cn]
				}
				// SIM не указан и флага нет: сопоставляем, только если у этой
				// комплектации в каталоге ровно один SIM-вариант (решение владельца).
				if len(matches) == 0 && candidates[i].Region == "" && strings.HasPrefix(cn, "iphone") && stripSIM(cn) == cn {
					if one := byNoSIM[cn]; len(one) == 1 {
						matches = one
					}
				}
			}
		}
		if len(matches) == 0 {
			// «5G» поставщика — маркетинговая пометка, в каталоге её обычно нет.
			// Принимаем только единственный вариант, иначе не угадываем.
			if s := strip5G(norm); s != norm {
				if one := byNo5G[s]; len(one) == 1 {
					matches = one
				}
			}
		}
		if len(matches) == 0 {
			// Последний шаг: симметричный ключ для семейств без своей канонизации.
			for _, g := range genericKeys(candidates[i].Name) {
				if matches = byGen[g]; len(matches) > 0 {
					break
				}
			}
		}
		switch len(matches) {
		case 0:
			candidates[i].MatchStatus = "unmatched"
		case 1:
			candidates[i].MatchStatus = "exact"
			candidates[i].VariantID = matches[0].ID
			candidates[i].VariantKey = matches[0].Key
		default:
			candidates[i].MatchStatus = "ambiguous"
		}
	}
}

var simTailRE = regexp.MustCompile(`\s+(?:sim\s*\+\s*esim|esim|2\s*sim|sim)$`)

// stripSIM убирает SIM-суффикс из нормализованного имени iPhone.
func stripSIM(n string) string { return simTailRE.ReplaceAllString(n, "") }

var g5RE = regexp.MustCompile(`\b5g\b`)

// strip5G убирает пометку 5G из нормализованного имени.
func strip5G(n string) string {
	return strings.Join(strings.Fields(g5RE.ReplaceAllString(n, " ")), " ")
}

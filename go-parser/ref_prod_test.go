package main

import (
	"encoding/csv"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"testing"
)

// Замер на выгрузке с прода (только чтение). Запуск:
//
//	PROD_REF_DIR=/путь go test -run TestProdReference -v ./...
//
// В каталоге: variants.tsv (id, canonical_key, display_name, status, model_status)
// и unmatched.tsv (product_name, count, source_id). Без переменной тест пропускается.
func TestProdReference(t *testing.T) {
	dir := os.Getenv("PROD_REF_DIR")
	if dir == "" {
		t.Skip("PROD_REF_DIR не задан")
	}
	byName := map[string][]matchedVariant{}
	for _, f := range readTSV(t, filepath.Join(dir, "variants.tsv")) {
		id, _ := strconv.ParseInt(f[0], 10, 64)
		if n := normalizedName(f[2]); n != "" {
			byName[n] = append(byName[n], matchedVariant{id, f[1]})
		}
	}
	byGen := map[string][]matchedVariant{}
	for _, f := range readTSV(t, filepath.Join(dir, "variants.tsv")) {
		id, _ := strconv.ParseInt(f[0], 10, 64)
		for _, g := range genericKeys(f[2]) {
			byGen[g] = append(byGen[g], matchedVariant{id, f[1]})
		}
	}
	m := &Matcher{byGen: byGen, byName: byName, byAlias: map[int64]map[string][]matchedVariant{}}

	var total, oldExact, newExact, rejected, ambiguous int
	unresolved := map[string]int{}
	resolvedSample := []string{}
	for _, f := range readTSV(t, filepath.Join(dir, "unmatched.tsv")) {
		cnt, _ := strconv.Atoi(f[1])
		total += cnt

		// старое поведение: только точное имя
		if len(byName[normalizedName(f[0])]) == 1 {
			oldExact += cnt
		}
		cs := []Candidate{{Name: f[0]}}
		m.match(cs, 0)
		switch cs[0].MatchStatus {
		case "exact":
			newExact += cnt
			if len(resolvedSample) < 15 {
				resolvedSample = append(resolvedSample, f[0]+"  =>  "+cs[0].VariantKey)
			}
		case "ambiguous":
			ambiguous += cnt
		default:
			if _, rej := canonicalizeName(f[0]); rej != "" {
				rejected += cnt
			}
			unresolved[firstWords(f[0], 2)] += cnt
		}
	}
	t.Logf("строк unmatched на проде: %d", total)
	t.Logf("старый матчер закрыл: %d, новый: %d, неоднозначно: %d, отсев по правилам: %d", oldExact, newExact, ambiguous, rejected)
	for _, s := range resolvedSample {
		t.Logf("  ок: %s", s)
	}
	type kv struct {
		k string
		v int
	}
	var top []kv
	for k, v := range unresolved {
		top = append(top, kv{k, v})
	}
	sort.Slice(top, func(i, j int) bool { return top[i].v > top[j].v })
	t.Log("крупнейшие нераспознанные начала строк:")
	for i, e := range top {
		if i >= 25 {
			break
		}
		t.Logf("  %5d  %s", e.v, e.k)
	}
}

func firstWords(s string, n int) string {
	w := strings.Fields(s)
	if len(w) > n {
		w = w[:n]
	}
	return strings.Join(w, " ")
}

func readTSV(t *testing.T, path string) [][]string {
	f, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	// Выгрузка сделана как CSV с табуляцией: кавычки вокруг названий с дюймами
	// («Galaxy Tab S10 Lite 10.9" …») — часть формата, а не имени.
	r := csv.NewReader(f)
	r.Comma = '	'
	r.FieldsPerRecord = -1
	r.LazyQuotes = true
	rows, err := r.ReadAll()
	if err != nil {
		t.Fatal(err)
	}
	var out [][]string
	for _, p := range rows {
		if len(p) >= 2 {
			out = append(out, p)
		}
	}
	return out
}

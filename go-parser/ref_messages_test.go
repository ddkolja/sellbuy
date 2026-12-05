package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"testing"
)

// Прогон реальных сообщений через парсер и сравнение с офферами, которые прод
// записал сам (регресс: прежнее не должно пропасть, новое — приветствуется).
//
//	PROD_REF_DIR=/путь go test -run TestProdMessages -v ./...
//
// Файлы: variants.tsv, messages.jsonl (source_id, message_id, text),
// offers.jsonl (source_id, message_id, source_line, variant_id, supplier_price_rub).
func TestProdMessages(t *testing.T) {
	dir := os.Getenv("PROD_REF_DIR")
	if dir == "" {
		t.Skip("PROD_REF_DIR не задан")
	}
	byName := map[string][]matchedVariant{}
	display := map[int64]string{}
	byGen := map[string][]matchedVariant{}
	byNoSIM := map[string][]matchedVariant{}
	for _, f := range readTSV(t, filepath.Join(dir, "variants.tsv")) {
		id, _ := strconv.ParseInt(f[0], 10, 64)
		display[id] = f[2]
		for _, g := range genericKeys(f[2]) {
			byGen[g] = append(byGen[g], matchedVariant{id, f[1]})
		}
		if n := stripSIM(normalizedName(f[2])); len(f[2]) > 6 && f[2][:6] == "iPhone" {
			byNoSIM[n] = append(byNoSIM[n], matchedVariant{id, f[1]})
		}
		if n := normalizedName(f[2]); n != "" {
			byName[n] = append(byName[n], matchedVariant{id, f[1]})
		}
	}
	m := &Matcher{byNoSIM: byNoSIM, byGen: byGen, byName: byName, byAlias: map[int64]map[string][]matchedVariant{}}

	type key struct {
		src, msg int64
		line     int
		variant  int64
	}
	prod := map[key]int{}
	for _, l := range readJSONL(t, filepath.Join(dir, "offers.jsonl")) {
		prod[key{int64(l["source_id"].(float64)), int64(l["message_id"].(float64)), int(l["source_line"].(float64)), int64(l["variant_id"].(float64))}] = int(l["supplier_price_rub"].(float64))
	}

	got := map[key]int{}
	msgs := 0
	inScope := map[[2]int64]bool{}
	for _, l := range readJSONL(t, filepath.Join(dir, "messages.jsonl")) {
		src, mid := int64(l["source_id"].(float64)), int64(l["message_id"].(float64))
		text, _ := l["text"].(string)
		inScope[[2]int64{src, mid}] = true
		msgs++
		cs := parseCandidates(text)
		m.match(cs, src)
		for _, c := range cs {
			if c.MatchStatus == "exact" {
				got[key{src, mid, c.Line, c.VariantID}] = c.PriceRUB
			}
		}
	}

	var same, changed, missing, extra int
	var missingEx, changedEx, extraEx []string
	for k, p := range prod {
		if !inScope[[2]int64{k.src, k.msg}] {
			continue // сообщение не текстовое (Excel) — вне этого прогона
		}
		g, ok := got[k]
		switch {
		case !ok:
			missing++
			missingEx = append(missingEx, fmt.Sprintf("src %d msg %d стр %d %s %d₽", k.src, k.msg, k.line, display[k.variant], p))
		case g != p:
			changed++
			changedEx = append(changedEx, fmt.Sprintf("%s: прод %d, новый %d", display[k.variant], p, g))
		default:
			same++
		}
	}
	for k := range got {
		if _, ok := prod[k]; !ok {
			extra++
			if len(extraEx) < 10 {
				extraEx = append(extraEx, fmt.Sprintf("src %d msg %d стр %d %s %d₽", k.src, k.msg, k.line, display[k.variant], got[k]))
			}
		}
	}
	sort.Strings(missingEx)
	t.Logf("сообщений: %d; офферов прода в этих сообщениях: совпало %d, цена иная %d, ПРОПАЛО %d; новых %d",
		msgs, same, changed, missing, extra)
	for _, s := range missingEx {
		t.Logf("  пропало: %s", s)
	}
	for _, s := range changedEx {
		t.Logf("  цена:    %s", s)
	}
	for _, s := range extraEx {
		t.Logf("  новое:   %s", s)
	}
	if missing > 0 || changed > 0 {
		t.Errorf("регресс относительно прода: пропало %d, цена иная %d", missing, changed)
	}
}

func readJSONL(t *testing.T, path string) []map[string]any {
	f, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	var out []map[string]any
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 4<<20), 4<<20)
	for sc.Scan() {
		var m map[string]any
		if err := json.Unmarshal(sc.Bytes(), &m); err == nil {
			out = append(out, m)
		}
	}
	return out
}

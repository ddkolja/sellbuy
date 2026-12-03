package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"os"
	"path/filepath"
	"strings"
	"time"

	"context"
	"github.com/jackc/pgx/v5"
)

type LegacyItem struct {
	Price int    `json:"price"`
	Name  string `json:"name"`
}

type Event struct {
	Kind        string       `json:"kind,omitempty"`
	ChatID      int64        `json:"chat_id"`
	MessageID   int64        `json:"message_id"`
	Source      string       `json:"source"`
	ConfirmedAt string       `json:"confirmed_at"`
	Text        string       `json:"text"`
	ExcelPath   string       `json:"excel_path,omitempty"`
	CaseExcel   bool         `json:"case_excel,omitempty"`
	PythonItems []LegacyItem `json:"python_items"`
}

type Result struct {
	EventID             string      `json:"event_id"`
	ChatID              int64       `json:"chat_id"`
	MessageID           int64       `json:"message_id"`
	ConfirmedAt         string      `json:"confirmed_at"`
	ParsedAt            string      `json:"parsed_at"`
	Candidates          []Candidate `json:"candidates"`
	PythonPriceCount    int         `json:"python_price_count"`
	GoPriceCount        int         `json:"go_price_count"`
	MatchedVariantCount int         `json:"matched_variant_count"`
	SamePriceMultiset   bool        `json:"same_price_multiset"`
	SameVariantMultiset bool        `json:"same_variant_multiset"`
}

func compare(e Event) (Result, error) {
	return compareWithMatcher(e, nil)
}

func compareWithMatcher(e Event, matcher *Matcher) (Result, error) {
	var candidates []Candidate
	if e.Kind == "excel" {
		if !strings.HasPrefix(filepath.Clean(e.ExcelPath), "/var/lib/sellbuy-go-shadow/excel/") {
			return Result{}, fmt.Errorf("excel path outside private shadow directory")
		}
		var err error
		if e.CaseExcel {
			candidates, err = parseCaseExcelCandidates(e.ExcelPath)
		} else {
			candidates, err = parseExcelCandidates(e.ExcelPath)
		}
		if err != nil {
			return Result{}, err
		}
	} else {
		candidates = parseCandidates(e.Text)
	}
	if candidates == nil {
		candidates = []Candidate{}
	}
	if matcher != nil {
		matcher.match(candidates)
	}
	matched := 0
	for _, candidate := range candidates {
		if candidate.MatchStatus == "exact" {
			matched++
		}
	}
	legacy := map[int]int{}
	goPrices := map[int]int{}
	legacyVariants := map[string]int{}
	goVariants := map[string]int{}
	for _, item := range e.PythonItems {
		if item.Price > 0 {
			legacy[item.Price]++
			legacyVariants[variantCompareKey(item.Name, item.Price)]++
		}
	}
	for _, item := range candidates {
		goPrices[item.PriceRUB]++
		goVariants[variantCompareKey(item.Name, item.PriceRUB)]++
	}
	same := len(legacy) == len(goPrices)
	for price, count := range legacy {
		if goPrices[price] != count {
			same = false
		}
	}
	sameVariants := len(legacyVariants) == len(goVariants)
	for key, count := range legacyVariants {
		if goVariants[key] != count {
			sameVariants = false
		}
	}
	h := sha256.Sum256([]byte(fmt.Sprintf("%d:%d:%s:%s:%s", e.ChatID, e.MessageID, e.ConfirmedAt, e.Text, e.ExcelPath)))
	return Result{
		EventID: hex.EncodeToString(h[:16]), ChatID: e.ChatID,
		MessageID: e.MessageID, ConfirmedAt: e.ConfirmedAt,
		ParsedAt:   time.Now().UTC().Format(time.RFC3339),
		Candidates: candidates, PythonPriceCount: len(e.PythonItems),
		GoPriceCount: len(candidates), MatchedVariantCount: matched,
		SamePriceMultiset:   same,
		SameVariantMultiset: sameVariants,
	}, nil
}

func variantCompareKey(name string, price int) string {
	name = regionRE.ReplaceAllString(name, "")
	name = strings.TrimSpace(strings.ToLower(name))
	name = strings.Join(strings.Fields(name), " ")
	return fmt.Sprintf("%s|%d", name, price)
}

func readOffset(path string) int64 {
	data, err := os.ReadFile(path)
	if err != nil {
		return 0
	}
	var offset int64
	if json.Unmarshal(data, &offset) != nil || offset < 0 {
		return 0
	}
	return offset
}

func writeOffset(path string, offset int64) error {
	data, _ := json.Marshal(offset)
	tmp := path + ".tmp"
	if err := os.WriteFile(tmp, data, 0600); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}

func drain(input, output, checkpoint string, matcher *Matcher, save func(Result, Event) error) (int, error) {
	in, err := os.Open(input)
	if errors.Is(err, os.ErrNotExist) {
		return 0, nil
	}
	if err != nil {
		return 0, err
	}
	defer in.Close()
	position := readOffset(checkpoint)
	if stat, err := in.Stat(); err == nil && position > stat.Size() {
		position = 0
	}
	if _, err := in.Seek(position, io.SeekStart); err != nil {
		return 0, err
	}
	out, err := os.OpenFile(output, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0600)
	if err != nil {
		return 0, err
	}
	defer out.Close()
	reader := bufio.NewReader(in)
	count := 0
	for {
		line, err := reader.ReadBytes('\n')
		if errors.Is(err, io.EOF) {
			return count, nil // Retain incomplete final line for next pass.
		}
		if err != nil {
			return count, err
		}
		var event Event
		if err := json.Unmarshal(line, &event); err != nil {
			return count, fmt.Errorf("invalid input at byte %d: %w", position, err)
		}
		result, err := compareWithMatcher(event, matcher)
		if err != nil {
			return count, fmt.Errorf("shadow parse at byte %d: %w", position, err)
		}
		encoded, err := json.Marshal(result)
		if err != nil {
			return count, err
		}
		if save != nil {
			if err := save(result, event); err != nil {
				return count, fmt.Errorf("PostgreSQL shadow write at byte %d: %w", position, err)
			}
		}
		if _, err := out.Write(append(encoded, '\n')); err != nil {
			return count, err
		}
		if err := out.Sync(); err != nil {
			return count, err
		}
		position += int64(len(line))
		if err := writeOffset(checkpoint, position); err != nil {
			return count, err
		}
		count++
	}
}

func main() {
	input := flag.String("input", "/var/lib/sellbuy-go-shadow/inbox.jsonl", "approved source events")
	output := flag.String("output", "/var/lib/sellbuy-go-shadow/results.jsonl", "shadow parse results")
	checkpoint := flag.String("checkpoint", "/var/lib/sellbuy-go-shadow/offset.json", "byte checkpoint")
	once := flag.Bool("once", false, "process available events and exit")
	noDB := flag.Bool("no-db", false, "skip PostgreSQL writes for isolated fixtures")
	catalog := flag.String("catalog", "/var/lib/sellbuy-catalog/catalog.json", "curated variant projection")
	flag.Parse()
	var save func(Result, Event) error
	if !*noDB {
		conn, err := pgx.Connect(context.Background(), "host=/var/run/postgresql dbname=sellbuy user=sellbuy-shadow")
		if err != nil {
			log.Fatal(err)
		}
		defer conn.Close(context.Background())
		save = func(result Result, event Event) error { return saveShadowParse(conn, result, event) }
	}
	for _, path := range []string{*output, *checkpoint} {
		if err := os.MkdirAll(filepath.Dir(path), 0750); err != nil {
			log.Fatal(err)
		}
	}
	var matcher *Matcher
	if *catalog != "" {
		matcher = &Matcher{path: *catalog}
	}
	for {
		if matcher != nil {
			if err := matcher.load(); err != nil {
				log.Fatal(err)
			}
		}
		count, err := drain(*input, *output, *checkpoint, matcher, save)
		if err != nil {
			log.Fatal(err)
		}
		if count > 0 {
			log.Printf("processed %d approved price messages", count)
		}
		if *once {
			return
		}
		time.Sleep(time.Second)
	}
}

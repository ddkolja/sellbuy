package main

import (
	"archive/zip"
	"fmt"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

var caseSKU = regexp.MustCompile(`^[A-Za-z0-9._()/-]{4,60}$`)
var casePrice = regexp.MustCompile(`(?i)^\s*(\d{1,3}(?:[ .\x{00a0}]\d{3})*|\d{1,6})(?:[,.]0{1,2})?\s*(?:₽|руб\.?)?\s*$`)
var caseDevice = regexp.MustCompile(`(?i)\b(?:i(?:phone|ph|p)\s*\d{2}|galaxy\s+[saz]\d{1,2}|samsung\s+[saz]\d{1,2}|ipad\s+\w+|airpods\s+\w+)\b`)
var caseColour = regexp.MustCompile(`(?i)\b(?:black|white|blue|red|green|pink|orange|purple|gold|silver|glacier|burgundy|brown|transparent|clear|translucent|grey|gray|midnight|cream|yellow|beige|titanium)\b`)
var caseType = regexp.MustCompile(`(?i)\b(?:case|cover|wallet)\b|чехол|накладк|обложк`)
var caseReplica = regexp.MustCompile(`(?i)1\s*:\s*1|реплик|копи[яи]|\breplica\b|\bfake\b`)
var caseBrands = []string{"Benks", "Kzdoo", "K-Doo", "Momax", "Hoco", "Mosbros", "Airity", "Baseus", "Maxco", "Pitaka", "UAG", "Vaja", "Uniq"}
var caseBrandPatterns = func() []*regexp.Regexp {
	patterns := make([]*regexp.Regexp, 0, len(caseBrands))
	for _, brand := range caseBrands {
		patterns = append(patterns, regexp.MustCompile(`(?i)\b`+regexp.QuoteMeta(brand)+`\b`))
	}
	return patterns
}()

func casePriceValue(value string) int {
	m := casePrice.FindStringSubmatch(value)
	if m == nil {
		return 0
	}
	clean := strings.NewReplacer(" ", "", ".", "", "\u00a0", "").Replace(m[1])
	price, err := strconv.Atoi(clean)
	if err != nil || price <= 0 || price >= 1_000_000 {
		return 0
	}
	return price
}

func caseColumns(row []string) (code, name, price int) {
	code, name, price = -1, -1, -1
	for i, cell := range row {
		v := strings.ToLower(strings.TrimSpace(cell))
		switch v {
		case "код", "артикул", "sku", "series":
			if code < 0 {
				code = i
			}
		case "наименование", "model", "товар", "название":
			if name < 0 {
				name = i
			}
		}
		if price < 0 && (strings.Contains(v, "цена") || strings.HasPrefix(v, "price")) {
			price = i
		}
	}
	return
}

func identifiableCase(name string) bool {
	if !caseDevice.MatchString(name) || !caseType.MatchString(name) || caseReplica.MatchString(name) {
		return false
	}
	if !caseColour.MatchString(name) {
		lower := strings.ToLower(name)
		colourFound := false
		for _, root := range []string{"черн", "бел", "син", "красн", "зел", "розов", "прозрачн", "сер"} {
			if strings.Contains(lower, root) {
				colourFound = true
				break
			}
		}
		if !colourFound {
			return false
		}
	}
	for _, pattern := range caseBrandPatterns {
		if pattern.MatchString(name) {
			return true
		}
	}
	return false
}

// parseCaseExcelCandidates mirrors the separate case-workbook rules: a valid
// SKU, supported brand, exact device, colour, case type and price are required.
// It reads only a previously approved source workbook and never creates a SKU.
func parseCaseExcelCandidates(path string) ([]Candidate, error) {
	archive, err := zip.OpenReader(path)
	if err != nil {
		return nil, err
	}
	defer archive.Close()
	var shared []string
	var sheets []*zip.File
	for _, file := range archive.File {
		if file.Name == "xl/sharedStrings.xml" {
			var data sharedStrings
			if err := readZipXML(file, &data); err != nil {
				return nil, err
			}
			for _, item := range data.Items {
				shared = append(shared, richText(item))
			}
		} else if strings.HasPrefix(file.Name, "xl/worksheets/sheet") && strings.HasSuffix(file.Name, ".xml") {
			sheets = append(sheets, file)
		}
	}
	sort.Slice(sheets, func(i, j int) bool { return sheets[i].Name < sheets[j].Name })
	var out []Candidate
	bySKU := map[string]int{}
	for _, file := range sheets {
		var sheet xlsxSheet
		if err := readZipXML(file, &sheet); err != nil {
			return nil, fmt.Errorf("%s: %w", file.Name, err)
		}
		codeCol, nameCol, priceCol := -1, -1, -1
		for rowIndex, row := range sheet.Rows {
			values := rowValues(row, shared)
			if rowIndex < 25 {
				c, n, p := caseColumns(values)
				if c >= 0 && n >= 0 && p >= 0 {
					codeCol, nameCol, priceCol = c, n, p
					continue
				}
			}
			if codeCol < 0 && len(values) > 3 && caseSKU.MatchString(values[1]) && casePriceValue(values[3]) > 0 {
				codeCol, nameCol, priceCol = 1, 2, 3
			}
			if codeCol < 0 || codeCol >= len(values) || nameCol >= len(values) || priceCol >= len(values) {
				continue
			}
			sku, name := strings.TrimSpace(values[codeCol]), strings.TrimSpace(values[nameCol])
			price := casePriceValue(values[priceCol])
			if !caseSKU.MatchString(sku) || price == 0 || !identifiableCase(name) {
				continue
			}
			line := row.Number
			if line <= 0 {
				line = rowIndex + 1
			}
			candidate := Candidate{Sheet: filepath.Base(file.Name), Line: line, SKU: sku,
				Name: name, PriceRUB: price, Confidence: "review"}
			if index, exists := bySKU[sku]; exists {
				out[index] = candidate
			} else {
				bySKU[sku] = len(out)
				out = append(out, candidate)
			}
		}
	}
	return out, nil
}

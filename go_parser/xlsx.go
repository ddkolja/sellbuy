package main

import (
	"archive/zip"
	"encoding/xml"
	"fmt"
	"io"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

type xlsxText struct {
	Text string `xml:"t"`
	Runs []struct {
		Text string `xml:"t"`
	} `xml:"r"`
}

type xlsxCell struct {
	Ref    string   `xml:"r,attr"`
	Type   string   `xml:"t,attr"`
	Value  string   `xml:"v"`
	Inline xlsxText `xml:"is"`
}

type xlsxRow struct {
	Number int        `xml:"r,attr"`
	Cells  []xlsxCell `xml:"c"`
}

type xlsxSheet struct {
	Rows []xlsxRow `xml:"sheetData>row"`
}

type sharedStrings struct {
	Items []xlsxText `xml:"si"`
}

var (
	priceCellRE = regexp.MustCompile(`(?i)^\s*(\d{1,3}(?:[ .\x{00a0}]\d{3}){1,2}|\d{3,7})(?:[,.]00)?\s*(?:₽|руб\.?|р\.?)?\s*$`)
	colRE       = regexp.MustCompile(`^[A-Z]+`)
)

func cellColumn(ref string) int {
	letters := colRE.FindString(strings.ToUpper(ref))
	index := 0
	for _, r := range letters {
		index = index*26 + int(r-'A'+1)
	}
	return index - 1
}

func richText(x xlsxText) string {
	var b strings.Builder
	b.WriteString(x.Text)
	for _, run := range x.Runs {
		b.WriteString(run.Text)
	}
	return b.String()
}

func rowValues(row xlsxRow, shared []string) []string {
	values := make([]string, 0, len(row.Cells))
	for _, cell := range row.Cells {
		index := cellColumn(cell.Ref)
		if index < 0 || index > 1024 {
			continue
		}
		for len(values) <= index {
			values = append(values, "")
		}
		value := cell.Value
		if cell.Type == "s" {
			i, err := strconv.Atoi(value)
			if err == nil && i >= 0 && i < len(shared) {
				value = shared[i]
			}
		} else if cell.Type == "inlineStr" {
			value = richText(cell.Inline)
		}
		values[index] = strings.TrimSpace(value)
	}
	return values
}

func headerColumns(row []string) (nameCol, priceCol int) {
	nameCol, priceCol = -1, -1
	supplierCol, retailCol := -1, -1
	for i, value := range row {
		v := strings.ToLower(strings.TrimSpace(value))
		if nameCol < 0 && hasAny(v, "товар", "наименование", "название", "name", "product", "модель", "model", "full_name") {
			nameCol = i
		}
		if supplierCol < 0 && hasAny(v, "закупка", "себест", "cost", "supplier_price", "вход") {
			supplierCol = i
		} else if retailCol < 0 && hasAny(v, "цена", "price", "розница", "продажа", "стоимость", "прайс") {
			retailCol = i
		}
	}
	if supplierCol >= 0 {
		priceCol = supplierCol
	} else {
		priceCol = retailCol
	}
	return nameCol, priceCol
}

func hasAny(s string, parts ...string) bool {
	for _, p := range parts {
		if strings.Contains(s, p) {
			return true
		}
	}
	return false
}

func parsePriceCell(s string) int {
	m := priceCellRE.FindStringSubmatch(s)
	if m == nil {
		return 0
	}
	digits := strings.NewReplacer(" ", "", ".", "", "\u00a0", "").Replace(m[1])
	price, err := strconv.Atoi(digits)
	if err != nil || price < 500 || price > 2_000_000 || (price >= 1990 && price <= 2030) {
		return 0
	}
	return price
}

func readZipXML(file *zip.File, target any) error {
	if file.UncompressedSize64 > 100<<20 {
		return fmt.Errorf("xlsx part too large: %s", file.Name)
	}
	r, err := file.Open()
	if err != nil {
		return err
	}
	defer r.Close()
	return xml.NewDecoder(io.LimitReader(r, 100<<20)).Decode(target)
}

// XLSX parser reads values from every worksheet. It does not infer product
// details or make any price customer-visible.
func parseExcelCandidates(path string) ([]Candidate, error) {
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
	out := make([]Candidate, 0)
	for _, file := range sheets {
		var sheet xlsxSheet
		if err := readZipXML(file, &sheet); err != nil {
			return nil, err
		}
		nameCol, priceCol := -1, -1
		for rowIndex, row := range sheet.Rows {
			values := rowValues(row, shared)
			if nameCol < 0 || priceCol < 0 {
				if rowIndex < 20 {
					nameCol, priceCol = headerColumns(values)
				}
				if nameCol >= 0 && priceCol >= 0 {
					continue
				}
				if rowIndex == 0 && len(values) >= 2 && len(values) <= 4 && parsePriceCell(values[len(values)-1]) > 0 {
					nameCol, priceCol = len(values)-2, len(values)-1
				}
			}
			if nameCol < 0 || priceCol < 0 || nameCol >= len(values) || priceCol >= len(values) {
				continue
			}
			name := strings.TrimSpace(values[nameCol])
			price := parsePriceCell(values[priceCol])
			if len(name) < 5 || !containsLetter(name) || price == 0 || noiseRE.MatchString(name) {
				continue
			}
			line := row.Number
			if line <= 0 {
				line = rowIndex + 1
			}
			out = append(out, Candidate{Sheet: filepath.Base(file.Name), Line: line, Name: name, PriceRUB: price, Confidence: "review"})
		}
	}
	return out, nil
}

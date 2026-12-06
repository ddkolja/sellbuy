package main

import (
	"archive/zip"
	"os"
	"path/filepath"
	"testing"
)

func TestExcelCandidates(t *testing.T) {
	path := filepath.Join(t.TempDir(), "supplier.xlsx")
	f, err := os.Create(path)
	if err != nil {
		t.Fatal(err)
	}
	z := zip.NewWriter(f)
	parts := map[string]string{
		"xl/sharedStrings.xml":     `<?xml version="1.0"?><sst><si><t>Товар</t></si><si><t>Закупка</t></si><si><t>Poco F9 Ultra 12/256GB Black</t></si><si><t>Poco F9 Ultra 16/512GB Dark Cherry</t></si></sst>`,
		"xl/worksheets/sheet1.xml": `<?xml version="1.0"?><worksheet><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row><row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>61300</v></c></row><row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3"><v>72500</v></c></row></sheetData></worksheet>`,
	}
	for name, content := range parts {
		w, err := z.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := w.Write([]byte(content)); err != nil {
			t.Fatal(err)
		}
	}
	if err := z.Close(); err != nil {
		t.Fatal(err)
	}
	if err := f.Close(); err != nil {
		t.Fatal(err)
	}
	got, err := parseExcelCandidates(path)
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != 2 || got[0].PriceRUB != 61300 || got[1].PriceRUB != 72500 {
		t.Fatalf("unexpected candidates: %+v", got)
	}
}

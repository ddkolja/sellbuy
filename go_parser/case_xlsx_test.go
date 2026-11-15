package main

import (
	"archive/zip"
	"os"
	"path/filepath"
	"testing"
)

func TestCaseExcelRequiresIdentifiableSKUDeviceAndColour(t *testing.T) {
	path := filepath.Join(t.TempDir(), "cases.xlsx")
	f, err := os.Create(path)
	if err != nil {
		t.Fatal(err)
	}
	z := zip.NewWriter(f)
	parts := map[string]string{
		"xl/sharedStrings.xml":     `<?xml version="1.0"?><sst><si><t>Артикул</t></si><si><t>Название</t></si><si><t>Цена</t></si><si><t>Benks case iPhone 18 Pro Black</t></si><si><t>Benks case iPhone 18 Pro</t></si><si><t>Benks replica case iPhone 18 Pro Black</t></si></sst>`,
		"xl/worksheets/sheet1.xml": `<?xml version="1.0"?><worksheet><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row><row r="2"><c r="A2" t="inlineStr"><is><t>BNK-001</t></is></c><c r="B2" t="s"><v>3</v></c><c r="C2"><v>1200</v></c></row><row r="3"><c r="A3" t="inlineStr"><is><t>BNK-002</t></is></c><c r="B3" t="s"><v>4</v></c><c r="C3"><v>900</v></c></row><row r="4"><c r="A4" t="inlineStr"><is><t>BNK-003</t></is></c><c r="B4" t="s"><v>5</v></c><c r="C4"><v>800</v></c></row><row r="5"><c r="A5" t="inlineStr"><is><t>BNK-001</t></is></c><c r="B5" t="s"><v>3</v></c><c r="C5"><v>1300</v></c></row></sheetData></worksheet>`,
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
	got, err := parseCaseExcelCandidates(path)
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != 1 || got[0].SKU != "BNK-001" || got[0].PriceRUB != 1300 {
		t.Fatalf("unexpected case candidates: %+v", got)
	}
}

func TestCasePriceDecimalFormatting(t *testing.T) {
	for _, input := range []string{"1200", "1 200", "1 200.00", "1200,00"} {
		if got := casePriceValue(input); got != 1200 {
			t.Errorf("%q => %d", input, got)
		}
	}
}

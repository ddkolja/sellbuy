package main

import (
	"encoding/json"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
)

func TestCatalogPaginationAndDraftExclusion(t *testing.T) {
	path := filepath.Join(t.TempDir(), "catalog.json")
	data := Snapshot{GeneratedAt: "2026-11-14T21:00:00+03:00", Models: []Model{
		{ID: 1, Category: "Телефоны", Brand: "Apple", Name: "iPhone Test", Variants: []Variant{
			{ID: 11, Name: "iPhone Test 256GB Black eSIM", Key: "a"},
			{ID: 12, Name: "iPhone Test 512GB Black eSIM", Key: "b"},
		}},
		{ID: 2, Category: "Аксессуары", Brand: "Apple", Name: "Bare Adapter", Variants: []Variant{}},
	}}
	raw, _ := json.Marshal(data)
	if err := os.WriteFile(path, raw, 0600); err != nil {
		t.Fatal(err)
	}
	store := NewStore(path)
	if err := store.Reload(); err != nil {
		t.Fatal(err)
	}
	handler := serve(store)
	models := httptest.NewRecorder()
	handler.ServeHTTP(models, httptest.NewRequest("GET", "/v1/catalog/models?limit=1", nil))
	if models.Code != 200 {
		t.Fatalf("models HTTP %d", models.Code)
	}
	var modelResult struct {
		Total  int   `json:"total"`
		Models []any `json:"models"`
	}
	if err := json.Unmarshal(models.Body.Bytes(), &modelResult); err != nil {
		t.Fatal(err)
	}
	if modelResult.Total != 1 || len(modelResult.Models) != 1 {
		t.Fatalf("unexpected models: %+v", modelResult)
	}
	variants := httptest.NewRecorder()
	handler.ServeHTTP(variants, httptest.NewRequest("GET", "/v1/catalog/variants?model_id=1&limit=1&offset=1", nil))
	var variantResult struct {
		Total    int       `json:"total"`
		Variants []Variant `json:"variants"`
	}
	if err := json.Unmarshal(variants.Body.Bytes(), &variantResult); err != nil {
		t.Fatal(err)
	}
	if variantResult.Total != 2 || len(variantResult.Variants) != 1 || variantResult.Variants[0].ID != 12 {
		t.Fatalf("unexpected variants: %+v", variantResult)
	}
	if variantResult.Variants[0].Price != nil {
		t.Fatal("unverified price exposed")
	}
}

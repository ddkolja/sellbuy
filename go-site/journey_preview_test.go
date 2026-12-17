package main

import (
	"encoding/json"
	"net/http/httptest"
	"os"
	"sort"
	"strings"
	"testing"
)

// Optional local HTML snapshot of the real templates, for previewing a new build
// against the isolated sample even while the old test binary is running.
func TestJourneySnapshot(t *testing.T) {
	if os.Getenv("POND_SNAPSHOT") != "1" {
		t.Skip()
	}
	var data struct {
		Items []struct {
			ID                                  int
			Title, Category, Model, Slug, Brand string
			Photos                              []string
		}
	}
	b, err := os.ReadFile("pond/.sample.json")
	if err != nil {
		t.Fatal(err)
	}
	if err = json.Unmarshal(b, &data); err != nil {
		t.Fatal(err)
	}
	sort.Slice(data.Items, func(i, j int) bool { return data.Items[i].ID > data.Items[j].ID })
	counts := map[string]int{}
	picks := map[string]homeFeatured{}
	brands := map[string]bool{}
	var recent []homeFeatured
	var url string
	r := httptest.NewRequest("GET", "/", nil)
	for _, p := range data.Items {
		counts[p.Category]++
		if p.Brand != "" {
			brands[p.Brand] = true
		}
		path := "/product/" + p.Slug + "/"
		if url == "" && p.Model == "iPhone 18 Pro" && strings.Contains(p.Title, "Silver") {
			url = path
		}
		if len(p.Photos) == 0 || picks[p.Category].URL != "" {
			continue
		}
		f := homeFeatured{Title: p.Title, Category: p.Category, Photo: normalizePhoto(p.Photos[0]), URL: path}
		picks[p.Category] = f
		switch p.Category {
		case "Наушники", "Часы", "Консоли", "Акустика", "Умные колонки":
			if len(recent) < 3 {
				recent = append(recent, f)
			}
		}
	}
	d := homeFromRows(counts, picks)
	for i, c := range d.Categories {
		if photo := picks[c.Name].Photo; photo != "" && (c.Name == "Наушники" || c.Name == "Чехлы") {
			d.Categories[i].Photo = photo
		}
	}
	d.Spotlight.URL = url
	d.New = recent
	for name := range brands {
		d.Brands = append(d.Brands, catalogOption{Name: name, URL: filterURL(r, "brand", name)})
	}
	sort.Slice(d.Brands, func(i, j int) bool { return d.Brands[i].Name < d.Brands[j].Name })
	html, err := renderHomeHTML(d)
	if err != nil {
		t.Fatal(err)
	}
	w := httptest.NewRecorder()
	render(w, r, "Техника для вашей жизни", html)
	if !strings.Contains(w.Body.String(), "journey.css") {
		t.Fatal("missing assets")
	}
	if err = os.WriteFile("static/pond/review.html", w.Body.Bytes(), 0644); err != nil {
		t.Fatal(err)
	}
}

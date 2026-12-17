package main

import (
	"cmp"
	"context"
	"encoding/json"
	"net/http"
	"os"
	"strings"
	"testing"

	"github.com/jackc/pgx/v5/pgxpool"
)

// Only used by pond/preview.sh. No production credentials, admin or notification worker.
func TestPreview(t *testing.T) {
	dir := os.Getenv("POND_PREVIEW")
	if !strings.HasPrefix(dir, "/tmp/veranda.") {
		t.Skip()
	}
	ctx := context.Background()
	var err error
	pool, err = pgxpool.New(ctx, "host="+dir+" dbname=postgres")
	if err != nil {
		t.Fatal(err)
	}
	defer pool.Close()
	b, err := os.ReadFile("pond/.sample.json")
	if err != nil || !json.Valid(b) {
		t.Fatal("Run node sample.mjs first", err)
	}
	for _, sql := range []string{
		"INSERT INTO site.pages(slug,title,html) SELECT slug,title,html FROM jsonb_to_recordset($1::jsonb->'pages') x(slug text,title text,html text)",
		"INSERT INTO site.products(wp_id,slug,title,category,brand,model,photos,regular_price,price_known,price_at,description_html) SELECT id,slug,title,category,brand,model,photos,price,price>0,($1::jsonb->>'at')::bigint,coalesce(description,'') FROM jsonb_to_recordset($1::jsonb->'items') x(id bigint,slug text,title text,category text,brand text,model text,photos jsonb,price bigint,description text)",
	} {
		if _, err = pool.Exec(ctx, sql, string(b)); err != nil {
			t.Fatal(err)
		}
	}
	m := http.NewServeMux()
	m.HandleFunc("GET /{$}", homePage)
	m.HandleFunc("GET /catalog/", catalog)
	m.HandleFunc("GET /product/", productPage)
	m.HandleFunc("GET /request/", requestPage)
	m.HandleFunc("POST /api/site/order", placeOrder)
	for _, slug := range []string{"about", "delivery", "contacts"} {
		m.HandleFunc("GET /"+slug+"/", func(w http.ResponseWriter, r *http.Request) { page(w, r, slug) })
	}
	m.Handle("/static/", http.StripPrefix("/static/", http.FileServer(http.Dir("static"))))
	for _, path := range []string{"/site.css", "/site.js"} {
		m.Handle(path, http.FileServer(http.Dir("static")))
	}
	m.HandleFunc("GET /wp-content/", func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "https://verandaby.shop"+r.URL.EscapedPath(), 302)
	})
	addr := "127.0.0.1:" + cmp.Or(os.Getenv("POND_PORT"), "8150")
	t.Log("Preview http://" + addr)
	t.Fatal(http.ListenAndServe(addr, m))
}

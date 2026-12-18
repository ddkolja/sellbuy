package main

import (
	"bytes"
	"encoding/xml"
	"net/http"
)

func robots(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "text/plain; charset=utf-8")
	w.Write([]byte("User-agent: *\nAllow: /\nDisallow: /manage/\nSitemap: https://verandaby.shop/sitemap.xml\n"))
}

func sitemap(w http.ResponseWriter, r *http.Request) {
	rows, err := pool.Query(r.Context(), `SELECT path FROM (
		SELECT CASE WHEN slug='home' THEN '/' ELSE '/'||slug||'/' END AS path FROM site.pages
		WHERE slug NOT IN ('cart','checkout','request','my-account','shop')
		UNION ALL SELECT '/product/'||slug||'/' AS path FROM site.products WHERE active AND category IN ('Телефоны','Планшеты','Часы','Акустика','Умные колонки','Наушники','Консоли','Игры','Чехлы','Аксессуары') AND lower(brand)<>'pitaka'
	) paths ORDER BY path`)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	defer rows.Close()
	var b bytes.Buffer
	b.WriteString(`<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">`)
	for rows.Next() {
		var path string
		if rows.Scan(&path) != nil {
			http.Error(w, "database", 500)
			return
		}
		b.WriteString(`<url><loc>`)
		xml.EscapeText(&b, []byte("https://verandaby.shop"+path))
		b.WriteString(`</loc></url>`)
	}
	if rows.Err() != nil {
		http.Error(w, "database", 500)
		return
	}
	b.WriteString(`</urlset>`)
	w.Header().Set("Content-Type", "application/xml; charset=utf-8")
	w.Header().Set("Cache-Control", "public, max-age=300")
	w.Write(b.Bytes())
}

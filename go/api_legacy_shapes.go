package main

// Совместимость страниц панели (index.html, monitor.html) с Go-API.
// Страницы написаны под ответы старой панели: totals/sources/suppliers у
// /api/parser/monitor и week_total/by_day/last_listing_at/sources.active у
// /api/dashboard. Здесь эти поля ДОБАВЛЯЮТСЯ к ответам существующих
// обработчиков (их собственные поля остаются), данные берутся из catalog.*.

import (
	"context"
	"encoding/json"
	"log"
	"net/http"
	"net/http/httptest"
	"time"
)

const sourceStaleAfter = 24 * time.Hour

// sourceStatus: ok / stale / empty — по времени последнего сообщения источника.
func sourceStatus(last *time.Time, now time.Time) string {
	if last == nil {
		return "empty"
	}
	if now.Sub(*last) > sourceStaleAfter {
		return "stale"
	}
	return "ok"
}

func minutesAgo(t *time.Time, now time.Time) interface{} {
	if t == nil {
		return nil
	}
	m := int(now.Sub(*t).Minutes())
	if m < 0 {
		m = 0
	}
	return m
}

// withExtraFields вызывает next в памяти, и если ответ — JSON-объект с кодом 200,
// дополняет его через extra. Любой сбой extra не ломает исходный ответ.
func withExtraFields(next http.HandlerFunc, extra func(ctx context.Context, body map[string]interface{}) error) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		rec := httptest.NewRecorder()
		next(rec, r)
		var body map[string]interface{}
		if rec.Code == http.StatusOK && json.Unmarshal(rec.Body.Bytes(), &body) == nil && body != nil {
			ctx, cancel := context.WithTimeout(r.Context(), 8*time.Second)
			defer cancel()
			if err := extra(ctx, body); err != nil {
				log.Printf("legacy fields %s: %v", r.URL.Path, err)
			}
			sendJSON(w, http.StatusOK, body)
			return
		}
		for k, v := range rec.Header() {
			w.Header()[k] = v
		}
		w.WriteHeader(rec.Code)
		w.Write(rec.Body.Bytes())
	}
}

func asInt64(v interface{}) int64 {
	if f, ok := v.(float64); ok {
		return int64(f)
	}
	return 0
}

// monitorWithLegacyFields добавляет totals, sources, suppliers к /api/parser/monitor.
func monitorWithLegacyFields(next http.HandlerFunc) http.HandlerFunc {
	return withExtraFields(next, func(ctx context.Context, body map[string]interface{}) error {
		now := time.Now()
		var offersAll int64
		if err := db.Pool.QueryRow(ctx, `SELECT COUNT(*) FROM catalog.offers`).Scan(&offersAll); err != nil {
			return err
		}
		rows, err := db.Pool.Query(ctx, `
			WITH msg AS (SELECT source_id, MAX(received_at) last_at FROM catalog.source_messages GROUP BY source_id),
			     cnt AS (SELECT m.source_id, COUNT(*) n FROM catalog.offers o
			             JOIN catalog.source_messages m ON m.id = o.message_id GROUP BY m.source_id)
			SELECT s.id, s.label, s.source_type, COALESCE(cnt.n, 0), msg.last_at
			FROM catalog.supplier_sources s
			LEFT JOIN msg ON msg.source_id = s.id
			LEFT JOIN cnt ON cnt.source_id = s.id
			WHERE s.enabled ORDER BY s.id`)
		if err != nil {
			return err
		}
		defer rows.Close()
		sources := []map[string]interface{}{}
		known := map[string]bool{}
		ok := 0
		for rows.Next() {
			var (
				id, items int64
				label, st string
				last      *time.Time
			)
			if err := rows.Scan(&id, &label, &st, &items, &last); err != nil {
				return err
			}
			status := sourceStatus(last, now)
			if status == "ok" {
				ok++
			}
			typ := "new" // «поток»
			if st != "telegram" {
				typ = "updated" // «каталог»
			}
			known[label] = true
			sources = append(sources, map[string]interface{}{
				"chat_id": id, "title": label, "type": typ, "items": items,
				"ago_min": minutesAgo(last, now), "status": status,
			})
		}
		if err := rows.Err(); err != nil {
			return err
		}

		srows, err := db.Pool.Query(ctx, `
			SELECT source_label, COUNT(*), MAX(observed_at)
			FROM catalog.current_offers GROUP BY source_label ORDER BY COUNT(*) DESC`)
		if err != nil {
			return err
		}
		defer srows.Close()
		suppliers := []map[string]interface{}{}
		for srows.Next() {
			var (
				label string
				n     int64
				last  *time.Time
			)
			if err := srows.Scan(&label, &n, &last); err != nil {
				return err
			}
			suppliers = append(suppliers, map[string]interface{}{
				"supplier": label, "items": n, "ago_min": minutesAgo(last, now), "known": known[label],
			})
		}
		if err := srows.Err(); err != nil {
			return err
		}
		body["totals"] = map[string]interface{}{
			"items": offersAll, "with_price": asInt64(body["offers_active"]),
			"sources_active": len(sources), "sources_ok": ok, "sources_problem": len(sources) - ok,
		}
		body["sources"] = sources
		body["suppliers"] = suppliers
		return nil
	})
}

// dashboardWithLegacyFields добавляет week_total, by_day, last_listing_at и
// реальное число активных источников к /api/dashboard.
func dashboardWithLegacyFields(next http.HandlerFunc) http.HandlerFunc {
	return withExtraFields(next, func(ctx context.Context, body map[string]interface{}) error {
		var weekTotal, active int64
		var lastListing *time.Time
		if err := db.Pool.QueryRow(ctx, `
			SELECT (SELECT COUNT(*) FROM listings WHERE created_at >= NOW() - INTERVAL '7 days'),
			       (SELECT MAX(created_at) FROM listings),
			       (SELECT COUNT(*) FROM catalog.supplier_sources WHERE enabled)`).
			Scan(&weekTotal, &lastListing, &active); err != nil {
			return err
		}
		rows, err := db.Pool.Query(ctx, `
			SELECT DATE(created_at)::text, COUNT(*) FROM listings
			WHERE created_at >= NOW() - INTERVAL '7 days' GROUP BY 1 ORDER BY 1`)
		if err != nil {
			return err
		}
		defer rows.Close()
		byDay := []map[string]interface{}{}
		for rows.Next() {
			var day string
			var n int64
			if err := rows.Scan(&day, &n); err != nil {
				return err
			}
			byDay = append(byDay, map[string]interface{}{"date": day, "count": n})
		}
		if err := rows.Err(); err != nil {
			return err
		}
		body["week_total"] = weekTotal
		body["by_day"] = byDay
		if lastListing != nil {
			body["last_listing_at"] = lastListing.Format(time.RFC3339)
		}
		body["sources"] = map[string]interface{}{"active": active, "failing": []interface{}{}}
		return nil
	})
}

// handleParserRefreshInfo: ручного обновления нет — прайсы забирает служба
// sellbuy-parser сама. Честный ответ вместо молчаливой заглушки.
func handleParserRefreshInfo(w http.ResponseWriter, r *http.Request) {
	sendJSON(w, http.StatusOK, map[string]interface{}{
		"ok":    false,
		"error": "ручное обновление не нужно: служба парсера сама забирает новые прайсы",
	})
}

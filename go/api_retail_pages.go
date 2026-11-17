package main

// api_retail_pages.go — страницы панели: «Розница», «Каталог», «Автопостинг»,
// «Автоответчик», «Шаблоны», «Мои прайсы», «Источники уведомлений», «Добавить чат».
//
// Перенос Python-эталона (webapp_server.py + config.py + dictionaries.py) на
// Go + PostgreSQL (pgx v5). Существующие маршруты api_full.go не дублируются:
// /api/catalog, /api/categories, /api/autopost/, /api/templates/,
// /api/templates/add, /api/pricelist/, /api/retail/overview, /api/my_chats/
// уже зарегистрированы там. /api/my_chats/{user_id} и /api/my_chats/add|update|delete
// регистрируются здесь более специфичными паттернами (заглушка /api/my_chats/
// из api_full.go на них не влияет — ServeMux отдаёт более конкретный паттерн).

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/http"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/jackc/pgx/v5"
)

// photoBaseURL — раздача фотографий каталога (как в go-api).
const photoBaseURL = "https://sellbuybot.dieza.net/photos/"

// predefinedChats — предустановленные чаты мониторинга (перенос config.py,
// PREDEFINED_CHATS). Отдаются как в эталоне — голым массивом.
var predefinedChats = []map[string]string{
	{"username": "gorbushka_moskva", "title": "Горбушка Москва"},
	{"username": "gorbushka_sale", "title": "Горбушка Sale"},
	{"username": "gorbushka13", "title": "Горбушка"},
	{"username": "gorbushka_market_chat", "title": "Горбушка Market"},
	{"username": "gorbushka_opt", "title": "Горбушка Опт"},
	{"username": "tamoshub", "title": "Тамошхаб"},
	{"username": "Baraxolka_apple", "title": "Барахолка Apple"},
	{"username": "savel_ru", "title": "Савёл"},
	{"username": "AppleRUMoskva", "title": "Apple RU Москва"},
	{"username": "gorbushka_digital", "title": "Горбушка Digital"},
	{"username": "gorbushka_trade", "title": "Горбушка Trade"},
}

// registerRetailPages регистрирует маршруты страниц панели. Вызывается один
// раз с тем же mux, что возвращает initAPI(). Новые public-таблицы создаются
// на месте (CREATE TABLE IF NOT EXISTS).
func registerRetailPages(mux *http.ServeMux) {
	initRetailPageTables()

	// ── Розница ──
	mux.HandleFunc("/api/retail/sources", handleRetailSources) // поставщики + «цену дал один поставщик»
	mux.HandleFunc("/api/retail/shops", handleRetailShops)     // GET список / POST добавить
	mux.HandleFunc("/api/retail/shops/", handleRetailShopDel)  // DELETE /{id}

	// ── Каталог: карточка позиции ──
	mux.HandleFunc("/api/product", handleProduct)

	// ── Запросы цен ──
	mux.HandleFunc("/api/price_requests", handlePriceRequests)
	mux.HandleFunc("/api/price_requests/", handlePriceRequestItem)
	mux.HandleFunc("/api/price-request-routing", handlePriceRequestRouting) // фронтенд price_requests.html

	// ── Добавить чат ──
	mux.HandleFunc("/api/predefined_chats", handlePredefinedChats)
	mux.HandleFunc("/api/my_chats/{user_id}", handleMyChatsList) // конкретнее заглушки "/api/my_chats/"
	mux.HandleFunc("/api/my_chats/add", handleMyChatsAdd)
	mux.HandleFunc("/api/my_chats/update", handleMyChatsUpdate)
	mux.HandleFunc("/api/my_chats/delete", handleMyChatsDelete)

	// ── Источники уведомлений ──
	// Фронтенд зовёт /api/notification-sources, задача панели — /api/notification:
	// один обработчик на оба имени.
	mux.HandleFunc("/api/notification", handleNotificationSources)
	mux.HandleFunc("/api/notification-sources", handleNotificationSources)

	// ── Словари и сводные данные ──
	mux.HandleFunc("/api/dict", handleDict)
	mux.HandleFunc("/api/master", handleMaster)
	mux.HandleFunc("/api/client", handleClient)

	// ── Автоответчик (в api_full.go не зарегистрирован) ──
	mux.HandleFunc("/api/autoreply/", handleAutoreplySettings)
}

// initRetailPageTables создаёт недостающие public-таблицы при регистрации.
// Ошибки не фатальны: панель должна подняться даже на пустой базе.
func initRetailPageTables() {
	if db == nil || db.Pool == nil {
		log.Println("retail pages: база не подключена, таблицы не созданы")
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()

	stmts := []string{
		// Магазины розницы (страница «Розница», вкладка «Магазины»)
		`CREATE TABLE IF NOT EXISTS public.retail_shops (
			id         bigserial PRIMARY KEY,
			name       text NOT NULL UNIQUE,
			site       text NOT NULL DEFAULT '',
			bot        text NOT NULL DEFAULT '',
			note       text NOT NULL DEFAULT '',
			created_at timestamptz NOT NULL DEFAULT now()
		)`,
		`INSERT INTO public.retail_shops (name, site, note)
		 VALUES ('Veranda BY', 'https://veranda.by', 'основная витрина')
		 ON CONFLICT (name) DO NOTHING`,

		// Источники уведомлений: новостные каналы и группы продавцов
		`CREATE TABLE IF NOT EXISTS public.notification_sources (
			id         bigserial PRIMARY KEY,
			kind       text NOT NULL,              -- news_channel | seller_group
			title      text NOT NULL DEFAULT '',
			username   text NOT NULL DEFAULT '',
			enabled    boolean NOT NULL DEFAULT true,
			created_at timestamptz NOT NULL DEFAULT now(),
			updated_at timestamptz NOT NULL DEFAULT now()
		)`,
		`CREATE UNIQUE INDEX IF NOT EXISTS notification_sources_news_uniq
		 ON public.notification_sources (kind, username) WHERE kind = 'news_channel'`,

		// Ключ-значение для настроек панели без отдельных таблиц:
		// маршрутизация запросов цен, витрина клиента.
		`CREATE TABLE IF NOT EXISTS public.panel_kv (
			key        text PRIMARY KEY,
			value      jsonb NOT NULL,
			updated_at timestamptz NOT NULL DEFAULT now()
		)`,
	}
	for _, s := range stmts {
		if _, err := db.Pool.Exec(ctx, s); err != nil {
			log.Printf("retail pages: init таблиц: %v", err)
			return
		}
	}
}

// ── утилиты ──

// pathIDSuffix разбирает числовой суффикс пути вида /api/xxx/123.
func pathIDSuffix(r *http.Request, prefix string) (int64, bool) {
	raw := strings.TrimPrefix(r.URL.Path, prefix)
	raw = strings.Trim(raw, "/")
	id, err := strconv.ParseInt(raw, 10, 64)
	if err != nil || id <= 0 {
		return 0, false
	}
	return id, true
}

// queryLimit читает ?limit= с потолком.
func queryLimit(r *http.Request, def, max int) int {
	n := def
	if raw := r.URL.Query().Get("limit"); raw != "" {
		if v, err := strconv.Atoi(raw); err == nil && v > 0 {
			n = v
		}
	}
	if n > max {
		n = max
	}
	return n
}

func requirePost(w http.ResponseWriter, r *http.Request) bool {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return false
	}
	return true
}

func requireGet(w http.ResponseWriter, r *http.Request) bool {
	if r.Method != http.MethodGet {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return false
	}
	return true
}

// ════════════════════════════ РОЗНИЦА ════════════════════════════

// handleRetailSources — GET /api/retail/sources.
// Поставщики из catalog.supplier_sources плюс отчёт «цену дал один поставщик»
// по текущим предложениям (вкладка retail.html «Цену дал один поставщик»).
func handleRetailSources(w http.ResponseWriter, r *http.Request) {
	if !requireGet(w, r) {
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()

	// Сводка: у скольких позиций ровно один поставщик / несколько.
	var singleTotal, severalTotal int64
	err := db.Pool.QueryRow(ctx, `
		WITH per_variant AS (
			SELECT co.variant_id, count(DISTINCT co.source_label) AS suppliers
			FROM catalog.current_offers co
			GROUP BY co.variant_id
		)
		SELECT count(*) FILTER (WHERE suppliers = 1),
		       count(*) FILTER (WHERE suppliers > 1)
		FROM per_variant`).Scan(&singleTotal, &severalTotal)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}

	// Единственные предложения: раздел, комплектация, поставщик, цена.
	single := []map[string]interface{}{}
	rows, err := db.Pool.Query(ctx, `
		WITH per_variant AS (
			SELECT co.variant_id, count(DISTINCT co.source_label) AS suppliers
			FROM catalog.current_offers co
			GROUP BY co.variant_id
		)
		SELECT c.name, v.display_name, co.source_label,
		       min(co.supplier_price_rub)::float8
		FROM catalog.current_offers co
		JOIN per_variant pv ON pv.variant_id = co.variant_id AND pv.suppliers = 1
		JOIN catalog.variants v ON v.id = co.variant_id
		JOIN catalog.models m ON m.id = v.model_id
		JOIN catalog.categories c ON c.id = m.category_id
		GROUP BY c.name, v.display_name, co.source_label
		ORDER BY c.name, v.display_name
		LIMIT 200`)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer rows.Close()
	for rows.Next() {
		var category, variant, supplier string
		var price float64
		if err := rows.Scan(&category, &variant, &supplier, &price); err == nil {
			single = append(single, map[string]interface{}{
				"category": category, "variant": variant,
				"supplier": supplier, "price": price,
			})
		}
	}

	// Источники-поставщики.
	suppliers := []map[string]interface{}{}
	srows, err := db.Pool.Query(ctx, `
		SELECT id, source_type, COALESCE(external_key, ''), label, enabled,
		       COALESCE(approved_at::text, '')
		FROM catalog.supplier_sources
		ORDER BY label
		LIMIT 500`)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer srows.Close()
	for srows.Next() {
		var id int64
		var sourceType, externalKey, label string
		var enabled bool
		var approvedAt string
		if err := srows.Scan(&id, &sourceType, &externalKey, &label, &enabled, &approvedAt); err == nil {
			suppliers = append(suppliers, map[string]interface{}{
				"id": id, "source_type": sourceType, "external_key": externalKey,
				"label": label, "enabled": enabled, "approved_at": approvedAt,
			})
		}
	}

	sendOK(w, map[string]interface{}{
		"ok": true, "at": time.Now().Format(time.RFC3339),
		"single_total": singleTotal, "several_total": severalTotal,
		"single": single, "suppliers": suppliers,
	})
}

// handleRetailShops — GET/POST /api/retail/shops: список и добавление магазинов.
func handleRetailShops(w http.ResponseWriter, r *http.Request) {
	switch r.Method {
	case http.MethodGet:
		ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
		defer cancel()
		rows, err := db.Pool.Query(ctx,
			`SELECT id, name, site, bot, note FROM public.retail_shops ORDER BY id`)
		if err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		defer rows.Close()
		shops := []map[string]interface{}{}
		for rows.Next() {
			var id int64
			var name, site, botUser, note string
			if err := rows.Scan(&id, &name, &site, &botUser, &note); err == nil {
				shops = append(shops, map[string]interface{}{
					"id": id, "name": name, "site": site, "bot": botUser, "note": note,
				})
			}
		}
		sendOK(w, map[string]interface{}{"ok": true, "shops": shops})

	case http.MethodPost:
		var req struct {
			Name string `json:"name"`
			Site string `json:"site"`
			Bot  string `json:"bot"`
			Note string `json:"note"`
		}
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			sendError(w, http.StatusBadRequest, "Invalid request")
			return
		}
		req.Name = strings.TrimSpace(req.Name)
		if req.Name == "" {
			sendError(w, http.StatusBadRequest, "нужно название магазина")
			return
		}
		ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
		defer cancel()
		var id int64
		err := db.Pool.QueryRow(ctx, `
			INSERT INTO public.retail_shops (name, site, bot, note)
			VALUES ($1, $2, $3, $4)
			ON CONFLICT (name) DO UPDATE SET site = EXCLUDED.site
			RETURNING id`, req.Name, req.Site, req.Bot, req.Note).Scan(&id)
		if err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		sendOK(w, map[string]interface{}{
			"ok": true,
			"shop": map[string]interface{}{
				"id": id, "name": req.Name, "site": req.Site, "bot": req.Bot, "note": req.Note,
			},
		})

	default:
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
	}
}

// handleRetailShopDel — DELETE /api/retail/shops/{id}.
// Защищённый магазин «Veranda BY» (как в retail.html) удалить нельзя.
func handleRetailShopDel(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodDelete {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	id, ok := pathIDSuffix(r, "/api/retail/shops/")
	if !ok {
		sendError(w, http.StatusBadRequest, "bad shop id")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()
	tag, err := db.Pool.Exec(ctx,
		`DELETE FROM public.retail_shops WHERE id = $1 AND name <> 'Veranda BY'`, id)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	if tag.RowsAffected() == 0 {
		sendError(w, http.StatusBadRequest, "магазин не найден или защищён")
		return
	}
	sendOKSimple(w, "deleted")
}

// ════════════════════════════ КАТАЛОГ: КАРТОЧКА ════════════════════════════

// handleProduct — GET /api/product?variant_id=: карточка позиции — модель,
// имя, цена (лучшая текущая), фото и история предложений.
func handleProduct(w http.ResponseWriter, r *http.Request) {
	if !requireGet(w, r) {
		return
	}
	variantID, err := strconv.ParseInt(r.URL.Query().Get("variant_id"), 10, 64)
	if err != nil || variantID <= 0 {
		sendError(w, http.StatusBadRequest, "Missing 'variant_id' parameter")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()

	var (
		filesRaw                []byte
		retail, supplier        *float64
		supplierLabel           *string
		observedAt              *time.Time
		category, brand, model  string
		displayName, displayKey string
	)
	err = db.Pool.QueryRow(ctx, `
		SELECT v.id, v.display_name, v.canonical_key, m.brand, m.name,
		       COALESCE(c.name, ''), COALESCE(vp.files, '[]'::jsonb),
		       co.retail_price_rub::float8, co.supplier_price_rub::float8,
		       co.source_label, co.observed_at
		FROM catalog.variants v
		JOIN catalog.models m ON m.id = v.model_id
		LEFT JOIN catalog.categories c ON c.id = m.category_id
		LEFT JOIN catalog.variant_photos vp ON vp.variant_id = v.id
		LEFT JOIN catalog.current_offers co ON co.variant_id = v.id
		WHERE v.id = $1
		ORDER BY co.supplier_price_rub NULLS LAST
		LIMIT 1`, variantID).Scan(
		&variantID, &displayName, &displayKey, &brand, &model, &category, &filesRaw,
		&retail, &supplier, &supplierLabel, &observedAt)
	if errors.Is(err, pgx.ErrNoRows) {
		sendError(w, http.StatusNotFound, "вариант не найден")
		return
	}
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}

	var files []string
	_ = json.Unmarshal(filesRaw, &files)
	photos := make([]string, 0, len(files))
	for _, f := range files {
		photos = append(photos, photoBaseURL+f)
	}

	product := map[string]interface{}{
		"variant_id":    variantID,
		"display_name":  displayName,
		"canonical_key": displayKey,
		"brand":         brand,
		"model":         model,
		"category":      category,
		"photos":        photos,
	}
	if retail != nil {
		product["retail_price"] = *retail
	}
	if supplier != nil {
		product["supplier_price"] = *supplier
	}
	if supplierLabel != nil {
		product["supplier"] = *supplierLabel
	}
	if observedAt != nil {
		product["observed_at"] = observedAt.Format(time.RFC3339)
	}

	// История предложений: последние offers по варианту.
	offers := []map[string]interface{}{}
	rows, err := db.Pool.Query(ctx, `
		SELECT o.supplier_price_rub::float8, o.retail_price_rub::float8,
		       o.state, o.observed_at, sm.source_url, s.label
		FROM catalog.offers o
		LEFT JOIN catalog.source_messages sm ON sm.id = o.message_id
		LEFT JOIN catalog.supplier_sources s ON s.id = sm.source_id
		WHERE o.variant_id = $1
		ORDER BY o.observed_at DESC
		LIMIT 20`, variantID)
	if err == nil {
		defer rows.Close()
		for rows.Next() {
			var supPrice, retPrice float64
			var state string
			var observed time.Time
			var url, label *string
			if err := rows.Scan(&supPrice, &retPrice, &state, &observed, &url, &label); err == nil {
				item := map[string]interface{}{
					"supplier_price": supPrice, "retail_price": retPrice,
					"state": state, "observed_at": observed.Format(time.RFC3339),
					"time": observed.Format("15:04"),
				}
				if url != nil {
					item["url"] = *url
				}
				if label != nil {
					item["supplier"] = *label
				}
				offers = append(offers, item)
			}
		}
	}

	sendOK(w, map[string]interface{}{"ok": true, "product": product, "offers": offers})
}

// ════════════════════════════ ЗАПРОСЫ ЦЕН ════════════════════════════

// handlePriceRequests — GET /api/price_requests?limit=&status=:
// заявки на добавление в чат (public.chat_requests, перенесена из sqlite).
func handlePriceRequests(w http.ResponseWriter, r *http.Request) {
	if !requireGet(w, r) {
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	limit := queryLimit(r, 100, 500)
	status := r.URL.Query().Get("status")

	rows, err := db.Pool.Query(ctx, `
		SELECT id, COALESCE(user_id, 0), COALESCE(link, ''),
		       COALESCE(status, 'pending'), created_at
		FROM public.chat_requests
		WHERE ($1 = '' OR status = $1)
		ORDER BY created_at DESC
		LIMIT $2`, status, limit)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer rows.Close()

	requests := []map[string]interface{}{}
	for rows.Next() {
		var id, uid int64
		var link, st string
		var createdAt time.Time
		if err := rows.Scan(&id, &uid, &link, &st, &createdAt); err == nil {
			requests = append(requests, map[string]interface{}{
				"id": id, "user_id": uid, "link": link,
				"status": st, "created_at": createdAt.Format(time.RFC3339),
			})
		}
	}
	sendOK(w, map[string]interface{}{"ok": true, "requests": requests})
}

// handlePriceRequestItem — GET /api/price_requests/{id}.
func handlePriceRequestItem(w http.ResponseWriter, r *http.Request) {
	if !requireGet(w, r) {
		return
	}
	id, ok := pathIDSuffix(r, "/api/price_requests/")
	if !ok {
		sendError(w, http.StatusBadRequest, "bad request id")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	var uid int64
	var link, st string
	var createdAt time.Time
	err := db.Pool.QueryRow(ctx, `
		SELECT COALESCE(user_id, 0), COALESCE(link, ''),
		       COALESCE(status, 'pending'), created_at
		FROM public.chat_requests WHERE id = $1`, id).Scan(&uid, &link, &st, &createdAt)
	if errors.Is(err, pgx.ErrNoRows) {
		sendError(w, http.StatusNotFound, "запрос не найден")
		return
	}
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendOK(w, map[string]interface{}{"ok": true, "request": map[string]interface{}{
		"id": id, "user_id": uid, "link": link,
		"status": st, "created_at": createdAt.Format(time.RFC3339),
	}})
}

// handlePriceRequestRouting — GET/POST /api/price-request-routing:
// кому приходят запросы цен (страница price_requests.html). Конфиг — одна
// JSON-запись в public.panel_kv, каталог для выбора — дерево категория|бренд|модель.
func handlePriceRequestRouting(w http.ResponseWriter, r *http.Request) {
	switch r.Method {
	case http.MethodGet:
		ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
		defer cancel()

		config := map[string]interface{}{"recipients": []interface{}{}}
		var raw []byte
		err := db.Pool.QueryRow(ctx,
			`SELECT value FROM public.panel_kv WHERE key = 'price_request_routing'`).Scan(&raw)
		if err == nil {
			var parsed map[string]interface{}
			if json.Unmarshal(raw, &parsed) == nil && parsed != nil {
				config = parsed
			}
		} else if !errors.Is(err, pgx.ErrNoRows) {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		if _, ok := config["recipients"]; !ok {
			config["recipients"] = []interface{}{}
		}

		// Каталог: [категория, бренд, модель] — как ожидает фронтенд.
		catalogRows := [][]string{}
		rows, qerr := db.Pool.Query(ctx, `
			SELECT c.name, m.brand, m.name
			FROM catalog.categories c
			JOIN catalog.models m ON m.category_id = c.id
			WHERE m.status = 'active'
			ORDER BY c.name, m.brand, m.name
			LIMIT 500`)
		if qerr == nil {
			defer rows.Close()
			for rows.Next() {
				var cat, brand, model string
				if err := rows.Scan(&cat, &brand, &model); err == nil {
					catalogRows = append(catalogRows, []string{cat, brand, model})
				}
			}
		}
		sendOK(w, map[string]interface{}{"config": config, "catalog": catalogRows})

	case http.MethodPost:
		var body map[string]interface{}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			sendError(w, http.StatusBadRequest, "Invalid request")
			return
		}
		recipients, ok := body["recipients"].([]interface{})
		if !ok {
			sendError(w, http.StatusBadRequest, "нужно поле recipients")
			return
		}
		config := map[string]interface{}{"recipients": recipients}
		payload, _ := json.Marshal(config)
		ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
		defer cancel()
		_, err := db.Pool.Exec(ctx, `
			INSERT INTO public.panel_kv (key, value, updated_at)
			VALUES ('price_request_routing', $1::jsonb, now())
			ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()`,
			string(payload))
		if err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		sendOK(w, map[string]interface{}{"config": config})

	default:
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
	}
}

// ════════════════════════════ ДОБАВИТЬ ЧАТ ════════════════════════════

// handlePredefinedChats — GET /api/predefined_chats: константы из config.py.
func handlePredefinedChats(w http.ResponseWriter, r *http.Request) {
	if !requireGet(w, r) {
		return
	}
	sendJSON(w, http.StatusOK, predefinedChats)
}

// handleMyChatsList — GET /api/my_chats/{user_id}: чаты мониторинга
// пользователя. Перенос api_my_chats: parser_sources плюс значения
// monitor_chats из radar_settings, которых ещё нет в списке.
func handleMyChatsList(w http.ResponseWriter, r *http.Request) {
	if !requireGet(w, r) {
		return
	}
	uid, ok := pathIDSuffix(r, "/api/my_chats/")
	if !ok {
		sendError(w, http.StatusBadRequest, "bad user id")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()

	chats := []map[string]interface{}{}
	known := map[string]bool{} // username без @ (lower) и chat_id строкой

	rows, err := db.Pool.Query(ctx, `
		SELECT id, COALESCE(chat_id, 0), COALESCE(chat_title, ''),
		       COALESCE(chat_username, ''), is_active, is_global
		FROM public.parser_sources
		ORDER BY id DESC`)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer rows.Close()
	for rows.Next() {
		var id, chatID int64
		var title, username string
		var isActive, isGlobal bool
		if err := rows.Scan(&id, &chatID, &title, &username, &isActive, &isGlobal); err == nil {
			chats = append(chats, map[string]interface{}{
				"id": id, "chat_id": chatID, "chat_title": title,
				"chat_username": username, "is_active": isActive, "is_global": isGlobal,
			})
			if username != "" {
				known[strings.ToLower(strings.TrimPrefix(username, "@"))] = true
			}
			if chatID != 0 {
				known[strconv.FormatInt(chatID, 10)] = true
			}
		}
	}

	// monitor_chats радара, добавленные с других аккаунтов, — тоже показать.
	var monitorRaw []byte
	err = db.Pool.QueryRow(ctx,
		`SELECT COALESCE(monitor_chats, '[]'::jsonb) FROM public.radar_settings WHERE user_id = $1`,
		uid).Scan(&monitorRaw)
	if err == nil {
		var monitor []string
		if json.Unmarshal(monitorRaw, &monitor) == nil {
			for _, m := range monitor {
				if m == "" || known[strings.ToLower(strings.TrimPrefix(m, "@"))] || known[m] {
					continue
				}
				chat := map[string]interface{}{"id": int64(0), "chat_title": m}
				if v, err := strconv.ParseInt(m, 10, 64); err == nil {
					chat["chat_id"] = v
				} else {
					chat["chat_username"] = strings.TrimPrefix(m, "@")
				}
				chats = append(chats, chat)
				known[strings.ToLower(strings.TrimPrefix(m, "@"))] = true
			}
		}
	}

	// Фронтенд ждёт голый массив (как api_my_chats в эталоне).
	sendJSON(w, http.StatusOK, chats)
}

// syncMonitorChats добавляет чат в monitor_chats радара пользователя
// (radar_settings.user_id ссылается на users — пользователя создаём при необходимости).
func syncMonitorChats(ctx context.Context, uid int64, value string) {
	if uid <= 0 || value == "" {
		return
	}
	if _, err := db.Pool.Exec(ctx,
		`INSERT INTO public.users (user_id) VALUES ($1) ON CONFLICT DO NOTHING`, uid); err != nil {
		return
	}
	var raw []byte
	err := db.Pool.QueryRow(ctx,
		`SELECT COALESCE(monitor_chats, '[]'::jsonb) FROM public.radar_settings WHERE user_id = $1`,
		uid).Scan(&raw)
	var monitor []string
	if err == nil {
		_ = json.Unmarshal(raw, &monitor)
	}
	for _, m := range monitor {
		if strings.EqualFold(m, value) {
			return // уже есть
		}
	}
	monitor = append(monitor, value)
	payload, _ := json.Marshal(monitor)
	_, _ = db.Pool.Exec(ctx, `
		INSERT INTO public.radar_settings (user_id, monitor_chats)
		VALUES ($1, $2::jsonb)
		ON CONFLICT (user_id) DO UPDATE SET monitor_chats = EXCLUDED.monitor_chats`,
		uid, string(payload))
}

// usernameFromLink достаёт @username из ссылки или заголовка ссылки
// (перенос логики api_my_chats_add: последний сегмент пути, минус «@»).
func usernameFromLink(link string) string {
	if strings.Contains(link, "/") {
		return lastPathSegment(link)
	}
	return strings.ReplaceAll(link, "@", "")
}

func lastPathSegment(link string) string {
	parts := strings.Split(link, "/")
	return strings.ReplaceAll(parts[len(parts)-1], "@", "")
}

// handleMyChatsAdd — POST /api/my_chats/add {uid, title, link, chat_id, is_global}.
func handleMyChatsAdd(w http.ResponseWriter, r *http.Request) {
	if !requirePost(w, r) {
		return
	}
	var req struct {
		UID      int64       `json:"uid"`
		Title    string      `json:"title"`
		Link     string      `json:"link"`
		ChatID   json.Number `json:"chat_id"`
		IsGlobal bool        `json:"is_global"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		sendError(w, http.StatusBadRequest, "Invalid request")
		return
	}
	username := usernameFromLink(req.Link)

	var chatID *int64
	if s := req.ChatID.String(); s != "" && s != "null" {
		if v, err := strconv.ParseInt(s, 10, 64); err == nil && v != 0 {
			chatID = &v
		}
	}

	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()

	// Уже есть? Тогда только переключаем is_global.
	var existingID int64
	query := `SELECT id FROM public.parser_sources WHERE chat_username = $1 AND chat_username <> ''`
	args := []interface{}{username}
	if chatID != nil {
		query = `SELECT id FROM public.parser_sources WHERE chat_id = $1`
		args = []interface{}{*chatID}
	}
	err := db.Pool.QueryRow(ctx, query, args...).Scan(&existingID)
	if err == nil {
		if _, err := db.Pool.Exec(ctx,
			`UPDATE public.parser_sources SET is_global = $2 WHERE id = $1`,
			existingID, req.IsGlobal); err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		syncMonitorChats(ctx, req.UID, monitorValue(username, chatID))
		sendOK(w, map[string]interface{}{
			"success": true,
			"chat": map[string]interface{}{"id": existingID, "chat_title": req.Title,
				"chat_username": username, "is_global": req.IsGlobal},
		})
		return
	}
	if !errors.Is(err, pgx.ErrNoRows) {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}

	var newID int64
	err = db.Pool.QueryRow(ctx, `
		INSERT INTO public.parser_sources (chat_id, chat_title, chat_username, is_global)
		VALUES ($1, $2, $3, $4) RETURNING id`,
		chatID, req.Title, username, req.IsGlobal).Scan(&newID)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	syncMonitorChats(ctx, req.UID, monitorValue(username, chatID))
	sendOK(w, map[string]interface{}{
		"success": true,
		"chat": map[string]interface{}{"id": newID, "chat_title": req.Title,
			"chat_username": username, "is_global": req.IsGlobal},
	})
}

func monitorValue(username string, chatID *int64) string {
	if username != "" {
		return username
	}
	if chatID != nil {
		return strconv.FormatInt(*chatID, 10)
	}
	return ""
}

// handleMyChatsUpdate — POST /api/my_chats/update {id, chat_id, title, link}.
func handleMyChatsUpdate(w http.ResponseWriter, r *http.Request) {
	if !requirePost(w, r) {
		return
	}
	var req struct {
		ID     int64       `json:"id"`
		Title  string      `json:"title"`
		Link   string      `json:"link"`
		ChatID json.Number `json:"chat_id"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		sendError(w, http.StatusBadRequest, "Invalid request")
		return
	}
	if req.ID <= 0 {
		sendError(w, http.StatusBadRequest, "No DB ID")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()

	var chatID int64
	var title, username string
	err := db.Pool.QueryRow(ctx,
		`SELECT COALESCE(chat_id, 0), COALESCE(chat_title, ''), COALESCE(chat_username, '')
		 FROM public.parser_sources WHERE id = $1`, req.ID).Scan(&chatID, &title, &username)
	if errors.Is(err, pgx.ErrNoRows) {
		sendError(w, http.StatusNotFound, "Not found")
		return
	}
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}

	if s := req.ChatID.String(); s != "" && s != "null" {
		if v, err := strconv.ParseInt(s, 10, 64); err == nil && v != 0 {
			chatID = v
		}
	}
	if req.Link != "" {
		username = usernameFromLink(req.Link)
	}
	if req.Title != "" {
		title = req.Title
	}
	if _, err := db.Pool.Exec(ctx, `
		UPDATE public.parser_sources SET chat_id = $2, chat_title = $3, chat_username = $4
		WHERE id = $1`, req.ID, chatID, title, username); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendOK(w, map[string]interface{}{
		"success": true,
		"chat": map[string]interface{}{"id": req.ID, "chat_id": chatID,
			"chat_title": title, "chat_username": username},
	})
}

// handleMyChatsDelete — POST /api/my_chats/delete {id}.
func handleMyChatsDelete(w http.ResponseWriter, r *http.Request) {
	if !requirePost(w, r) {
		return
	}
	var req struct {
		ID int64 `json:"id"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil || req.ID <= 0 {
		sendError(w, http.StatusBadRequest, "Invalid request")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()
	if _, err := db.Pool.Exec(ctx,
		`DELETE FROM public.parser_sources WHERE id = $1`, req.ID); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendOK(w, map[string]interface{}{"success": true})
}

// ══════════════════════ ИСТОЧНИКИ УВЕДОМЛЕНИЙ ══════════════════════

// notificationPayload читает public.notification_sources и собирает ответ
// в форме notification_sources.html: {news_channels, seller_groups}.
func notificationPayload(ctx context.Context) (map[string]interface{}, error) {
	rows, err := db.Pool.Query(ctx, `
		SELECT kind, id, COALESCE(title, ''), COALESCE(username, ''), enabled
		FROM public.notification_sources
		ORDER BY kind, COALESCE(NULLIF(title, ''), username), id`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	news := []map[string]interface{}{}
	sellers := []map[string]interface{}{}
	for rows.Next() {
		var kind string
		var id int64
		var title, username string
		var enabled bool
		if err := rows.Scan(&kind, &id, &title, &username, &enabled); err != nil {
			continue
		}
		if kind == "news_channel" {
			news = append(news, map[string]interface{}{
				"username": username, "title": title, "enabled": enabled,
			})
		} else {
			sellers = append(sellers, map[string]interface{}{
				"id": id, "title": title, "username": username, "enabled": enabled,
			})
		}
	}
	return map[string]interface{}{"news_channels": news, "seller_groups": sellers}, nil
}

// handleNotificationSources — GET/POST /api/notification и /api/notification-sources.
func handleNotificationSources(w http.ResponseWriter, r *http.Request) {
	switch r.Method {
	case http.MethodGet:
		ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
		defer cancel()
		payload, err := notificationPayload(ctx)
		if err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		sendJSON(w, http.StatusOK, payload)

	case http.MethodPost:
		var body struct {
			NewsChannels []struct {
				Username string `json:"username"`
				Enabled  bool   `json:"enabled"`
			} `json:"news_channels"`
			SellerGroups []struct {
				ID      int64 `json:"id"`
				Enabled bool  `json:"enabled"`
			} `json:"seller_groups"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			sendError(w, http.StatusBadRequest, "Invalid request")
			return
		}
		ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
		defer cancel()

		for _, ch := range body.NewsChannels {
			if ch.Username == "" {
				continue
			}
			if _, err := db.Pool.Exec(ctx, `
				INSERT INTO public.notification_sources (kind, username, enabled)
				VALUES ('news_channel', $1, $2)
				ON CONFLICT (kind, username) WHERE kind = 'news_channel'
				DO UPDATE SET enabled = EXCLUDED.enabled, updated_at = now()`,
				ch.Username, ch.Enabled); err != nil {
				sendError(w, http.StatusInternalServerError, "database error")
				return
			}
		}
		for _, g := range body.SellerGroups {
			if g.ID <= 0 {
				continue
			}
			if _, err := db.Pool.Exec(ctx, `
				UPDATE public.notification_sources
				SET enabled = $2, updated_at = now()
				WHERE id = $1 AND kind = 'seller_group'`, g.ID, g.Enabled); err != nil {
				sendError(w, http.StatusInternalServerError, "database error")
				return
			}
		}
		payload, err := notificationPayload(ctx)
		if err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		sendJSON(w, http.StatusOK, payload)

	default:
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
	}
}

// ══════════════════════ СЛОВАРИ И СВОДНЫЕ ══════════════════════

// retailDictJSON — статический словарь распознавания эталона (dictionaries.py,
// функция api_dict): бренды → категории → продукты с псевдонимами.
const retailDictJSON = `{"brands":[{"brand":"A4Tech","categories":["Наушники"],"products":[{"name":"Audio","category":"Наушники","aliases":["a4tech","fstyler","fh100","fh100i"]}],"product_count":1},{"brand":"AMD","categories":["Процессоры"],"products":[{"name":"CPU","category":"Процессоры","aliases":["amd","ryzen"]}],"product_count":1},{"brand":"Ac Electric","categories":["Климатическая техника"],"products":[{"name":"Climate","category":"Климатическая техника","aliases":["ac electric","ace-07"]}],"product_count":1},{"brand":"Anker","categories":["Наушники"],"products":[{"name":"Soundcore","category":"Наушники","aliases":["soundcore","саундкор","boom 3i","select go","h30i","k20i"]}],"product_count":1},{"brand":"Apple","categories":["Аксессуары","Компьютеры","Мониторы","Наушники","Остальное","Планшеты","Телефоны","Умный дом","Часы"],"products":[{"name":"Accessory","category":"Аксессуары","aliases":["мультипорт","multiport"]},{"name":"AirPods","category":"Наушники","aliases":["airpods","аирподс","эирподс","подсы","аирподсы","air pods"]},{"name":"AirTag","category":"Аксессуары","aliases":["airtag","аиртаг","эиртаг","метка apple","air tag"]},{"name":"Apple Pencil","category":"Аксессуары","aliases":["apple pencil","pencil pro","pencil usb-c","pencil usbc","эпл пенсил","стилус apple"]},{"name":"Apple TV","category":"Умный дом","aliases":["apple tv","эпл тв"]},{"name":"Apple Watch","category":"Часы","aliases":["apple watch","эпл вотч","часы apple","iwatch","watch ultra","watch series"]},{"name":"Cable","category":"Аксессуары","aliases":["кабель","cable"]},{"name":"EarPods","category":"Наушники","aliases":["earpods","ear pods","еарподс"]},{"name":"HomePod","category":"Умный дом","aliases":["homepod","хоумпод"]},{"name":"Mac Mini","category":"Компьютеры","aliases":["mac mini","мак мини"]},{"name":"Mac Studio","category":"Компьютеры","aliases":["mac studio","мак студио"]},{"name":"MacBook","category":"Компьютеры","aliases":["macbook","макбук","мак бук"]},{"name":"MagSafe","category":"Аксессуары","aliases":["magsafe","магсейф","magsafe charger","magsafe duo","magsafe battery"]},{"name":"Magic Keyboard","category":"Аксессуары","aliases":["magic keyboard","клавиатура apple","keyboard apple"]},{"name":"Magic Mouse","category":"Аксессуары","aliases":["magic mouse","мэджик маус","мышь apple"]},{"name":"Magic Trackpad","category":"Аксессуары","aliases":["magic trackpad","трекпад apple","trackpad"]},{"name":"Power Adapter","category":"Аксессуары","aliases":["adapter","power adapter","адаптер","зарядка","блок питания","20 w"]},{"name":"Pro Display XDR","category":"Мониторы","aliases":["pro display xdr","pro display","display xdr"]},{"name":"Pro Stand","category":"Аксессуары","aliases":["pro stand","apple pro stand","apple stand"]},{"name":"Siri Remote","category":"Остальное","aliases":["siri remote"]},{"name":"Studio Display","category":"Мониторы","aliases":["studio display","apple display 27","apple display series"]},{"name":"VESA Mount","category":"Аксессуары","aliases":["vesa mount","apple vesa mount","vesa adapter"]},{"name":"iMac","category":"Компьютеры","aliases":["imac","аймак"]},{"name":"iPad","category":"Планшеты","aliases":["ipad","айпад","айпэд","ipro","pad mini","pad pro"]},{"name":"iPhone","category":"Телефоны","aliases":["iphone","айфон","ифон","айф"]}],"product_count":25},{"brand":"Ballu","categories":["Климатическая техника"],"products":[{"name":"Climate","category":"Климатическая техника","aliases":["ballu","apollo","solo turbo","eclipse","orbis","igreen"]}],"product_count":1},{"brand":"Bang & Olufsen","categories":["Наушники"],"products":[{"name":"B&O","category":"Наушники","aliases":["beoplay","beosound","b&o","beoplay portal"]}],"product_count":1},{"brand":"Beats","categories":["Наушники"],"products":[{"name":"Наушники","category":"Наушники","aliases":["beats","powerbeats","beats solo","beats studio","beats fit","beats flex"]}],"product_count":1},{"brand":"Bose","categories":["Наушники"],"products":[{"name":"Bose","category":"Наушники","aliases":["bose","боуз"]}],"product_count":1},{"brand":"Bowers & Wilkins","categories":["Наушники"],"products":[{"name":"Bowers","category":"Наушники","aliases":["px7","px8","px6","pi5","pi6","pi7"]}],"product_count":1},{"brand":"Canon","categories":["Фототехника"],"products":[{"name":"EOS DSLR","category":"Фототехника","aliases":["eos 5d","eos 6d","eos 7d","eos 90d","eos 80d","eos 77d"]},{"name":"EOS R","category":"Фототехника","aliases":["eos r","эос р","canon r","кэнон r"]},{"name":"PowerShot","category":"Фототехника","aliases":["powershot","паuershot","sx740","sx730","sx620","g7x"]}],"product_count":3},{"brand":"DJI","categories":["Дроны","Фототехника"],"products":[{"name":"Action Cameras","category":"Фототехника","aliases":["action","экшен камера","osmo action","osmo pocket","pocket 3"]},{"name":"Drones","category":"Дроны","aliases":["mavic","мавик","dji mini","air 3","avata"]},{"name":"Gimbals","category":"Фототехника","aliases":["osmo mobile","ronin","rs 3","rs 4","gimbal","стабилизатор"]}],"product_count":3},{"brand":"Denzel","categories":["Климатическая техника"],"products":[{"name":"Climate","category":"Климатическая техника","aliases":["denzel","hybridx","xce-"]}],"product_count":1},{"brand":"Devialet","categories":["Акустика"],"products":[{"name":"Speakers","category":"Акустика","aliases":["devialet","phantom","astra","opera de paris","light pearl","deep forest"]}],"product_count":1},{"brand":"Dreame","categories":["Пылесосы"],"products":[{"name":"Vacuum","category":"Пылесосы","aliases":["dreame","h12s"]}],"product_count":1},{"brand":"Dyson","categories":["Очистители воздуха","Пылесосы","Роботы-пылесосы","Стайлеры","Сушилки для рук","Фены"],"products":[{"name":"Dyson","category":"Пылесосы","aliases":["dyson v","дайсон v","dyson gen","dyson pencilvac","dyson wash","dyson on track"]},{"name":"Dyson Air","category":"Очистители воздуха","aliases":["dyson ph","dyson hushjet","hushjet","dyson purifier","dyson humidify","dyson cool"]},{"name":"Dyson Hair Dryer","category":"Фены","aliases":["dyson hd","дайсон фен","supersonic","суперсоник"]},{"name":"Dyson Hand Dryer","category":"Сушилки для рук","aliases":["dyson hand dryer","dyson airblade","hu02"]},{"name":"Dyson Robot","category":"Роботы-пылесосы","aliases":["dyson spot","dyson 360","dyson robot"]},{"name":"Dyson Styler","category":"Стайлеры","aliases":["dyson hs","dyson ht","airwrap","эйрврап","airstrait","hs09"]}],"product_count":6},{"brand":"Electrolux","categories":["Климатическая техника"],"products":[{"name":"Climate","category":"Климатическая техника","aliases":["electrolux","eacs","npx","air stream","ewh","gwh"]}],"product_count":1},{"brand":"Fifine","categories":["Наушники"],"products":[{"name":"Audio","category":"Наушники","aliases":["fifine","h9","ampligame","a6t","a8","am8"]}],"product_count":1},{"brand":"Firelight","categories":["Климатическая техника"],"products":[{"name":"Climate","category":"Климатическая техника","aliases":["firelight","bfp/p"]}],"product_count":1},{"brand":"Fujifilm","categories":["Фототехника"],"products":[{"name":"Instax","category":"Фототехника","aliases":["instax","инстакс"]}],"product_count":1},{"brand":"Garmin","categories":["Аксессуары","Часы"],"products":[{"name":"Garmin Fenix","category":"Часы","aliases":["fenix","феникс"]},{"name":"Garmin Forerunner","category":"Часы","aliases":["forerunner","форераннер","fore runner"]},{"name":"Garmin HRM","category":"Аксессуары","aliases":["hrm","пульсометр"]},{"name":"Garmin Index","category":"Аксессуары","aliases":["index sleep","sleep monitor","sleep moniror"]},{"name":"Garmin Instinct","category":"Часы","aliases":["instinct","инстинкт"]},{"name":"Garmin Lily","category":"Часы","aliases":["lily","лили"]},{"name":"Garmin Marq","category":"Часы","aliases":["marq","марк"]},{"name":"Garmin Tactix","category":"Часы","aliases":["tactix","тактикс"]},{"name":"Garmin Venu","category":"Часы","aliases":["venu","вену"]}],"product_count":9},{"brand":"GoPro","categories":["Фототехника"],"products":[{"name":"GoPro Hero","category":"Фототехника","aliases":["hero","хиро","gopro"]}],"product_count":1},{"brand":"Google","categories":["Телефоны","Часы"],"products":[{"name":"Pixel","category":"Телефоны","aliases":["pixel","пиксель"]},{"name":"Pixel Watch","category":"Часы","aliases":["pixel watch","пиксель вотч","часы pixel","часы пиксель"]}],"product_count":2},{"brand":"Harman Kardon","categories":["Акустика"],"products":[{"name":"Speaker","category":"Акустика","aliases":["onyx studio","aura studio","go+play","soundsticks","citation","harman"]}],"product_count":1},{"brand":"Hisense","categories":["Акустика","Телевизоры"],"products":[{"name":"TV","category":"Телевизоры","aliases":["hisense ","hisense tv","тв hisense","hisense 100","hisense 32","hisense 40"]},{"name":"Акустика","category":"Акустика","aliases":["party rocker one","party rocket","party thunder","hisense ax","hisense hs","hisense ht"]}],"product_count":2},{"brand":"Hommyn","categories":["Климатическая техника"],"products":[{"name":"Climate","category":"Климатическая техника","aliases":["hommyn"]}],"product_count":1},{"brand":"Honor","categories":["Телефоны"],"products":[{"name":"Honor","category":"Телефоны","aliases":["honor","хонор"]}],"product_count":1},{"brand":"Huawei","categories":["Планшеты","Телефоны"],"products":[{"name":"Huawei","category":"Телефоны","aliases":["huawei","хуавей"]},{"name":"Huawei MatePad","category":"Планшеты","aliases":["matepad","мейтпад","mate pad","мэйтпад"]}],"product_count":2},{"brand":"Insta360","categories":["Камеры"],"products":[{"name":"Camera","category":"Камеры","aliases":["insta360","insta 360"]}],"product_count":1},{"brand":"Intel","categories":["Процессоры"],"products":[{"name":"CPU","category":"Процессоры","aliases":["intel","core i","core ultra"]}],"product_count":1},{"brand":"JBL","categories":["Аксессуары","Акустика","Наушники"],"products":[{"name":"Earphones","category":"Наушники","aliases":["наушники jbl","jbl наушники","tws","quantum","tour","tune"]},{"name":"JBL Boombox","category":"Акустика","aliases":["boombox","бумбокс"]},{"name":"JBL Charge","category":"Акустика","aliases":["charge","чардж"]},{"name":"JBL Clip","category":"Акустика","aliases":["clip","клип"]},{"name":"JBL Flip","category":"Акустика","aliases":["flip","флип"]},{"name":"JBL Go","category":"Акустика","aliases":["jbl go","jbl го"]},{"name":"JBL Soundbar","category":"Акустика","aliases":["soundbar","саундбар"]},{"name":"JBL Xtreme","category":"Акустика","aliases":["xtreme","экстрим"]},{"name":"PartyLight","category":"Акустика","aliases":["partylight","party light"]},{"name":"Partybox","category":"Акустика","aliases":["partybox","патибокс"]},{"name":"Аксессуары JBL","category":"Аксессуары","aliases":["микрофоны","микрофон","microphone","pm100","доп батарея","батарея"]}],"product_count":11},{"brand":"Kitfort","categories":["Бытовая техника"],"products":[{"name":"Tech","category":"Бытовая техника","aliases":["kitfort","kt-"]}],"product_count":1},{"brand":"Kodak","categories":["Фототехника"],"products":[{"name":"Kodak","category":"Фототехника","aliases":["kodak","кодак"]}],"product_count":1},{"brand":"LEGO","categories":["Игрушки"],"products":[{"name":"LEGO","category":"Игрушки","aliases":["lego","лего","technic","техник"]}],"product_count":1},{"brand":"LG","categories":["Телевизоры"],"products":[{"name":"TV","category":"Телевизоры","aliases":["lg ","lg tv","oled","qned","nano","lg 100"]}],"product_count":1},{"brand":"Logitech","categories":["Периферия"],"products":[{"name":"Logitech","category":"Периферия","aliases":["logitech","логитек","z150","z313","g pro","g435"]}],"product_count":1},{"brand":"MTX","categories":["Климатическая техника"],"products":[{"name":"Climate","category":"Климатическая техника","aliases":["mtx","fh-3000","och-1000"]}],"product_count":1},{"brand":"Mad Catz","categories":["Наушники"],"products":[{"name":"Audio","category":"Наушники","aliases":["mad catz","p.i.l.o.t."]}],"product_count":1},{"brand":"Marshall","categories":["Наушники"],"products":[{"name":"Marshall","category":"Наушники","aliases":["marshall","маршал"]}],"product_count":1},{"brand":"Meta","categories":["Консоли"],"products":[{"name":"Quest","category":"Консоли","aliases":["quest","квест","meta quest","oculus quest"]}],"product_count":1},{"brand":"Microsoft","categories":["Консоли"],"products":[{"name":"Xbox","category":"Консоли","aliases":["xbox","хбокс","иксбокс"]}],"product_count":1},{"brand":"Nikon","categories":["Фототехника"],"products":[{"name":"Nikon DSLR","category":"Фототехника","aliases":["nikon d","d850","d780","d750","d7500","d5600"]},{"name":"Nikon Z","category":"Фототехника","aliases":["nikon z","никон z","nikon zf","nikon zfc"]}],"product_count":2},{"brand":"Nintendo","categories":["Консоли"],"products":[{"name":"Switch","category":"Консоли","aliases":["switch","свитч","свич"]}],"product_count":1},{"brand":"Nothing","categories":["Телефоны"],"products":[{"name":"Nothing Phone","category":"Телефоны","aliases":["nothing phone","нафинг фон","phone ("]}],"product_count":1},{"brand":"Oculus","categories":["Консоли"],"products":[{"name":"Meta Quest","category":"Консоли","aliases":["quest","квест","oculus"]}],"product_count":1},{"brand":"OnePlus","categories":["Планшеты","Телефоны"],"products":[{"name":"OnePlus","category":"Телефоны","aliases":["oneplus","один плюс"]},{"name":"OnePlus Pad","category":"Планшеты","aliases":["oneplus pad","один плюс пад"]}],"product_count":2},{"brand":"PLAUD","categories":["Аксессуары"],"products":[{"name":"Plaud","category":"Аксессуары","aliases":["plaud","note pro","notepin"]}],"product_count":1},{"brand":"Ray-Ban","categories":["Остальное"],"products":[{"name":"Ray-Ban Meta","category":"Остальное","aliases":["ray-ban meta","ray ban meta","rayban meta","очки ray-ban","очки ray ban","ray-ban gen"]}],"product_count":1},{"brand":"Realme","categories":["Телефоны"],"products":[{"name":"Realme Телефоны","category":"Телефоны","aliases":["realme","gt","narzo","rilmi"]}],"product_count":1},{"brand":"Roborock","categories":["Бытовая техника"],"products":[{"name":"Roborock","category":"Бытовая техника","aliases":["roborock","роборок"]}],"product_count":1},{"brand":"Royal Thermo","categories":["Климатическая техника"],"products":[{"name":"Climate","category":"Климатическая техника","aliases":["royal thermo","rwh","gwh 10","gwh 11"]}],"product_count":1},{"brand":"Saeco","categories":["Кофемашины"],"products":[{"name":"Coffee","category":"Кофемашины","aliases":["saeco","phedra","magic m1"]}],"product_count":1},{"brand":"Samsung","categories":["Аксессуары","Наушники","Планшеты","Саундбары","Телевизоры","Телефоны","Часы"],"products":[{"name":"Earphones","category":"Наушники","aliases":["samsung earphones","наушники samsung","наушники type-c","наушники akg"]},{"name":"Galaxy A","category":"Телефоны","aliases":["galaxy a","галакси а","samsung a","самсунг a","a15","a16"]},{"name":"Galaxy Buds","category":"Наушники","aliases":["galaxy buds","samsung buds","галакси бадс","бадсы"]},{"name":"Galaxy Fit","category":"Часы","aliases":["galaxy fit","галакси фит"]},{"name":"Galaxy S","category":"Телефоны","aliases":["galaxy s","галакси с","галакси s","samsung s","s10","s20"]},{"name":"Galaxy Tab","category":"Планшеты","aliases":["galaxy tab","галакси таб","таб самсунг"]},{"name":"Galaxy Watch","category":"Часы","aliases":["galaxy watch","галакси вотч","samsung watch","galaxy active"]},{"name":"Galaxy Z","category":"Телефоны","aliases":["galaxy z","галакси z","галакси з","z flip","z fold"]},{"name":"Power Adapter","category":"Аксессуары","aliases":["блок samsung","зарядка samsung","power adapter","адаптер samsung"]},{"name":"Soundbars","category":"Саундбары","aliases":["samsung hw-","hw-b650f","hw-b750f","hw-q930f"]},{"name":"TV","category":"Телевизоры","aliases":["samsung qe","samsung ue","qe85","qe83","qe77","qe75"]}],"product_count":11},{"brand":"SanDisk","categories":["Остальное"],"products":[{"name":"Flash Drive","category":"Остальное","aliases":["usb","type-c","type c","флешка","flash"]}],"product_count":1},{"brand":"Sharp","categories":["Климатическая техника"],"products":[{"name":"Climate","category":"Климатическая техника","aliases":["sharp fz","fz-d60hfe","fz-d60dfe"]}],"product_count":1},{"brand":"Sony","categories":["VR","Аксессуары","Игры","Консоли","Наушники","Подписки"],"products":[{"name":"DualSense","category":"Аксессуары","aliases":["dualsense","дуалсенс","геймпад","джойстик","joystick"]},{"name":"PlayStation 4","category":"Консоли","aliases":["ps4","пс4","playstation 4","плейстейшн 4","ps 4","пс 4"]},{"name":"PlayStation 5","category":"Консоли","aliases":["ps5","пс5","playstation 5","плейстейшн 5","плойка","ps 5"]},{"name":"PlayStation Accessories","category":"Аксессуары","aliases":["disc drive","дисковод","док станция","charging station","док-станция","подставка"]},{"name":"PlayStation Games","category":"Игры","aliases":["игр","game","ps5","пс5"]},{"name":"PlayStation Portal","category":"Консоли","aliases":["playstation portal","playstation 5 portal","portal","портал"]},{"name":"PlayStation Subscriptions","category":"Подписки","aliases":["подписка","playstation plus","ps plus"]},{"name":"PlayStation VR2","category":"VR","aliases":["sony vr2","vr2","playstation vr","ps vr","psvr","vr 2"]},{"name":"Pulse Elite","category":"Наушники","aliases":["pulse elite","пульс элит"]},{"name":"Pulse Explore","category":"Наушники","aliases":["pulse explore","пульс эксплор","explore"]},{"name":"Sony WF","category":"Наушники","aliases":["wf-1000xm","wf1000xm","sony wf"]},{"name":"Sony WH","category":"Наушники","aliases":["wh-1000xm","wh1000xm","sony wh"]}],"product_count":12},{"brand":"Sony Sound","categories":["Саундбары"],"products":[{"name":"Soundbars","category":"Саундбары","aliases":["sony ht-","ht-g700","ht-s20r","ht-s400","ht-s500rf","ht-s700rf"]}],"product_count":1},{"brand":"Steam","categories":["Консоли"],"products":[{"name":"Steam Deck","category":"Консоли","aliases":["steam deck","стим дек"]}],"product_count":1},{"brand":"TBS","categories":["Дроны"],"products":[{"name":"Drone","category":"Дроны","aliases":["tbs 2 pro"]}],"product_count":1},{"brand":"TECNO","categories":["Телефоны"],"products":[{"name":"TECNO","category":"Телефоны","aliases":["tecno","megabook","мегабук"]}],"product_count":1},{"brand":"Tineco","categories":["Пылесосы"],"products":[{"name":"Vacuum","category":"Пылесосы","aliases":["tineco","icarpet","ifloor"]}],"product_count":1},{"brand":"Topdevice","categories":["Телевизоры"],"products":[{"name":"TV","category":"Телевизоры","aliases":["topdevice","tdtv"]}],"product_count":1},{"brand":"Valve","categories":["Консоли"],"products":[{"name":"Steam Deck","category":"Консоли","aliases":["steam deck","стим дек","steamdeck"]}],"product_count":1},{"brand":"Vention","categories":["Наушники"],"products":[{"name":"Audio","category":"Наушники","aliases":["vention","nbks0"]}],"product_count":1},{"brand":"Xiaomi","categories":["Бытовая техника","Климатическая техника","Наушники","Планшеты","Пылесосы","Телевизоры","Телефоны"],"products":[{"name":"Audio","category":"Наушники","aliases":["redmi buds","mijia smart audio glasses","bhr08vygl"]},{"name":"Climate","category":"Климатическая техника","aliases":["xiaomi humidifier","smart humidifier","bhr6605eu","bhr6026eu"]},{"name":"Kitchen","category":"Бытовая техника","aliases":["xiaomi air fryer","xiaomi dual zone","xiaomi smart air fryer","air fryer"]},{"name":"Poco","category":"Телефоны","aliases":["poco","поко"]},{"name":"Redmi","category":"Телефоны","aliases":["redmi","редми"]},{"name":"Redmi Pad","category":"Планшеты","aliases":["redmi pad","редми пад"]},{"name":"TV","category":"Телевизоры","aliases":["xiaomi tv","tv a pro","tv a32","tv a43","tv a50","tv a55"]},{"name":"Vacuum","category":"Пылесосы","aliases":["xiaomi vacuum","vacuum cleaner","robot vacuum","truclean"]},{"name":"Xiaomi","category":"Телефоны","aliases":["xiaomi","сяоми","xiomi"]}],"product_count":9},{"brand":"iRobot","categories":["Бытовая техника"],"products":[{"name":"Roomba","category":"Бытовая техника","aliases":["roomba","румба"]}],"product_count":1},{"brand":"ВК ASRock","categories":["Видеокарты"],"products":[{"name":"GPU","category":"Видеокарты","aliases":["asrock","arc b580","b580","arc b570","b570"]}],"product_count":1},{"brand":"ВК Gigabyte","categories":["Видеокарты"],"products":[{"name":"GPU","category":"Видеокарты","aliases":["gigabyte"]}],"product_count":1},{"brand":"ВК Inno3D","categories":["Видеокарты"],"products":[{"name":"GPU","category":"Видеокарты","aliases":["inno3d"]}],"product_count":1},{"brand":"ВК MAXSUN","categories":["Видеокарты"],"products":[{"name":"GPU","category":"Видеокарты","aliases":["maxsun"]}],"product_count":1},{"brand":"ВК MSI","categories":["Видеокарты"],"products":[{"name":"GPU","category":"Видеокарты","aliases":["msi","geforce rtx msi","msi rtx"]}],"product_count":1},{"brand":"ВК Palit","categories":["Видеокарты"],"products":[{"name":"GPU","category":"Видеокарты","aliases":["palit"]}],"product_count":1},{"brand":"Крипта","categories":["Крипта"],"products":[{"name":"BNB","category":"Крипта","aliases":["bnb","бнб","binance coin"]},{"name":"Bitcoin","category":"Крипта","aliases":["btc","биткоин","bitcoin","битка","бтс","btc/usdt"]},{"name":"Ethereum","category":"Крипта","aliases":["eth","эфириум","эфир","ethereum","eth/usdt"]},{"name":"NOT","category":"Крипта","aliases":["notcoin","ноткоин","not coin"]},{"name":"Solana","category":"Крипта","aliases":["sol","солана","solana","sol/usdt"]},{"name":"TON","category":"Крипта","aliases":["ton","тон","toncoin","тонкоин","ton/usdt"]},{"name":"TRX","category":"Крипта","aliases":["trx","трх"]},{"name":"USDC","category":"Крипта","aliases":["usdc","юсдс","usd coin"]},{"name":"USDT","category":"Крипта","aliases":["usdt","юсдт","тезер","tether","usdt trc","usdt erc"]}],"product_count":9},{"brand":"СHiQ","categories":["Климатическая техника"],"products":[{"name":"Climate","category":"Климатическая техника","aliases":["chiq","csdh-"]}],"product_count":1},{"brand":"Яндекс","categories":["Телевизоры","Умный дом"],"products":[{"name":"TV","category":"Телевизоры","aliases":["яндекс тв","тв станция","yndx tv","телевизор яндекс"]},{"name":"Яндекс Станция","category":"Умный дом","aliases":["яндекс станция","станция мини","станция","алиса","колонка алиса","яндекс лайт"]}],"product_count":2}]}`

var retailDictOnce sync.Once

var retailDictValue map[string]interface{}

// handleDict — GET /api/dict: словарь распознавания (бренды → категории →
// продукты). Статика, сгенерированная из dictionaries.py эталона.
func handleDict(w http.ResponseWriter, r *http.Request) {
	if !requireGet(w, r) {
		return
	}
	retailDictOnce.Do(func() {
		if err := json.Unmarshal([]byte(retailDictJSON), &retailDictValue); err != nil {
			log.Printf("dict: словарь не читается: %v", err)
			retailDictValue = map[string]interface{}{"brands": []interface{}{}}
		}
	})
	sendJSON(w, http.StatusOK, retailDictValue)
}

// handleMaster — GET /api/master: сводка «что сейчас прислали поставщики»
// (перенос /api/master-prices: строки предложений + счётчики по поставщикам
// и категориям). По умолчанию — живые предложения (catalog.current_offers),
// ?all=1 — все принятые offers за последние сутки.
func handleMaster(w http.ResponseWriter, r *http.Request) {
	if !requireGet(w, r) {
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()

	q := strings.ToLower(strings.TrimSpace(r.URL.Query().Get("q")))
	cat := r.URL.Query().Get("category")
	sup := r.URL.Query().Get("supplier")
	all := r.URL.Query().Get("all") == "1"
	limit := queryLimit(r, 1000, 2000)

	query := `
		SELECT COALESCE(c.name, ''), m.brand, v.display_name, s.label,
		       o.supplier_price_rub::float8, o.observed_at
		FROM catalog.offers o
		JOIN catalog.source_messages sm ON sm.id = o.message_id
		LEFT JOIN catalog.supplier_sources s ON s.id = sm.source_id
		JOIN catalog.variants v ON v.id = o.variant_id
		JOIN catalog.models m ON m.id = v.model_id
		LEFT JOIN catalog.categories c ON c.id = m.category_id
		WHERE o.state = 'accepted'`
	if !all {
		query += ` AND o.observed_at >= current_date`
	}
	args := []interface{}{}
	if cat != "" {
		args = append(args, cat)
		query += fmt.Sprintf(` AND COALESCE(c.name, '') = $%d`, len(args))
	}
	if sup != "" {
		args = append(args, sup)
		query += fmt.Sprintf(` AND s.label = $%d`, len(args))
	}
	if q != "" {
		args = append(args, "%"+q+"%")
		query += fmt.Sprintf(` AND LOWER(v.display_name) LIKE $%d`, len(args))
	}
	args = append(args, limit)
	query += fmt.Sprintf(` ORDER BY c.name, v.display_name, o.supplier_price_rub LIMIT $%d`, len(args))

	rows, err := db.Pool.Query(ctx, query, args...)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer rows.Close()

	today := time.Now().Format("2006-01-02")
	supplierCounts := map[string]int64{}
	categoryCounts := map[string]int64{}
	out := []map[string]interface{}{}
	for rows.Next() {
		var category, brand, name string
		var label *string
		var price float64
		var observed time.Time
		if err := rows.Scan(&category, &brand, &name, &label, &price, &observed); err != nil {
			continue
		}
		supplier := ""
		if label != nil {
			supplier = *label
		}
		fresh := observed.Format("2006-01-02") == today
		if supplier != "" {
			supplierCounts[supplier]++
		}
		if category != "" {
			categoryCounts[category]++
		}
		out = append(out, map[string]interface{}{
			"category": category, "brand": brand, "name": name,
			"supplier": supplier, "price": price,
			"time": observed.Format("15:04"), "fresh": fresh,
		})
	}

	suppliers := make([]map[string]interface{}, 0, len(supplierCounts))
	for name, cnt := range supplierCounts {
		suppliers = append(suppliers, map[string]interface{}{"name": name, "count": cnt})
	}
	sort.Slice(suppliers, func(i, j int) bool {
		if suppliers[i]["count"].(int64) != suppliers[j]["count"].(int64) {
			return suppliers[i]["count"].(int64) > suppliers[j]["count"].(int64)
		}
		return suppliers[i]["name"].(string) < suppliers[j]["name"].(string)
	})
	categories := make([]map[string]interface{}, 0, len(categoryCounts))
	for name, cnt := range categoryCounts {
		categories = append(categories, map[string]interface{}{"name": name, "count": cnt})
	}
	sort.Slice(categories, func(i, j int) bool {
		if categories[i]["count"].(int64) != categories[j]["count"].(int64) {
			return categories[i]["count"].(int64) > categories[j]["count"].(int64)
		}
		return categories[i]["name"].(string) < categories[j]["name"].(string)
	})

	sendOK(w, map[string]interface{}{
		"total": len(out), "rows": out, "suppliers": suppliers, "categories": categories,
	})
}

// handleClient — GET/POST /api/client: витрина клиента — категории, которые
// видит клиентский бот (перенос /api/client-categories). Хранится в panel_kv,
// при пустом значении — все одобренные категории панели.
func handleClient(w http.ResponseWriter, r *http.Request) {
	switch r.Method {
	case http.MethodGet:
		ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
		defer cancel()

		var raw []byte
		err := db.Pool.QueryRow(ctx,
			`SELECT value FROM public.panel_kv WHERE key = 'client_categories'`).Scan(&raw)
		if err == nil {
			var parsed struct {
				Categories []string `json:"categories"`
			}
			if json.Unmarshal(raw, &parsed) == nil && len(parsed.Categories) > 0 {
				sendOK(w, map[string]interface{}{"categories": parsed.Categories})
				return
			}
		} else if !errors.Is(err, pgx.ErrNoRows) {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}

		// Дефолт: одобренные категории панели.
		fallback := []string{}
		rows, qerr := db.Pool.Query(ctx,
			`SELECT name FROM public.categories WHERE approved ORDER BY sort_order, name`)
		if qerr == nil {
			defer rows.Close()
			for rows.Next() {
				var name string
				if err := rows.Scan(&name); err == nil && name != "" {
					fallback = append(fallback, name)
				}
			}
		}
		sendOK(w, map[string]interface{}{"categories": fallback})

	case http.MethodPost:
		var body struct {
			Categories []string `json:"categories"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			sendError(w, http.StatusBadRequest, "Invalid request")
			return
		}
		seen := map[string]bool{}
		unique := make([]string, 0, len(body.Categories))
		for _, c := range body.Categories {
			c = strings.TrimSpace(c)
			if c != "" && !seen[c] {
				seen[c] = true
				unique = append(unique, c)
			}
		}
		if len(unique) == 0 {
			sendError(w, http.StatusBadRequest, "пустой список")
			return
		}
		payload, _ := json.Marshal(map[string]interface{}{"categories": unique})
		ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
		defer cancel()
		if _, err := db.Pool.Exec(ctx, `
			INSERT INTO public.panel_kv (key, value, updated_at)
			VALUES ('client_categories', $1::jsonb, now())
			ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()`,
			string(payload)); err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		sendOK(w, map[string]interface{}{"ok": true, "categories": unique})

	default:
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
	}
}

// ════════════════════════════ АВТООТВЕТЧИК ════════════════════════════

// handleAutoreplySettings — GET /api/autoreply/{user_id}: настройки
// автоответчика из public.autoreply_settings (rules — JSON-массив id позиций
// прайса, как ждёт autoreply.html).
func handleAutoreplySettings(w http.ResponseWriter, r *http.Request) {
	if !requireGet(w, r) {
		return
	}
	uid, ok := pathIDSuffix(r, "/api/autoreply/")
	if !ok {
		sendError(w, http.StatusBadRequest, "bad user id")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	enabled := false
	rules := []interface{}{}
	var raw []byte
	err := db.Pool.QueryRow(ctx,
		`SELECT enabled, COALESCE(rules, '[]'::jsonb) FROM public.autoreply_settings WHERE user_id = $1`,
		uid).Scan(&enabled, &raw)
	if err == nil {
		_ = json.Unmarshal(raw, &rules)
	} else if !errors.Is(err, pgx.ErrNoRows) {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendOK(w, map[string]interface{}{"enabled": enabled, "rules": rules})
}

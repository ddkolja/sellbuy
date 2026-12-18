// api_parser_pages.go — раздел «Наши цены» (parser.html): товары, источники,
// правила наценки/округления, CSV-выгрузка, монитор и текущий прайс.
// Данные — только из PostgreSQL (схема catalog), без копий в памяти.
//
// Регистрация: добавить одну строку в initAPI() файла api_full.go:
//
//	registerParserPages(mux)
//
// Маршруты регистрируются с методом («GET /api/parser/items»), поэтому
// перекрывают старые заглушки из initAPI для тех же путей и не конфликтуют
// с ними (паттерн с методом — строгое подмножество паттерна без метода).
package main

import (
	"context"
	"encoding/csv"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strconv"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
)

// registerParserPages вешает обработчики раздела «Наши цены» на общий mux.
func registerParserPages(mux *http.ServeMux) {
	// Позиции с ценами (catalog.current_offers → variants → models → categories)
	mux.HandleFunc("GET /api/parser/items", handleParserCatalogItems)

	// Источники: catalog.supplier_sources
	mux.HandleFunc("GET /api/parser/sources", handleParserSupplierSources)
	mux.HandleFunc("POST /api/parser/sources", handleParserSourceCreate)
	mux.HandleFunc("PATCH /api/parser/sources/{id}", handleParserSourceUpdate)
	mux.HandleFunc("POST /api/parser/sources/{id}", handleParserSourceUpdate)
	mux.HandleFunc("DELETE /api/parser/sources/{id}", handleParserSourceDelete)
	mux.HandleFunc("POST /api/parser/sources/bulk_toggle", handleParserSourcesBulkToggle)

	// Правила наценки и округления — обе таблицы catalog.markup_rules
	mux.HandleFunc("GET /api/parser/markup", handleParserMarkupList)
	mux.HandleFunc("POST /api/parser/markup", handleParserMarkupSave)
	mux.HandleFunc("DELETE /api/parser/markup", handleParserMarkupClear)
	mux.HandleFunc("DELETE /api/parser/markup/{rule_id}", handleParserMarkupDelete)
	mux.HandleFunc("GET /api/parser/rounding", handleParserRoundingList)
	mux.HandleFunc("POST /api/parser/rounding", handleParserRoundingSave)
	mux.HandleFunc("DELETE /api/parser/rounding/{id}", handleParserRoundingDelete)

	// Перечитать каталог: реально парсер — отдельная служба, здесь только отчёт
	mux.HandleFunc("POST /api/parser/refresh", handleParserRefreshInfo)
	mux.HandleFunc("POST /api/parser/refresh/{id}", handleParserRefreshInfo)

	// CSV-выгрузки (раздел ';', колонки как в Python): '' | /markup | /master | /tilda | /avito
	mux.HandleFunc("GET /api/parser/export/", handleParserExportCSV)
	mux.HandleFunc("GET /api/parser/export/markup", handleParserExportCSV)

	// Монитор: offers всего/активных, последние source_messages, время парсера
	mux.HandleFunc("GET /api/parser/monitor", monitorWithLegacyFields(handleParserMonitorState))

	// Связи позиций с сообщениями-источниками (offers → source_messages)
	mux.HandleFunc("GET /api/parser/links/", handleParserMessageLinks)

	// Шапка страницы parser.html (счётчики)
	mux.HandleFunc("GET /api/parser/stats", handleParserStatsShort)

	// Текущий прайс: canonical_key → розничная цена (словарь)
	mux.HandleFunc("GET /api/price", handlePriceDict)
}

// ── общие помощники ──────────────────────────────────────────

func parserCtx(r *http.Request) (context.Context, context.CancelFunc) {
	return context.WithTimeout(r.Context(), 10*time.Second)
}

func pathID(r *http.Request, name string) (int64, bool) {
	id, err := strconv.ParseInt(r.PathValue(name), 10, 64)
	if err != nil || id <= 0 {
		return 0, false
	}
	return id, true
}

// nilIfEmpty превращает пустую строку в NULL-семантику («любое» в markup_rules).
func nilIfEmpty(s string) *string {
	s = strings.TrimSpace(s)
	if s == "" {
		return nil
	}
	return &s
}

func timeOrNil(t *time.Time) interface{} {
	if t == nil {
		return nil
	}
	return t.Format(time.RFC3339)
}

// ── GET /api/parser/items — позиции с ценами ─────────────────

func handleParserCatalogItems(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	// Фильтры как в Python-эталоне (?category=&brand=), плюс ?limit= и ?q=
	cat := strings.TrimSpace(r.URL.Query().Get("category"))
	brand := strings.TrimSpace(r.URL.Query().Get("brand"))
	q := strings.TrimSpace(r.URL.Query().Get("q"))
	limit := 0
	if l := r.URL.Query().Get("limit"); l != "" {
		if n, err := strconv.Atoi(l); err == nil && n > 0 {
			limit = n
		}
	}

	where := []string{"TRUE"}
	args := []interface{}{}
	if cat != "" {
		args = append(args, cat)
		where = append(where, fmt.Sprintf("c.name = $%d", len(args)))
	}
	if brand != "" {
		args = append(args, brand)
		where = append(where, fmt.Sprintf("m.brand = $%d", len(args)))
	}
	if q != "" {
		args = append(args, "%"+strings.ToLower(q)+"%")
		where = append(where, fmt.Sprintf("(LOWER(v.display_name) LIKE $%d OR LOWER(m.brand) LIKE $%d)",
			len(args), len(args)))
	}
	query := `
		SELECT co.id, co.variant_id, v.canonical_key, v.display_name,
		       m.brand, m.name, c.name, c.slug,
		       co.supplier_price_rub, co.retail_price_rub,
		       co.source_label, co.source_url, co.observed_at, co.valid_until
		FROM catalog.current_offers co
		JOIN catalog.variants v ON v.id = co.variant_id
		JOIN catalog.models m   ON m.id = v.model_id
		JOIN catalog.categories c ON c.id = m.category_id
		WHERE ` + strings.Join(where, " AND ") + `
		ORDER BY co.retail_price_rub DESC, v.display_name`
	if limit > 0 {
		args = append(args, limit)
		query += fmt.Sprintf(" LIMIT $%d", len(args))
	}

	rows, err := db.Pool.Query(ctx, query, args...)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer rows.Close()

	items := []map[string]interface{}{}
	for rows.Next() {
		var (
			id, variantID, supplierPrice, retail                                           int64
			canonicalKey, displayName, brandName, modelName, catName, catSlug, sourceLabel string
			sourceURL                                                                      *string
			observedAt, validUntil                                                         *time.Time
		)
		if err := rows.Scan(&id, &variantID, &canonicalKey, &displayName,
			&brandName, &modelName, &catName, &catSlug,
			&supplierPrice, &retail, &sourceLabel, &sourceURL, &observedAt, &validUntil); err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		items = append(items, map[string]interface{}{
			// Поля как у Python parser_items / как их ест parser.html
			"id": id, "variant_id": variantID,
			"sku": canonicalKey, "sku_display": canonicalKey,
			"canonical_key":  canonicalKey,
			"brand":          brandName,
			"product":        modelName,
			"full_name":      displayName,
			"category":       catName,
			"category_slug":  catSlug,
			"supplier_price": supplierPrice,
			"our_price":      retail,
			"retail_price":   retail,
			"supplier":       sourceLabel,
			"source_url":     sourceURL,
			"observed_at":    timeOrNil(observedAt),
			"updated_at":     timeOrNil(observedAt),
			"valid_until":    timeOrNil(validUntil),
		})
	}
	if err := rows.Err(); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	// Python-эталон и parser.html ждут голый массив, без обёртки
	sendJSON(w, http.StatusOK, items)
}

// ── GET /api/parser/sources — catalog.supplier_sources ────────

func handleParserSupplierSources(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	rows, err := db.Pool.Query(ctx, `
		SELECT s.id, s.source_type, s.external_key, s.label, s.enabled,
		       s.approved_by, s.approved_at, s.created_at,
		       (SELECT MAX(sm.posted_at) FROM catalog.source_messages sm WHERE sm.source_id = s.id),
		       (SELECT COUNT(*) FROM catalog.source_messages sm WHERE sm.source_id = s.id)
		FROM catalog.supplier_sources s
		ORDER BY s.id`)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer rows.Close()

	sources := []map[string]interface{}{}
	for rows.Next() {
		var (
			id                              int64
			sourceType, externalKey, label  string
			enabled                         bool
			approvedBy                      *string
			approvedAt, createdAt, lastSeen *time.Time
			messagesCount                   int64
		)
		if err := rows.Scan(&id, &sourceType, &externalKey, &label, &enabled,
			&approvedBy, &approvedAt, &createdAt, &lastSeen, &messagesCount); err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		src := map[string]interface{}{
			"id": id, "label": label, "enabled": enabled,
			"source_type": sourceType, "external_key": externalKey,
			// Совместимость с parser.html (жидёт chat_id/chat_title/is_active)
			"is_active": enabled, "chat_title": label,
			"approved":       approvedAt != nil,
			"approved_at":    timeOrNil(approvedAt),
			"created_at":     timeOrNil(createdAt),
			"last_seen_at":   timeOrNil(lastSeen),
			"messages_count": messagesCount,
		}
		// У telegram-источников external_key — это chat_id (так пишет go-ingest)
		if sourceType == "telegram" {
			if chatID, err := strconv.ParseInt(externalKey, 10, 64); err == nil {
				src["chat_id"] = chatID
			}
		}
		sources = append(sources, src)
	}
	if err := rows.Err(); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendJSON(w, http.StatusOK, sources) // голый массив, как Python
}

// ── POST /api/parser/sources — добавить источник ──────────────

func handleParserSourceCreate(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	var req struct {
		ChatID      *int64  `json:"chat_id"`
		ChatTitle   *string `json:"chat_title"`
		Label       *string `json:"label"`
		ExternalKey *string `json:"external_key"`
		SourceType  *string `json:"source_type"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		sendError(w, http.StatusBadRequest, "Invalid request")
		return
	}

	sourceType := "telegram"
	if req.SourceType != nil && *req.SourceType != "" {
		sourceType = strings.TrimSpace(*req.SourceType)
	}
	if sourceType != "telegram" && sourceType != "excel" && sourceType != "manual" {
		sendError(w, http.StatusBadRequest, "source_type must be telegram|excel|manual")
		return
	}

	label := strings.TrimSpace(deref(req.Label, deref(req.ChatTitle, "")))
	if label == "" {
		sendError(w, http.StatusBadRequest, "label (chat_title) required")
		return
	}

	externalKey := strings.TrimSpace(deref(req.ExternalKey, ""))
	if externalKey == "" && req.ChatID != nil {
		externalKey = strconv.FormatInt(*req.ChatID, 10)
	}
	if externalKey == "" && sourceType == "telegram" {
		sendError(w, http.StatusBadRequest, "chat_id required for telegram source")
		return
	}
	if externalKey == "" {
		externalKey = label // excel/manual: уникальный ключ не задан — берём название
	}

	var id int64
	err := db.Pool.QueryRow(ctx, `
		INSERT INTO catalog.supplier_sources
		    (source_type, external_key, label, created_by, approved_by, approved_at, enabled)
		VALUES ($1, $2, $3, 'panel', 'panel', now(), true)
		ON CONFLICT (source_type, external_key)
		DO UPDATE SET label = EXCLUDED.label
		RETURNING id`,
		sourceType, externalKey, label).Scan(&id)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendJSON(w, http.StatusOK, map[string]interface{}{"ok": true, "id": id})
}

// ── PATCH|POST /api/parser/sources/{id} — вкл/выкл, переименовать ──

func handleParserSourceUpdate(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	id, ok := pathID(r, "id")
	if !ok {
		sendError(w, http.StatusBadRequest, "Bad source id")
		return
	}

	var req struct {
		Label      *string `json:"label"`
		ChatTitle  *string `json:"chat_title"` // алиас из parser.html
		Enabled    *bool   `json:"enabled"`
		IsActive   *bool   `json:"is_active"` // алиас из parser.html
		SourceType *string `json:"source_type"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		sendError(w, http.StatusBadRequest, "Invalid request")
		return
	}

	label := req.Label
	if label == nil {
		label = req.ChatTitle
	}
	if label != nil {
		v := strings.TrimSpace(*label)
		if v == "" {
			sendError(w, http.StatusBadRequest, "label must not be empty")
			return
		}
		label = &v
	}
	enabled := req.Enabled
	if enabled == nil {
		enabled = req.IsActive
	}
	sourceType := req.SourceType
	if sourceType != nil {
		v := strings.TrimSpace(*sourceType)
		if v != "telegram" && v != "excel" && v != "manual" {
			sendError(w, http.StatusBadRequest, "source_type must be telegram|excel|manual")
			return
		}
		sourceType = &v
	}

	// Включать можно только одобренный источник (CHECK в схеме): первое
	// включение из панели проставляет approved_by/approved_at.
	var (
		outID       int64
		outLabel    string
		outEnabled  bool
		outApproved bool
	)
	err := db.Pool.QueryRow(ctx, `
		UPDATE catalog.supplier_sources SET
		    label       = COALESCE($2, label),
		    source_type = COALESCE($3, source_type),
		    enabled     = COALESCE($4, enabled),
		    approved_by = CASE WHEN COALESCE($4, enabled) AND approved_by IS NULL
		                       THEN 'panel' ELSE approved_by END,
		    approved_at = CASE WHEN COALESCE($4, enabled) AND approved_at IS NULL
		                       THEN now() ELSE approved_at END
		WHERE id = $1
		RETURNING id, label, enabled, (approved_at IS NOT NULL)`,
		id, label, sourceType, enabled).Scan(&outID, &outLabel, &outEnabled, &outApproved)
	if errors.Is(err, pgx.ErrNoRows) {
		sendError(w, http.StatusNotFound, "source not found")
		return
	}
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendJSON(w, http.StatusOK, map[string]interface{}{
		"ok": true, "id": outID, "label": outLabel, "enabled": outEnabled, "approved": outApproved,
	})
}

// ── DELETE /api/parser/sources/{id} — источник вместе с данными ──

func handleParserSourceDelete(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	id, ok := pathID(r, "id")
	if !ok {
		sendError(w, http.StatusBadRequest, "Bad source id")
		return
	}

	tx, err := db.Pool.Begin(ctx)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer tx.Rollback(ctx)

	var exists bool
	if err := tx.QueryRow(ctx, `SELECT EXISTS(SELECT 1 FROM catalog.supplier_sources WHERE id = $1)`, id).Scan(&exists); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	if !exists {
		sendError(w, http.StatusNotFound, "source not found")
		return
	}

	// Цепочка FK: offer_events → offers → source_messages → supplier_sources
	for _, q := range []string{
		`DELETE FROM catalog.offer_events WHERE offer_id IN (
		     SELECT o.id FROM catalog.offers o
		     JOIN catalog.source_messages sm ON sm.id = o.message_id
		     WHERE sm.source_id = $1)`,
		`DELETE FROM catalog.offers WHERE message_id IN (
		     SELECT id FROM catalog.source_messages WHERE source_id = $1)`,
		`DELETE FROM catalog.source_messages WHERE source_id = $1`,
		`DELETE FROM catalog.supplier_sources WHERE id = $1`,
	} {
		if _, err := tx.Exec(ctx, q, id); err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
	}
	if err := tx.Commit(ctx); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendJSON(w, http.StatusOK, map[string]interface{}{"ok": true})
}

// ── POST /api/parser/sources/bulk_toggle — массово вкл/выкл ──

func handleParserSourcesBulkToggle(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	var req struct {
		ActiveIDs []int64 `json:"active_ids"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		sendError(w, http.StatusBadRequest, "Invalid request")
		return
	}
	if req.ActiveIDs == nil {
		req.ActiveIDs = []int64{}
	}

	_, err := db.Pool.Exec(ctx, `
		UPDATE catalog.supplier_sources s SET
		    enabled     = s.id = ANY($1::bigint[]),
		    approved_by = CASE WHEN s.id = ANY($1::bigint[]) AND s.approved_by IS NULL
		                       THEN 'panel' ELSE s.approved_by END,
		    approved_at = CASE WHEN s.id = ANY($1::bigint[]) AND s.approved_at IS NULL
		                       THEN now() ELSE s.approved_at END`,
		req.ActiveIDs)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	// parser.html проверяет status=='ok' || ok — отдаём и то и другое
	sendJSON(w, http.StatusOK, map[string]interface{}{"ok": true, "status": "ok"})
}

// ── GET /api/parser/markup — правила наценки ──────────────────

func markupRuleRows(ctx context.Context) ([]map[string]interface{}, error) {
	rows, err := db.Pool.Query(ctx, `
		SELECT id, category_slug, brand, model_name,
		       percent::float8, round_to, active, updated_at
		FROM catalog.markup_rules
		ORDER BY id`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	rules := []map[string]interface{}{}
	for rows.Next() {
		var (
			id           int64
			categorySlug *string
			brand        *string
			modelName    *string
			percent      float64
			roundTo      int64
			active       bool
			updatedAt    time.Time
		)
		if err := rows.Scan(&id, &categorySlug, &brand, &modelName, &percent, &roundTo, &active, &updatedAt); err != nil {
			return nil, err
		}
		rules = append(rules, map[string]interface{}{
			"id":            id,
			"category_slug": categorySlug,
			"brand":         brand,
			"model_name":    modelName,
			"percent":       percent,
			"round_to":      roundTo,
			"active":        active,
			"updated_at":    updatedAt.Format(time.RFC3339),
		})
	}
	return rules, rows.Err()
}

func handleParserMarkupList(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	rules, err := markupRuleRows(ctx)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendJSON(w, http.StatusOK, rules) // голый массив, как Python
}

// ── POST /api/parser/markup — сохранить правило ───────────────

func handleParserMarkupSave(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	var req struct {
		ID           *int64   `json:"id"`
		CategorySlug *string  `json:"category_slug"`
		Brand        *string  `json:"brand"`
		ModelName    *string  `json:"model_name"`
		Percent      *float64 `json:"percent"`
		RoundTo      *int64   `json:"round_to"`
		Active       *bool    `json:"active"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		sendError(w, http.StatusBadRequest, "Invalid request")
		return
	}
	if req.CategorySlug != nil {
		req.CategorySlug = nilIfEmpty(*req.CategorySlug)
	}
	if req.Brand != nil {
		req.Brand = nilIfEmpty(*req.Brand)
	}
	if req.ModelName != nil {
		req.ModelName = nilIfEmpty(*req.ModelName)
	}
	if req.Percent != nil && (*req.Percent < 0 || *req.Percent >= 1000) {
		sendError(w, http.StatusBadRequest, "percent must be in [0, 1000)")
		return
	}
	if req.RoundTo != nil && *req.RoundTo < 0 {
		sendError(w, http.StatusBadRequest, "round_to must be >= 0")
		return
	}

	var id int64
	if req.ID != nil && *req.ID > 0 {
		err := db.Pool.QueryRow(ctx, `
			UPDATE catalog.markup_rules SET
			    category_slug = COALESCE($2, category_slug),
			    brand         = COALESCE($3, brand),
			    model_name    = COALESCE($4, model_name),
			    percent       = COALESCE($5, percent),
			    round_to      = COALESCE($6, round_to),
			    active        = COALESCE($7, active),
			    updated_at    = now()
			WHERE id = $1
			RETURNING id`,
			*req.ID, req.CategorySlug, req.Brand, req.ModelName, req.Percent, req.RoundTo, req.Active).Scan(&id)
		if errors.Is(err, pgx.ErrNoRows) {
			sendError(w, http.StatusNotFound, "rule not found")
			return
		}
		if err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
	} else {
		percent := 15.0
		if req.Percent != nil {
			percent = *req.Percent
		}
		roundTo := int64(100)
		if req.RoundTo != nil {
			roundTo = *req.RoundTo
		}
		active := true
		if req.Active != nil {
			active = *req.Active
		}
		err := db.Pool.QueryRow(ctx, `
			INSERT INTO catalog.markup_rules
			    (category_slug, brand, model_name, percent, round_to, active)
			VALUES ($1, $2, $3, $4, $5, $6)
			RETURNING id`,
			req.CategorySlug, req.Brand, req.ModelName, percent, roundTo, active).Scan(&id)
		if err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
	}
	sendJSON(w, http.StatusOK, map[string]interface{}{"ok": true, "id": id})
}

func handleParserMarkupDelete(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	id, ok := pathID(r, "rule_id")
	if !ok {
		sendError(w, http.StatusBadRequest, "Bad rule id")
		return
	}
	tag, err := db.Pool.Exec(ctx, `DELETE FROM catalog.markup_rules WHERE id = $1`, id)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendJSON(w, http.StatusOK, map[string]interface{}{"ok": tag.RowsAffected() > 0})
}

func handleParserMarkupClear(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	if _, err := db.Pool.Exec(ctx, `DELETE FROM catalog.markup_rules`); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendJSON(w, http.StatusOK, map[string]interface{}{"ok": true})
}

// ── /api/parser/rounding — округление, та же таблица markup_rules ──

func handleParserRoundingList(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	rules, err := markupRuleRows(ctx)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendJSON(w, http.StatusOK, rules) // голый массив, как Python
}

func handleParserRoundingSave(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	var req struct {
		ID           *int64   `json:"id"`
		RoundTo      *int64   `json:"round_to"`
		CategorySlug *string  `json:"category_slug"`
		Brand        *string  `json:"brand"`
		ModelName    *string  `json:"model_name"`
		Percent      *float64 `json:"percent"`
		Active       *bool    `json:"active"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		sendError(w, http.StatusBadRequest, "Invalid request")
		return
	}
	if req.RoundTo != nil && *req.RoundTo < 0 {
		sendError(w, http.StatusBadRequest, "round_to must be >= 0")
		return
	}
	if req.CategorySlug != nil {
		req.CategorySlug = nilIfEmpty(*req.CategorySlug)
	}
	if req.Brand != nil {
		req.Brand = nilIfEmpty(*req.Brand)
	}
	if req.ModelName != nil {
		req.ModelName = nilIfEmpty(*req.ModelName)
	}

	var id int64
	if req.ID != nil && *req.ID > 0 {
		err := db.Pool.QueryRow(ctx, `
			UPDATE catalog.markup_rules SET
			    round_to      = COALESCE($2, round_to),
			    category_slug = COALESCE($3, category_slug),
			    brand         = COALESCE($4, brand),
			    model_name    = COALESCE($5, model_name),
			    percent       = COALESCE($6, percent),
			    active        = COALESCE($7, active),
			    updated_at    = now()
			WHERE id = $1
			RETURNING id`,
			*req.ID, req.RoundTo, req.CategorySlug, req.Brand, req.ModelName, req.Percent, req.Active).Scan(&id)
		if errors.Is(err, pgx.ErrNoRows) {
			sendError(w, http.StatusNotFound, "rule not found")
			return
		}
		if err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
	} else {
		roundTo := int64(100)
		if req.RoundTo != nil {
			roundTo = *req.RoundTo
		}
		percent := 15.0 // percent NOT NULL и без DEFAULT в схеме — берём базовый
		if req.Percent != nil {
			percent = *req.Percent
		}
		err := db.Pool.QueryRow(ctx, `
			INSERT INTO catalog.markup_rules (percent, round_to)
			VALUES ($1, $2)
			RETURNING id`, percent, roundTo).Scan(&id)
		if err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
	}
	sendJSON(w, http.StatusOK, map[string]interface{}{"ok": true, "id": id})
}

func handleParserRoundingDelete(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	id, ok := pathID(r, "id")
	if !ok {
		sendError(w, http.StatusBadRequest, "Bad rule id")
		return
	}
	tag, err := db.Pool.Exec(ctx, `DELETE FROM catalog.markup_rules WHERE id = $1`, id)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendJSON(w, http.StatusOK, map[string]interface{}{"ok": tag.RowsAffected() > 0})
}

// ── POST /api/parser/refresh — каталог перечитает служба парсера ──

func handleParserRefreshNoop(w http.ResponseWriter, r *http.Request) {
	// Реальный парсер (sellbuy-parser) — отдельная служба: она сама подхватывает
	// данные из ingest.raw_messages. Ничего не пересоздаём, только отчитываемся.
	sendJSON(w, http.StatusOK, map[string]string{"status": "ok"})
}

// ── GET /api/parser/export/ и /api/parser/export/markup — CSV ──

func handleParserExportCSV(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	etype := strings.Trim(strings.TrimPrefix(r.URL.Path, "/api/parser/export"), "/")
	switch etype {
	case "", "master":
		etype = "master"
	case "tilda", "avito", "markup":
	default:
		sendError(w, http.StatusNotFound, "unknown export type")
		return
	}

	rows, err := db.Pool.Query(ctx, `
		SELECT v.canonical_key, m.brand, m.name, v.display_name, c.name,
		       co.supplier_price_rub, co.retail_price_rub, co.source_label, co.observed_at
		FROM catalog.current_offers co
		JOIN catalog.variants v ON v.id = co.variant_id
		JOIN catalog.models m   ON m.id = v.model_id
		JOIN catalog.categories c ON c.id = m.category_id
		ORDER BY m.brand, v.display_name`)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer rows.Close()

	// Колонки — как в Python-эталоне (_sync_write_sheets), раздел ';'
	var header []string
	switch etype {
	case "master":
		header = []string{"Артикул", "Бренд", "Товар", "Регион", "Категория", "Входная цена", "Поставщик", "Дата изменения"}
	case "markup":
		header = []string{"Раздел", "Бренд", "Позиция", "Товар", "Входная цена", "Наша цена"}
	default: // tilda / avito
		header = []string{"Артикул", "Бренд", "Товар", "Категория", "Наша цена"}
	}

	w.Header().Set("Content-Type", "text/csv; charset=utf-8")
	w.Header().Set("Content-Disposition",
		fmt.Sprintf("attachment; filename=\"sellbuy_price_%s_%s.csv\"", etype, time.Now().Format("20060102")))
	io.WriteString(w, "\uFEFF") // BOM: Excel иначе путает кириллицу

	cw := csv.NewWriter(w)
	cw.Comma = ';'
	cw.UseCRLF = true
	cw.Write(header)

	for rows.Next() {
		var (
			canonicalKey, brand, modelName, displayName, catName, sourceLabel string
			supplierPrice, retail                                             int64
			observedAt                                                        *time.Time
		)
		if err := rows.Scan(&canonicalKey, &brand, &modelName, &displayName, &catName,
			&supplierPrice, &retail, &sourceLabel, &observedAt); err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		date := ""
		if observedAt != nil {
			date = observedAt.Format("02.01.2006 15:04")
		}
		var rec []string
		switch etype {
		case "master":
			rec = []string{canonicalKey, brand, displayName, "" /* Регион: аналога flags нет */, catName,
				strconv.FormatInt(supplierPrice, 10), sourceLabel, date}
		case "markup":
			rec = []string{catName, brand, modelName, displayName,
				strconv.FormatInt(supplierPrice, 10), strconv.FormatInt(retail, 10)}
		default:
			rec = []string{canonicalKey, brand, displayName, catName, strconv.FormatInt(retail, 10)}
		}
		cw.Write(rec)
	}
	if err := rows.Err(); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	cw.Flush()
}

// ── GET /api/parser/monitor — состояние конвейера ─────────────

func handleParserMonitorState(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	var (
		offersTotal, offersActive, sourcesTotal, sourcesEnabled int64
		lastOfferAt, lastMessageAt                              *time.Time
	)
	if err := db.Pool.QueryRow(ctx, `
		SELECT (SELECT COUNT(*) FROM catalog.offers),
		       (SELECT COUNT(*) FROM catalog.current_offers),
		       (SELECT COUNT(*) FROM catalog.supplier_sources),
		       (SELECT COUNT(*) FROM catalog.supplier_sources WHERE enabled),
		       (SELECT MAX(observed_at) FROM catalog.offers),
		       (SELECT MAX(received_at) FROM catalog.source_messages)`).
		Scan(&offersTotal, &offersActive, &sourcesTotal, &sourcesEnabled, &lastOfferAt, &lastMessageAt); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}

	rows, err := db.Pool.Query(ctx, `
		SELECT sm.id, sm.source_id, s.label, sm.external_id, sm.source_url,
		       sm.posted_at, sm.received_at,
		       (SELECT COUNT(*) FROM catalog.offers o WHERE o.message_id = sm.id)
		FROM catalog.source_messages sm
		JOIN catalog.supplier_sources s ON s.id = sm.source_id
		ORDER BY sm.received_at DESC
		LIMIT 20`)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer rows.Close()

	messages := []map[string]interface{}{}
	for rows.Next() {
		var (
			msgID, sourceID, offerCount int64
			label, externalID           string
			sourceURL                   *string
			postedAt, receivedAt        *time.Time
		)
		if err := rows.Scan(&msgID, &sourceID, &label, &externalID, &sourceURL,
			&postedAt, &receivedAt, &offerCount); err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		messages = append(messages, map[string]interface{}{
			"id": msgID, "source_id": sourceID, "source_label": label,
			"external_id": externalID, "source_url": sourceURL,
			"posted_at": timeOrNil(postedAt), "received_at": timeOrNil(receivedAt),
			"offers": offerCount,
		})
	}
	if err := rows.Err(); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}

	sendJSON(w, http.StatusOK, map[string]interface{}{
		"offers_total":    offersTotal,
		"offers_active":   offersActive,
		"sources_total":   sourcesTotal,
		"sources_enabled": sourcesEnabled,
		"last_offer_at":   timeOrNil(lastOfferAt),   // время парсера: последний размеченный прайс
		"last_message_at": timeOrNil(lastMessageAt), // последнее сообщение-источник
		"recent_messages": messages,
	})
}

// ── GET /api/parser/links/ — offers → source_messages ─────────

func handleParserMessageLinks(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	limit := 500
	if l := r.URL.Query().Get("limit"); l != "" {
		if n, err := strconv.Atoi(l); err == nil && n > 0 {
			limit = n
		}
	}

	rows, err := db.Pool.Query(ctx, `
		SELECT co.id, co.variant_id, v.canonical_key, v.display_name,
		       m.brand, m.name, c.name,
		       co.supplier_price_rub, co.retail_price_rub,
		       co.observed_at, co.valid_until, co.source_url, co.source_label,
		       sm.id, sm.external_id, sm.posted_at, sm.source_id
		FROM catalog.current_offers co
		JOIN catalog.offers o    ON o.id = co.id
		JOIN catalog.source_messages sm ON sm.id = o.message_id
		JOIN catalog.supplier_sources s ON s.id = sm.source_id
		JOIN catalog.variants v  ON v.id = co.variant_id
		JOIN catalog.models m    ON m.id = v.model_id
		JOIN catalog.categories c ON c.id = m.category_id
		ORDER BY co.observed_at DESC
		LIMIT $1`, limit)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer rows.Close()

	links := []map[string]interface{}{}
	for rows.Next() {
		var (
			offerID, variantID, sourceID, messageID      int64
			canonicalKey, displayName, brand, model, cat string
			externalID, sourceLabel                      string
			supplierPrice, retail                        int64
			sourceURL                                    *string
			observedAt, validUntil, postedAt             *time.Time
		)
		if err := rows.Scan(&offerID, &variantID, &canonicalKey, &displayName,
			&brand, &model, &cat,
			&supplierPrice, &retail,
			&observedAt, &validUntil, &sourceURL, &sourceLabel,
			&messageID, &externalID, &postedAt, &sourceID); err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		links = append(links, map[string]interface{}{
			"offer_id": offerID, "variant_id": variantID,
			"canonical_key": canonicalKey, "display_name": displayName,
			"brand": brand, "model": model, "category": cat,
			"supplier_price": supplierPrice, "retail_price": retail,
			"observed_at": timeOrNil(observedAt), "valid_until": timeOrNil(validUntil),
			"source_url": sourceURL, "source_label": sourceLabel,
			"message_id": messageID, "external_id": externalID,
			"posted_at": timeOrNil(postedAt), "source_id": sourceID,
		})
	}
	if err := rows.Err(); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendJSON(w, http.StatusOK, links) // голый массив, как Python
}

// ── GET /api/parser/stats — счётчики для шапки parser.html ────

func handleParserStatsShort(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	var totalItems, sourcesCount int64
	var lastUpdate *time.Time
	if err := db.Pool.QueryRow(ctx, `
		SELECT (SELECT COUNT(*) FROM catalog.current_offers),
		       (SELECT COUNT(*) FROM catalog.supplier_sources WHERE enabled),
		       (SELECT MAX(observed_at) FROM catalog.offers)`).
		Scan(&totalItems, &sourcesCount, &lastUpdate); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	last := ""
	if lastUpdate != nil {
		last = lastUpdate.Format("02.01.2006 15:04") // формат Python-эталона
	}
	sendJSON(w, http.StatusOK, map[string]interface{}{
		"total_items": totalItems, "sources_count": sourcesCount, "last_update": last,
	})
}

// ── GET /api/price — текущий прайс ключ → розница ─────────────

func handlePriceDict(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := parserCtx(r)
	defer cancel()

	rows, err := db.Pool.Query(ctx, `
		SELECT v.canonical_key, MIN(co.retail_price_rub)
		FROM catalog.current_offers co
		JOIN catalog.variants v ON v.id = co.variant_id
		GROUP BY v.canonical_key`)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	defer rows.Close()

	prices := map[string]int64{}
	for rows.Next() {
		var key string
		var price int64
		if err := rows.Scan(&key, &price); err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		prices[key] = price
	}
	if err := rows.Err(); err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendJSON(w, http.StatusOK, prices)
}

// deref возвращает значение указателя или запасной вариант.
func deref[T any](p *T, fallback T) T {
	if p == nil {
		return fallback
	}
	return *p
}

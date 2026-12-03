package main

import (
	"encoding/json"
	"net/http"
	"strconv"
	"strings"
	"time"
)

// registerRadarPages — разделы «Радар», «Запросы», «Аналитика» из PostgreSQL.
func registerRadarPages(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/analytics/velocity", handleVelocity)
	mux.HandleFunc("GET /api/analytics/demand/paged", handleDemandPaged)
	mux.HandleFunc("GET /api/analytics/bot", handleAnalyticsBot)
	// Паттерны без метода: внутри проверяем, иначе конфликт со старыми
	// маршрутом /api/radar/save из api_full.go (правила ServeMux).
	mux.HandleFunc("/api/radar", handleRadarFeedGuarded)
	mux.HandleFunc("/api/radar/{$}", handleRadarFeedGuarded)
	mux.HandleFunc("/api/radar/{uid}", handleRadarSettings)
	mux.HandleFunc("/api/pricelist/{uid}", handlePricelistUser)
	mux.HandleFunc("/api/requests/catalog", handleRequestsCatalog)
	mux.HandleFunc("/api/requests/history/{uid}", handleRequestsHistory)
	mux.HandleFunc("/api/radar/presets/{$}", handleRadarPresetsListGuarded)
	mux.HandleFunc("/api/radar/presets/{uid}", handleRadarPresetsByUserGuarded)
	mux.HandleFunc("/api/radar/presets/save", handleRadarPresetSaveGuarded)
	mux.HandleFunc("GET /api/requests/saved/", handleRequestsSavedV2)
	mux.HandleFunc("POST /api/requests/send", handleRequestsSendV2)
	mux.HandleFunc("GET /api/chats", handleChats)
}

// handleVelocity — динамика спроса/предложения по московским дням.
func handleVelocity(w http.ResponseWriter, r *http.Request) {
	days := clampDays(r.URL.Query().Get("days"))
	rows, err := db.Pool.Query(r.Context(), `
		SELECT to_char((created_at AT TIME ZONE 'Europe/Moscow')::date, 'YYYY-MM-DD') AS day,
		       msg_type, COUNT(*)
		FROM public.listings
		WHERE created_at > now() - make_interval(days => $1)
		      AND msg_type IN ('wtb','wts') AND NOT is_spam
		GROUP BY 1, 2 ORDER BY 1`, days)
	if err != nil {
		sendError(w, http.StatusInternalServerError, err.Error())
		return
	}
	defer rows.Close()
	type point struct {
		Date string `json:"date"`
		WTB  int    `json:"wtb"`
		WTS  int    `json:"wts"`
	}
	byDate := map[string]*point{}
	var order []string
	for rows.Next() {
		var day, mt string
		var n int
		if err := rows.Scan(&day, &mt, &n); err != nil {
			sendError(w, http.StatusInternalServerError, err.Error())
			return
		}
		p, ok := byDate[day]
		if !ok {
			p = &point{Date: day}
			byDate[day] = p
			order = append(order, day)
		}
		if mt == "wtb" {
			p.WTB = n
		} else {
			p.WTS = n
		}
	}
	out := make([]point, 0, len(order))
	for _, d := range order {
		out = append(out, *byDate[d])
	}
	sendJSON(w, http.StatusOK, out)
}

// handleDemandPaged — таблица спроса с пагинацией и поиском.
func handleDemandPaged(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query()
	days := clampDays(q.Get("days"))
	page, _ := strconv.Atoi(q.Get("page"))
	if page < 1 {
		page = 1
	}
	search := strings.TrimSpace(q.Get("q"))
	const per = 50
	where := `WHERE created_at > now() - make_interval(days => $1) AND msg_type IN ('wtb','wts') AND NOT is_spam`
	args := []any{days}
	if search != "" {
		args = append(args, "%"+search+"%")
		where += ` AND (raw_text ILIKE $2 OR brand ILIKE $2 OR model ILIKE $2)`
	}
	var total int
	if err := db.Pool.QueryRow(r.Context(),
		`SELECT COUNT(*) FROM public.listings `+where, args...).Scan(&total); err != nil {
		sendError(w, http.StatusInternalServerError, err.Error())
		return
	}
	args = append(args, per, (page-1)*per)
	rows, err := db.Pool.Query(r.Context(), `
		SELECT id, chat_id, message_id, msg_type, COALESCE(brand,''), COALESCE(model,''),
		       COALESCE(raw_text,''), created_at
		FROM public.listings `+where+`
		ORDER BY created_at DESC LIMIT $`+strconv.Itoa(len(args)-1)+` OFFSET $`+strconv.Itoa(len(args)),
		args...)
	if err != nil {
		sendError(w, http.StatusInternalServerError, err.Error())
		return
	}
	defer rows.Close()
	type row struct {
		ID        int64  `json:"id"`
		ChatID    int64  `json:"chat_id"`
		MessageID int64  `json:"message_id"`
		Type      string `json:"msg_type"`
		Brand     string `json:"brand"`
		Model     string `json:"model"`
		Text      string `json:"text"`
		CreatedAt string `json:"created_at"`
	}
	items := []row{}
	for rows.Next() {
		var it row
		var at time.Time
		if err := rows.Scan(&it.ID, &it.ChatID, &it.MessageID, &it.Type, &it.Brand,
			&it.Model, &it.Text, &at); err != nil {
			sendError(w, http.StatusInternalServerError, err.Error())
			return
		}
		it.CreatedAt = at.Format("2006-01-02 15:04")
		items = append(items, it)
	}
	sendJSON(w, http.StatusOK, map[string]any{
		"items": items, "total": total, "page": page, "per_page": per,
		"pages": (total + per - 1) / per,
	})
}

func handleAnalyticsBot(w http.ResponseWriter, r *http.Request) {
	var users, today, wtb int
	db.Pool.QueryRow(r.Context(), `SELECT COUNT(*) FROM public.users`).Scan(&users)
	db.Pool.QueryRow(r.Context(), `
		SELECT COUNT(*) FROM public.listings
		WHERE created_at > now() - make_interval(hours => 24)`).Scan(&today)
	db.Pool.QueryRow(r.Context(), `
		SELECT COUNT(*) FROM public.listings
		WHERE created_at > now() - make_interval(hours => 24) AND msg_type = 'wtb'`).Scan(&wtb)
	sendJSON(w, http.StatusOK, map[string]any{
		"users": users, "listings_24h": today, "demand_24h": wtb,
	})
}

// handleRadarFeed — лента «куплю» с фильтрами пресета.
func handleRadarFeed(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query()
	days := clampDays(q.Get("days"))
	where := `WHERE created_at > now() - make_interval(days => $1) AND msg_type = 'wtb' AND NOT is_spam`
	args := []any{days}
	if kw := strings.TrimSpace(q.Get("keyword")); kw != "" {
		args = append(args, "%"+kw+"%")
		where += ` AND raw_text ILIKE $` + strconv.Itoa(len(args))
	}
	limit := 100
	if n, err := strconv.Atoi(q.Get("limit")); err == nil && n > 0 && n <= 500 {
		limit = n
	}
	args = append(args, limit)
	rows, err := db.Pool.Query(r.Context(), `
		SELECT id, chat_id, message_id, COALESCE(raw_text,''), created_at
		FROM public.listings `+where+`
		ORDER BY created_at DESC LIMIT $`+strconv.Itoa(len(args)), args...)
	if err != nil {
		sendError(w, http.StatusInternalServerError, err.Error())
		return
	}
	defer rows.Close()
	type item struct {
		ID        int64  `json:"id"`
		ChatID    int64  `json:"chat_id"`
		MessageID int64  `json:"message_id"`
		Text      string `json:"text"`
		CreatedAt string `json:"created_at"`
		Link      string `json:"link"`
	}
	items := []item{}
	for rows.Next() {
		var it item
		var at time.Time
		if err := rows.Scan(&it.ID, &it.ChatID, &it.MessageID, &it.Text, &at); err != nil {
			sendError(w, http.StatusInternalServerError, err.Error())
			return
		}
		it.CreatedAt = at.Format("2006-01-02 15:04")
		it.Link = "https://t.me/c/" + strconv.FormatInt(-it.ChatID-1000000000000, 10) + "/" + strconv.FormatInt(it.MessageID, 10)
		items = append(items, it)
	}
	sendJSON(w, http.StatusOK, items)
}

func handleRadarPresetsList(w http.ResponseWriter, r *http.Request) {
	uid := authenticatedUserID(r)
	if uid <= 0 {
		sendError(w, http.StatusForbidden, "forbidden")
		return
	}
	rows, err := db.Pool.Query(r.Context(), `
		SELECT id, user_id, name, COALESCE(data,'{}'::jsonb)::text
		FROM public.radar_filter_presets WHERE user_id=$1 ORDER BY id DESC`, uid)
	if err != nil {
		sendError(w, http.StatusInternalServerError, err.Error())
		return
	}
	defer rows.Close()
	type preset struct {
		ID     int64           `json:"id"`
		UserID int64           `json:"user_id"`
		Name   string          `json:"name"`
		Data   json.RawMessage `json:"data"`
	}
	out := []preset{}
	for rows.Next() {
		var p preset
		var f string
		if err := rows.Scan(&p.ID, &p.UserID, &p.Name, &f); err != nil {
			sendError(w, http.StatusInternalServerError, err.Error())
			return
		}
		p.Data = json.RawMessage(f)
		out = append(out, p)
	}
	if err := rows.Err(); err != nil {
		sendError(w, http.StatusInternalServerError, "failed to read presets")
		return
	}
	sendJSON(w, http.StatusOK, out)
}

// handleRadarPresetsByUser — пресеты пользователя: фронт зовёт /api/radar/presets/<user_id>.
func handleRadarPresetsByUser(w http.ResponseWriter, r *http.Request) {
	uid, err := strconv.ParseInt(r.PathValue("uid"), 10, 64)
	if err != nil || uid <= 0 {
		sendError(w, http.StatusBadRequest, "bad uid")
		return
	}
	if authenticatedUserID(r) != uid {
		sendError(w, http.StatusForbidden, "forbidden")
		return
	}
	rows, err := db.Pool.Query(r.Context(), `
		SELECT id, name, COALESCE(data,'{}'::jsonb)::text
		FROM public.radar_filter_presets WHERE user_id=$1 ORDER BY id DESC`, uid)
	if err != nil {
		sendError(w, http.StatusInternalServerError, err.Error())
		return
	}
	defer rows.Close()
	type preset struct {
		ID   int64           `json:"id"`
		Name string          `json:"name"`
		Data json.RawMessage `json:"data"`
	}
	out := []preset{}
	for rows.Next() {
		var p preset
		var f string
		if err := rows.Scan(&p.ID, &p.Name, &f); err != nil {
			sendError(w, http.StatusInternalServerError, err.Error())
			return
		}
		p.Data = json.RawMessage(f)
		out = append(out, p)
	}
	if err := rows.Err(); err != nil {
		sendError(w, http.StatusInternalServerError, "failed to read presets")
		return
	}
	sendJSON(w, http.StatusOK, out)
}

func handleRadarPresetSave(w http.ResponseWriter, r *http.Request) {
	body, err := decodeRadarBody(w, r)
	if err != nil {
		sendError(w, http.StatusBadRequest, "invalid JSON")
		return
	}
	uid, err := radarUserID(body)
	if err != nil {
		sendError(w, http.StatusBadRequest, "invalid user_id")
		return
	}
	if authenticatedUserID(r) != uid {
		sendError(w, http.StatusForbidden, "forbidden")
		return
	}
	var name string
	if err := json.Unmarshal(body["name"], &name); err != nil || strings.TrimSpace(name) == "" || len(name) > 100 {
		sendError(w, http.StatusBadRequest, "invalid name")
		return
	}
	name = strings.TrimSpace(name)
	var existingID int64
	if raw, ok := body["id"]; ok {
		if err := json.Unmarshal(raw, &existingID); err != nil || existingID <= 0 {
			sendError(w, http.StatusBadRequest, "invalid id")
			return
		}
	}
	delete(body, "user_id")
	delete(body, "name")
	delete(body, "id")
	data, err := json.Marshal(body)
	if err != nil {
		sendError(w, http.StatusBadRequest, "invalid data")
		return
	}
	var id int64
	if existingID > 0 {
		tag, err := db.Pool.Exec(r.Context(),
			`UPDATE public.radar_filter_presets SET name=$3, data=$4::jsonb, updated_at=now()
			 WHERE id=$1 AND user_id=$2`, existingID, uid, name, string(data))
		if err != nil {
			sendError(w, http.StatusInternalServerError, "failed to save preset")
			return
		}
		if tag.RowsAffected() == 0 {
			sendError(w, http.StatusNotFound, "preset not found")
			return
		}
		id = existingID
	} else {
		if _, err := db.Pool.Exec(r.Context(),
			`INSERT INTO public.users (user_id) VALUES ($1) ON CONFLICT DO NOTHING`, uid); err != nil {
			sendError(w, http.StatusInternalServerError, "failed to save preset")
			return
		}
		if err := db.Pool.QueryRow(r.Context(), `
			INSERT INTO public.radar_filter_presets (user_id, name, data)
			VALUES ($1,$2,$3::jsonb) RETURNING id`,
			uid, name, string(data)).Scan(&id); err != nil {
			sendError(w, http.StatusInternalServerError, "failed to save preset")
			return
		}
	}
	sendOK(w, map[string]any{"ok": true, "id": id})
}

func handleRadarPresetDelete(w http.ResponseWriter, r *http.Request) {
	id, err := strconv.ParseInt(r.PathValue("uid"), 10, 64)
	if err != nil || id <= 0 {
		sendError(w, http.StatusBadRequest, "bad id")
		return
	}
	uid, err := strconv.ParseInt(r.URL.Query().Get("user_id"), 10, 64)
	if err != nil || uid <= 0 {
		sendError(w, http.StatusBadRequest, "bad user_id")
		return
	}
	if authenticatedUserID(r) != uid {
		sendError(w, http.StatusForbidden, "forbidden")
		return
	}
	tag, err := db.Pool.Exec(r.Context(),
		`DELETE FROM public.radar_filter_presets WHERE id=$1 AND user_id=$2`, id, uid)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "failed to delete preset")
		return
	}
	if tag.RowsAffected() == 0 {
		sendError(w, http.StatusNotFound, "preset not found")
		return
	}
	sendOK(w, map[string]any{"ok": true})
}

func handleRequestsSavedV2(w http.ResponseWriter, r *http.Request) {
	uid := strings.TrimPrefix(r.URL.Path, "/api/requests/saved/")
	if uid == "" {
		uid = r.URL.Query().Get("user_id")
	}
	args := []any{}
	filter := ""
	if n, err := strconv.ParseInt(uid, 10, 64); err == nil && n > 0 {
		args = append(args, n)
		filter = " WHERE user_id = $1"
	}
	q := `SELECT id, user_id, COALESCE(link,''), COALESCE(status,'new'), created_at FROM public.chat_requests` + filter + ` ORDER BY id DESC LIMIT 100`
	rows, err := db.Pool.Query(r.Context(), q, args...)
	if err != nil {
		sendError(w, http.StatusInternalServerError, err.Error())
		return
	}
	defer rows.Close()
	type req struct {
		ID        int64  `json:"id"`
		UserID    int64  `json:"user_id"`
		Text      string `json:"text"`
		Status    string `json:"status"`
		CreatedAt string `json:"created_at"`
	}
	out := []req{}
	for rows.Next() {
		var it req
		var at time.Time
		if err := rows.Scan(&it.ID, &it.UserID, &it.Text, &it.Status, &at); err != nil {
			sendError(w, http.StatusInternalServerError, err.Error())
			return
		}
		it.CreatedAt = at.Format("2006-01-02 15:04")
		out = append(out, it)
	}
	sendJSON(w, http.StatusOK, out)
}

func handleRequestsSendV2(w http.ResponseWriter, r *http.Request) {
	var body struct {
		UserID int64  `json:"user_id"`
		Text   string `json:"text"`
		ChatID int64  `json:"chat_id"`
	}
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil || strings.TrimSpace(body.Text) == "" {
		sendError(w, http.StatusBadRequest, "invalid")
		return
	}
	var id int64
	if err := db.Pool.QueryRow(r.Context(), `
		INSERT INTO public.chat_requests (user_id, link, status, created_at)
		VALUES ($1, $2, 'new', now()) RETURNING id`,
		body.UserID, body.Text).Scan(&id); err != nil {
		sendError(w, http.StatusInternalServerError, err.Error())
		return
	}
	sendOK(w, map[string]any{"id": id, "status": "new"})
}

func handleChats(w http.ResponseWriter, r *http.Request) {
	rows, err := db.Pool.Query(r.Context(), `
		SELECT chat_id, COUNT(*) AS n, MAX(created_at) AS last_at
		FROM public.listings
		WHERE created_at > now() - make_interval(days => 30)
		GROUP BY chat_id ORDER BY n DESC LIMIT 100`)
	if err != nil {
		sendError(w, http.StatusInternalServerError, err.Error())
		return
	}
	defer rows.Close()
	type chat struct {
		ChatID   int64  `json:"chat_id"`
		Messages int    `json:"messages"`
		LastAt   string `json:"last_at"`
	}
	out := []chat{}
	for rows.Next() {
		var c chat
		var at time.Time
		if err := rows.Scan(&c.ChatID, &c.Messages, &at); err != nil {
			sendError(w, http.StatusInternalServerError, err.Error())
			return
		}
		c.LastAt = at.Format("2006-01-02 15:04")
		out = append(out, c)
	}
	sendJSON(w, http.StatusOK, out)
}

func clampDays(s string) int {
	n, err := strconv.Atoi(s)
	if err != nil || n <= 0 {
		return 7
	}
	if n > 90 {
		return 90
	}
	return n
}

// Обёртки с проверкой метода (паттерны без метода ради совместимости ServeMux).

func handleRadarFeedGuarded(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
		return
	}
	handleRadarFeed(w, r)
}

func handleRadarPresetsListGuarded(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
		return
	}
	handleRadarPresetsList(w, r)
}

func handleRadarPresetsByUserGuarded(w http.ResponseWriter, r *http.Request) {
	// Фронт удаляет пресет тем же путём: DELETE /api/radar/presets/<id>?user_id=
	if r.Method == http.MethodDelete {
		handleRadarPresetDelete(w, r)
		return
	}
	if r.Method != http.MethodGet {
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
		return
	}
	handleRadarPresetsByUser(w, r)
}

func handleRadarPresetSaveGuarded(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
		return
	}
	handleRadarPresetSave(w, r)
}

func handleRadarPresetDeleteGuarded(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodDelete {
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
		return
	}
	handleRadarPresetDelete(w, r)
}

// handleRadarSettings — GET /api/radar/<user_id>: настройки радара объектом
// (фронт читает show_wtb/plus_words/... сразу), POST — сохранить.
func handleRadarSettings(w http.ResponseWriter, r *http.Request) {
	uid, err := strconv.ParseInt(r.PathValue("uid"), 10, 64)
	if err != nil || uid <= 0 {
		sendError(w, http.StatusBadRequest, "bad uid")
		return
	}
	if authenticatedUserID(r) != uid {
		sendError(w, http.StatusForbidden, "forbidden")
		return
	}
	if r.Method == http.MethodPost {
		body, err := decodeRadarBody(w, r)
		if err != nil {
			sendError(w, http.StatusBadRequest, "invalid JSON")
			return
		}
		current, err := loadRadarSettings(r.Context(), uid)
		if err != nil {
			sendError(w, http.StatusInternalServerError, "failed to load settings")
			return
		}
		updated, err := parseRadarSettingsInput(current, body)
		if err != nil {
			sendError(w, http.StatusBadRequest, err.Error())
			return
		}
		if err := saveRadarSettings(r.Context(), uid, updated); err != nil {
			sendError(w, http.StatusInternalServerError, "failed to save settings")
			return
		}
		sendJSON(w, http.StatusOK, updated)
		return
	}
	if r.Method != http.MethodGet {
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
		return
	}
	settings, err := loadRadarSettings(r.Context(), uid)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "failed to load settings")
		return
	}
	sendJSON(w, http.StatusOK, settings)
}

// handlePricelistUser — GET /api/pricelist/<uid>: голый массив позиций пользователя.
func handlePricelistUser(w http.ResponseWriter, r *http.Request) {
	uid, err := strconv.ParseInt(r.PathValue("uid"), 10, 64)
	if err != nil || uid <= 0 {
		sendError(w, http.StatusBadRequest, "bad uid")
		return
	}
	rows, err := db.Pool.Query(r.Context(), `
		SELECT id, COALESCE(brand,''), COALESCE(product,''), COALESCE(model,''),
		       COALESCE(price,0), COALESCE(currency,'RUB'), COALESCE(description,''),
		       COALESCE(category_id,0)
		FROM public.pricelist WHERE user_id=$1 ORDER BY id`, uid)
	if err != nil {
		sendError(w, http.StatusInternalServerError, err.Error())
		return
	}
	defer rows.Close()
	type item struct {
		ID          int64  `json:"id"`
		Brand       string `json:"brand"`
		Product     string `json:"product"`
		Model       string `json:"model"`
		Price       int    `json:"price"`
		Currency    string `json:"currency"`
		Description string `json:"description"`
		CategoryID  int    `json:"category_id"`
	}
	out := []item{}
	for rows.Next() {
		var it item
		if err := rows.Scan(&it.ID, &it.Brand, &it.Product, &it.Model, &it.Price,
			&it.Currency, &it.Description, &it.CategoryID); err != nil {
			sendError(w, http.StatusInternalServerError, err.Error())
			return
		}
		out = append(out, it)
	}
	sendJSON(w, http.StatusOK, out)
}

// handleRequestsCatalog — каталог для формы запроса: категории и бренды.
func handleRequestsCatalog(w http.ResponseWriter, r *http.Request) {
	cats := []string{}
	rows, err := db.Pool.Query(r.Context(), `SELECT name FROM public.categories WHERE approved = true ORDER BY sort_order`)
	if err == nil {
		for rows.Next() {
			var n string
			_ = rows.Scan(&n)
			cats = append(cats, n)
		}
		rows.Close()
	}
	brands := []string{}
	if rows, err := db.Pool.Query(r.Context(), `
		SELECT DISTINCT brand FROM catalog.models WHERE brand <> '' ORDER BY brand LIMIT 200`); err == nil {
		for rows.Next() {
			var b string
			_ = rows.Scan(&b)
			brands = append(brands, b)
		}
		rows.Close()
	}
	sendJSON(w, http.StatusOK, map[string]any{"categories": cats, "brands": brands})
}

// handleRequestsHistory — история запросов пользователя.
func handleRequestsHistory(w http.ResponseWriter, r *http.Request) {
	uid, err := strconv.ParseInt(r.PathValue("uid"), 10, 64)
	if err != nil || uid <= 0 {
		sendError(w, http.StatusBadRequest, "bad uid")
		return
	}
	rows, err := db.Pool.Query(r.Context(), `
		SELECT id, COALESCE(link,''), COALESCE(status,'new'), created_at
		FROM public.chat_requests WHERE user_id=$1 ORDER BY id DESC LIMIT 50`, uid)
	if err != nil {
		sendError(w, http.StatusInternalServerError, err.Error())
		return
	}
	defer rows.Close()
	type req struct {
		ID        int64  `json:"id"`
		Text      string `json:"text"`
		Status    string `json:"status"`
		CreatedAt string `json:"created_at"`
	}
	out := []req{}
	for rows.Next() {
		var it req
		var at time.Time
		if err := rows.Scan(&it.ID, &it.Text, &it.Status, &at); err != nil {
			sendError(w, http.StatusInternalServerError, err.Error())
			return
		}
		it.CreatedAt = at.Format("2006-01-02 15:04")
		out = append(out, it)
	}
	sendJSON(w, http.StatusOK, out)
}

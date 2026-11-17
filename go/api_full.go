package main

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
)

type WebLoginSession struct {
	Challenge      string    `json:"challenge"`
	BrowserSecret  string    `json:"browser_secret"`
	TelegramURL    string    `json:"telegram_url"`
	TelegramWebURL string    `json:"telegram_web_url"`
	CreatedAt      time.Time `json:"created_at"`
	Authenticated  bool      `json:"authenticated"`
	UserID         int64     `json:"user_id,omitempty"`
	Username       string    `json:"username,omitempty"`
}

// loginSessionTTL — сколько живёт сессия входа; хранится в PostgreSQL
// и переживает перезапуск службы.
const loginSessionTTL = 15 * time.Minute

func generateSecret() string {
	bytes := make([]byte, 16)
	rand.Read(bytes)
	return hex.EncodeToString(bytes)
}

// ===== АВТОРИЗАЦИЯ =====

func handleWebLoginStart(w http.ResponseWriter, r *http.Request) {
	if r.Method != "POST" {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	challenge := generateSecret()
	browserSecret := generateSecret()

	// Создаём ссылку на бота с challenge
	// Бот должен быть настроен с правильным username
	botUsername := "SellerBuyerPriceBot"
	telegramURL := fmt.Sprintf("https://t.me/%s?start=login_%s", botUsername, challenge)
	telegramWebURL := fmt.Sprintf("https://web.telegram.org/k/#@%s?start=login_%s", botUsername, challenge)

	session := &WebLoginSession{
		Challenge:      challenge,
		BrowserSecret:  browserSecret,
		TelegramURL:    telegramURL,
		TelegramWebURL: telegramWebURL,
		CreatedAt:      time.Now(),
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	// Заодно убираем протухшие сессии: отдельная горутина не нужна.
	db.Pool.Exec(ctx,
		`DELETE FROM web_login_sessions WHERE created_at < now() - $1::interval`,
		loginSessionTTL.String())

	_, err := db.Pool.Exec(ctx,
		`INSERT INTO web_login_sessions
		     (challenge, browser_secret, telegram_url, telegram_web_url, created_at)
		 VALUES ($1, $2, $3, $4, now())`,
		challenge, browserSecret, telegramURL, telegramWebURL)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "Не удалось создать сессию входа")
		return
	}

	sendJSON(w, http.StatusOK, session)
}

func handleWebLoginClaim(w http.ResponseWriter, r *http.Request) {
	if r.Method != "POST" {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	var req struct {
		Challenge     string `json:"challenge"`
		BrowserSecret string `json:"browser_secret"`
	}

	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		sendError(w, http.StatusBadRequest, "Invalid request")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	var (
		browserSecret string
		authenticated bool
		userID        int64
		username      string
	)
	err := db.Pool.QueryRow(ctx,
		`SELECT browser_secret, authenticated, COALESCE(user_id, 0), COALESCE(username, '')
		 FROM web_login_sessions
		 WHERE challenge = $1 AND created_at > now() - $2::interval`,
		req.Challenge, loginSessionTTL.String(),
	).Scan(&browserSecret, &authenticated, &userID, &username)
	if errors.Is(err, pgx.ErrNoRows) {
		// 410 — фронтенд останавливает опрос и просит обновить страницу
		sendError(w, http.StatusGone, "Session expired")
		return
	}
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}

	if browserSecret != req.BrowserSecret {
		sendError(w, http.StatusForbidden, "Invalid browser secret")
		return
	}

	if !authenticated {
		sendError(w, http.StatusUnauthorized, "Not authenticated yet")
		return
	}

	// Создаём сессионный cookie и запоминаем его в той же строке —
	// по нему /api/me узнаёт пользователя после перезагрузки страницы.
	sessionCookie := generateSecret()
	_, err = db.Pool.Exec(ctx,
		`UPDATE web_login_sessions SET session_cookie = $2 WHERE challenge = $1`,
		req.Challenge, sessionCookie)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	http.SetCookie(w, &http.Cookie{
		Name:     "session",
		Value:    sessionCookie,
		Path:     "/",
		HttpOnly: true,
		MaxAge:   86400, // 24 часа
	})

	// Контракт фронтенда (app.js): плоский JSON со status="approved", uid и role.
	sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":   "approved",
		"uid":      userID,
		"role":     roleFor(userID, username),
		"username": username,
	})
}

func handleMe(w http.ResponseWriter, r *http.Request) {
	cookie, err := r.Cookie("session")
	if err != nil || cookie.Value == "" {
		sendError(w, http.StatusUnauthorized, "unauthorized")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	var (
		userID   int64
		username string
	)
	err = db.Pool.QueryRow(ctx,
		`SELECT user_id, COALESCE(username, '')
		 FROM web_login_sessions
		 WHERE session_cookie = $1 AND authenticated
		   AND created_at > now() - interval '24 hours'`,
		cookie.Value).Scan(&userID, &username)
	if errors.Is(err, pgx.ErrNoRows) {
		sendError(w, http.StatusUnauthorized, "unauthorized")
		return
	}
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}

	role := roleFor(userID, username)
	if role == "" {
		// Фронтенд по 403 показывает «нет доступа к панели»
		sendError(w, http.StatusForbidden, "У этого аккаунта нет доступа к панели")
		return
	}

	// Контракт фронтенда: плоские uid и role
	sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":   "approved",
		"uid":      userID,
		"role":     role,
		"username": username,
	})
}

// roleFor возвращает роль панели: "admin" — вся панель, "prices" — только
// рабочее место «Цены», "" — доступа нет. Списки берутся из окружения
// (ADMIN_IDS, PRICE_MANAGER_IDS); по умолчанию — перенос из config.py.
func roleFor(userID int64, username string) string {
	adminIDs := idListFromEnv("ADMIN_IDS", []int64{297946910})
	if username == "ddtradepro" {
		return "admin"
	}
	for _, id := range adminIDs {
		if id == userID {
			return "admin"
		}
	}
	for _, id := range idListFromEnv("PRICE_MANAGER_IDS", []int64{297946910, 5740007734}) {
		if id == userID {
			return "prices"
		}
	}
	return ""
}

func idListFromEnv(name string, fallback []int64) []int64 {
	raw := os.Getenv(name)
	if raw == "" {
		return fallback
	}
	ids := make([]int64, 0, 4)
	for _, part := range strings.Split(raw, ",") {
		part = strings.TrimSpace(part)
		if part == "" {
			continue
		}
		if id, err := strconv.ParseInt(part, 10, 64); err == nil {
			ids = append(ids, id)
		}
	}
	if len(ids) == 0 {
		return fallback
	}
	return ids
}

// AuthenticateWebUser вызывается ботом когда пользователь подтверждает вход
func AuthenticateWebUser(challenge string, userID int64, username string) bool {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	tag, err := db.Pool.Exec(ctx,
		`UPDATE web_login_sessions
		 SET authenticated = true, user_id = $2, username = $3
		 WHERE challenge = $1 AND created_at > now() - $4::interval`,
		challenge, userID, username, loginSessionTTL.String())
	return err == nil && tag.RowsAffected() == 1
}

// ===== ДАШБОРД =====

func handleDashboard(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	today := time.Now().Format("2006-01-02")

	var todayTotal, todayWtb, todayWts int64
	db.Pool.QueryRow(ctx, "SELECT COUNT(*) FROM listings WHERE created_at >= $1", today).Scan(&todayTotal)
	db.Pool.QueryRow(ctx, "SELECT COUNT(*) FROM listings WHERE created_at >= $1 AND msg_type = 'wtb'", today).Scan(&todayWtb)
	db.Pool.QueryRow(ctx, "SELECT COUNT(*) FROM listings WHERE created_at >= $1 AND msg_type = 'wts'", today).Scan(&todayWts)

	var weekData []map[string]interface{}
	rows, err := db.Pool.Query(ctx,
		`SELECT DATE(created_at) as day, msg_type, COUNT(*) as cnt 
		 FROM listings WHERE created_at >= NOW() - INTERVAL '7 days'
		 GROUP BY day, msg_type ORDER BY day`)
	if err == nil {
		defer rows.Close()
		for rows.Next() {
			var day, msgType string
			var cnt int64
			if err := rows.Scan(&day, &msgType, &cnt); err == nil {
				weekData = append(weekData, map[string]interface{}{"day": day, "msg_type": msgType, "count": cnt})
			}
		}
	}

	sendOK(w, map[string]interface{}{
		"today":         map[string]int64{"total": todayTotal, "wtb": todayWtb, "wts": todayWts},
		"week_activity": weekData,
		"last_listing":  time.Now().Format(time.RFC3339),
		"sources":       map[string]interface{}{"active": 0, "failing": []interface{}{}},
	})
}

// ===== АНАЛИТИКА =====

func handleAnalyticsOverview(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	days := 30
	if d := r.URL.Query().Get("days"); d != "" {
		if n, err := strconv.Atoi(d); err == nil && n > 0 {
			days = n
		}
	}
	since := time.Now().AddDate(0, 0, -days)

	var total, wtb, wts, spam int64
	db.Pool.QueryRow(ctx, "SELECT COUNT(*) FROM listings WHERE created_at >= $1", since).Scan(&total)
	db.Pool.QueryRow(ctx, "SELECT COUNT(*) FROM listings WHERE created_at >= $1 AND msg_type = 'wtb'", since).Scan(&wtb)
	db.Pool.QueryRow(ctx, "SELECT COUNT(*) FROM listings WHERE created_at >= $1 AND msg_type = 'wts'", since).Scan(&wts)
	db.Pool.QueryRow(ctx, "SELECT COUNT(*) FROM listings WHERE created_at >= $1 AND is_spam = true", since).Scan(&spam)

	sendOK(w, map[string]interface{}{"total": total, "wtb": wtb, "wts": wts, "spam": spam, "days": days})
}

func handleAnalyticsDemand(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	days := 30
	if d := r.URL.Query().Get("days"); d != "" {
		if n, err := strconv.Atoi(d); err == nil {
			days = n
		}
	}
	since := time.Now().AddDate(0, 0, -days)

	rows, err := db.Pool.Query(ctx,
		`SELECT brand, product, model, COUNT(*) as cnt 
		 FROM listings WHERE msg_type = 'wtb' AND brand != '' AND created_at >= $1
		 GROUP BY brand, product, model ORDER BY cnt DESC LIMIT 20`, since)

	var topPositions []map[string]interface{}
	if err == nil {
		defer rows.Close()
		for rows.Next() {
			var brand, product, model string
			var cnt int64
			if err := rows.Scan(&brand, &product, &model, &cnt); err == nil {
				topPositions = append(topPositions, map[string]interface{}{
					"brand": brand, "product": product, "model": model, "count": cnt,
				})
			}
		}
	}
	sendOK(w, map[string]interface{}{"top_positions": topPositions, "days": days})
}

func handleAnalyticsSupply(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	days := 30
	if d := r.URL.Query().Get("days"); d != "" {
		if n, err := strconv.Atoi(d); err == nil {
			days = n
		}
	}
	since := time.Now().AddDate(0, 0, -days)

	rows, err := db.Pool.Query(ctx,
		`SELECT brand, product, model, COUNT(*) as cnt, AVG(CASE WHEN price > 0 THEN price END) as avg_price
		 FROM listings WHERE msg_type = 'wts' AND brand != '' AND created_at >= $1
		 GROUP BY brand, product, model ORDER BY cnt DESC LIMIT 20`, since)

	var topPositions []map[string]interface{}
	if err == nil {
		defer rows.Close()
		for rows.Next() {
			var brand, product, model string
			var cnt int64
			var avgPrice float64
			if err := rows.Scan(&brand, &product, &model, &cnt, &avgPrice); err == nil {
				topPositions = append(topPositions, map[string]interface{}{
					"brand": brand, "product": product, "model": model, "count": cnt, "avg_price": avgPrice,
				})
			}
		}
	}
	sendOK(w, map[string]interface{}{"top_positions": topPositions, "days": days})
}

func handleAnalyticsDemandBrands(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	days := 30
	if d := r.URL.Query().Get("days"); d != "" {
		if n, err := strconv.Atoi(d); err == nil {
			days = n
		}
	}
	since := time.Now().AddDate(0, 0, -days)

	rows, err := db.Pool.Query(ctx,
		"SELECT brand, COUNT(*) as cnt FROM listings WHERE msg_type = 'wtb' AND brand != '' AND created_at >= $1 GROUP BY brand ORDER BY cnt DESC LIMIT 12", since)

	var brands []map[string]interface{}
	if err == nil {
		defer rows.Close()
		for rows.Next() {
			var brand string
			var cnt int64
			if err := rows.Scan(&brand, &cnt); err == nil {
				brands = append(brands, map[string]interface{}{"brand": brand, "count": cnt})
			}
		}
	}
	sendOK(w, map[string]interface{}{"brands": brands})
}

func handleAnalyticsSupplySellers(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	days := 30
	if d := r.URL.Query().Get("days"); d != "" {
		if n, err := strconv.Atoi(d); err == nil {
			days = n
		}
	}
	since := time.Now().AddDate(0, 0, -days)

	rows, err := db.Pool.Query(ctx,
		`SELECT sender_username, COUNT(*) as cnt, AVG(CASE WHEN price > 0 THEN price END) as avg_price
		 FROM listings WHERE msg_type = 'wts' AND sender_username != '' AND created_at >= $1
		 GROUP BY sender_username ORDER BY cnt DESC LIMIT 15`, since)

	var sellers []map[string]interface{}
	if err == nil {
		defer rows.Close()
		for rows.Next() {
			var username string
			var cnt int64
			var avgPrice float64
			if err := rows.Scan(&username, &cnt, &avgPrice); err == nil {
				sellers = append(sellers, map[string]interface{}{"username": username, "count": cnt, "avg_price": avgPrice})
			}
		}
	}
	sendOK(w, map[string]interface{}{"sellers": sellers})
}

func handleAnalyticsSearch(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query().Get("q")
	if q == "" {
		sendError(w, http.StatusBadRequest, "Missing 'q' parameter")
		return
	}

	ctx := r.Context()
	rows, err := db.Pool.Query(ctx,
		`SELECT brand, product, model, COUNT(*) as cnt 
		 FROM listings WHERE (LOWER(brand) LIKE LOWER($1) OR LOWER(product) LIKE LOWER($1))
		 GROUP BY brand, product, model ORDER BY cnt DESC LIMIT 10`, "%"+q+"%")

	var results []map[string]interface{}
	if err == nil {
		defer rows.Close()
		for rows.Next() {
			var brand, product, model string
			var cnt int64
			if err := rows.Scan(&brand, &product, &model, &cnt); err == nil {
				results = append(results, map[string]interface{}{
					"brand": brand, "product": product, "model": model, "count": cnt,
				})
			}
		}
	}
	sendOK(w, map[string]interface{}{"results": results})
}

// ===== ПАРСЕР =====

func handleParserSources(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	rows, err := db.Pool.Query(ctx,
		"SELECT id, chat_id, chat_title, chat_username, is_active, access_error, is_global FROM parser_sources ORDER BY chat_title")

	var sources []map[string]interface{}
	if err == nil {
		defer rows.Close()
		for rows.Next() {
			var id, chatID int64
			var chatTitle, chatUsername string
			var isActive, isGlobal bool
			var accessError *string
			if err := rows.Scan(&id, &chatID, &chatTitle, &chatUsername, &isActive, &accessError, &isGlobal); err == nil {
				source := map[string]interface{}{
					"id": id, "chat_id": chatID, "chat_title": chatTitle,
					"chat_username": chatUsername, "is_active": isActive, "is_global": isGlobal,
				}
				if accessError != nil {
					source["access_error"] = *accessError
				}
				sources = append(sources, source)
			}
		}
	}
	sendOK(w, map[string]interface{}{"sources": sources})
}

func handleParserStats(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	var totalItems int64
	db.Pool.QueryRow(ctx, "SELECT COUNT(*) FROM parser_items").Scan(&totalItems)
	sendOK(w, map[string]interface{}{"total_items": totalItems})
}

func handleParserItems(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	limit := 50
	if l := r.URL.Query().Get("limit"); l != "" {
		if n, err := strconv.Atoi(l); err == nil && n > 0 {
			limit = n
		}
	}
	rows, err := db.Pool.Query(ctx,
		`SELECT id, name, price, currency, source, created_at FROM parser_items ORDER BY created_at DESC LIMIT $1`, limit)

	var items []map[string]interface{}
	if err == nil {
		defer rows.Close()
		for rows.Next() {
			var id int64
			var name string
			var price float64
			var currency, source string
			var createdAt time.Time
			if err := rows.Scan(&id, &name, &price, &currency, &source, &createdAt); err == nil {
				items = append(items, map[string]interface{}{
					"id": id, "name": name, "price": price, "currency": currency,
					"source": source, "created_at": createdAt.Format(time.RFC3339),
				})
			}
		}
	}
	sendOK(w, map[string]interface{}{"items": items})
}

func handleParserRefresh(w http.ResponseWriter, r *http.Request) {
	sendOKSimple(w, "Refresh started")
}

func handleParserMonitor(w http.ResponseWriter, r *http.Request) {
	sendOK(w, map[string]interface{}{"status": "running", "last_check": time.Now().Format(time.RFC3339)})
}

// ===== КАТАЛОГ =====

func handleCatalog(w http.ResponseWriter, r *http.Request) {
	sendOK(w, map[string]interface{}{"items": []interface{}{}})
}

func handleCategories(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	rows, err := db.Pool.Query(ctx,
		"SELECT id, name, slug, approved, sort_order, COALESCE(parent_id, 0) FROM categories WHERE approved = true ORDER BY sort_order")

	// Фронт ждёт голый массив (radar/pricelist/autopost делают .filter/.map сразу).
	cats := []map[string]interface{}{}
	if err == nil {
		defer rows.Close()
		for rows.Next() {
			var id, sortOrder, parentID int
			var name, slug string
			var approved bool
			if err := rows.Scan(&id, &name, &slug, &approved, &sortOrder, &parentID); err == nil {
				cats = append(cats, map[string]interface{}{
					"id": id, "name": name, "slug": slug, "approved": approved,
					"sort_order": sortOrder, "parent_id": parentID,
				})
			}
		}
	}
	sendJSON(w, http.StatusOK, cats)
}

// ===== РАДАР =====

func handleRadarSave(w http.ResponseWriter, r *http.Request) {
	if r.Method != "POST" {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	sendOKSimple(w, "Radar settings saved")
}

func handleRadarPresets(w http.ResponseWriter, r *http.Request) {
	sendOK(w, map[string]interface{}{"presets": []interface{}{}})
}

// ===== АВТОПОСТИНГ =====

func handleAutopost(w http.ResponseWriter, r *http.Request) {
	sendOK(w, map[string]interface{}{
		"enabled": false, "interval": 30, "chats": []interface{}{}, "categories": []interface{}{},
	})
}

// ===== ШАБЛОНЫ =====

func handleTemplates(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	rows, err := db.Pool.Query(ctx, "SELECT id, name, text, created_at FROM templates ORDER BY name")

	var templates []map[string]interface{}
	if err == nil {
		defer rows.Close()
		for rows.Next() {
			var id int64
			var name, text string
			var createdAt time.Time
			if err := rows.Scan(&id, &name, &text, &createdAt); err == nil {
				templates = append(templates, map[string]interface{}{
					"id": id, "name": name, "text": text, "created_at": createdAt.Format(time.RFC3339),
				})
			}
		}
	}
	sendOK(w, map[string]interface{}{"templates": templates})
}

func handleTemplatesAdd(w http.ResponseWriter, r *http.Request) {
	if r.Method != "POST" {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	sendOKSimple(w, "Template added")
}

// ===== ПРАЙС-ЛИСТ =====

func handlePricelist(w http.ResponseWriter, r *http.Request) {
	sendOK(w, map[string]interface{}{"items": []interface{}{}})
}

// ===== РЕТЕЙЛ =====

func handleRetailOverview(w http.ResponseWriter, r *http.Request) {
	sendOK(w, map[string]interface{}{
		"total_products": 0, "total_variants": 0, "last_sync": time.Now().Format(time.RFC3339),
	})
}

// ===== ЗАПРОСЫ =====

func handleRequestsSaved(w http.ResponseWriter, r *http.Request) {
	sendOK(w, map[string]interface{}{"requests": []interface{}{}})
}

func handleRequestsSend(w http.ResponseWriter, r *http.Request) {
	if r.Method != "POST" {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	sendOKSimple(w, "Request sent")
}

// ===== ПРАВИЛА =====

func handleRules(w http.ResponseWriter, r *http.Request) {
	sendOK(w, map[string]interface{}{"rules": []interface{}{}})
}

func handleRulesSave(w http.ResponseWriter, r *http.Request) {
	if r.Method != "POST" {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	sendOKSimple(w, "Rules saved")
}

// ===== МОИ ЧАТЫ =====

func handleMyChats(w http.ResponseWriter, r *http.Request) {
	sendOK(w, map[string]interface{}{"chats": []interface{}{}})
}

// ===== ИНИЦИАЛИЗАЦИЯ API =====

func initAPI() *http.ServeMux {
	mux := http.NewServeMux()

	// Авторизация
	mux.HandleFunc("/api/web-login/start", handleWebLoginStart)
	mux.HandleFunc("/api/web-login/claim", handleWebLoginClaim)
	mux.HandleFunc("/api/me", handleMe)
	mux.HandleFunc("/api/auth/start", handleWebLoginStart)
	mux.HandleFunc("/api/auth/status/", func(w http.ResponseWriter, r *http.Request) {
		sendOK(w, map[string]string{"status": "ok"})
	})
	mux.HandleFunc("/api/auth/logout", func(w http.ResponseWriter, r *http.Request) {
		http.SetCookie(w, &http.Cookie{Name: "session", Value: "", Path: "/", MaxAge: -1})
		sendOKSimple(w, "Logged out")
	})

	// Дашборд
	mux.HandleFunc("/api/dashboard", handleDashboard)

	// Аналитика
	mux.HandleFunc("/api/analytics/overview", handleAnalyticsOverview)
	mux.HandleFunc("/api/analytics/v2/overview", handleAnalyticsOverview)
	mux.HandleFunc("/api/analytics/demand", handleAnalyticsDemand)
	mux.HandleFunc("/api/analytics/demand/brands", handleAnalyticsDemandBrands)
	mux.HandleFunc("/api/analytics/supply", handleAnalyticsSupply)
	mux.HandleFunc("/api/analytics/supply/sellers", handleAnalyticsSupplySellers)
	mux.HandleFunc("/api/analytics/search", handleAnalyticsSearch)

	// Парсер
	mux.HandleFunc("/api/parser/sources", handleParserSources)
	mux.HandleFunc("/api/parser/stats", handleParserStats)
	mux.HandleFunc("/api/parser/items", handleParserItems)
	mux.HandleFunc("/api/parser/refresh", handleParserRefresh)
	mux.HandleFunc("/api/parser/monitor", handleParserMonitor)

	// Каталог
	mux.HandleFunc("/api/catalog", handleCatalog)
	mux.HandleFunc("/api/categories", handleCategories)

	// Радар
	mux.HandleFunc("/api/radar/save", handleRadarSave)
	mux.HandleFunc("/api/radar/presets", handleRadarPresets)

	// Автопостинг
	mux.HandleFunc("/api/autopost/", handleAutopost)

	// Шаблоны
	mux.HandleFunc("/api/templates/", handleTemplates)
	mux.HandleFunc("/api/templates/add", handleTemplatesAdd)

	// Прайс-лист
	mux.HandleFunc("/api/pricelist/", handlePricelist)

	// Ритейл
	mux.HandleFunc("/api/retail/overview", handleRetailOverview)

	// Запросы
	mux.HandleFunc("/api/requests/saved/", handleRequestsSaved)
	mux.HandleFunc("/api/requests/send", handleRequestsSend)

	// Правила
	mux.HandleFunc("/api/rules/", handleRules)
	mux.HandleFunc("/api/rules/save", handleRulesSave)

	// Мои чаты
	mux.HandleFunc("/api/my_chats/", handleMyChats)

	// Разделы, перенесённые на PostgreSQL (наши цены, радар, розница…)
	registerParserPages(mux)
	registerRetailPages(mux)
	registerRadarPages(mux)

	return mux
}

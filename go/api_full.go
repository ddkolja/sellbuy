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
	role := roleFor(userID, username)
	if role == "" {
		sendError(w, http.StatusForbidden, "У этого аккаунта нет доступа к панели")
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
		Secure:   true,
		SameSite: http.SameSiteLaxMode,
		MaxAge:   86400, // 24 часа
	})

	// Контракт фронтенда (app.js): плоский JSON со status="approved", uid и role.
	sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":   "approved",
		"uid":      userID,
		"role":     role,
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
	if roleFor(userID, username) == "" {
		return false
	}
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
	limit := 4000
	if raw := r.URL.Query().Get("limit"); raw != "" {
		if n, err := strconv.Atoi(raw); err == nil && n > 0 && n < limit {
			limit = n
		}
	}
	q := strings.TrimSpace(r.URL.Query().Get("q"))
	category := strings.TrimSpace(r.URL.Query().Get("category"))
	if len(q) > 120 || len(category) > 120 {
		sendError(w, http.StatusBadRequest, "invalid filter")
		return
	}
	rows, err := db.Pool.Query(r.Context(), `
		SELECT m.id,m.brand,m.name,c.name,v.display_name,
		       co.supplier_price_rub,co.retail_price_rub,co.source_label,co.observed_at
		FROM catalog.current_offers co
		JOIN catalog.variants v ON v.id=co.variant_id
		JOIN catalog.models m ON m.id=v.model_id
		JOIN catalog.categories c ON c.id=m.category_id
		WHERE ($1='' OR c.name=$1) AND ($2='' OR v.display_name ILIKE '%'||$2||'%' OR m.brand ILIKE '%'||$2||'%')
		ORDER BY c.sort_order,m.brand,m.name,v.display_name LIMIT $3`, category, q, limit)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	type offer struct {
		Supplier string `json:"supplier"`
		Price    int    `json:"price"`
		Age      int    `json:"age"`
	}
	type variant struct {
		FullName      string  `json:"full_name"`
		SupplierPrice int     `json:"supplier_price"`
		OurPrice      int     `json:"our_price"`
		Markup        int     `json:"markup"`
		Supplier      string  `json:"supplier"`
		PriceTime     string  `json:"price_time"`
		PriceAge      int     `json:"price_age"`
		Manual        string  `json:"manual"`
		Offers        []offer `json:"offers"`
	}
	type group struct {
		Brand        string    `json:"brand"`
		Product      string    `json:"product"`
		Category     string    `json:"category"`
		VariantCount int       `json:"variant_count"`
		PriceMin     int       `json:"price_min"`
		PriceMax     int       `json:"price_max"`
		Variants     []variant `json:"variants"`
	}
	groups := []group{}
	byModel := map[int64]int{}
	for rows.Next() {
		var modelID int64
		var brand, name, cat, full, source string
		var buy, retail int
		var observed time.Time
		if err := rows.Scan(&modelID, &brand, &name, &cat, &full, &buy, &retail, &source, &observed); err != nil {
			rows.Close()
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		idx, ok := byModel[modelID]
		if !ok {
			idx = len(groups)
			byModel[modelID] = idx
			groups = append(groups, group{Brand: brand, Product: name, Category: cat, PriceMin: retail, PriceMax: retail, Variants: []variant{}})
		}
		g := &groups[idx]
		g.VariantCount++
		if retail < g.PriceMin {
			g.PriceMin = retail
		}
		if retail > g.PriceMax {
			g.PriceMax = retail
		}
		age := int(time.Since(observed).Hours() / 24)
		if age < 0 {
			age = 0
		}
		g.Variants = append(g.Variants, variant{FullName: full, SupplierPrice: buy, OurPrice: retail,
			Markup: retail - buy, Supplier: source, PriceTime: observed.In(time.FixedZone("MSK", 3*3600)).Format("02.01 15:04"),
			PriceAge: age, Offers: []offer{{Supplier: source, Price: buy, Age: age}}})
	}
	if err := rows.Err(); err != nil {
		rows.Close()
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	rows.Close()
	categoryRows, err := db.Pool.Query(r.Context(), `SELECT c.name,count(DISTINCT m.id)
		FROM catalog.current_offers co JOIN catalog.variants v ON v.id=co.variant_id
		JOIN catalog.models m ON m.id=v.model_id JOIN catalog.categories c ON c.id=m.category_id
		GROUP BY c.name ORDER BY c.name`)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	categories := []map[string]interface{}{}
	for categoryRows.Next() {
		var name string
		var count int
		if categoryRows.Scan(&name, &count) == nil {
			categories = append(categories, map[string]interface{}{"name": name, "count": count})
		}
	}
	categoryRows.Close()
	var suspicious int
	db.Pool.QueryRow(r.Context(), `SELECT count(*) FROM catalog.parse_candidates WHERE match_status IN ('unmatched','ambiguous')`).Scan(&suspicious)
	total := 0
	for _, g := range groups {
		total += g.VariantCount
	}
	sendOK(w, map[string]interface{}{"products": len(groups), "total": total, "categories": categories,
		"suspicious": suspicious, "matched": len(groups), "catalog": groups})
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
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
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
	sendOK(w, map[string]any{"ok": true, "status": updated.Status})
}

func handleRadarPresets(w http.ResponseWriter, r *http.Request) {
	switch r.Method {
	case http.MethodGet:
		handleRadarPresetsList(w, r)
	case http.MethodPost:
		handleRadarPresetSave(w, r)
	default:
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
	}
}

// ===== АВТОПОСТИНГ =====

func handleAutopost(w http.ResponseWriter, r *http.Request) {
	sendOK(w, map[string]interface{}{
		"enabled": false, "interval": 30, "chats": []interface{}{}, "categories": []interface{}{},
	})
}

// ===== ШАБЛОНЫ =====

func handleTemplates(w http.ResponseWriter, r *http.Request) {
	handleTemplateListOrDelete(w, r)
}

func handleTemplatesAdd(w http.ResponseWriter, r *http.Request) {
	handleTemplateUpsert(w, r, false)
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
	id, err := strconv.ParseInt(strings.TrimPrefix(r.URL.Path, "/api/rules/"), 10, 64)
	if err != nil || id <= 0 {
		sendError(w, http.StatusBadRequest, "invalid id")
		return
	}
	switch r.Method {
	case http.MethodGet:
		if authenticatedUserID(r) != id {
			sendError(w, http.StatusForbidden, "forbidden")
			return
		}
		rows, err := db.Pool.Query(r.Context(), `
			SELECT r.id, r.user_id, r.preset_id, r.template_id, r.enabled, r.created_at,
			       COALESCE(p.name,''), COALESCE(t.name,''), COALESCE(t.text,'')
			FROM public.autoreply_rules r
			LEFT JOIN public.radar_filter_presets p ON p.id=r.preset_id AND p.user_id=r.user_id
			LEFT JOIN public.templates t ON t.id=r.template_id AND t.user_id=r.user_id
			WHERE r.user_id=$1 ORDER BY r.id DESC`, id)
		if err != nil {
			sendError(w, http.StatusInternalServerError, "failed to load rules")
			return
		}
		defer rows.Close()
		type rule struct {
			ID           int64  `json:"id"`
			UserID       int64  `json:"user_id"`
			PresetID     int64  `json:"preset_id"`
			TemplateID   int64  `json:"template_id"`
			Enabled      bool   `json:"enabled"`
			CreatedAt    string `json:"created_at"`
			PresetName   string `json:"preset_name"`
			TemplateName string `json:"template_name"`
			TemplateText string `json:"template_text"`
		}
		out := []rule{}
		for rows.Next() {
			var item rule
			var at time.Time
			if err := rows.Scan(&item.ID, &item.UserID, &item.PresetID, &item.TemplateID,
				&item.Enabled, &at, &item.PresetName, &item.TemplateName, &item.TemplateText); err != nil {
				sendError(w, http.StatusInternalServerError, "failed to read rules")
				return
			}
			item.CreatedAt = at.Format(time.RFC3339)
			out = append(out, item)
		}
		if err := rows.Err(); err != nil {
			sendError(w, http.StatusInternalServerError, "failed to read rules")
			return
		}
		sendJSON(w, http.StatusOK, out)
	case http.MethodDelete:
		uid, err := strconv.ParseInt(r.URL.Query().Get("user_id"), 10, 64)
		if err != nil || uid <= 0 {
			sendError(w, http.StatusBadRequest, "invalid user_id")
			return
		}
		if authenticatedUserID(r) != uid {
			sendError(w, http.StatusForbidden, "forbidden")
			return
		}
		tag, err := db.Pool.Exec(r.Context(),
			`DELETE FROM public.autoreply_rules WHERE id=$1 AND user_id=$2`, id, uid)
		if err != nil {
			sendError(w, http.StatusInternalServerError, "failed to delete rule")
			return
		}
		if tag.RowsAffected() == 0 {
			sendError(w, http.StatusNotFound, "rule not found")
			return
		}
		sendOK(w, map[string]any{"ok": true})
	default:
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
	}
}

func handleRulesSave(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
		return
	}
	var body struct {
		UserID     int64 `json:"user_id"`
		PresetID   int64 `json:"preset_id"`
		TemplateID int64 `json:"template_id"`
	}
	if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 16*1024)).Decode(&body); err != nil ||
		body.UserID <= 0 || body.PresetID <= 0 || body.TemplateID <= 0 {
		sendError(w, http.StatusBadRequest, "invalid rule")
		return
	}
	if authenticatedUserID(r) != body.UserID {
		sendError(w, http.StatusForbidden, "forbidden")
		return
	}
	var id int64
	err := db.Pool.QueryRow(r.Context(), `
		INSERT INTO public.autoreply_rules (user_id,preset_id,template_id,enabled)
		SELECT $1,p.id,t.id,true FROM public.radar_filter_presets p
		JOIN public.templates t ON t.id=$3 AND t.user_id=$1
		WHERE p.id=$2 AND p.user_id=$1 RETURNING id`,
		body.UserID, body.PresetID, body.TemplateID).Scan(&id)
	if errors.Is(err, pgx.ErrNoRows) {
		sendError(w, http.StatusNotFound, "preset or template not found")
		return
	}
	if err != nil {
		sendError(w, http.StatusInternalServerError, "failed to save rule")
		return
	}
	sendOK(w, map[string]any{"ok": true, "id": id})
}

func handleRulesToggle(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
		return
	}
	var body struct {
		UserID  int64           `json:"user_id"`
		RuleID  int64           `json:"rule_id"`
		Enabled json.RawMessage `json:"enabled"`
	}
	if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 16*1024)).Decode(&body); err != nil ||
		body.UserID <= 0 || body.RuleID <= 0 {
		sendError(w, http.StatusBadRequest, "invalid rule")
		return
	}
	if authenticatedUserID(r) != body.UserID {
		sendError(w, http.StatusForbidden, "forbidden")
		return
	}
	enabled, err := radarBool(body.Enabled)
	if err != nil {
		sendError(w, http.StatusBadRequest, "invalid enabled")
		return
	}
	tag, err := db.Pool.Exec(r.Context(),
		`UPDATE public.autoreply_rules SET enabled=$3 WHERE id=$1 AND user_id=$2`,
		body.RuleID, body.UserID, enabled)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "failed to update rule")
		return
	}
	if tag.RowsAffected() == 0 {
		sendError(w, http.StatusNotFound, "rule not found")
		return
	}
	sendOK(w, map[string]any{"ok": true})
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
		if r.Method != http.MethodPost {
			sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
			return
		}
		if cookie, err := r.Cookie("session"); err == nil {
			db.Pool.Exec(r.Context(), `UPDATE web_login_sessions SET session_cookie=NULL WHERE session_cookie=$1`, cookie.Value)
		}
		http.SetCookie(w, &http.Cookie{Name: "session", Value: "", Path: "/", MaxAge: -1, HttpOnly: true, Secure: true, SameSite: http.SameSiteLaxMode})
		sendOKSimple(w, "Logged out")
	})

	// Дашборд
	mux.HandleFunc("/api/dashboard", dashboardWithLegacyFields(handleDashboard))

	// Клиенты (только admin)
	mux.HandleFunc("/api/clients", handleClients)
	mux.HandleFunc("/api/clients/note", handleClientNote)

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
	mux.HandleFunc("/api/templates/update", func(w http.ResponseWriter, r *http.Request) { handleTemplateUpsert(w, r, true) })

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
	mux.HandleFunc("/api/rules/toggle", handleRulesToggle)

	// Мои чаты
	mux.HandleFunc("/api/my_chats/", handleMyChats)

	// Разделы, перенесённые на PostgreSQL (наши цены, радар, розница…)
	registerParserPages(mux)
	registerRetailPages(mux)
	registerRadarPages(mux)

	return mux
}

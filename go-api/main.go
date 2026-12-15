// catalogapi — /api/v1 для сайта, витрины и iOS. Данные только из PostgreSQL.
// Контракт повторяет прежний Python veranda-api: те же маршруты и поля.
package main

import (
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
)

var (
	db        *pgxpool.Pool
	botToken  string
	adminChat int64
	catCache  catalogCache
)

type variant struct {
	Key        string            `json:"key"`
	Slug       string            `json:"slug"`
	Name       string            `json:"name"`
	Attributes map[string]string `json:"attributes"`
	Photo      *string           `json:"photo"`
	Photos     []string          `json:"photos"`
	price      int
}

type position struct {
	Model    string    `json:"model"`
	Slug     string    `json:"slug"`
	Variants []variant `json:"variants"`
	maxPrice int
}

type brandNode struct {
	Name      string     `json:"name"`
	Slug      string     `json:"slug"`
	Positions []position `json:"positions"`
	sum       int
}

type section struct {
	Name   string      `json:"name"`
	Slug   string      `json:"slug"`
	Brands []brandNode `json:"brands"`
	sum    int
}

type catalogCache struct {
	mu        sync.RWMutex
	at        time.Time
	sections  []section
	index     map[string]indexEntry
	variantN  int
	positionN int
}

type indexEntry struct {
	category, brand, model, name string
}

func main() {
	log.SetFlags(log.LstdFlags | log.Lshortfile)
	if err := run(); err != nil {
		log.Fatal(err)
	}
}

func run() error {
	dsn := flag.String("dsn", envStr("DATABASE_URL", "postgres://localhost:5432/sellbuy"), "PostgreSQL DSN")
	listen := flag.String("listen", envStr("LISTEN", "127.0.0.1:8148"), "адрес")
	flag.Parse()

	botToken = envStr("PRICEBOT_TOKEN", os.Getenv("BOT_TOKEN"))
	adminChat, _ = strconv.ParseInt(envStr("ADMIN_CHAT_ID", "297946910"), 10, 64)

	var err error
	db, err = pgxpool.New(context.Background(), *dsn)
	if err != nil {
		return fmt.Errorf("база: %w", err)
	}
	defer db.Close()
	pingCtx, cancelPing := context.WithTimeout(context.Background(), 5*time.Second)
	if err := db.Ping(pingCtx); err != nil {
		cancelPing()
		return fmt.Errorf("база недоступна: %w", err)
	}
	cancelPing()

	mux := http.NewServeMux()
	mux.HandleFunc("/api/v1/health", handleHealth)
	mux.HandleFunc("/api/v1/meta", handleMeta)
	mux.HandleFunc("/api/v1/catalog", handleCatalog)
	mux.HandleFunc("/api/v1/prices", handlePrices)
	mux.HandleFunc("/api/v1/order", handleOrder)
	mux.HandleFunc("/api/v1/orders", handleOrders)
	mux.HandleFunc("/api/v1/me", handleMe)
	mux.HandleFunc("/api/v1/search", handleSearch)

	log.Printf("catalog API на %s", *listen)
	listener, err := net.Listen("tcp", *listen)
	if err != nil {
		return err
	}
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()
	return serveHTTP(ctx, listener, cors(mux))
}

func serveHTTP(ctx context.Context, listener net.Listener, handler http.Handler) error {
	server := &http.Server{
		Handler:           handler,
		ReadHeaderTimeout: 5 * time.Second,
		IdleTimeout:       60 * time.Second,
	}
	done := make(chan struct{})
	go func() {
		select {
		case <-ctx.Done():
			shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
			defer cancel()
			if err := server.Shutdown(shutdownCtx); err != nil {
				log.Printf("catalog API shutdown: %v", err)
			}
		case <-done:
		}
	}()
	err := server.Serve(listener)
	close(done)
	if errors.Is(err, http.ErrServerClosed) {
		return nil
	}
	return err
}

func cors(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		origin := r.Header.Get("Origin")
		h := w.Header()
		h.Set("Vary", "Origin")
		switch origin {
		case "https://verandaby.shop", "https://www.verandaby.shop",
			"https://verandaby.ru", "https://www.verandaby.ru", "https://sellbuybot.dieza.net":
			h.Set("Access-Control-Allow-Origin", origin)
		case "":
		default:
			w.WriteHeader(http.StatusForbidden)
			return
		}
		h.Set("Access-Control-Allow-Headers", "Content-Type")
		h.Set("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
		if r.Method == http.MethodOptions {
			w.WriteHeader(http.StatusNoContent)
			return
		}
		next.ServeHTTP(w, r)
	})
}

func send(w http.ResponseWriter, status int, body interface{}) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(body)
}

// ── окно 10:30–19:30 Москвы, без слова «закрыт» и часов ─────────────

func window() map[string]interface{} {
	msk, _ := time.LoadLocation("Europe/Moscow")
	now := time.Now().In(msk)
	mins := now.Hour()*60 + now.Minute()
	open := mins >= 630 && mins < 1170 // 10:30–19:30 Москвы
	msg := interface{}(nil)
	if !open {
		if mins >= 1170 || mins < 180 { // вечером и глубокой ночью — завтра
			msg = "Возвращайтесь завтра."
		} else {
			msg = "Вернитесь позже."
		}
	}
	return map[string]interface{}{
		"open": open, "timezone": "Europe/Moscow",
		"now": now.Format(time.RFC3339), "message": msg,
	}
}

// ── каталог из PostgreSQL, кеш 60 секунд ────────────────────────────

func loadCatalog() ([]section, map[string]indexEntry, int, int, error) {
	catCache.mu.RLock()
	fresh := time.Since(catCache.at) < time.Minute
	catCache.mu.RUnlock()
	if fresh {
		catCache.mu.RLock()
		defer catCache.mu.RUnlock()
		return catCache.sections, catCache.index, catCache.variantN, catCache.positionN, nil
	}

	rows, err := db.Query(context.Background(), `
		SELECT c.name, m.brand, m.name, v.canonical_key, v.display_name,
		       co.retail_price_rub, COALESCE(vp.files, '[]')
		FROM catalog.categories c
		JOIN catalog.models m ON m.category_id = c.id
		JOIN catalog.variants v ON v.model_id = m.id
		LEFT JOIN (
			-- Один вариант — одна строка: current_offers содержит оффер на каждого
			-- поставщика, и прямой JOIN размножал варианты в выдаче каталога.
			SELECT variant_id, min(retail_price_rub) AS retail_price_rub
			FROM catalog.current_offers
			GROUP BY variant_id
		) co ON co.variant_id = v.id
		LEFT JOIN catalog.variant_photos vp ON vp.variant_id = v.id
		WHERE c.id IS NOT NULL AND m.status = 'active' AND v.status = 'active'
		ORDER BY c.name, m.brand, m.name, v.display_name`)
	if err != nil {
		return nil, nil, 0, 0, err
	}
	defer rows.Close()

	const photoBase = "https://sellbuybot.dieza.net/photos/" // v= перебивает кеш Cloudflare после переезда файлов
	secMap := map[string]*section{}
	secOrder := []string{}
	index := map[string]indexEntry{}
	var variantN, positionN int
	for rows.Next() {
		var cat, brand, model, key, name string
		var price *int
		var filesRaw []byte
		if err := rows.Scan(&cat, &brand, &model, &key, &name, &price, &filesRaw); err != nil {
			return nil, nil, 0, 0, err
		}
		var files []string
		_ = json.Unmarshal(filesRaw, &files)
		sec, ok := secMap[cat]
		if !ok {
			sec = &section{Name: cat, Slug: slug(cat)}
			secMap[cat] = sec
			secOrder = append(secOrder, cat)
		}
		var bn *brandNode
		for i := range sec.Brands {
			if sec.Brands[i].Name == brand {
				bn = &sec.Brands[i]
				break
			}
		}
		if bn == nil {
			sec.Brands = append(sec.Brands, brandNode{Name: brand, Slug: slug(brand)})
			bn = &sec.Brands[len(sec.Brands)-1]
		}
		var pos *position
		for i := range bn.Positions {
			if bn.Positions[i].Model == model {
				pos = &bn.Positions[i]
				break
			}
		}
		if pos == nil {
			bn.Positions = append(bn.Positions, position{Model: model, Slug: slug(model)})
			pos = &bn.Positions[len(bn.Positions)-1]
			positionN++
		}
		v := variant{
			Key: key, Slug: slug(name), Name: name,
			Attributes: attributes(name), Photos: []string{},
		}
		for _, f := range files {
			v.Photos = append(v.Photos, photoBase+f+"?v=20261116")
		}
		if len(v.Photos) > 0 {
			v.Photo = &v.Photos[0]
		}
		if price != nil {
			v.price = *price
		}
		pos.Variants = append(pos.Variants, v)
		if v.price > pos.maxPrice {
			pos.maxPrice = v.price
		}
		index[key] = indexEntry{cat, brand, model, name}
		variantN++
	}

	sections := make([]section, 0, len(secOrder))
	for _, name := range secOrder {
		sections = append(sections, *secMap[name])
	}
	dearestFirst(sections)

	catCache.mu.Lock()
	catCache.at, catCache.sections, catCache.index = time.Now(), sections, index
	catCache.variantN, catCache.positionN = variantN, positionN
	catCache.mu.Unlock()
	return sections, index, variantN, positionN, nil
}

// dearestFirst — дорогое выше; без цены — в конец своего уровня.
func dearestFirst(sections []section) {
	for si := range sections {
		s := &sections[si]
		smax := 0
		for bi := range s.Brands {
			b := &s.Brands[bi]
			bmax := 0
			for pi := range b.Positions {
				p := &b.Positions[pi]
				sort.SliceStable(p.Variants, func(i, j int) bool { return p.Variants[i].price > p.Variants[j].price })
				bmax += p.maxPrice
			}
			sort.SliceStable(b.Positions, func(i, j int) bool { return b.Positions[i].maxPrice > b.Positions[j].maxPrice })
			b.sum = bmax
			smax += bmax
		}
		sort.SliceStable(s.Brands, func(i, j int) bool { return s.Brands[i].sum > s.Brands[j].sum })
		s.sum = smax
	}
	sort.SliceStable(sections, func(i, j int) bool { return sections[i].sum > sections[j].sum })
}

// ── цены ────────────────────────────────────────────────────────────

func prices() (map[string]int, error) {
	rows, err := db.Query(context.Background(), `
		SELECT v.canonical_key, co.retail_price_rub
		FROM catalog.current_offers co
		JOIN catalog.variants v ON v.id = co.variant_id`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := map[string]int{}
	for rows.Next() {
		var key string
		var price int
		if err := rows.Scan(&key, &price); err != nil {
			return nil, err
		}
		out[key] = price
	}
	return out, rows.Err()
}

// ── обработчики ─────────────────────────────────────────────────────

func handleHealth(w http.ResponseWriter, r *http.Request) {
	if err := db.Ping(r.Context()); err != nil {
		send(w, 503, map[string]interface{}{"ok": false})
		return
	}
	send(w, 200, map[string]bool{"ok": true})
}

func handleMeta(w http.ResponseWriter, r *http.Request) {
	send(w, 200, map[string]interface{}{"ok": true, "window": window()})
}

func handleCatalog(w http.ResponseWriter, r *http.Request) {
	sections, _, vN, pN, err := loadCatalog()
	if err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}
	send(w, 200, map[string]interface{}{
		"ok": true, "window": window(),
		"positions": pN, "variants": vN, "sections": sections,
	})
}

func handlePrices(w http.ResponseWriter, r *http.Request) {
	win := window()
	if !win["open"].(bool) {
		send(w, 403, map[string]interface{}{"ok": false, "reason": "closed",
			"message": win["message"], "window": win})
		return
	}
	p, err := prices()
	if err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}
	send(w, 200, map[string]interface{}{
		"ok": true, "window": win, "in_stock": len(p), "prices": p,
	})
}

func handleOrder(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		send(w, 405, map[string]interface{}{"ok": false, "reason": "method"})
		return
	}
	win := window()
	if !win["open"].(bool) {
		send(w, 403, map[string]interface{}{"ok": false, "reason": "closed",
			"message": win["message"], "window": win})
		return
	}
	var body struct {
		Items []struct {
			Key      string `json:"key"`
			Quantity int    `json:"quantity"`
		} `json:"items"`
		Phone    string `json:"phone"`
		Name     string `json:"name"`
		Telegram string `json:"telegram"`
		Channel  string `json:"channel"`
		Comment  string `json:"comment"`
		InitData string `json:"tg_init_data"`
		Delivery string `json:"delivery_method"`
		Address  string `json:"delivery_address"`
	}
	if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20)).Decode(&body); err != nil ||
		len(body.Items) == 0 || len(body.Items) > 50 || len(strings.TrimSpace(body.Phone)) < 6 {
		send(w, 400, map[string]interface{}{"ok": false, "reason": "invalid",
			"message": "Корзина пуста или не заполнен телефон"})
		return
	}
	if len(body.Phone) > 80 || len(body.Name) > 200 || len(body.Telegram) > 200 ||
		len(body.Comment) > 2000 || len(body.Address) > 500 || len(body.Delivery) > 40 {
		send(w, 400, map[string]interface{}{"ok": false, "reason": "invalid"})
		return
	}
	_, index, _, _, err := loadCatalog()
	if err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}
	priceMap, err := prices()
	if err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}
	type line = orderLine
	var resolved []orderLine
	var unknown, gone []string
	for _, it := range body.Items {
		q := it.Quantity
		if q < 1 || q > 99 {
			q = 1
		}
		e, ok := index[it.Key]
		if !ok {
			unknown = append(unknown, it.Key)
			continue
		}
		p, ok := priceMap[it.Key]
		if !ok {
			gone = append(gone, e.name)
			continue
		}
		resolved = append(resolved, line{e.category, e.brand, e.model, e.name, it.Key, p, q})
	}
	if len(unknown) > 0 {
		send(w, 400, map[string]interface{}{"ok": false, "reason": "unknown_items", "items": unknown})
		return
	}
	if len(gone) > 0 {
		send(w, 409, map[string]interface{}{"ok": false, "reason": "out_of_stock", "items": gone,
			"message": "Эти позиции сейчас не в наличии, цена изменилась или снята"})
		return
	}

	tgID, tgName := validateInitData(body.InitData)
	if tgID == 0 {
		tgID, tgName = 0, strings.TrimSpace(body.Name)
	}
	source := map[string]string{"bot": "из бота", "app": "из приложения"}[body.Channel]
	if source == "" {
		source = "с сайта"
	}
	if tgID != 0 {
		source = "из витрины Telegram"
	}

	ctx := r.Context()
	tx, err := db.Begin(ctx)
	if err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}
	defer tx.Rollback(ctx)
	var customerID int64
	if err := tx.QueryRow(ctx, `
		INSERT INTO sales.customers (telegram_id, phone, name)
		VALUES (NULLIF($1,0), NULLIF($2,''), NULLIF($3,''))
		ON CONFLICT (telegram_id) DO UPDATE SET phone = EXCLUDED.phone, updated_at = now()
		RETURNING id`, tgID, strings.TrimSpace(body.Phone), tgName).Scan(&customerID); err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}
	total := 0
	for _, l := range resolved {
		total += l.Price * l.Quantity
	}
	var number int64
	if err := tx.QueryRow(ctx, `
		INSERT INTO sales.orders
		    (customer_id, status, total_rub, created_at, source, contact_telegram,
		     delivery_method, delivery_address, customer_comment, payment_method)
		VALUES ($1, 'new', $2, now(), $3, $4, $5, $6, $7, 'cash_on_delivery')
		RETURNING id`, customerID, total, source, strings.TrimSpace(body.Telegram),
		strings.TrimSpace(body.Delivery), strings.TrimSpace(body.Address),
		strings.TrimSpace(body.Comment)).Scan(&number); err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}
	for _, l := range resolved {
		var variantID *int64
		_ = tx.QueryRow(ctx, `SELECT id FROM catalog.variants WHERE canonical_key=$1`, l.Key).Scan(&variantID)
		if _, err := tx.Exec(ctx, `
			INSERT INTO sales.order_items (order_id, variant_id, display_name, price_rub, qty)
			VALUES ($1,$2,$3,$4,$5)`, number, variantID, l.Name, l.Price, l.Quantity); err != nil {
			send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
			return
		}
	}
	if err := tx.Commit(ctx); err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}

	go notifyStaff(number, source, body.Phone, tgID, resolved)
	send(w, 200, map[string]interface{}{
		"ok": true, "order_id": number, "total": total, "items": len(resolved),
		"message": "Заявка принята. Цены предварительные, менеджер подтвердит наличие и итог.",
	})
}

func handleOrders(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		send(w, 405, map[string]interface{}{"ok": false, "reason": "method"})
		return
	}
	var body struct {
		InitData string `json:"tg_init_data"`
	}
	_ = json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<18)).Decode(&body)
	tgID, _ := validateInitData(body.InitData)
	if tgID == 0 {
		send(w, 401, map[string]interface{}{"ok": false, "reason": "no_identity"})
		return
	}
	rows, err := db.Query(r.Context(), `
		SELECT o.id, o.status, o.total_rub, o.created_at,
		       coalesce(string_agg(oi.display_name || ' ×' || oi.qty, '; '), '')
		FROM sales.orders o
		JOIN sales.customers c ON c.id = o.customer_id
		LEFT JOIN sales.order_items oi ON oi.order_id = o.id
		WHERE c.telegram_id = $1
		GROUP BY o.id ORDER BY o.id DESC LIMIT 50`, tgID)
	if err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}
	defer rows.Close()
	type order struct {
		ID        int64  `json:"order_id"`
		Status    string `json:"status"`
		Total     int    `json:"total"`
		CreatedAt string `json:"created_at"`
		Items     string `json:"items"`
	}
	var out []order
	for rows.Next() {
		var o order
		var total *int
		if err := rows.Scan(&o.ID, &o.Status, &total, &o.CreatedAt, &o.Items); err != nil {
			send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
			return
		}
		if total != nil {
			o.Total = *total
		}
		out = append(out, o)
	}
	if err := rows.Err(); err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}
	send(w, 200, map[string]interface{}{"ok": true, "orders": out})
}

func handleMe(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		send(w, 405, map[string]interface{}{"ok": false, "reason": "method"})
		return
	}
	var body struct {
		InitData string `json:"tg_init_data"`
	}
	_ = json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<18)).Decode(&body)
	tgID, tgName := validateInitData(body.InitData)
	if tgID == 0 {
		send(w, 401, map[string]interface{}{"ok": false, "reason": "no_identity"})
		return
	}
	var phone, name *string
	_ = db.QueryRow(r.Context(),
		`SELECT phone, name FROM sales.customers WHERE telegram_id=$1`, tgID).Scan(&phone, &name)
	if name == nil || *name == "" {
		name = &tgName
	}
	send(w, 200, map[string]interface{}{"ok": true, "account": map[string]interface{}{
		"telegram_id": tgID, "name": name, "phone": phone,
	}})
}

func handleSearch(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		send(w, 405, map[string]interface{}{"ok": false, "reason": "method"})
		return
	}
	var body struct {
		Query string `json:"query"`
	}
	_ = json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<16)).Decode(&body)
	q := strings.TrimSpace(body.Query)
	if len(q) < 2 {
		send(w, 200, map[string]interface{}{"ok": true, "results": []string{}})
		return
	}
	rows, err := db.Query(r.Context(), `
		SELECT v.display_name FROM catalog.variants v
		JOIN catalog.models m ON m.id = v.model_id
		WHERE v.status='active' AND m.status='active'
		  AND v.display_name ILIKE '%' || $1 || '%'
		ORDER BY v.display_name LIMIT 20`, q)
	if err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}
	defer rows.Close()
	var out []string
	for rows.Next() {
		var name string
		if err := rows.Scan(&name); err != nil {
			send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
			return
		}
		out = append(out, name)
	}
	if err := rows.Err(); err != nil {
		send(w, 502, map[string]interface{}{"ok": false, "reason": "internal"})
		return
	}
	send(w, 200, map[string]interface{}{"ok": true, "results": out})
}

// ── Telegram initData (подпись) ─────────────────────────────────────

// validateInitData проверяет подпись Telegram и возвращает (id, имя).
func validateInitData(raw string) (int64, string) {
	if raw == "" || len(raw) > 16384 || botToken == "" {
		return 0, ""
	}
	values, err := url.ParseQuery(raw)
	if err != nil || len(values["hash"]) != 1 || len(values["auth_date"]) != 1 || len(values["user"]) != 1 {
		return 0, ""
	}
	authUnix, err := strconv.ParseInt(values.Get("auth_date"), 10, 64)
	if err != nil || authUnix > time.Now().Unix()+60 || authUnix < time.Now().Add(-24*time.Hour).Unix() {
		return 0, ""
	}
	keys := make([]string, 0, len(values))
	for k, entries := range values {
		if len(entries) != 1 {
			return 0, ""
		}
		if k != "hash" && k != "signature" {
			keys = append(keys, k)
		}
	}
	sort.Strings(keys)
	var check strings.Builder
	for i, k := range keys {
		if i > 0 {
			check.WriteByte('\n')
		}
		fmt.Fprintf(&check, "%s=%s", k, values.Get(k))
	}
	secretMAC := hmac.New(sha256.New, []byte("WebAppData"))
	secretMAC.Write([]byte(botToken))
	mac := hmac.New(sha256.New, secretMAC.Sum(nil))
	mac.Write([]byte(check.String()))
	provided, err := hex.DecodeString(values.Get("hash"))
	if err != nil || !hmac.Equal(provided, mac.Sum(nil)) {
		return 0, ""
	}
	var user struct {
		ID        int64  `json:"id"`
		FirstName string `json:"first_name"`
		LastName  string `json:"last_name"`
	}
	if err := json.Unmarshal([]byte(values.Get("user")), &user); err != nil || user.ID == 0 {
		return 0, ""
	}
	return user.ID, strings.TrimSpace(user.FirstName + " " + user.LastName)
}

// ── уведомление сотрудникам ─────────────────────────────────────────

type orderLine struct {
	Category, Brand, Model, Name, Key string
	Price, Quantity                   int
}

func notifyStaff(number int64, source, phone string, tgID int64, lines []orderLine) {
	var b strings.Builder
	fmt.Fprintf(&b, "🛒 <b>Заказ №%d</b> (%s)\n", number, source)
	for _, l := range lines {
		fmt.Fprintf(&b, "• %s — %d ₽ ×%d\n", l.Name, l.Price, l.Quantity)
	}
	fmt.Fprintf(&b, "☎ %s", phone)
	if tgID != 0 {
		fmt.Fprintf(&b, " | tg:%d", tgID)
	}
	form := url.Values{"chat_id": {strconv.FormatInt(adminChat, 10)},
		"text": {b.String()}, "parse_mode": {"HTML"}}
	req, _ := http.NewRequest("POST", "https://api.telegram.org/bot"+botToken+"/sendMessage",
		strings.NewReader(form.Encode()))
	req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	client := &http.Client{Timeout: 8 * time.Second}
	if resp, err := client.Do(req); err != nil {
		log.Printf("заявка %d не ушла сотрудникам: %v", number, err)
	} else {
		resp.Body.Close()
	}
}

// ── утилиты ─────────────────────────────────────────────────────────

var (
	storageRE = regexp.MustCompile(`(?i)(\d+)\s*(gb|tb|гб|тб)`)
	colorList = []string{"Black", "White", "Blue", "Red", "Green", "Yellow", "Pink",
		"Purple", "Gray", "Grey", "Titanium", "Natural", "Desert", "Silver",
		"Deep Blue", "Cosmic Orange", "Ultramarine", "Mint", "Graphite",
		"Midnight", "Starlight", "Space Black", "Alpine Loop"}
)

func attributes(name string) map[string]string {
	out := map[string]string{}
	if m := storageRE.FindStringSubmatch(name); m != nil {
		out["storage"] = strings.ToUpper(strings.NewReplacer("гб", "GB", "тб", "TB").Replace(m[0]))
	}
	lower := strings.ToLower(name)
	for _, c := range colorList {
		if strings.Contains(lower, strings.ToLower(c)) {
			out["color"] = c
			break
		}
	}
	return out
}

var cyr = map[string]string{"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
	"ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
	"н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
	"х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "",
	"э": "e", "ю": "yu", "я": "ya"}

func slug(s string) string {
	var b strings.Builder
	for _, r := range strings.ToLower(strings.TrimSpace(s)) {
		switch {
		case r >= 'a' && r <= 'z' || r >= '0' && r <= '9':
			b.WriteRune(r)
		case cyr[string(r)] != "":
			b.WriteString(cyr[string(r)])
		default:
			b.WriteByte('-')
		}
	}
	return strings.Trim(b.String(), "-")
}

func envStr(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

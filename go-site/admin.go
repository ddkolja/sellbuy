package main

import (
	"context"
	"crypto/hmac"
	"crypto/pbkdf2"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"html/template"
	"io"
	"log"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"
)

func passwordKey(password string, salt []byte) []byte {
	key, err := pbkdf2.Key(sha256.New, password, salt, 600000, 32)
	if err != nil {
		panic(err)
	}
	return key
}

func createAdmin() {
	username := os.Getenv("SITE_ADMIN_USERNAME")
	password := os.Getenv("SITE_ADMIN_PASSWORD")
	if len(username) < 3 || len(password) < 20 {
		log.Fatal("admin username or password missing/short")
	}
	salt := make([]byte, 32)
	if _, err := rand.Read(salt); err != nil {
		log.Fatal(err)
	}
	_, err := pool.Exec(context.Background(), `INSERT INTO site.admin_users(username,salt,password_hash)
		VALUES($1,$2,$3) ON CONFLICT(username) DO UPDATE SET salt=EXCLUDED.salt,password_hash=EXCLUDED.password_hash`, username, salt, passwordKey(password, salt))
	if err != nil {
		log.Fatal(err)
	}
	log.Printf("site admin %q created", username)
}

func adminRoutes() http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		path := strings.TrimPrefix(r.URL.Path, "/manage/")
		if path == "login" {
			adminLogin(w, r)
			return
		}
		username, ok := adminUser(r)
		if !ok {
			http.Redirect(w, r, "/manage/login", http.StatusSeeOther)
			return
		}
		if r.Method == http.MethodPost && !sameSitePost(r) {
			http.Error(w, "forbidden", 403)
			return
		}
		switch path {
		case "", "/":
			adminHome(w, r, username)
		case "logout":
			adminLogout(w, r)
		case "pages":
			adminPages(w, r)
		case "page":
			adminPage(w, r)
		case "products":
			adminProducts(w, r)
		case "product":
			adminProduct(w, r)
		case "orders":
			adminOrders(w, r)
		case "order":
			adminOrder(w, r)
		case "media":
			adminMedia(w, r)
		case "prices":
			adminPrices(w, r)
		default:
			http.NotFound(w, r)
		}
	})
}

func sameSitePost(r *http.Request) bool {
	origin := r.Header.Get("Origin")
	if origin == "" {
		return false
	}
	u, err := url.Parse(origin)
	return err == nil && u.Host == r.Host && (u.Scheme == "https" || u.Host == "127.0.0.1:8150")
}

func adminHTML(w http.ResponseWriter, title, body string) {
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	fmt.Fprintf(w, `<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>%s — Veranda BY</title><link rel="stylesheet" href="/site.css"></head><body class="manage"><header><a href="/manage/">Управление Veranda BY</a><nav><a href="/manage/pages">Страницы</a><a href="/manage/products">Товары</a><a href="/manage/prices">Цены</a><a href="/manage/orders">Заказы</a><a href="/manage/media">Медиа</a><form method="post" action="/manage/logout"><button>Выйти</button></form></nav></header><main><h1>%s</h1>%s</main></body></html>`, template.HTMLEscapeString(title), template.HTMLEscapeString(title), body)
}

func adminUser(r *http.Request) (string, bool) {
	cookie, err := r.Cookie("site_admin")
	if err != nil || len(cookie.Value) != 64 {
		return "", false
	}
	bytes, err := hex.DecodeString(cookie.Value)
	if err != nil {
		return "", false
	}
	hash := sha256.Sum256(bytes)
	var username string
	err = pool.QueryRow(r.Context(), `SELECT username FROM site.admin_sessions WHERE token_hash=$1 AND expires_at>now()`, hash[:]).Scan(&username)
	return username, err == nil
}

func adminLogin(w http.ResponseWriter, r *http.Request) {
	if r.Method == http.MethodGet {
		adminHTML(w, "Вход в управление", `<form method="post" action="/manage/login" class="manage-form"><label>Логин<input name="username" required autocomplete="username"></label><label>Пароль<input name="password" type="password" required autocomplete="current-password"></label><button>Войти</button></form>`)
		return
	}
	if r.Method != http.MethodPost || !sameSitePost(r) {
		http.Error(w, "forbidden", 403)
		return
	}
	r.Body = http.MaxBytesReader(w, r.Body, 4096)
	if r.ParseForm() != nil {
		http.Error(w, "invalid", 400)
		return
	}
	username := r.FormValue("username")
	password := r.FormValue("password")
	var salt, hash []byte
	err := pool.QueryRow(r.Context(), `SELECT salt,password_hash FROM site.admin_users WHERE username=$1`, username).Scan(&salt, &hash)
	if err != nil || !hmac.Equal(passwordKey(password, salt), hash) {
		time.Sleep(300 * time.Millisecond)
		adminHTML(w, "Вход в управление", `<p class="error">Неверный логин или пароль.</p><a href="/manage/login">Повторить</a>`)
		return
	}
	token := make([]byte, 32)
	if _, err := rand.Read(token); err != nil {
		http.Error(w, "random", 500)
		return
	}
	tokenHash := sha256.Sum256(token)
	_, err = pool.Exec(r.Context(), `INSERT INTO site.admin_sessions(token_hash,username,expires_at) VALUES($1,$2,now()+interval '12 hours')`, tokenHash[:], username)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	http.SetCookie(w, &http.Cookie{Name: "site_admin", Value: hex.EncodeToString(token), Path: "/manage/", HttpOnly: true, Secure: true, SameSite: http.SameSiteStrictMode, MaxAge: 43200})
	http.Redirect(w, r, "/manage/", http.StatusSeeOther)
}

func adminLogout(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "method", 405)
		return
	}
	if cookie, err := r.Cookie("site_admin"); err == nil {
		if b, e := hex.DecodeString(cookie.Value); e == nil {
			h := sha256.Sum256(b)
			pool.Exec(r.Context(), `DELETE FROM site.admin_sessions WHERE token_hash=$1`, h[:])
		}
	}
	http.SetCookie(w, &http.Cookie{Name: "site_admin", Value: "", Path: "/manage/", MaxAge: -1, HttpOnly: true, Secure: true, SameSite: http.SameSiteStrictMode})
	http.Redirect(w, r, "/manage/login", http.StatusSeeOther)
}

func adminHome(w http.ResponseWriter, r *http.Request, username string) {
	var pages, products, orders, media int
	pool.QueryRow(r.Context(), `SELECT count(*) FROM site.pages`).Scan(&pages)
	pool.QueryRow(r.Context(), `SELECT count(*) FROM site.products WHERE active`).Scan(&products)
	pool.QueryRow(r.Context(), `SELECT count(*) FROM sales.orders`).Scan(&orders)
	pool.QueryRow(r.Context(), `SELECT count(*) FROM site.media`).Scan(&media)
	adminHTML(w, "Обзор", fmt.Sprintf(`<p>Вошли как %s.</p><div class="manage-cards"><a href="/manage/pages">Страницы: %d</a><a href="/manage/products">Товары: %d</a><a href="/manage/prices">Разбор цен</a><a href="/manage/orders">Заказы: %d</a><a href="/manage/media">Медиа: %d</a></div>`, template.HTMLEscapeString(username), pages, products, orders, media))
}

func adminPages(w http.ResponseWriter, r *http.Request) {
	if r.Method == http.MethodPost {
		r.Body = http.MaxBytesReader(w, r.Body, 1<<20)
		if r.ParseForm() != nil {
			http.Error(w, "invalid", 400)
			return
		}
		slug, title := strings.TrimSpace(r.FormValue("slug")), strings.TrimSpace(r.FormValue("title"))
		if !regexp.MustCompile(`^[a-z0-9-]{2,80}$`).MatchString(slug) || len(title) < 2 || len(title) > 200 {
			http.Error(w, "invalid", 400)
			return
		}
		if _, err := pool.Exec(r.Context(), `INSERT INTO site.pages(slug,title,html) VALUES($1,$2,'')`, slug, title); err != nil {
			http.Error(w, "page exists or database error", 409)
			return
		}
		http.Redirect(w, r, "/manage/page?slug="+url.QueryEscape(slug), http.StatusSeeOther)
		return
	}
	rows, err := pool.Query(r.Context(), `SELECT slug,title FROM site.pages ORDER BY slug`)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	defer rows.Close()
	var b strings.Builder
	b.WriteString(`<form method="post" class="manage-create"><input name="slug" placeholder="Адрес латиницей" required><input name="title" placeholder="Заголовок" required><button>Создать страницу</button></form>`)
	b.WriteString(`<table><tr><th>Адрес</th><th>Заголовок</th></tr>`)
	for rows.Next() {
		var slug, title string
		if rows.Scan(&slug, &title) == nil {
			fmt.Fprintf(&b, `<tr><td><a href="/manage/page?slug=%s">/%s/</a></td><td>%s</td></tr>`, url.QueryEscape(slug), template.HTMLEscapeString(slug), template.HTMLEscapeString(title))
		}
	}
	b.WriteString(`</table>`)
	adminHTML(w, "Страницы", b.String())
}

func adminPage(w http.ResponseWriter, r *http.Request) {
	slug := r.URL.Query().Get("slug")
	if slug == "" {
		http.Error(w, "slug", 400)
		return
	}
	if r.Method == http.MethodPost {
		r.Body = http.MaxBytesReader(w, r.Body, 2<<20)
		if r.ParseForm() != nil {
			http.Error(w, "invalid", 400)
			return
		}
		title, html := r.FormValue("title"), r.FormValue("html")
		if len(title) < 1 || len(title) > 200 || len(html) > 1<<20 {
			http.Error(w, "invalid", 400)
			return
		}
		_, err := pool.Exec(r.Context(), `UPDATE site.pages SET title=$2,html=$3,updated_at=now() WHERE slug=$1`, slug, title, html)
		if err != nil {
			http.Error(w, "database", 500)
			return
		}
		http.Redirect(w, r, "/manage/pages", http.StatusSeeOther)
		return
	}
	var title, html string
	if pool.QueryRow(r.Context(), `SELECT title,html FROM site.pages WHERE slug=$1`, slug).Scan(&title, &html) != nil {
		http.NotFound(w, r)
		return
	}
	adminHTML(w, "Страница: "+slug, fmt.Sprintf(`<form class="manage-form" method="post" action="/manage/page?slug=%s"><label>Заголовок<input name="title" value="%s"></label><label>HTML страницы<textarea name="html" rows="25">%s</textarea></label><button>Сохранить</button></form>`, url.QueryEscape(slug), template.HTMLEscapeString(title), template.HTMLEscapeString(html)))
}

func adminProducts(w http.ResponseWriter, r *http.Request) {
	if r.Method == http.MethodPost {
		r.Body = http.MaxBytesReader(w, r.Body, 4096)
		if r.ParseForm() != nil {
			http.Error(w, "invalid", 400)
			return
		}
		title, category, brand, model := strings.TrimSpace(r.FormValue("title")), strings.TrimSpace(r.FormValue("category")), strings.TrimSpace(r.FormValue("brand")), strings.TrimSpace(r.FormValue("model"))
		if len(title) < 2 || len(title) > 200 || len(category) < 2 || len(brand) < 2 || len(model) < 2 {
			http.Error(w, "invalid", 400)
			return
		}
		var id int64
		if pool.QueryRow(r.Context(), `SELECT nextval('site.product_id_seq')`).Scan(&id) != nil {
			http.Error(w, "database", 500)
			return
		}
		_, err := pool.Exec(r.Context(), `INSERT INTO site.products(wp_id,slug,title,category,brand,model,manual)
			VALUES($1,$2,$3,$4,$5,$6,true)`, id, fmt.Sprintf("site-%d", id), title, category, brand, model)
		if err != nil {
			http.Error(w, "database", 500)
			return
		}
		http.Redirect(w, r, fmt.Sprintf("/manage/product?id=%d", id), http.StatusSeeOther)
		return
	}
	q := strings.TrimSpace(r.URL.Query().Get("q"))
	if len(q) > 120 {
		http.Error(w, "invalid", 400)
		return
	}
	rows, err := pool.Query(r.Context(), `SELECT wp_id,title,category,brand,regular_price::text,active FROM site.products
		WHERE $1='' OR title ILIKE '%'||$1||'%' OR sku ILIKE '%'||$1||'%' ORDER BY wp_id DESC LIMIT 100`, q)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	defer rows.Close()
	var b strings.Builder
	b.WriteString(`<form method="post" class="manage-create"><input name="title" placeholder="Название товара" required><input name="category" placeholder="Категория" required><input name="brand" placeholder="Бренд" required><input name="model" placeholder="Модель" required><button>Добавить товар</button></form>`)
	fmt.Fprintf(&b, `<form method="get"><input name="q" value="%s" placeholder="Поиск по названию или SKU"><button>Найти</button></form><table><tr><th>ID</th><th>Товар</th><th>Категория</th><th>Цена</th><th>Активен</th></tr>`, template.HTMLEscapeString(q))
	for rows.Next() {
		var id int64
		var title, cat, brand, price string
		var active bool
		if rows.Scan(&id, &title, &cat, &brand, &price, &active) == nil {
			fmt.Fprintf(&b, `<tr><td>%d</td><td><a href="/manage/product?id=%d">%s</a><br><small>%s</small></td><td>%s</td><td>%s ₽</td><td>%v</td></tr>`, id, id, template.HTMLEscapeString(title), template.HTMLEscapeString(brand), template.HTMLEscapeString(cat), price, active)
		}
	}
	b.WriteString(`</table>`)
	adminHTML(w, "Товары", b.String())
}

func adminProduct(w http.ResponseWriter, r *http.Request) {
	id, err := strconv.ParseInt(r.URL.Query().Get("id"), 10, 64)
	if err != nil {
		http.Error(w, "id", 400)
		return
	}
	if r.Method == http.MethodPost {
		r.Body = http.MaxBytesReader(w, r.Body, 2<<20)
		if r.ParseForm() != nil {
			http.Error(w, "invalid", 400)
			return
		}
		price, err := strconv.ParseFloat(r.FormValue("regular_price"), 64)
		if err != nil || price < 0 || price > 2e6 {
			http.Error(w, "price", 400)
			return
		}
		photos := strings.Split(strings.TrimSpace(r.FormValue("photos")), "\n")
		clean := []string{}
		for _, p := range photos {
			p = strings.TrimSpace(p)
			if p != "" && len(p) < 500 && (strings.HasPrefix(p, "https://") || strings.HasPrefix(p, "/site-media/")) {
				clean = append(clean, p)
			}
		}
		photosJSON, _ := json.Marshal(clean)
		_, err = pool.Exec(r.Context(), `UPDATE site.products SET title=$2,category=$3,brand=$4,model=$5,
			description_html=$6,regular_price=$7,price_known=$8,price_at=$9,photos=$10,active=$11,updated_at=now() WHERE wp_id=$1`,
			id, r.FormValue("title"), r.FormValue("category"), r.FormValue("brand"), r.FormValue("model"), r.FormValue("description_html"), price,
			r.FormValue("price_known") == "1", time.Now().Unix(), photosJSON, r.FormValue("active") == "1")
		if err != nil {
			http.Error(w, "database", 500)
			return
		}
		http.Redirect(w, r, "/manage/products", http.StatusSeeOther)
		return
	}
	var title, cat, brand, model, desc string
	var price float64
	var known, active bool
	var photosJSON []byte
	if pool.QueryRow(r.Context(), `SELECT title,category,brand,model,description_html,regular_price::float8,price_known,photos,active FROM site.products WHERE wp_id=$1`, id).Scan(&title, &cat, &brand, &model, &desc, &price, &known, &photosJSON, &active) != nil {
		http.NotFound(w, r)
		return
	}
	var photos []string
	json.Unmarshal(photosJSON, &photos)
	check := func(v bool) string {
		if v {
			return "checked"
		}
		return ""
	}
	adminHTML(w, "Товар: "+title, fmt.Sprintf(`<form class="manage-form" method="post" action="/manage/product?id=%d"><label>Название<input name="title" value="%s"></label><label>Категория<input name="category" value="%s"></label><label>Бренд<input name="brand" value="%s"></label><label>Модель<input name="model" value="%s"></label><label>Цена, ₽<input type="number" min="0" step="1" name="regular_price" value="%.0f"></label><label><input type="checkbox" name="price_known" value="1" %s> Актуальная цена</label><label><input type="checkbox" name="active" value="1" %s> Показывать на сайте</label><label>Описание HTML<textarea name="description_html" rows="12">%s</textarea></label><label>Фото, по одному URL на строку<textarea name="photos" rows="5">%s</textarea></label><button>Сохранить</button></form>`, id, template.HTMLEscapeString(title), template.HTMLEscapeString(cat), template.HTMLEscapeString(brand), template.HTMLEscapeString(model), price, check(known), check(active), template.HTMLEscapeString(desc), template.HTMLEscapeString(strings.Join(photos, "\n"))))
}

func adminOrders(w http.ResponseWriter, r *http.Request) {
	rows, err := pool.Query(r.Context(), `SELECT o.id,o.status,o.total_rub::text,o.created_at,COALESCE(c.name,''),COALESCE(c.phone,''),o.source
		FROM sales.orders o JOIN sales.customers c ON c.id=o.customer_id ORDER BY o.id DESC LIMIT 100`)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	defer rows.Close()
	var b strings.Builder
	b.WriteString(`<table><tr><th>№</th><th>Дата</th><th>Клиент</th><th>Телефон</th><th>Источник</th><th>Сумма</th><th>Статус</th></tr>`)
	for rows.Next() {
		var id int64
		var status, total, name, phone, source string
		var at time.Time
		if rows.Scan(&id, &status, &total, &at, &name, &phone, &source) == nil {
			fmt.Fprintf(&b, `<tr><td><a href="/manage/order?id=%d">%d</a></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s ₽</td><td>%s</td></tr>`, id, id, at.Format("02.01.2006 15:04"), template.HTMLEscapeString(name), template.HTMLEscapeString(phone), template.HTMLEscapeString(source), total, template.HTMLEscapeString(status))
		}
	}
	b.WriteString(`</table><h2>Исторические заказы WordPress</h2><p>Сохранены в site.legacy_orders; доступны для сверки при переносе.</p>`)
	legacy, err := pool.Query(r.Context(), `SELECT wp_id,COALESCE(payload->>'status',''),COALESCE(payload->>'total',''),COALESCE(payload->>'created_at',''),COALESCE(payload->>'name','') FROM site.legacy_orders ORDER BY wp_id DESC LIMIT 100`)
	if err == nil {
		b.WriteString(`<table><tr><th>№ WP</th><th>Дата</th><th>Клиент</th><th>Итого</th><th>Статус</th></tr>`)
		for legacy.Next() {
			var id int64
			var status, total, at, name string
			if legacy.Scan(&id, &status, &total, &at, &name) == nil {
				fmt.Fprintf(&b, `<tr><td>%d</td><td>%s</td><td>%s</td><td>%s ₽</td><td>%s</td></tr>`, id, template.HTMLEscapeString(at), template.HTMLEscapeString(name), template.HTMLEscapeString(total), template.HTMLEscapeString(status))
			}
		}
		legacy.Close()
		b.WriteString(`</table>`)
	}
	adminHTML(w, "Заказы", b.String())
}

func adminOrder(w http.ResponseWriter, r *http.Request) {
	id, err := strconv.ParseInt(r.URL.Query().Get("id"), 10, 64)
	if err != nil {
		http.Error(w, "id", 400)
		return
	}
	if r.Method == http.MethodPost {
		r.Body = http.MaxBytesReader(w, r.Body, 4096)
		if r.ParseForm() != nil {
			http.Error(w, "invalid", 400)
			return
		}
		status := r.FormValue("status")
		switch status {
		case "new", "confirmed", "completed", "cancelled":
		default:
			http.Error(w, "status", 400)
			return
		}
		_, err = pool.Exec(r.Context(), `UPDATE sales.orders SET status=$2 WHERE id=$1`, id, status)
		if err != nil {
			http.Error(w, "database", 500)
			return
		}
		http.Redirect(w, r, "/manage/orders", http.StatusSeeOther)
		return
	}
	var status, name, phone, delivery, address, comment string
	err = pool.QueryRow(r.Context(), `SELECT o.status,COALESCE(c.name,''),COALESCE(c.phone,''),o.delivery_method,o.delivery_address,o.customer_comment FROM sales.orders o JOIN sales.customers c ON c.id=o.customer_id WHERE o.id=$1`, id).Scan(&status, &name, &phone, &delivery, &address, &comment)
	if err != nil {
		http.NotFound(w, r)
		return
	}
	rows, err := pool.Query(r.Context(), `SELECT display_name,qty,price_rub::text FROM sales.order_items WHERE order_id=$1`, id)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	defer rows.Close()
	var b strings.Builder
	fmt.Fprintf(&b, `<p>%s · %s</p><p>Получение: %s, %s</p><p>Комментарий: %s</p><ul>`, template.HTMLEscapeString(name), template.HTMLEscapeString(phone), template.HTMLEscapeString(delivery), template.HTMLEscapeString(address), template.HTMLEscapeString(comment))
	for rows.Next() {
		var name, price string
		var qty int
		if rows.Scan(&name, &qty, &price) == nil {
			fmt.Fprintf(&b, `<li>%s ×%d — %s ₽</li>`, template.HTMLEscapeString(name), qty, price)
		}
	}
	fmt.Fprintf(&b, `</ul><form method="post" action="/manage/order?id=%d"><label>Статус <select name="status">`, id)
	for _, s := range []string{"new", "confirmed", "completed", "cancelled"} {
		if s == status {
			fmt.Fprintf(&b, `<option selected>%s</option>`, s)
		} else {
			fmt.Fprintf(&b, `<option>%s</option>`, s)
		}
	}
	b.WriteString(`</select></label><button>Сохранить</button></form>`)
	adminHTML(w, fmt.Sprintf("Заказ №%d", id), b.String())
}

func adminMedia(w http.ResponseWriter, r *http.Request) {
	dir := env("SITE_MEDIA_DIR", "/var/lib/sellbuy/site-uploads")
	if r.Method == http.MethodPost {
		r.Body = http.MaxBytesReader(w, r.Body, 12<<20)
		file, header, err := r.FormFile("image")
		if err != nil {
			http.Error(w, "file", 400)
			return
		}
		defer file.Close()
		if header.Size > 10<<20 {
			http.Error(w, "too large", 413)
			return
		}
		content, err := io.ReadAll(io.LimitReader(file, 10<<20+1))
		if err != nil || len(content) > 10<<20 {
			http.Error(w, "too large", 413)
			return
		}
		mime := http.DetectContentType(content)
		ext := ""
		switch mime {
		case "image/jpeg":
			ext = ".jpg"
		case "image/png":
			ext = ".png"
		case "image/webp":
			ext = ".webp"
		default:
			http.Error(w, "image required", 400)
			return
		}
		random := make([]byte, 16)
		rand.Read(random)
		name := hex.EncodeToString(random) + ext
		if err := os.MkdirAll(dir, 0755); err != nil {
			http.Error(w, "storage", 500)
			return
		}
		if err := os.WriteFile(filepath.Join(dir, name), content, 0644); err != nil {
			http.Error(w, "storage", 500)
			return
		}
		http.Redirect(w, r, "/manage/media", http.StatusSeeOther)
		return
	}
	files, _ := os.ReadDir(dir)
	var b strings.Builder
	b.WriteString(`<form method="post" enctype="multipart/form-data"><input type="file" name="image" accept="image/png,image/jpeg,image/webp" required><button>Загрузить</button></form><p>Скопируйте URL фотографии в карточку товара.</p><ul>`)
	for _, f := range files {
		if !f.IsDir() {
			name := template.HTMLEscapeString(f.Name())
			fmt.Fprintf(&b, `<li><a href="/site-media/%s">/site-media/%s</a></li>`, name, name)
		}
	}
	b.WriteString(`</ul>`)
	q := strings.TrimSpace(r.URL.Query().Get("q"))
	if len(q) > 120 {
		q = ""
	}
	fmt.Fprintf(&b, `<h2>Импортированные изображения WordPress</h2><form method="get"><input name="q" value="%s" placeholder="Найти файл"><button>Найти</button></form><ul>`, template.HTMLEscapeString(q))
	rows, err := pool.Query(r.Context(), `SELECT wp_id,url FROM site.media WHERE $1='' OR url ILIKE '%'||$1||'%' ORDER BY wp_id DESC LIMIT 100`, q)
	if err == nil {
		for rows.Next() {
			var id int64
			var path string
			if rows.Scan(&id, &path) == nil {
				fmt.Fprintf(&b, `<li>%d — <a href="%s">%s</a></li>`, id, template.HTMLEscapeString(path), template.HTMLEscapeString(path))
			}
		}
		rows.Close()
	}
	b.WriteString(`</ul>`)
	adminHTML(w, "Медиа", b.String())
}

package main

import (
	"context"
	"encoding/json"
	"errors"
	"html/template"
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

var pool *pgxpool.Pool

type product struct {
	ID                                         int64
	Slug, Title, Category, Brand, Model, Photo string
	Raw                                        string // категория в базе; Category — рубрика витрины ("" = скрыт)
	SKU                                        string
	URL                                        template.URL
	Description                                template.HTML
	RegularPrice                               float64
	PriceKnown                                 bool
	PriceAt                                    int64
	LivePrice                                  *int64
	Price                                      int64
}

type modelGroup struct {
	Category, Brand, Model, Photo string
	Products                      []product
	Starting                      int64
}

type catalogSection struct {
	Name, Label string
	Count       int
	Groups      []modelGroup
}

type catalogOption struct {
	Name, Label string
	Count       int
	URL         template.URL
	Active      bool
}

func render(w http.ResponseWriter, r *http.Request, title string, content template.HTML) {
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	canonical := r.URL.EscapedPath()
	if canonical == "" {
		canonical = "/"
	}
	if err := layout.Execute(w, struct {
		Title     string
		Content   template.HTML
		Year      int
		Canonical string
	}{title, content, time.Now().Year(), canonical}); err != nil {
		log.Printf("render: %v", err)
	}
}

func page(w http.ResponseWriter, r *http.Request, slug string) {
	var title, html string
	err := pool.QueryRow(r.Context(), `SELECT title, html FROM site.pages WHERE slug=$1`, slug).Scan(&title, &html)
	if errors.Is(err, pgx.ErrNoRows) {
		http.NotFound(w, r)
		return
	}
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	html = strings.ReplaceAll(html, "https://verandaby.ru/", "/")
	html = strings.ReplaceAll(html, "https://verandaby.shop/", "/")
	if slug != "home" && !strings.HasPrefix(strings.TrimSpace(html), "<main") {
		html = `<main class="page-wrap"><div class="container"><h1 class="page-title">` + template.HTMLEscapeString(title) + `</h1>` + html + `</div></main>`
	}
	render(w, r, title, template.HTML(html))
}

func moscowPrice(p product, now time.Time) int64 {
	msk, _ := time.LoadLocation("Europe/Moscow")
	local := now.In(msk)
	minute := local.Hour()*60 + local.Minute()
	if minute < 630 || minute >= 1170 {
		return 0
	}
	if p.LivePrice != nil && *p.LivePrice > 0 {
		return *p.LivePrice
	}
	if p.PriceKnown && p.RegularPrice > 0 && p.PriceAt > 0 &&
		time.Unix(p.PriceAt, 0).In(msk).Format("2006-01-02") == local.Format("2006-01-02") {
		return int64(p.RegularPrice)
	}
	return 0
}

const productSelect = `SELECT p.wp_id,p.slug,p.title,p.category,p.brand,p.model,
    COALESCE(p.photos->>0,''),p.description_html,p.regular_price::float8,p.price_known,p.price_at,
    live.retail_price_rub,p.sku
    FROM site.products p
    LEFT JOIN (
        SELECT v.display_name, min(co.retail_price_rub) AS retail_price_rub
        FROM catalog.current_offers co JOIN catalog.variants v ON v.id=co.variant_id
        GROUP BY v.display_name
    ) live ON live.display_name=p.title
    WHERE p.active`

func scanProduct(rows pgx.Rows) (product, error) {
	var p product
	var description string
	err := rows.Scan(&p.ID, &p.Slug, &p.Title, &p.Category, &p.Brand, &p.Model, &p.Photo,
		&description, &p.RegularPrice, &p.PriceKnown, &p.PriceAt, &p.LivePrice, &p.SKU)
	p.Photo = normalizePhoto(p.Photo)
	p.Raw = p.Category
	p.Category = showcaseCategory(p.Raw, p.Brand, p.Model)
	p.Description = template.HTML(description)
	if err == nil {
		p.URL = template.URL("/product/" + p.Slug + "/")
		p.Price = moscowPrice(p, time.Now())
	}
	return p, err
}

func filterURL(r *http.Request, key, value string) template.URL {
	q := r.URL.Query()
	q.Del("catalog_page")
	if value == "" {
		q.Del(key)
	} else {
		q.Set(key, value)
	}
	if key == "cat" {
		q.Del("brand")
		q.Del("rubric")
	}
	if key == "rubric" {
		q.Del("brand")
	}
	if len(q) == 0 {
		return "/catalog/"
	}
	return template.URL("/catalog/?" + q.Encode())
}

func catalogCategories(r *http.Request) ([]catalogOption, error) {
	rows, err := pool.Query(r.Context(), `SELECT category,brand,model,count(*) FROM site.products WHERE active GROUP BY 1,2,3`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	counts := map[string]int{}
	for rows.Next() {
		var c, b, m string
		var n int
		if err = rows.Scan(&c, &b, &m, &n); err != nil {
			return nil, err
		}
		if shop := showcaseCategory(c, b, m); shop != "" {
			counts[shop] += n
		}
	}
	var out []catalogOption
	for _, name := range showcaseOrder {
		if counts[name] > 0 {
			out = append(out, catalogOption{Name: name, Label: name, Count: counts[name]})
		}
	}
	return out, rows.Err()
}

func optionsFromCounts(r *http.Request, key, selected string, counts map[string]int) []catalogOption {
	values := make([]string, 0, len(counts))
	for name := range counts {
		values = append(values, name)
	}
	if key == "rubric" {
		sort.Slice(values, func(i, j int) bool {
			if ri, rj := rubricRank(values[i]), rubricRank(values[j]); ri != rj {
				return ri < rj
			}
			if counts[values[i]] == counts[values[j]] {
				return values[i] < values[j]
			}
			return counts[values[i]] > counts[values[j]]
		})
	} else {
		sort.Strings(values)
	}
	out := make([]catalogOption, 0, len(values))
	for _, name := range values {
		out = append(out, catalogOption{Name: name, Label: name, Count: counts[name], URL: filterURL(r, key, name), Active: name == selected})
	}
	return out
}

func catalog(w http.ResponseWriter, r *http.Request) {
	q := strings.TrimSpace(r.URL.Query().Get("q"))
	category := strings.TrimSpace(r.URL.Query().Get("cat"))
	brand := strings.TrimSpace(r.URL.Query().Get("brand"))
	rubric := strings.TrimSpace(r.URL.Query().Get("rubric"))
	category = oldCategoryNames(category)
	available := r.URL.Query().Get("available") == "1"
	if len(q) > 120 || len(category) > 100 || len(brand) > 100 || len(rubric) > 100 {
		http.Error(w, "invalid filter", 400)
		return
	}
	rows, err := pool.Query(r.Context(), productSelect+` AND ($1='' OR p.title ILIKE '%'||$1||'%' OR p.brand ILIKE '%'||$1||'%')
	    ORDER BY p.brand,p.model,p.title`, q)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	defer rows.Close()
	groups := []modelGroup{}
	index := map[string]int{}
	resultCount := 0
	categoryResultCounts := map[string]int{}
	brandCounts := map[string]int{}
	rubricCounts := map[string]int{}
	for rows.Next() {
		p, err := scanProduct(rows)
		if err != nil {
			http.Error(w, "database", 500)
			return
		}
		if p.Category == "" || (category != "" && p.Category != category) {
			continue
		}
		itemRubric := catalogRubric(p.Raw, p.Brand, p.Model)
		if category != "" {
			rubricCounts[itemRubric]++
		}
		if rubric != "" && itemRubric != rubric {
			continue
		}
		brandCounts[p.Brand]++
		if brand != "" && p.Brand != brand {
			continue
		}
		if available && p.Price == 0 {
			continue
		}
		resultCount++
		categoryResultCounts[p.Category]++
		key := p.Category + "\x00" + p.Brand + "\x00" + p.Model
		i, ok := index[key]
		if !ok {
			i = len(groups)
			index[key] = i
			groups = append(groups, modelGroup{Category: p.Category, Brand: p.Brand, Model: p.Model, Photo: p.Photo})
		}
		g := &groups[i]
		g.Products = append(g.Products, p)
		if g.Photo == "" {
			g.Photo = p.Photo
		}
		if p.Price > 0 && (g.Starting == 0 || p.Price < g.Starting) {
			g.Starting = p.Price
		}
	}
	if rows.Err() != nil {
		http.Error(w, "database", 500)
		return
	}
	sort.SliceStable(groups, func(i, j int) bool { return showcaseRank(groups[i].Category) < showcaseRank(groups[j].Category) })
	categories, err := catalogCategories(r)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	for i := range categories {
		categories[i].URL = filterURL(r, "cat", categories[i].Name)
		categories[i].Active = categories[i].Name == category
	}
	brands := optionsFromCounts(r, "brand", brand, brandCounts)
	rubrics := optionsFromCounts(r, "rubric", rubric, rubricCounts)
	pageNum, _ := strconv.Atoi(r.URL.Query().Get("catalog_page"))
	if pageNum < 1 {
		pageNum = 1
	}
	start := (pageNum - 1) * 24
	if start > len(groups) {
		start = len(groups)
	}
	end := start + 24
	if end > len(groups) {
		end = len(groups)
	}
	nextQuery := r.URL.Query()
	nextQuery.Set("catalog_page", strconv.Itoa(pageNum+1))
	sections := []catalogSection{}
	sectionIndex := map[string]int{}
	for _, g := range groups[start:end] {
		i, ok := sectionIndex[g.Category]
		if !ok {
			i = len(sections)
			sectionIndex[g.Category] = i
			label := g.Category
			sections = append(sections, catalogSection{Name: g.Category, Label: label, Count: categoryResultCounts[g.Category]})
		}
		sections[i].Groups = append(sections[i].Groups, g)
	}
	// Keep page membership, filters and every configuration unchanged.
	for _, section := range sections {
		sort.SliceStable(section.Groups, func(i, j int) bool { return section.Groups[i].Photo != "" && section.Groups[j].Photo == "" })
	}
	totalProducts := 0
	for _, c := range categories {
		totalProducts += c.Count
	}
	data := struct {
		Sections                                []catalogSection
		Categories, Brands, Rubrics             []catalogOption
		Count, TotalProducts, Page, Pages       int
		Query, Category, Brand, Rubric, NextURL string
		BrandAllURL, RubricAllURL               template.URL
		Available                               bool
	}{
		sections, categories, brands, rubrics, resultCount, totalProducts, pageNum, (len(groups) + 23) / 24, q, category, brand, rubric, "/catalog/?" + nextQuery.Encode(), filterURL(r, "brand", ""), filterURL(r, "rubric", ""), available}
	var b strings.Builder
	if err := catalogTmpl.Execute(&b, data); err != nil {
		http.Error(w, "render", 500)
		return
	}
	render(w, r, "Каталог", template.HTML(b.String()))
}

func productPage(w http.ResponseWriter, r *http.Request) {
	slug := strings.ToLower(strings.Trim(strings.TrimPrefix(r.URL.EscapedPath(), "/product/"), "/"))
	if slug == "" || strings.Contains(slug, "/") {
		http.NotFound(w, r)
		return
	}
	rows, err := pool.Query(r.Context(), productSelect+` AND lower(p.slug)=$1`, slug)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	defer rows.Close()
	if !rows.Next() {
		http.NotFound(w, r)
		return
	}
	p, err := scanProduct(rows)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	rows.Close()
	if p.Category == "" {
		http.NotFound(w, r)
		return
	}
	d := detailsData{product: p}
	var photos []string
	err = pool.QueryRow(r.Context(), `SELECT photos FROM site.products WHERE wp_id=$1 AND active`, p.ID).Scan(&photos)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	for _, photo := range photos {
		if photo != "" {
			d.Gallery = append(d.Gallery, normalizePhoto(photo))
		}
	}
	if p.Model != "" {
		related, err := pool.Query(r.Context(), productSelect+` AND p.category=$1 AND p.brand=$2 AND p.model=$3 ORDER BY p.title,p.wp_id`, p.Raw, p.Brand, p.Model)
		if err != nil {
			http.Error(w, "database", 500)
			return
		}
		defer related.Close()
		for related.Next() {
			q, err := scanProduct(related)
			if err != nil {
				http.Error(w, "database", 500)
				return
			}
			d.Variants = append(d.Variants, q)
		}
		if related.Err() != nil {
			http.Error(w, "database", 500)
			return
		}
		d.Choices = choices(p, d.Variants)
	}
	var b strings.Builder
	if err := productTmpl.Execute(&b, d); err != nil {
		http.Error(w, "render", 500)
		return
	}
	render(w, r, p.Title, template.HTML(b.String()))
}

func main() {
	dsn := os.Getenv("DATABASE_URL")
	if dsn == "" {
		log.Fatal("DATABASE_URL required")
	}
	var err error
	pool, err = pgxpool.New(context.Background(), dsn)
	if err != nil {
		log.Fatal(err)
	}
	defer pool.Close()
	if err = pool.Ping(context.Background()); err != nil {
		log.Fatal(err)
	}
	if len(os.Args) > 1 && os.Args[1] == "create-admin" {
		createAdmin()
		return
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go notificationWorker(ctx)
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet {
			w.WriteHeader(http.StatusMethodNotAllowed)
			return
		}
		if r.URL.Path == "/" {
			homePage(w, r)
			return
		}
		path := strings.Trim(r.URL.Path, "/")
		if strings.Count(path, "/") == 0 && strings.HasSuffix(r.URL.Path, "/") && path != "" {
			page(w, r, path)
			return
		}
		http.NotFound(w, r)
	})
	mux.HandleFunc("GET /catalog/", catalog)
	mux.Handle("/shop/", http.StripPrefix("/shop/", http.FileServer(http.Dir(env("SHOP_UI_DIR", "/var/www/veranda-shop-ui")))))
	mux.HandleFunc("GET /product/", productPage)
	for _, slug := range []string{"about", "delivery", "contacts"} {
		s := slug
		mux.HandleFunc("GET /"+s+"/", func(w http.ResponseWriter, r *http.Request) { page(w, r, s) })
	}
	mux.HandleFunc("GET /request/", requestPage)
	mux.HandleFunc("GET /cart/", func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "/request/", http.StatusMovedPermanently)
	})
	mux.HandleFunc("GET /checkout/", func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "/request/", http.StatusMovedPermanently)
	})
	mux.HandleFunc("POST /api/site/order", placeOrder)
	mux.Handle("/manage/", adminRoutes())
	mux.HandleFunc("GET /robots.txt", robots)
	mux.HandleFunc("GET /sitemap.xml", sitemap)
	mux.HandleFunc("GET /wp-sitemap.xml", sitemap)
	proxyURL, _ := url.Parse("http://127.0.0.1:8149")
	mux.Handle("/api/v1/", httputil.NewSingleHostReverseProxy(proxyURL))
	themeDir := env("THEME_DIR", "/var/www/veranda-wp/wp-content/themes/veranda-theme")
	uploadDir := env("UPLOAD_DIR", "/var/www/veranda-wp/wp-content/uploads")
	themeExtensions := map[string]bool{".css": true, ".js": true, ".png": true, ".jpg": true, ".jpeg": true, ".webp": true, ".gif": true, ".avif": true, ".woff2": true, ".woff": true, ".ico": true}
	uploadExtensions := map[string]bool{".png": true, ".jpg": true, ".jpeg": true, ".webp": true, ".gif": true, ".avif": true, ".pdf": true, ".mp4": true}
	mux.Handle("/wp-content/themes/veranda-theme/", http.StripPrefix("/wp-content/themes/veranda-theme/", allowedFiles(themeDir, themeExtensions)))
	mux.Handle("/wp-content/uploads/", http.StripPrefix("/wp-content/uploads/", allowedFiles(uploadDir, uploadExtensions)))
	mux.Handle("/site-media/", http.StripPrefix("/site-media/", http.FileServer(http.Dir(env("SITE_MEDIA_DIR", "/var/lib/sellbuy/site-uploads")))))
	mux.Handle("/site.js", http.FileServer(http.Dir(env("STATIC_DIR", "/opt/sellbuy/site/static"))))
	mux.Handle("/static/", http.StripPrefix("/static/", http.FileServer(http.Dir(env("STATIC_DIR", "/opt/sellbuy/site/static")))))
	mux.Handle("/site.css", http.FileServer(http.Dir(env("STATIC_DIR", "/opt/sellbuy/site/static"))))
	server := &http.Server{Addr: env("LISTEN", "127.0.0.1:8150"), Handler: mux, ReadHeaderTimeout: 5 * time.Second, IdleTimeout: 60 * time.Second}
	log.Printf("Veranda Go site on %s", server.Addr)
	log.Fatal(server.ListenAndServe())
}

func env(key, def string) string {
	if x := os.Getenv(key); x != "" {
		return x
	}
	return def
}

func allowedFiles(root string, extensions map[string]bool) http.Handler {
	fileServer := http.FileServer(http.Dir(root))
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		name := filepath.Base(r.URL.Path)
		if strings.HasPrefix(name, ".") || !extensions[strings.ToLower(filepath.Ext(name))] {
			http.NotFound(w, r)
			return
		}
		fileServer.ServeHTTP(w, r)
	})
}

func jsonReply(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(v)
}

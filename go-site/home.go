package main

import (
	"bytes"
	"html/template"
	"net/http"
	"net/url"
	"sort"
	"strconv"
	"strings"
)

type homeCategory struct {
	Name, URL, Photo string
	Count            int
}

type homeFeatured struct {
	Title, Category, URL, Photo string
}

type homeData struct {
	Spotlight     homeFeatured
	TotalText     string
	CategoryCount int
	Categories    []homeCategory
	Featured, New []homeFeatured
	Brands        []catalogOption
}

const themeAssets = "/wp-content/themes/veranda-theme/assets/"

// Плитки категорий главной в порядке показа. Ключ — site.products.category.
var homeCategoryOrder = showcaseOrder

// Фото из темы имеют приоритет; для остальных категорий берётся фото первого товара категории из БД.
var themePhotos = map[string]string{
	"Телефоны":   themeAssets + "iphone-18-pro-silver.png",
	"Аксессуары": themeAssets + "category-cases.png",
	"Акустика":   themeAssets + "category-headphones.png",
}

// Категории, из которых берутся карточки «Выбор недели» (последний товар с фото).
var homeFeaturedCategories = []string{"Телефоны", "Планшеты", "Смарт-часы"}

// groupThousands ставит неразрывный пробел между разрядами: 1729 → "1 729".
func groupThousands(n int) string {
	s := strconv.Itoa(n)
	var out []byte
	for i := range s {
		if i > 0 && (len(s)-i)%3 == 0 {
			out = append(out, string('\u00a0')...)
		}
		out = append(out, s[i])
	}
	return string(out)
}

// normalizePhoto переводит абсолютные ссылки на старый домен в относительные: фото отдаёт сам сайт.
func normalizePhoto(p string) string {
	p = strings.Replace(p, "https://verandaby.ru/", "/", 1)
	return strings.Replace(p, "https://verandaby.shop/", "/", 1)
}

// homePhoto возвращает фото плитки: из темы, если есть, иначе dbPhoto.
func homePhoto(category, dbPhoto string) string {
	if p, ok := themePhotos[category]; ok {
		return p
	}
	return dbPhoto
}

// buildHomeCategories выбирает плитки из homeCategoryOrder, которых есть в каталоге.
func buildHomeCategories(counts map[string]int, dbPhotos map[string]string) []homeCategory {
	var out []homeCategory
	for _, name := range homeCategoryOrder {
		n, ok := counts[name]
		if !ok || n == 0 {
			continue
		}
		out = append(out, homeCategory{
			Name:  name,
			Count: n,
			URL:   "/catalog/?cat=" + url.QueryEscape(name),
			Photo: homePhoto(name, dbPhotos[name]),
		})
	}
	return out
}

var homeTmpl = template.Must(template.New("home").Parse(`<main class="journey" id="main">
<div class="habitat" aria-hidden="true"></div>
<section class="chapter opening">
<div class="plate"><img src="/static/pond/iris.webp" alt="" fetchpriority="high"></div>
<div class="copy">
<h1>Техника для<br>вашей жизни</h1>
<p>Телефоны, ноутбуки и аксессуары<br>в московском «Горбушкином дворе».</p>
<a class="enter" href="/catalog/">Открыть каталог <svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" aria-hidden="true"><path d="M4 12h16m-7-7 7 7-7 7"/></svg></a>
</div>
{{with .Spotlight.URL}}<a class="focus-item" href="{{.}}"><img src="/static/pond/iphone-18-pro-silver.png" alt=""><div><small>Apple</small><b>iPhone 18 Pro</b></div><span aria-hidden="true">↗</span></a>{{end}}
<a href="#categories" class="discover"><span aria-hidden="true">↓</span> Категории</a>
</section>
<section class="chapter" id="categories"><div class="world wave"></div><div class="copy">
<h2>Категории</h2>
<nav class="species" aria-label="Популярные категории">{{range .Categories}}
<a href="{{.URL}}">{{if .Photo}}<img src="{{.Photo}}" alt="" loading="lazy">{{else if eq .Name "Смарт-часы"}}<svg class="watch" width="56" height="66" viewBox="0 0 56 66" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="9" y="13" width="38" height="40" rx="12"/><path d="M17 14l2-11h18l2 11M17 52l2 11h18l2-11M28 22v11l9 5M51 24v8"/></svg>{{end}}<span>{{.Name}}</span><small>{{.Count}} позиций</small></a>{{end}}</nav>
<a class="textlink" href="/catalog/">Все категории ↗</a></div></section>
{{template "show" .Featured}}
{{template "light" .New}}
<section class="chapter" id="brands"><div class="world orbit"></div><div class="copy"><h2>Бренды</h2>
<nav aria-label="Бренды" class="makers">{{range .Brands}}<a href="{{.URL}}">{{.Name}}</a>{{end}}</nav>
<a class="textlink" href="/catalog/">{{.TotalText}} позиций в {{.CategoryCount}} категориях ↗</a></div></section>
<section class="chapter" id="story"><div class="world lotus"></div><div class="copy"><h2>Вера и<br>Veranda BY</h2>
<p>В 2007 году Вера начала работать с техникой в сервисе по ремонту телефонов. В октябре 2024 года открыла свой магазин электроники в московском «Горбушкином дворе».</p>
<a class="textlink" href="/about/">История магазина ↗</a></div></section>
<section class="chapter" id="visit"><div class="world pine"></div><div class="copy"><h2>Приезжайте<br>в магазин</h2>
<p>Москва, Багратионовский проезд, 7к3<br>ТЦ «Горбушкин двор», 1 этаж, B1-039<br>Ежедневно с 10:00 до 20:00</p>
<a class="telephone" href="tel:+79030002848">+7 903 000 28 48</a>
<div class="reach"><a class="enter" href="https://t.me/veranda_by39">Telegram ↗</a><a href="/catalog/">В каталог ↗</a><a href="/contacts/">Контакты</a></div>
</div></section>
</main><script type="module" src="/static/pond/journey.js?v=14"></script>
{{define "show"}}<section id="selection" class="chapter showcase" aria-label="Выбор недели">
<div class="copy"><h2>Выбор недели</h2>{{template "slides" .}}</div></section>{{end}}
{{define "light"}}<section id="light" class="chapter showcase" aria-label="Новое в каталоге">
<div class="copy"><h2>Новое в каталоге</h2>{{template "slides" .}}
<div class="lighting" hidden><label>Свет <input type="range" min="0" max="100" value="65" aria-label="Яркость подсветки"></label>
<button aria-label="Шалфейный свет" aria-pressed="true" data-color="136 210 182"></button>
<button aria-label="Золотистый свет" aria-pressed="false" data-color="244 198 127"></button>
<button aria-label="Ледяной свет" aria-pressed="false" data-color="146 191 235"></button></div>
</div></section>{{end}}
{{define "slides"}}<div class="slides" aria-live="polite">
{{range .}}<a class="slide" href="{{.URL}}">
<div class="device"><img src="{{.Photo}}" alt="" loading="lazy" decoding="async"></div>
<span class="model">{{.Title}}</span><span class="textlink">К товару ↗</span>
</a>{{else}}<a href="/catalog/">Открыть каталог ↗</a>{{end}}</div>
{{if gt (len .) 1}}<div class="controls" hidden><button aria-label="Предыдущий товар" data-step="-1">←</button><button aria-label="Следующий товар" data-step="1">→</button></div>{{end}}{{end}}`))

func renderHomeHTML(d homeData) (template.HTML, error) {
	var b bytes.Buffer
	if err := homeTmpl.Execute(&b, d); err != nil {
		return "", err
	}
	return template.HTML(b.String()), nil
}

// homeFromRows собирает данные главной из подсчёта категорий и одного товара с фото на категорию.
func homeFromRows(counts map[string]int, featured map[string]homeFeatured) homeData {
	total := 0
	for _, n := range counts {
		total += n
	}
	dbPhotos := map[string]string{}
	for name, f := range featured {
		dbPhotos[name] = f.Photo
	}
	var cards []homeFeatured
	for _, name := range homeFeaturedCategories {
		if f, ok := featured[name]; ok {
			cards = append(cards, f)
		}
	}
	return homeData{
		TotalText:     groupThousands(total),
		CategoryCount: len(counts),
		Categories:    buildHomeCategories(counts, dbPhotos),
		Featured:      cards,
	}
}

func homePage(w http.ResponseWriter, r *http.Request) {
	counts := map[string]int{}
	rows, err := pool.Query(r.Context(), `SELECT category,brand,model,count(*) FROM site.products WHERE active GROUP BY 1,2,3`)
	if err != nil {
		http.Error(w, "database", http.StatusInternalServerError)
		return
	}
	for rows.Next() {
		var c, b, m string
		var n int
		if err := rows.Scan(&c, &b, &m, &n); err != nil {
			rows.Close()
			http.Error(w, "database", http.StatusInternalServerError)
			return
		}
		if shop := showcaseCategory(c, b, m); shop != "" {
			counts[shop] += n
		}
	}
	rows.Close()
	if rows.Err() != nil {
		http.Error(w, "database", http.StatusInternalServerError)
		return
	}
	// Последний по wp_id активный товар с фото в каждой рубрике витрины.
	featured := map[string]homeFeatured{}
	newest := map[string]int64{}
	rows, err = pool.Query(r.Context(), `SELECT DISTINCT ON (category,brand) category,brand,model,slug,title,photos->>0,wp_id
		FROM site.products WHERE active AND COALESCE(photos->>0,'') <> '' ORDER BY category,brand,wp_id DESC`)
	if err != nil {
		http.Error(w, "database", http.StatusInternalServerError)
		return
	}
	for rows.Next() {
		var category, brand, model, slug, title, photo string
		var id int64
		if err := rows.Scan(&category, &brand, &model, &slug, &title, &photo, &id); err != nil {
			rows.Close()
			http.Error(w, "database", http.StatusInternalServerError)
			return
		}
		shop := showcaseCategory(category, brand, model)
		if shop == "" || id <= newest[shop] {
			continue
		}
		newest[shop] = id
		featured[shop] = homeFeatured{Title: title, Category: shop, URL: "/product/" + slug + "/", Photo: normalizePhoto(photo)}
	}
	rows.Close()
	if rows.Err() != nil {
		http.Error(w, "database", http.StatusInternalServerError)
		return
	}
	d := homeFromRows(counts, featured)
	// Keep the approved studio photograph only while its silver configuration exists.
	var spotlight string
	if err = pool.QueryRow(r.Context(), `SELECT coalesce((SELECT slug FROM site.products WHERE active AND model='iPhone 18 Pro' AND brand='Apple' AND title ILIKE '%Silver%' ORDER BY wp_id DESC LIMIT 1),'')`).Scan(&spotlight); err != nil {
		http.Error(w, "database", 500)
		return
	}
	if spotlight != "" {
		d.Spotlight.URL = "/product/" + spotlight + "/"
	}

	// Prefer the actual catalog image where the legacy theme has an editorial composite.
	for i, c := range d.Categories {
		if photo := featured[c.Name].Photo; photo != "" && (c.Name == "Акустика" || c.Name == "Аксессуары") {
			d.Categories[i].Photo = photo
		}
	}
	// Recently added models, not a claim about a manufacturer's release date.
	rows, err = pool.Query(r.Context(), `SELECT DISTINCT ON (category,brand) category,brand,model,slug,title,photos->>0,wp_id FROM site.products
 WHERE active AND category IN ('Наушники','Часы','Консоли','Акустика','Умные колонки') AND COALESCE(photos->>0,'') <> ''
 ORDER BY category,brand,wp_id DESC`)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	type fresh struct {
		f  homeFeatured
		id int64
	}
	latest := map[string]fresh{}
	for rows.Next() {
		var c, brand, model, slug, title, photo string
		var id int64
		if err = rows.Scan(&c, &brand, &model, &slug, &title, &photo, &id); err != nil {
			rows.Close()
			http.Error(w, "database", 500)
			return
		}
		shop := showcaseCategory(c, brand, model)
		if shop == "" || id <= latest[shop].id {
			continue
		}
		latest[shop] = fresh{homeFeatured{Title: title, Category: shop, URL: "/product/" + slug + "/", Photo: normalizePhoto(photo)}, id}
	}
	rows.Close()
	if rows.Err() != nil {
		http.Error(w, "database", 500)
		return
	}
	var fl []fresh
	for _, f := range latest {
		fl = append(fl, f)
	}
	sort.Slice(fl, func(i, j int) bool { return fl[i].id > fl[j].id })
	for i := 0; i < len(fl) && i < 3; i++ {
		d.New = append(d.New, fl[i].f)
	}
	rows, err = pool.Query(r.Context(), `SELECT DISTINCT brand FROM site.products WHERE active AND brand<>'' AND category IN ('Телефоны','Планшеты','Часы','Акустика','Умные колонки','Наушники','Консоли','Игры','Чехлы','Аксессуары') AND lower(brand)<>'pitaka'`)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	for rows.Next() {
		var name string
		if err = rows.Scan(&name); err != nil {
			rows.Close()
			http.Error(w, "database", 500)
			return
		}
		d.Brands = append(d.Brands, catalogOption{Name: name, URL: filterURL(r, "brand", name)})
	}
	rows.Close()
	if rows.Err() != nil {
		http.Error(w, "database", 500)
		return
	}
	sort.Slice(d.Brands, func(i, j int) bool { return d.Brands[i].Name < d.Brands[j].Name })
	content, err := renderHomeHTML(d)
	if err != nil {
		http.Error(w, "template", http.StatusInternalServerError)
		return
	}
	render(w, r, "Техника для вашей жизни", content)
}

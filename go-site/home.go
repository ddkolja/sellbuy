package main

import (
	"bytes"
	"html/template"
	"net/http"
	"net/url"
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
	TotalText     string
	CategoryCount int
	Categories    []homeCategory
	Featured      []homeFeatured
}

const themeAssets = "/wp-content/themes/veranda-theme/assets/"

// Плитки категорий главной в порядке показа. Ключ — site.products.category.
var homeCategoryOrder = []string{"Телефоны", "Чехлы", "Наушники", "Планшеты", "Часы", "Ноутбуки"}

// Фото из темы имеют приоритет; для остальных категорий берётся фото первого товара категории из БД.
var themePhotos = map[string]string{
	"Телефоны": themeAssets + "iphone-18-pro-silver.png",
	"Чехлы":    themeAssets + "category-cases.png",
	"Наушники": themeAssets + "category-headphones.png",
}

// Категории, из которых берутся карточки «Выбор недели» (последний товар с фото).
var homeFeaturedCategories = []string{"Телефоны", "Планшеты", "Ноутбуки"}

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

var homeTmpl = template.Must(template.New("home").Parse(`<main class="hm">
<section class="hm-hero">
  <div class="hm-hero__copy">
    <span class="hm-eyebrow">Техника с человеческим подходом</span>
    <h1>Техника для вашей жизни.</h1>
    <p>Точная модель. Нужная комплектация. Поможем выбрать и проверим цену перед покупкой.</p>
    <a class="hm-btn hm-btn--light" href="/catalog/">Открыть каталог <span aria-hidden="true">↗</span></a>
  </div>
  <a class="hm-hero__visual" href="/catalog/" aria-label="Открыть каталог">
    <img src="` + themeAssets + `iphone-duo-night-sky.png" alt="" fetchpriority="high">
  </a>
</section>
<ul class="hm-strip">
  <li>Цену и наличие проверим перед покупкой</li>
  <li>Москва, ТЦ «Горбушкин двор», 1 этаж</li>
</ul>
<section class="hm-section">
  <div class="hm-title"><h2>Популярные категории</h2><a class="hm-link" href="/catalog/">Весь каталог →</a></div>
  <div class="hm-cats">{{range .Categories}}
    <a class="hm-cat{{if not .Photo}} hm-cat--plain{{end}}" href="{{.URL}}">{{if .Photo}}<img src="{{.Photo}}" alt="" loading="lazy">{{end}}<span class="hm-cat__shade" aria-hidden="true"></span><span class="hm-cat__text"><strong>{{.Name}}</strong><span>{{.Count}} позиций</span></span></a>{{end}}
  </div>
</section>
<section class="hm-section">
  <div class="hm-title"><h2>Выбор недели</h2><a class="hm-link" href="/catalog/">Весь каталог →</a></div>
  <div class="hm-featured">{{range .Featured}}
    <a class="hm-card" href="{{.URL}}"><span class="hm-card__photo"><img src="{{.Photo}}" alt="" loading="lazy"></span><span class="hm-card__cat">{{.Category}}</span><span class="hm-card__row"><strong>{{.Title}}</strong><span class="hm-card__go" aria-hidden="true">→</span></span></a>{{end}}
    <a class="hm-card hm-card--stat" href="/catalog/"><span class="hm-eyebrow">КАТАЛОГ</span><span class="hm-stat">{{.TotalText}}</span><span>позиций в {{.CategoryCount}} категориях</span><strong>Открыть каталог →</strong></a>
  </div>
</section>
<section class="hm-promo">
  <div class="hm-promo__copy"><h2>Выбирайте<br>с уверенностью.</h2><p>Подберём устройство, уточним цену и наличие перед покупкой.</p><a class="hm-btn hm-btn--light" href="/contacts/">Написать в Telegram</a></div>
  <img class="hm-promo__img" src="` + themeAssets + `veranda-living-room-v2.webp" alt="" loading="lazy" width="1672" height="941">
</section>
<section class="hm-steps">
  <div class="hm-step"><span>01</span><b>Точная модель</b><p>Подберём устройство под ваши задачи.</p></div>
  <div class="hm-step"><span>02</span><b>Нужная комплектация</b><p>Память, цвет и аксессуары, всё уточним заранее.</p></div>
  <div class="hm-step"><span>03</span><b>Цена и наличие</b><p>Менеджер подтвердит стоимость до покупки.</p></div>
</section>
</main>`))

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
	rows, err := pool.Query(r.Context(), `SELECT category, count(*) FROM site.products WHERE active GROUP BY category`)
	if err != nil {
		http.Error(w, "database", http.StatusInternalServerError)
		return
	}
	for rows.Next() {
		var name string
		var n int
		if err := rows.Scan(&name, &n); err != nil {
			rows.Close()
			http.Error(w, "database", http.StatusInternalServerError)
			return
		}
		counts[name] = n
	}
	rows.Close()
	if rows.Err() != nil {
		http.Error(w, "database", http.StatusInternalServerError)
		return
	}
	// Последний по wp_id активный товар с фото в каждой категории.
	featured := map[string]homeFeatured{}
	rows, err = pool.Query(r.Context(), `SELECT DISTINCT ON (category) category, slug, title, photos->>0
		FROM site.products WHERE active AND COALESCE(photos->>0,'') <> '' ORDER BY category, wp_id DESC`)
	if err != nil {
		http.Error(w, "database", http.StatusInternalServerError)
		return
	}
	for rows.Next() {
		var category, slug, title, photo string
		if err := rows.Scan(&category, &slug, &title, &photo); err != nil {
			rows.Close()
			http.Error(w, "database", http.StatusInternalServerError)
			return
		}
		featured[category] = homeFeatured{Title: title, Category: category, URL: "/product/" + slug + "/", Photo: normalizePhoto(photo)}
	}
	rows.Close()
	if rows.Err() != nil {
		http.Error(w, "database", http.StatusInternalServerError)
		return
	}
	content, err := renderHomeHTML(homeFromRows(counts, featured))
	if err != nil {
		http.Error(w, "template", http.StatusInternalServerError)
		return
	}
	render(w, r, "Техника для вашей жизни", content)
}

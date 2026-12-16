package main

import "html/template"

// variantsWord возвращает правильное склонение слова «вариант» для n.
func variantsWord(n int) string {
	m100, m10 := n%100, n%10
	switch {
	case m100 >= 11 && m100 <= 14:
		return "вариантов"
	case m10 == 1:
		return "вариант"
	case m10 >= 2 && m10 <= 4:
		return "варианта"
	}
	return "вариантов"
}

var catalogTmpl = template.Must(template.New("catalog").Funcs(template.FuncMap{"variants": variantsWord}).Parse(`<main class="page-wrap"><div class="container">
<div id="veranda-catalog" class="veranda-catalog">
<div class="catalog-intro"><span class="eyebrow">VERANDA BY / КАТАЛОГ</span><h1>{{if .Query}}{{.Query}}{{else if .Category}}{{.Category}}{{else}}Каталог{{end}}</h1><p>Выберите категорию или найдите нужную модель.</p></div>
<details class="catalog-directory" open><summary>Категории <span aria-hidden="true">⌄</span></summary>
<nav class="catalog-category-nav" aria-label="Категории товаров"><a class="catalog-category-link {{if not .Category}}is-active{{end}}" href="/catalog/"><strong>Все товары</strong><span>{{.TotalProducts}}</span></a>
{{range .Categories}}<a class="catalog-category-link {{if .Active}}is-active{{end}}" href="{{.URL}}"><strong>{{.Label}}</strong><span>{{.Count}}</span></a>{{end}}</nav></details>
{{if .Rubrics}}<nav class="catalog-rubric-nav" aria-label="Разделы каталога"><a class="catalog-rubric-link {{if not .Rubric}}is-active{{end}}" href="{{.RubricAllURL}}">Все разделы</a>{{range .Rubrics}}<a class="catalog-rubric-link {{if .Active}}is-active{{end}}" href="{{.URL}}">{{.Label}} <small>{{.Count}}</small></a>{{end}}</nav>{{end}}
<form class="catalog-filters" method="get" action="/catalog/"><label><span>Поиск устройства</span><input name="q" type="search" value="{{.Query}}" placeholder="Модель, цвет или память"></label>
<label><span>Категория</span><select name="cat"><option value="">Все категории</option>{{range .Categories}}<option value="{{.Name}}" {{if .Active}}selected{{end}}>{{.Label}}</option>{{end}}</select></label>
<label><span>Бренд</span><select name="brand"><option value="">Все бренды</option>{{range .Brands}}<option value="{{.Name}}" {{if .Active}}selected{{end}}>{{.Label}}</option>{{end}}</select></label>
<label class="catalog-available"><input type="checkbox" name="available" value="1" {{if .Available}}checked{{end}}><span>В наличии</span></label><button class="button" type="submit">Показать</button></form>
{{if .Brands}}<div class="catalog-brand-nav" aria-label="Бренды"><a class="catalog-brand-link" href="{{.BrandAllURL}}">Все бренды</a>{{range .Brands}}<a class="catalog-brand-link {{if .Active}}is-active{{end}}" href="{{.URL}}">{{.Label}} <small>{{.Count}}</small></a>{{end}}</div>{{end}}
<p class="catalog-result-count">Найдено {{.Count}} товаров</p>
{{range .Sections}}<section class="catalog-category-section"><div class="catalog-category-heading"><h2>{{.Label}}</h2><span>{{.Count}} товаров</span></div><div class="catalog-groups">
{{range .Groups}}<details class="model-card"><summary class="model-card__summary"><span class="model-preview">{{if .Photo}}<img class="model-preview__image" src="{{.Photo}}" alt="" loading="lazy">{{else}}<span class="model-preview__brand">{{.Brand}}</span>{{end}}</span>
<span class="model-card__identity"><small>{{.Brand}} · {{.Category}}</small><strong>{{.Model}}</strong><em>{{len .Products}} {{variants (len .Products)}}</em></span><span class="model-card__starting">{{if .Starting}}<span class="catalog-stock">В наличии</span> от {{.Starting}} ₽{{else}}Узнать цену{{end}}</span><span class="model-card__chevron" aria-hidden="true">⌄</span></summary>
<div class="model-variants">{{range .Products}}<div class="site-variant"><a href="{{.URL}}">{{.Title}}</a><span>{{if .Price}}{{.Price}} ₽{{else}}Цена по запросу{{end}}</span><button class="button site-add" type="button" data-id="{{.ID}}" data-name="{{.Title}}" data-price="{{.Price}}">В корзину</button></div>{{end}}</div></details>{{end}}
</div></section>{{end}}{{if lt .Page .Pages}}<a class="catalog-load-more" href="{{.NextURL}}">Показать ещё товары</a>{{end}}</div></div></main>`))

var productTmpl = template.Must(template.New("product").Parse(`<main class="page-wrap"><div class="container"><nav class="site-breadcrumb"><a href="/catalog/">Каталог</a> / {{.Category}} / {{.Brand}}</nav>
<div class="site-product"><div class="site-product__image">{{if .Photo}}<img src="{{.Photo}}" alt="{{.Title}}">{{end}}</div><div><span class="eyebrow">{{.Brand}} / {{.Model}}</span><h1>{{.Title}}</h1>
<p class="site-product__price">{{if .Price}}{{.Price}} ₽{{else}}Цена по запросу{{end}}</p><p>Менеджер подтвердит наличие и окончательную цену перед покупкой.</p>
<button class="button site-add" type="button" data-id="{{.ID}}" data-name="{{.Title}}" data-price="{{.Price}}">Добавить в корзину</button>
<div class="site-product__description">{{.Description}}</div></div></div></div></main>`))

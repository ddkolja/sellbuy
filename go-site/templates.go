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
<div class="catalog-intro"><h1>{{if .Query}}{{.Query}}{{else if .Category}}{{.Category}}{{else}}Каталог{{end}}</h1><a href="/catalog/">Сбросить фильтры</a></div>
<details class="catalog-directory"><summary>Все категории</summary>
<nav class="catalog-category-nav" aria-label="Категории товаров"><a class="catalog-category-link {{if not .Category}}is-active{{end}}" href="/catalog/"><strong>Все товары</strong><span>{{.TotalProducts}}</span></a>
{{range .Categories}}<a class="catalog-category-link {{if .Active}}is-active{{end}}" href="{{.URL}}"><strong>{{.Label}}</strong><span>{{.Count}}</span></a>{{end}}</nav></details>
{{if .Rubrics}}<nav class="catalog-rubric-nav" aria-label="Разделы каталога"><a class="catalog-rubric-link {{if not .Rubric}}is-active{{end}}" href="{{.RubricAllURL}}">Все разделы</a>{{range .Rubrics}}<a class="catalog-rubric-link {{if .Active}}is-active{{end}}" href="{{.URL}}">{{.Label}} <small>{{.Count}}</small></a>{{end}}</nav>{{end}}
<form class="catalog-filters" method="get" action="/catalog/"><label><span>Поиск устройства</span><input id="search" name="q" type="search" value="{{.Query}}" placeholder="Модель, цвет или память"></label>
<label><span>Категория</span><select name="cat"><option value="">Все категории</option>{{range .Categories}}<option value="{{.Name}}" {{if .Active}}selected{{end}}>{{.Label}}</option>{{end}}</select></label>
<label><span>Бренд</span><select name="brand"><option value="">Все бренды</option>{{range .Brands}}<option value="{{.Name}}" {{if .Active}}selected{{end}}>{{.Label}}</option>{{end}}</select></label>
<label class="catalog-available"><input type="checkbox" name="available" value="1" {{if .Available}}checked{{end}}><span>В наличии</span></label><button class="button" type="submit">Показать</button></form>
{{if .Brands}}<div class="catalog-brand-nav" aria-label="Бренды"><a class="catalog-brand-link" href="{{.BrandAllURL}}">Все бренды</a>{{range .Brands}}<a class="catalog-brand-link {{if .Active}}is-active{{end}}" href="{{.URL}}">{{.Label}} <small>{{.Count}}</small></a>{{end}}</div>{{end}}
<p class="catalog-result-count">Конфигураций по вашему запросу — {{.Count}}</p>{{if not .Sections}}<h2>Товаров не найдено</h2><p>Попробуйте изменить запрос или <a href="/catalog/">сбросить фильтры</a>.</p>{{end}}
{{range .Sections}}<section class="catalog-category-section"><div class="catalog-category-heading"><h2>{{.Label}}</h2><span>{{.Count}} {{variants .Count}}</span></div><div class="catalog-groups">
{{range .Groups}}<article class="model-card"><a class="model-card__summary" href="{{.Landing.URL}}"><span class="model-preview">{{if .Photo}}<img class="model-preview__image" src="{{if .Landing.Photo}}{{.Landing.Photo}}{{else}}{{.Photo}}{{end}}" alt="" loading="lazy">{{else}}<span class="model-preview__brand">{{.Brand}}</span>{{end}}</span>
<span class="model-card__identity"><small>{{.Brand}} · {{.Category}}</small><strong>{{.Model}}</strong><em>{{len .Products}} {{variants (len .Products)}}</em></span><span class="model-card__starting">{{if .Starting}}<span class="catalog-stock">В наличии</span> от {{.Starting}} ₽{{else}}Узнать цену{{end}}</span></a><details class="quick"><summary>Выбрать вариант</summary>
<div class="model-variants">{{range .Products}}<div class="site-variant"><a href="{{.URL}}">{{.Title}}</a><span>{{if .Price}}{{.Price}} ₽{{else}}Цена по запросу{{end}}</span><button class="button site-add" type="button" data-id="{{.ID}}" data-name="{{.Title}}" data-price="{{.Price}}">В корзину</button></div>{{end}}</div></details></article>{{end}}
</div></section>{{end}}{{if lt .Page .Pages}}<a class="catalog-load-more" href="{{.NextURL}}">Показать ещё товары</a>{{end}}</div></div></main>`))

var productTmpl = template.Must(template.New("product").Parse(`<main class="page-wrap"><div class="container">
<nav class="site-breadcrumb" aria-label="Категории"><a href="/catalog/">Каталог</a> / <a href="/catalog/?cat={{.Category}}">{{.Category}}</a> / <a href="/catalog/?brand={{.Brand}}">{{.Brand}}</a></nav>
<div class="site-product"><div class="gallery">
<div class="site-product__image">{{if .Gallery}}<a id="zoom" href="{{index .Gallery 0}}" aria-label="Увеличить фотографию"><img src="{{index .Gallery 0}}" alt="{{.Title}}"></a>{{else}}<span>{{.Brand}} · Фото пока нет</span>{{end}}</div>
{{if gt (len .Gallery) 1}}<nav aria-label="Фотографии товара" class="thumbs">{{range $i,$p:=.Gallery}}<a href="{{$p}}" {{if eq $i 0}}aria-current="true"{{end}}><img loading="lazy" src="{{$p}}" alt="Фото {{$.Title}}"></a>{{end}}</nav>{{end}}</div>
<div class="product-info"><small>{{.Brand}} / {{.Category}}</small><h1>{{.Title}}</h1>
<p class="site-product__price">{{if .Price}}{{.Price}} ₽ <small>В наличии</small>{{else}}Цена по запросу{{end}}</p>
{{range .Choices}}<div class="choices"><h2>{{.Label}}</h2>{{range .Options}}<a href="{{.Product.URL}}" {{if .Current}}aria-current="page"{{end}}>{{.Value}}</a>{{end}}</div>{{end}}
{{if gt (len .Variants) 1}}<details class="quick"><summary>Все комплектации ({{len .Variants}})</summary><div class="model-variants">{{range .Variants}}<a href="{{.URL}}" {{if eq .ID $.ID}}aria-current="page"{{end}}>{{.Title}} <strong>{{if .Price}}{{.Price}} ₽{{else}}По запросу{{end}}</strong></a>{{end}}</div></details>{{end}}
<button class="button site-add" type="button" data-id="{{.ID}}" data-name="{{.Title}}" data-price="{{.Price}}">Добавить в корзину</button>
<p>Менеджер подтвердит наличие и окончательную цену перед покупкой.</p>
<a href="/delivery/">Доставка и оплата</a>
{{if .Description}}<div class="site-product__description"><h2>О товаре</h2>{{.Description}}</div>{{end}}</div></div></div></main>`))

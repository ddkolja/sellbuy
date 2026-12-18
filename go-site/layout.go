package main

import "html/template"

// layout — общая оболочка всех публичных страниц: шапка, футер, виджет связи.
// Классы JS-хуков (#cart-count, .menu-toggle, #mobile-menu, .contact-widget*) не менять: их использует static/site.js.
var layout = template.Must(template.New("layout").Parse(`<!doctype html><html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{.Title}} — Veranda BY</title>
<link rel="canonical" href="https://verandaby.shop{{.Canonical}}">
<link rel="icon" type="image/png" href="/wp-content/themes/veranda-theme/assets/veranda-logo.png">
<link rel="stylesheet" href="/static/fonts/fonts.css?v=pond1">
<link rel="stylesheet" href="/site.css?v=pond2">{{if eq .Canonical "/"}}<link rel="stylesheet" href="/static/pond/journey.css?v=12">{{end}}</head><body>
<header class="vh"><div class="vh__inner">
<a class="vh__brand" href="/"><img src="/static/pond/veranda-logo.png" alt="Veranda BY"></a>
<nav class="vh__nav" aria-label="Основное меню"><a href="/catalog/">Каталог</a><a href="/about/">О нас</a><a href="/delivery/">Доставка и оплата</a><a href="/contacts/">Контакты</a></nav>
<div class="vh__actions">
<a class="vh__icon" href="/catalog/#search" aria-label="Поиск по каталогу"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"></circle><path d="M20 20l-4-4"></path></svg></a>
<a class="vh__cart" href="/request/"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 8h12l-1 12H7L6 8z"></path><path d="M9 8a3 3 0 016 0"></path></svg><span><span class="basket-label">Корзина</span> <span aria-live="polite" id="cart-count">0</span></span></a>
<button class="menu-toggle" aria-label="Открыть меню" aria-controls="mobile-menu" aria-expanded="false" type="button">☰</button>
</div>
</div>
<div class="mobile-menu" id="mobile-menu" hidden><div class="container"><a href="/catalog/">Каталог</a><a href="/about/">О нас</a><a href="/delivery/">Доставка и оплата</a><a href="/contacts/">Контакты</a><a href="/request/">Корзина</a><a href="tel:+79030002848">+7 903 000 28 48</a></div></div>
</header>
{{.Content}}
<footer class="vf"><div class="vf__inner">
<div class="vf__grid">
<div><div class="vf__brand">Veranda BY</div><p>Техника с человеческим подходом.</p></div>
<div><h4>Каталог</h4><a href="/catalog/?cat=%D0%A2%D0%B5%D0%BB%D0%B5%D1%84%D0%BE%D0%BD%D1%8B">Телефоны</a><a href="/catalog/?cat=%D0%9F%D0%BB%D0%B0%D0%BD%D1%88%D0%B5%D1%82%D1%8B">Планшеты</a><a href="/catalog/?cat=%D0%A1%D0%BC%D0%B0%D1%80%D1%82-%D1%87%D0%B0%D1%81%D1%8B">Смарт-часы</a><a href="/catalog/?cat=%D0%90%D0%BA%D1%83%D1%81%D1%82%D0%B8%D0%BA%D0%B0">Акустика</a><a href="/catalog/?cat=%D0%9A%D0%BE%D0%BD%D1%81%D0%BE%D0%BB%D0%B8">Консоли</a><a href="/catalog/?cat=%D0%90%D0%BA%D1%81%D0%B5%D1%81%D1%81%D1%83%D0%B0%D1%80%D1%8B">Аксессуары</a></div>
<div><h4>Магазин</h4><a href="/about/">О нас</a><a href="/delivery/">Доставка и оплата</a><a href="/request/">Корзина</a><a href="/contacts/">Контакты</a></div>
<div><h4>Контакты</h4><p>Багратионовский проезд, 7к3<br>ТЦ «Горбушкин двор», 1 этаж, B1-039</p><p class="vf__muted">Ежедневно, 10:00–20:00</p><a href="tel:+79030002848">+7 903 000 28 48</a><a href="https://t.me/veranda_by39" target="_blank" rel="noopener noreferrer">t.me/veranda_by39</a></div>
</div>
<div class="vf__word" aria-hidden="true">Veranda BY</div>
<div class="vf__bottom"><span>© {{.Year}} Veranda BY</span><span>Перед покупкой менеджер подтвердит цену и наличие</span></div>
</div></footer>
<div class="contact-widget" id="contact-widget"><div class="contact-widget__panel" id="contact-widget-panel" hidden><div class="contact-widget__heading"><strong>Напишите нам</strong><span>Подскажем по товару и проверим цену.</span></div><a class="contact-widget__link" href="https://t.me/veranda_by39" target="_blank" rel="noopener noreferrer">Telegram ↗</a><a class="contact-widget__link" href="tel:+79030002848">Позвонить +7 903 000 28 48 ↗</a><a class="contact-widget__request" href="/request/">Проверить цену товаров в корзине →</a></div><button class="contact-widget__toggle" type="button" aria-controls="contact-widget-panel" aria-expanded="false" aria-label="Связаться"><svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M21 11a9 9 0 0 1-12 8.5L4 21l1.2-5A9 9 0 1 1 21 11Z"/><path d="M8 10h8m-8 4h5"/></svg></button></div>
<script src="/site.js?v=pond1" defer></script></body></html>`))

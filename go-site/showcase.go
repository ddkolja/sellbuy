package main

import (
	"regexp"
	"strings"
)

// Витрина — это то, что видит покупатель. Её рубрики задала владелица магазина:
// Телефоны, Планшеты, Смарт-часы, Акустика, Консоли, Аксессуары.
// В базе (site.products.category) категории мельче и грязнее; здесь они сводятся к витрине.
// Всё, что не попало в витрину, на сайте не показывается (данные не удаляются).
var showcaseOrder = []string{"Телефоны", "Планшеты", "Смарт-часы", "Акустика", "Консоли", "Аксессуары"}

// Бренды, которые нельзя показывать ни при каких категориях (карантин по решению владелицы).
var hiddenBrands = map[string]bool{"pitaka": true}

// shopCategories — категории базы, которые попадают на витрину (для SQL-фильтров).
var shopCategories = []string{"Телефоны", "Планшеты", "Часы", "Акустика", "Умные колонки", "Наушники", "Консоли", "Игры", "Чехлы", "Аксессуары"}

// showcaseCategory возвращает рубрику витрины или "" для скрытого товара.
func showcaseCategory(category, brand, model string) string {
	if hiddenBrands[strings.ToLower(strings.TrimSpace(brand))] {
		return ""
	}
	switch category {
	case "Телефоны", "Планшеты":
		return category
	case "Часы":
		return "Смарт-часы"
	case "Акустика", "Умные колонки", "Наушники":
		return "Акустика"
	case "Консоли", "Игры":
		return "Консоли"
	case "Чехлы":
		return "Аксессуары"
	case "Аксессуары":
		if strings.Contains(strings.ToLower(model), "dualsense") {
			return "Консоли"
		}
		return "Аксессуары"
	}
	return ""
}

func showcaseRank(name string) int {
	for i, n := range showcaseOrder {
		if n == name {
			return i
		}
	}
	return len(showcaseOrder)
}

var (
	iphoneRubricRE = regexp.MustCompile(`(?i)\biPhone\s*(\d{1,2})\b`)
	galaxyRubricRE = regexp.MustCompile(`(?i)\bGalaxy\s*(S\d{2})\b`)
)

var seRE = regexp.MustCompile(`\bSE\b`)

// rubricPriority — рубрики, которые идут раньше остальных (по порядку), независимо от числа товаров.
var rubricPriority = []string{"Консоли", "Геймпады", "Игры", "Портативные колонки", "Умные колонки", "Наушники"}

func rubricRank(name string) int {
	for i, n := range rubricPriority {
		if n == name {
			return i
		}
	}
	return len(rubricPriority)
}

func has(s string, needles ...string) bool {
	s = strings.ToLower(s)
	for _, n := range needles {
		if strings.Contains(s, strings.ToLower(n)) {
			return true
		}
	}
	return false
}

// catalogRubric — раздел внутри рубрики (кнопки-фильтры над каталогом).
func catalogRubric(category, brand, model string) string {
	switch category {
	case "Телефоны":
		switch brand {
		case "Apple":
			return "iPhone"
		case "Samsung":
			return "Galaxy"
		case "Google":
			return "Pixel"
		case "Xiaomi":
			return "Xiaomi и Poco"
		}
		return brand
	case "Планшеты":
		switch {
		case has(model, "mini"):
			return "iPad mini"
		case has(model, "Pro"):
			return "iPad Pro"
		case has(model, "Air"):
			return "iPad Air"
		}
		return "iPad"
	case "Часы":
		switch brand {
		case "Apple":
			switch {
			case has(model, "Ultra"):
				return "Apple Watch Ultra"
			case seRE.MatchString(model):
				return "Apple Watch SE"
			}
			return "Apple Watch Series"
		case "Samsung":
			return "Galaxy Watch"
		}
		return brand
	case "Наушники":
		return "Наушники"
	case "Умные колонки":
		return "Умные колонки"
	case "Акустика":
		return "Портативные колонки"
	case "Консоли":
		return "Консоли"
	case "Игры":
		return "Игры"
	case "Чехлы":
		if m := iphoneRubricRE.FindStringSubmatch(model); m != nil {
			return "Чехлы для iPhone"
		}
		if galaxyRubricRE.MatchString(model) {
			return "Чехлы для Galaxy"
		}
		switch {
		case has(model, "iPad"):
			return "Чехлы для iPad"
		case has(model, "AirPods"):
			return "Чехлы для AirPods"
		case has(model, "iPhone"):
			return "Чехлы для iPhone"
		case has(model, "Galaxy"):
			return "Чехлы для Galaxy"
		}
		return "Другие чехлы"
	case "Аксессуары":
		switch {
		case has(model, "dualsense"):
			return "Геймпады"
		case has(model, "keyboard", "mouse", "trackpad"):
			return "Клавиатуры и мыши"
		case has(model, "pencil"):
			return "Стилусы"
		case has(model, "adapter", "magsafe", "charger"):
			return "Зарядки"
		case has(brand, "plaud"):
			return "Диктофоны"
		}
		return "Прочее"
	}
	return brand
}

// oldCategoryNames переводит старые названия категорий из закладок и ссылок в рубрики витрины.
func oldCategoryNames(name string) string {
	switch name {
	case "Часы":
		return "Смарт-часы"
	case "Чехлы":
		return "Аксессуары"
	case "Умные колонки", "Наушники":
		return "Акустика"
	}
	return name
}

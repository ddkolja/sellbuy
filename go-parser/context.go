package main

import (
	"regexp"
	"strings"
)

// Контекст раздела прайса. Поставщики пишут заголовок «📱iPhone📱», а строки под
// ним — «18 Pro 256 Gb Glacier - 107500» без слова iPhone (в Python это
// _apply_context). Здесь намеренно узко: контекст только «iPhone», и он
// добавляется лишь к строкам, которые начинаются с поколения (13–19, 17e) или
// «Air». Любой другой короткий заголовок без цены контекст сбрасывает.

var (
	ipGenStartRE = regexp.MustCompile(`(?i)^(?:1[3-9]e?|air)\b`)
	headerWordRE = regexp.MustCompile(`[\p{L}\p{N}]+`)
)

// headerContext обновляет контекст по строке без цены.
func headerContext(line, prev string) string {
	text := strings.TrimSpace(emojiRE.ReplaceAllString(line, " "))
	if text == "" || len([]rune(text)) > 40 {
		return prev // пустая или длинная строка — не заголовок
	}
	words := headerWordRE.FindAllString(strings.ToLower(text), -1)
	switch strings.Join(words, " ") {
	case "iphone", "iphones", "apple iphone":
		return "iPhone"
	}
	return "" // другой заголовок: контекст iPhone больше не действует
}

// applySectionContext добавляет «iPhone» к строке без бренда внутри раздела iPhone.
func applySectionContext(name, ctx string) string {
	if ctx != "iPhone" || strings.Contains(strings.ToLower(name), "iphone") || !ipGenStartRE.MatchString(name) {
		return name
	}
	return "iPhone " + name
}

package main

import (
	"fmt"
	"html/template"
	"net/http"
	"strconv"
	"strings"
)

// adminPrices lets an operator explicitly bind supplier spelling to a catalog
// variant. No unmatched candidate is published automatically.
func adminPrices(w http.ResponseWriter, r *http.Request) {
	if r.Method == http.MethodPost {
		r.Body = http.MaxBytesReader(w, r.Body, 4096)
		if r.ParseForm() != nil {
			http.Error(w, "invalid", 400)
			return
		}
		sourceID, sourceErr := strconv.ParseInt(r.FormValue("source_id"), 10, 64)
		variantID, variantErr := strconv.ParseInt(r.FormValue("variant_id"), 10, 64)
		name := strings.TrimSpace(r.FormValue("name"))
		if sourceErr != nil || variantErr != nil || sourceID <= 0 || variantID <= 0 || len(name) < 2 || len(name) > 300 {
			http.Error(w, "invalid", 400)
			return
		}
		var queued int
		err := pool.QueryRow(r.Context(), `SELECT catalog.approve_variant_alias($1,$2,$3)`, sourceID, name, variantID).Scan(&queued)
		if err != nil {
			http.Error(w, "mapping failed", 400)
			return
		}
		http.Redirect(w, r, "/manage/prices?queued="+strconv.Itoa(queued), http.StatusSeeOther)
		return
	}
	candidateQ := strings.TrimSpace(r.URL.Query().Get("candidate_q"))
	variantQ := strings.TrimSpace(r.URL.Query().Get("variant_q"))
	if len(candidateQ) > 120 || len(variantQ) > 120 {
		http.Error(w, "invalid", 400)
		return
	}
	var b strings.Builder
	b.WriteString(`<p>Укажите точный ID варианта для названия поставщика. После сохранения парсер повторно проверит сообщения и пересчитает цены.</p>`)
	if n := r.URL.Query().Get("queued"); n != "" {
		fmt.Fprintf(&b, `<p class="manage-success">Поставлено на повторный разбор сообщений: %s.</p>`, template.HTMLEscapeString(n))
	}
	fmt.Fprintf(&b, `<form method="get"><label>Название поставщика <input name="candidate_q" value="%s"></label><label>Вариант каталога <input name="variant_q" value="%s"></label><button>Найти</button></form>`, template.HTMLEscapeString(candidateQ), template.HTMLEscapeString(variantQ))
	variants, err := pool.Query(r.Context(), `SELECT v.id,v.display_name FROM catalog.variants v JOIN catalog.models m ON m.id=v.model_id
		WHERE v.status IN ('active','draft') AND m.status='active' AND ($1='' OR v.display_name ILIKE '%'||$1||'%')
		ORDER BY v.display_name LIMIT 100`, variantQ)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	b.WriteString(`<h2>Варианты каталога</h2><p>Найдите нужный вариант и скопируйте его ID в строку поставщика.</p><table><tr><th>ID</th><th>Вариант</th></tr>`)
	for variants.Next() {
		var id int64
		var name string
		if variants.Scan(&id, &name) == nil {
			fmt.Fprintf(&b, `<tr><td>%d</td><td>%s</td></tr>`, id, template.HTMLEscapeString(name))
		}
	}
	variants.Close()
	b.WriteString(`</table><h2>Требуют сопоставления</h2><table><tr><th>Источник</th><th>Название из прайса</th><th>Строк</th><th>Вариант</th></tr>`)
	rows, err := pool.Query(r.Context(), `SELECT source_id,product_name,count(*) FROM catalog.parse_candidates
		WHERE match_status IN ('unmatched','ambiguous') AND ($1='' OR product_name ILIKE '%'||$1||'%')
		GROUP BY source_id,product_name ORDER BY count(*) DESC,product_name LIMIT 100`, candidateQ)
	if err != nil {
		http.Error(w, "database", 500)
		return
	}
	for rows.Next() {
		var sourceID, count int64
		var name string
		if rows.Scan(&sourceID, &name, &count) == nil {
			fmt.Fprintf(&b, `<tr><td>%d</td><td>%s</td><td>%d</td><td><form method="post" action="/manage/prices"><input type="hidden" name="source_id" value="%d"><input type="hidden" name="name" value="%s"><input name="variant_id" type="number" min="1" required aria-label="ID варианта"><button>Сопоставить</button></form></td></tr>`,
				sourceID, template.HTMLEscapeString(name), count, sourceID, template.HTMLEscapeString(name))
		}
	}
	rows.Close()
	b.WriteString(`</table>`)
	adminHTML(w, "Разбор цен", b.String())
}

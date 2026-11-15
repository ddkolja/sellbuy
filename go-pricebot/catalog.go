package main

import (
	"context"
	"fmt"
	"strings"

	"github.com/go-telegram/bot/models"
)

// ─── Каталог: разделы → товары → позиции ───────────────────
// Навигация инлайн-кнопками; цены и наличие — из снимка каталога.

const pageSize = 10 // как PAGE_SIZE старого бота

// showCategories — корень каталога (новым сообщением или правкой под колбэком).
func (h *Bot) showCategories(ctx context.Context, chatID int64, lang string, cq *models.CallbackQuery) {
	cat, err := h.store.Catalog(ctx, false)
	if err != nil {
		h.send(ctx, chatID, t(lang, "catalog_error"), nil)
		return
	}
	if len(cat.Categories) == 0 {
		h.send(ctx, chatID, t(lang, "catalog_empty"), nil)
		return
	}
	rows := make([][]models.InlineKeyboardButton, 0, len(cat.Categories))
	for _, c := range cat.Categories {
		rows = append(rows, []models.InlineKeyboardButton{btn(c.Name, fmt.Sprintf("cat:%d", c.ID))})
	}
	markup := inline(rows...)
	if cq != nil {
		h.editOrSend(ctx, cq, t(lang, "pick_category"), markup)
	} else {
		h.send(ctx, chatID, t(lang, "pick_category"), markup)
	}
}

// categoryPage — товары раздела, «дорогое выше», постранично.
func (h *Bot) categoryPage(ctx context.Context, cq *models.CallbackQuery, chatID int64, lang string) {
	catID, page, ok := parseIDs(cq.Data)
	if !ok {
		h.answer(ctx, cq, t(lang, "stale_list"), true)
		return
	}
	cat, err := h.store.Catalog(ctx, false)
	if err != nil {
		h.answer(ctx, cq, t(lang, "catalog_error"), true)
		return
	}
	var catName string
	var modelsList []Model
	for _, c := range cat.Categories {
		if c.ID == catID {
			catName = c.Name
			break
		}
	}
	for _, m := range cat.Models {
		if m.CatID == catID {
			modelsList = append(modelsList, m)
		}
	}
	if catName == "" {
		h.answer(ctx, cq, t(lang, "stale_list"), true)
		return
	}
	if len(modelsList) == 0 {
		h.answer(ctx, cq, "", false)
		h.editOrSend(ctx, cq, t(lang, "catalog_empty"), nil)
		return
	}

	pages := (len(modelsList) + pageSize - 1) / pageSize
	if page >= pages {
		page = pages - 1
	}
	chunk := modelsList[page*pageSize : (page+1)*pageSize]

	head := fmt.Sprintf("🛍 <b>%s</b>", esc(catName))
	if pages > 1 {
		head += fmt.Sprintf("\n<i>%s</i>", t(lang, "page_of", page+1, pages))
	}
	rows := make([][]models.InlineKeyboardButton, 0, len(chunk)+2)
	for _, m := range chunk {
		label := strings.TrimSpace(m.Brand + " " + m.Name)
		rows = append(rows, []models.InlineKeyboardButton{btn(label, fmt.Sprintf("mdl:%d:0", m.ID))})
	}
	if moves := pager(lang, page, pages, fmt.Sprintf("cat:%d", catID)); moves != nil {
		rows = append(rows, moves)
	}
	rows = append(rows, []models.InlineKeyboardButton{btn(t(lang, "btn_back"), "cats")})
	h.answer(ctx, cq, "", false)
	h.editOrSend(ctx, cq, head, inline(rows...))
}

// pager — строка «⬅️ / Ещё ➡️» для постраничного списка.
func pager(lang string, page, pages int, prefix string) []models.InlineKeyboardButton {
	var moves []models.InlineKeyboardButton
	if page > 0 {
		moves = append(moves, btn("⬅️", fmt.Sprintf("%s:%d", prefix, page-1)))
	}
	if page+1 < pages {
		moves = append(moves, btn(t(lang, "more"), fmt.Sprintf("%s:%d", prefix, page+1)))
	}
	return moves
}

// modelPage — позиции товара: память/цвет с ценой в кнопке, дорогое выше.
func (h *Bot) modelPage(ctx context.Context, cq *models.CallbackQuery, chatID int64, lang string) {
	modelID, page, ok := parseIDs(cq.Data)
	if !ok {
		h.answer(ctx, cq, t(lang, "stale_list"), true)
		return
	}
	cat, err := h.store.Catalog(ctx, false)
	if err != nil {
		h.answer(ctx, cq, t(lang, "catalog_error"), true)
		return
	}
	variants := cat.Variants[modelID]
	var headModel Model
	found := false
	for _, m := range cat.Models {
		if m.ID == modelID {
			headModel = m
			found = true
			break
		}
	}
	if !found {
		h.answer(ctx, cq, t(lang, "stale_list"), true)
		return
	}

	head := fmt.Sprintf("🛍 <b>%s</b>", esc(strings.TrimSpace(headModel.Brand+" "+headModel.Name)))
	var rows [][]models.InlineKeyboardButton
	if len(variants) == 0 {
		// цены нет ни у одной позиции — карточка с «уточняйте»
		h.answer(ctx, cq, "", false)
		h.editOrSend(ctx, cq, head+"\n\n"+t(lang, "price_unknown"),
			inline([]models.InlineKeyboardButton{{Text: t(lang, "contact_btn"), URL: h.cfg.ManagerURL}}))
		return
	}

	pages := (len(variants) + pageSize - 1) / pageSize
	if page >= pages {
		page = pages - 1
	}
	chunk := variants[page*pageSize : (page+1)*pageSize]
	if pages > 1 {
		head += fmt.Sprintf("\n<i>%s</i>", t(lang, "page_of", page+1, pages))
	}
	for _, v := range chunk {
		label := fmt.Sprintf("%s · %s", v.Name, money(v.Price))
		rows = append(rows, []models.InlineKeyboardButton{btn(label, fmt.Sprintf("cart:add:%d", v.ID))})
	}
	if moves := pager(lang, page, pages, fmt.Sprintf("mdl:%d", modelID)); moves != nil {
		rows = append(rows, moves)
	}
	rows = append(rows, h.cartButton(cq.From.ID, lang))
	h.answer(ctx, cq, "", false)
	h.editOrSend(ctx, cq, head, inline(rows...))
}

// variantCard — карточка позиции; цена может отсутствовать («уточняйте»).
func (h *Bot) variantCard(ctx context.Context, cq *models.CallbackQuery, chatID int64, lang string) {
	variantID, _, ok := parseIDs(cq.Data)
	if !ok {
		h.answer(ctx, cq, t(lang, "variant_gone"), true)
		return
	}
	cat, err := h.store.Catalog(ctx, false)
	if err != nil {
		h.answer(ctx, cq, t(lang, "catalog_error"), true)
		return
	}
	v, found := cat.VariantByID[variantID]
	if !found {
		h.answer(ctx, cq, t(lang, "variant_gone"), true)
		return
	}
	var rows [][]models.InlineKeyboardButton
	if v.Price > 0 {
		rows = append(rows, []models.InlineKeyboardButton{btn("🧺 "+t(lang, "btn_cart"), fmt.Sprintf("cart:add:%d", v.ID))})
	} else {
		rows = append(rows, []models.InlineKeyboardButton{{Text: t(lang, "contact_btn"), URL: h.cfg.ManagerURL}})
	}
	rows = append(rows, h.cartButton(cq.From.ID, lang))
	text := fmt.Sprintf("🛍 <b>%s</b>\n\n%s", esc(v.Name),
		fmt.Sprintf("💰 %s\n%s", money(v.Price), t(lang, "cart_note")))
	if v.Price == 0 {
		text = fmt.Sprintf("🛍 <b>%s</b>\n\n%s", esc(v.Name), t(lang, "price_unknown"))
	}
	h.answer(ctx, cq, "", false)
	h.send(ctx, chatID, text, inline(rows...))
}

// cartButton — «🧺 Корзина (N)», когда в корзине что-то есть.
func (h *Bot) cartButton(uid int64, lang string) []models.InlineKeyboardButton {
	if _, count := h.sess.CartSnapshot(uid); count > 0 {
		return []models.InlineKeyboardButton{btn(fmt.Sprintf("%s (%d)", t(lang, "btn_cart"), count), "cart:open")}
	}
	return nil
}

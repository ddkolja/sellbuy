package main

import (
	"context"
	"encoding/json"
	"fmt"
	"regexp"
	"strings"

	tbot "github.com/go-telegram/bot"
	"github.com/go-telegram/bot/models"
)

var phoneRE = regexp.MustCompile(`^\+?\d[\d\s()-]{5,19}$`)

// ─── Корзина ───────────────────────────────────────────────

// sendCart — состав корзины с изменением количества и оформлением.
func (h *Bot) sendCart(ctx context.Context, chatID int64, uid int64, lang string) {
	lines, count := h.sess.CartSnapshot(uid)
	if count == 0 {
		h.send(ctx, chatID, t(lang, "cart_empty_msg"), h.mainMenu(lang))
		return
	}
	cat, err := h.store.Catalog(ctx, false)
	if err != nil {
		h.send(ctx, chatID, t(lang, "catalog_error"), nil)
		return
	}
	var b strings.Builder
	var total int64
	var rows [][]models.InlineKeyboardButton
	for _, ln := range lines {
		v, ok := cat.VariantByID[ln.VariantID]
		if !ok || v.Price <= 0 {
			continue // позиция ушла из каталога или без цены
		}
		sum := v.Price * int64(ln.Qty)
		total += sum
		fmt.Fprintf(&b, "• %s\n   %s × %d = %s\n", esc(v.Name), money(v.Price), ln.Qty, money(sum))
		rows = append(rows, []models.InlineKeyboardButton{
			btn("−", fmt.Sprintf("cart:dec:%d", v.ID)),
			btn(fmt.Sprintf("%s ×%d", shorten(v.Name), ln.Qty), "cart:none"),
			btn("+", fmt.Sprintf("cart:inc:%d", v.ID)),
			btn("✕", fmt.Sprintf("cart:del:%d", v.ID)),
		})
	}
	if total == 0 {
		h.sess.CartClear(uid)
		h.send(ctx, chatID, t(lang, "cart_unavail"), h.mainMenu(lang))
		return
	}
	rows = append(rows,
		[]models.InlineKeyboardButton{btn("✅ " + t(lang, "cart_checkout"), "cart:checkout")},
		[]models.InlineKeyboardButton{btn(t(lang, "cart_clear"), "cart:clear")},
		[]models.InlineKeyboardButton{btn("← " + t(lang, "btn_catalog"), "cats")},
	)
	text := fmt.Sprintf("<b>%s</b>\n\n%s<b>%s: %s</b>",
		t(lang, "cart_title"), b.String(), t(lang, "cart_total"), money(total))
	h.send(ctx, chatID, text, inline(rows...))
}

// cartCallback — действия корзины из инлайн-кнопок.
func (h *Bot) cartCallback(ctx context.Context, cq *models.CallbackQuery, chatID, uid int64, lang string) {
	data := strings.TrimPrefix(cq.Data, "cart:")
	h.answer(ctx, cq, "", false)
	switch {
	case data == "open":
		h.sendCart(ctx, chatID, uid, lang)
	case data == "clear":
		h.sess.CartClear(uid)
		h.send(ctx, chatID, t(lang, "cart_cleared"), h.mainMenu(lang))
	case data == "checkout":
		if !h.canOrder(uid) {
			h.send(ctx, chatID, closedMessage(timeNow()), nil)
			return
		}
		h.sess.SetStage(uid, checkoutPhone, "", "")
		h.send(ctx, chatID, t(lang, "phone_prompt"), inline(
			[]models.InlineKeyboardButton{btn(t(lang, "cancel_btn"), "cart:cancel")}))
	case data == "cancel":
		h.sess.SetStage(uid, "", "", "")
		h.send(ctx, chatID, t(lang, "checkout_cancel"), h.mainMenu(lang))
	case data == "none":
		// заглушка средней кнопки-названия
	case strings.HasPrefix(data, "add:"):
		var id int64
		fmt.Sscanf(strings.TrimPrefix(data, "add:"), "%d", &id)
		if h.sess.CartAdd(uid, id) {
			_, count := h.sess.CartSnapshot(uid)
			h.answer(ctx, cq, fmt.Sprintf("%s (%d)", t(lang, "added_to_cart"), count), false)
		} else {
			h.answer(ctx, cq, t(lang, "cart_full"), true)
		}
	case strings.HasPrefix(data, "inc:"):
		var id int64
		fmt.Sscanf(strings.TrimPrefix(data, "inc:"), "%d", &id)
		h.sess.CartChange(uid, id, 1)
		h.sendCart(ctx, chatID, uid, lang)
	case strings.HasPrefix(data, "dec:"):
		var id int64
		fmt.Sscanf(strings.TrimPrefix(data, "dec:"), "%d", &id)
		h.sess.CartChange(uid, id, -1)
		h.sendCart(ctx, chatID, uid, lang)
	case strings.HasPrefix(data, "del:"):
		var id int64
		fmt.Sscanf(strings.TrimPrefix(data, "del:"), "%d", &id)
		h.sess.CartRemove(uid, id)
		h.sendCart(ctx, chatID, uid, lang)
	}
}

// ─── Оформление ────────────────────────────────────────────

// inCheckout — шаги оформления текстом: телефон → адрес → подтверждение.
func (h *Bot) inCheckout(ctx context.Context, msg *models.Message, uid int64, lang, stage string) bool {
	text := strings.TrimSpace(msg.Text)
	if text == t(langRU, "cancel_checkout") || text == t(langBY, "cancel_checkout") {
		h.sess.SetStage(uid, "", "", "")
		h.send(ctx, msg.Chat.ID, t(lang, "checkout_cancel"), h.mainMenu(lang))
		return true
	}
	switch stage {
	case checkoutPhone:
		if !phoneRE.MatchString(text) {
			h.send(ctx, msg.Chat.ID, t(lang, "bad_phone"), nil)
			return true
		}
		h.sess.SetStage(uid, checkoutAddr, text, "")
		h.send(ctx, msg.Chat.ID, t(lang, "address_prompt"), inline(
			[]models.InlineKeyboardButton{btn(t(lang, "pickup"), "cart:cancel")},
			[]models.InlineKeyboardButton{btn(t(lang, "cancel_btn"), "cart:cancel")}))
	case checkoutAddr:
		var phone string
		h.sess.With(uid, func(s *Session) { phone = s.Phone })
		addr := text
		if text == t(langRU, "pickup") || text == t(langBY, "pickup") {
			addr = t(lang, "pickup")
		}
		h.sess.SetStage(uid, checkoutConfirm, phone, addr)
		h.sendConfirm(ctx, msg.Chat.ID, uid, lang, phone, addr)
	case checkoutConfirm:
		if text == t(langRU, "confirm_btn") || text == t(langBY, "confirm_btn") {
			h.placeOrder(ctx, msg.Chat.ID, uid, lang, msg.From)
		} else {
			var phone, addr string
			h.sess.With(uid, func(s *Session) { phone, addr = s.Phone, s.Address })
			h.sendConfirm(ctx, msg.Chat.ID, uid, lang, phone, addr)
		}
	}
	return true
}

func (h *Bot) sendConfirm(ctx context.Context, chatID, uid int64, lang, phone, addr string) {
	lines, _ := h.sess.CartSnapshot(uid)
	cat, err := h.store.Catalog(ctx, false)
	if err != nil || len(lines) == 0 {
		h.sess.SetStage(uid, "", "", "")
		h.send(ctx, chatID, t(lang, "cart_empty_msg"), h.mainMenu(lang))
		return
	}
	var b strings.Builder
	var total int64
	for _, ln := range lines {
		if v, ok := cat.VariantByID[ln.VariantID]; ok && v.Price > 0 {
			total += v.Price * int64(ln.Qty)
			fmt.Fprintf(&b, "• %s × %d — %s\n", esc(v.Name), ln.Qty, money(v.Price*int64(ln.Qty)))
		}
	}
	text := fmt.Sprintf("<b>%s</b>\n\n%s\n☎ %s\n📍 %s\n\n<b>%s: %s</b>",
		t(lang, "confirm_title"), b.String(), esc(phone), esc(addr), t(lang, "cart_total"), money(total))
	h.send(ctx, chatID, text, inline(
		[]models.InlineKeyboardButton{btn("✅ " + t(lang, "confirm_btn"), "ord:confirm")},
		[]models.InlineKeyboardButton{btn(t(lang, "cancel_btn"), "cart:cancel")}))
}

// orderCallback — подтверждение заказа кнопкой.
func (h *Bot) orderCallback(ctx context.Context, cq *models.CallbackQuery, chatID, uid int64, lang string) {
	if strings.HasSuffix(cq.Data, "confirm") {
		if !h.canOrder(uid) {
			h.answer(ctx, cq, closedMessage(timeNow()), true)
			return
		}
		h.answer(ctx, cq, "", false)
		h.placeOrder(ctx, chatID, uid, lang, &cq.From)
	}
}

// placeOrder — записать заказ в sales.*, уведомить, очистить корзину.
func (h *Bot) placeOrder(ctx context.Context, chatID, uid int64, lang string, from *models.User) {
	var phone, addr string
	lines, _ := h.sess.CartSnapshot(uid)
	cat, err := h.store.Catalog(ctx, false)
	if err != nil || len(lines) == 0 {
		h.sess.SetStage(uid, "", "", "")
		h.send(ctx, chatID, t(lang, "cart_empty_msg"), h.mainMenu(lang))
		return
	}
	h.sess.With(uid, func(s *Session) { phone, addr = s.Phone, s.Address })

	type item struct {
		VariantID int64  `json:"variant_id"`
		Name      string `json:"name"`
		Price     int64  `json:"price_rub"`
		Qty       int    `json:"qty"`
	}
	var items []item
	var total int64
	var b strings.Builder
	for _, ln := range lines {
		v, ok := cat.VariantByID[ln.VariantID]
		if !ok || v.Price <= 0 {
			continue
		}
		items = append(items, item{v.ID, v.Name, v.Price, ln.Qty})
		total += v.Price * int64(ln.Qty)
		fmt.Fprintf(&b, "• %s × %d — %s\n", v.Name, ln.Qty, money(v.Price*int64(ln.Qty)))
	}
	if len(items) == 0 {
		h.sess.CartClear(uid)
		h.sess.SetStage(uid, "", "", "")
		h.send(ctx, chatID, t(lang, "cart_unavail"), h.mainMenu(lang))
		return
	}
	payload, _ := json.Marshal(items)
	customerID, err := h.store.UpsertCustomer(ctx, uid, phone, from.FirstName)
	if err == nil {
		_, err = h.store.CreateOrder(ctx, customerID, payload, total)
	}
	if err != nil {
		h.send(ctx, chatID, t(lang, "order_fail"), h.mainMenu(lang))
		return
	}
	h.sess.CartClear(uid)
	h.sess.SetStage(uid, "", "", "")
	h.send(ctx, chatID, t(lang, "order_done"), h.mainMenu(lang))
	h.notifyManager(ctx, uid, phone, addr, from, b.String(), total)
}

// notifyManager — заявка сотруднику в Telegram.
func (h *Bot) notifyManager(ctx context.Context, uid int64, phone, addr string, from *models.User, items string, total int64) {
	if h.cfg.ManagerChatID == 0 {
		return
	}
	var b strings.Builder
	fmt.Fprintf(&b, "🛒 <b>Заказ из бота</b>\n\n%s\n☎ %s", items, phone)
	if addr != "" {
		fmt.Fprintf(&b, "\n📍 %s", addr)
	}
	fmt.Fprintf(&b, "\n👤 %s — tg:%d\n💰 <b>%s</b>", from.FirstName, uid, money(total))
	if _, err := h.b.SendMessage(ctx, &tbot.SendMessageParams{
		ChatID: h.cfg.ManagerChatID, Text: b.String(), ParseMode: models.ParseModeHTML,
	}); err != nil {
		fmt.Printf("менеджеру не доставлено: %v\n", err)
	}
}

// ─── Заказы / профиль / вопросы / контакт ──────────────────

func (h *Bot) sendOrders(ctx context.Context, chatID int64, uid int64, lang string) {
	orders, err := h.store.CustomerOrders(ctx, uid, 10)
	if err != nil {
		h.send(ctx, chatID, t(lang, "orders_error"), nil)
		return
	}
	if len(orders) == 0 {
		h.send(ctx, chatID, t(lang, "no_orders"), h.mainMenu(lang))
		return
	}
	var b strings.Builder
	fmt.Fprintf(&b, "<b>%s</b>\n\n", t(lang, "orders_title"))
	status := map[string]string{
		"new": t(lang, "st_new"), "confirmed": t(lang, "st_confirmed"),
		"done": t(lang, "st_delivered"), "delivered": t(lang, "st_delivered"),
	}
	for _, o := range orders {
		st := status[o.Status]
		if st == "" {
			st = o.Status
		}
		fmt.Fprintf(&b, "№%d — %s — %s\n", o.ID, st, money(o.Total))
	}
	h.send(ctx, chatID, b.String(), h.mainMenu(lang))
}

func (h *Bot) sendProfile(ctx context.Context, msg *models.Message, lang string) {
	uid := msg.From.ID
	phone, name, _ := h.store.CustomerProfile(context.Background(), uid)
	_, count := h.sess.CartSnapshot(uid)
	var b strings.Builder
	fmt.Fprintf(&b, "<b>%s</b>\n\n👤 %s\n🆔 %d", t(lang, "profile_title"), esc(name), uid)
	if phone != "" {
		fmt.Fprintf(&b, "\n☎ %s", esc(phone))
	}
	fmt.Fprintf(&b, "\n🧺 %s: %d", t(lang, "profile_cart"), count)
	if name == "" {
		fmt.Fprintf(&b, "\n\n%s", t(lang, "profile_nocart"))
	}
	h.send(context.Background(), msg.Chat.ID, b.String(), h.mainMenu(lang))
}

// faqEntries — вопросы-ответы; язык в тексте, как в старом боте.
var faqEntries = []struct{ q, a string }{
	{"Как оформить заказ?",
		"Выберите товар в каталоге, положите в корзину и нажмите «Оформить». " +
			"Менеджер подтвердит наличие и итоговую сумму."},
	{"Оплата и получение",
		"Оплата при получении, наличными. Дату и место доставки согласует менеджер."},
	{"Цены предварительные?",
		"Да, цены меняются в течение дня. Точную сумму подтверждает менеджер при оформлении."},
	{"Есть ли гарантия?",
		"Да, гарантия на всю технику. Сроки зависят от товара — уточняйте у менеджера."},
}

func (h *Bot) sendFAQ(ctx context.Context, chatID int64, lang string) {
	var rows [][]models.InlineKeyboardButton
	for i, e := range faqEntries {
		rows = append(rows, []models.InlineKeyboardButton{btn(e.q, fmt.Sprintf("faq:%d", i))})
	}
	h.send(ctx, chatID, "<b>"+t(lang, "faq_title")+"</b>", inline(rows...))
}

func (h *Bot) faqAnswer(ctx context.Context, cq *models.CallbackQuery, chatID int64, lang string) {
	idx := 0
	fmt.Sscanf(strings.TrimPrefix(cq.Data, "faq:"), "%d", &idx)
	h.answer(ctx, cq, "", false)
	if idx < 0 || idx >= len(faqEntries) {
		return
	}
	h.send(ctx, chatID, "<b>"+esc(faqEntries[idx].q)+"</b>\n\n"+esc(faqEntries[idx].a), nil)
}

func (h *Bot) sendContact(ctx context.Context, chatID int64, lang string) {
	h.send(ctx, chatID, t(lang, "contact_text"), inline(
		[]models.InlineKeyboardButton{{Text: t(lang, "contact_btn"), URL: h.cfg.ManagerURL}}))
}

// ─── мелочи ────────────────────────────────────────────────

func shorten(name string) string {
	r := []rune(name)
	if len(r) > 24 {
		return string(r[:21]) + "…"
	}
	return name
}

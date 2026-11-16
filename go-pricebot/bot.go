package main

import (
	"context"
	"fmt"
	"log"
	"strings"

	tbot "github.com/go-telegram/bot"
	"github.com/go-telegram/bot/models"
)

// Bot — покупательский бот Veranda BY.
type Bot struct {
	b     *tbot.Bot
	cfg   *Config
	store *Store
	sess  *Sessions
}

func NewBot(cfg *Config, store *Store, sess *Sessions) (*Bot, error) {
	h := &Bot{cfg: cfg, store: store, sess: sess}
	b, err := tbot.New(cfg.BotToken,
		tbot.WithDefaultHandler(h.route),
		tbot.WithAllowedUpdates(tbot.AllowedUpdates{"message", "callback_query"}),
	)
	if err != nil {
		return nil, fmt.Errorf("не удалось создать бота: %w", err)
	}
	h.b = b
	return h, nil
}

func (h *Bot) Start(ctx context.Context) error {
	// кнопка-меню ведёт в витрину, как в старом боте
	if _, err := h.b.SetChatMenuButton(ctx, &tbot.SetChatMenuButtonParams{
		MenuButton: models.MenuButtonWebApp{
			Type:   models.MenuButtonTypeWebApp,
			Text:   "Каталог",
			WebApp: models.WebAppInfo{URL: h.cfg.ShopURL},
		},
	}); err != nil {
		log.Printf("Не удалось назначить кнопку-меню витрины: %v", err)
	}
	if _, err := h.b.DeleteWebhook(ctx, &tbot.DeleteWebhookParams{DropPendingUpdates: true}); err != nil {
		return fmt.Errorf("delete webhook: %w", err)
	}
	log.Printf("Бот запущен, polling...")
	h.b.Start(ctx)
	return nil
}

// route — единая точка входа: сообщения и колбэки.
func (h *Bot) route(ctx context.Context, b *tbot.Bot, u *models.Update) {
	if u.CallbackQuery != nil {
		h.onCallback(ctx, u.CallbackQuery)
		return
	}
	if u.Message != nil {
		h.onMessage(ctx, u.Message)
	}
}

// ─── Клавиатуры ────────────────────────────────────────────

// mainMenu — главное меню; витрина открывается окном внутри Telegram.
func (h *Bot) mainMenu(lang string) models.ReplyKeyboardMarkup {
	k := func(key string) models.KeyboardButton {
		return models.KeyboardButton{Text: t(lang, key)}
	}
	return models.ReplyKeyboardMarkup{
		Keyboard: [][]models.KeyboardButton{
			{k("btn_catalog"), k("btn_cart")},
			{k("btn_orders"), k("btn_profile")},
			{k("btn_faq"), k("btn_contact")},
			{k("btn_lang"), k("btn_refresh")},
			{{Text: t(lang, "btn_shop"), WebApp: &models.WebAppInfo{URL: h.cfg.ShopURL}}},
		},
		ResizeKeyboard: true,
	}
}

func btn(text, data string) models.InlineKeyboardButton {
	return models.InlineKeyboardButton{Text: text, CallbackData: data}
}

func inline(rows ...[]models.InlineKeyboardButton) models.InlineKeyboardMarkup {
	return models.InlineKeyboardMarkup{InlineKeyboard: rows}
}

// ─── Отправка ──────────────────────────────────────────────

func (h *Bot) send(ctx context.Context, chatID int64, text string, markup models.ReplyMarkup) {
	if _, err := h.b.SendMessage(ctx, &tbot.SendMessageParams{
		ChatID: chatID, Text: text, ParseMode: models.ParseModeHTML, ReplyMarkup: markup,
	}); err != nil {
		log.Printf("SendMessage в чат %d: %v", chatID, err)
	}
}

// editOrSend — обновить сообщение под колбэком; если не выходит (старое,
// не меняется) — прислать новое.
func (h *Bot) editOrSend(ctx context.Context, cq *models.CallbackQuery, text string, markup models.ReplyMarkup) {
	msg := cq.Message.Message
	if msg != nil {
		if _, err := h.b.EditMessageText(ctx, &tbot.EditMessageTextParams{
			ChatID: msg.Chat.ID, MessageID: msg.ID, Text: text,
			ParseMode: models.ParseModeHTML, ReplyMarkup: markup,
		}); err == nil {
			return
		}
	}
	h.send(ctx, msg.Chat.ID, text, markup)
}

func (h *Bot) answer(ctx context.Context, cq *models.CallbackQuery, text string, alert bool) {
	_, _ = h.b.AnswerCallbackQuery(ctx, &tbot.AnswerCallbackQueryParams{
		CallbackQueryID: cq.ID, Text: text, ShowAlert: alert,
	})
}

// ─── Маршрут сообщений ─────────────────────────────────────

// buttonActions — подпись кнопки (обоих языков) → действие.
func buttonActions() map[string]string {
	m := map[string]string{}
	for _, key := range []string{
		"btn_catalog", "btn_cart", "btn_orders", "btn_profile", "btn_faq",
		"btn_contact", "btn_refresh", "btn_lang", "btn_back",
		"pickup", "cancel_checkout",
	} {
		m[t(langRU, key)] = key
		m[t(langBY, key)] = key
	}
	return m
}

// isManager — свой персонал: прайсы и заказы доступны всегда.
func (h *Bot) isManager(uid int64) bool {
	return uid == 297946910 || uid == 5740007734
}

// canBrowse — каталог и прайсы бот показывает круглосуточно
// (исключение по слову владельца, 2026-11-16); заказы — отдельная проверка.
func (h *Bot) canBrowse(int64) bool {
	return true
}

// canOrder — заказы: рабочее окно либо персонал.
func (h *Bot) canOrder(uid int64) bool {
	return customerWindowOpen(timeNow()) || h.isManager(uid)
}

func (h *Bot) onMessage(ctx context.Context, msg *models.Message) {
	if msg.From == nil {
		return
	}
	uid := msg.From.ID
	lang := h.sess.Lang(uid)

	// Исключение по слову владельца (2026-11-16): каталог и прайсы бот
	// показывает и ночью; заказы вне окна не оформляем, кроме персонала.
	if !h.canBrowse(uid) {
		h.send(ctx, msg.Chat.ID, closedMessage(timeNow()), nil)
		return
	}

	var stage string
	h.sess.With(uid, func(s *Session) { stage = s.Stage })
	if stage != "" {
		if h.inCheckout(ctx, msg, uid, lang, stage) {
			return
		}
	}

	text := strings.TrimSpace(msg.Text)
	switch {
	case text == "/start":
		h.sess.With(uid, func(s *Session) { s.Stage = "" })
		h.send(ctx, msg.Chat.ID, t(lang, "hello")+"\n\n"+t(lang, "start_prompt"), h.mainMenu(lang))
		return
	case text == "/cart":
		h.sendCart(ctx, msg.Chat.ID, uid, lang)
		return
	case text == "/orders":
		h.sendOrders(ctx, msg.Chat.ID, uid, lang)
		return
	case text == "/profile":
		h.sendProfile(ctx, msg, lang)
		return
	}

	if action, ok := buttonActions()[text]; ok {
		switch action {
		case "btn_catalog":
			h.showCategories(ctx, msg.Chat.ID, lang, nil)
		case "btn_cart":
			h.sendCart(ctx, msg.Chat.ID, uid, lang)
		case "btn_orders":
			h.sendOrders(ctx, msg.Chat.ID, uid, lang)
		case "btn_profile":
			h.sendProfile(ctx, msg, lang)
		case "btn_faq":
			h.sendFAQ(ctx, msg.Chat.ID, lang)
		case "btn_contact":
			h.sendContact(ctx, msg.Chat.ID, lang)
		case "btn_lang":
			lang = h.sess.ToggleLang(uid)
			h.send(ctx, msg.Chat.ID, t(lang, "lang_set"), h.mainMenu(lang))
		case "btn_refresh", "btn_back":
			// «Обновить» перечитывает цены из базы
			if action == "btn_refresh" {
				if _, err := h.store.Catalog(ctx, true); err != nil {
					log.Printf("Обновление каталога: %v", err)
				}
				h.send(ctx, msg.Chat.ID, t(lang, "refresh_done"), nil)
			}
			h.send(ctx, msg.Chat.ID, t(lang, "hello"), h.mainMenu(lang))
		case "cancel_checkout":
			h.sess.SetStage(uid, "", "", "")
			h.send(ctx, msg.Chat.ID, t(lang, "checkout_cancel"), h.mainMenu(lang))
		}
		return
	}

	h.send(ctx, msg.Chat.ID, t(lang, "nothing"), h.mainMenu(lang))
}

// ─── Маршрут колбэков ──────────────────────────────────────

func (h *Bot) onCallback(ctx context.Context, cq *models.CallbackQuery) {
	uid := cq.From.ID
	lang := h.sess.Lang(uid)

	if !h.canBrowse(uid) {
		h.answer(ctx, cq, closedMessage(timeNow()), true)
		return
	}
	if cq.Message.Message == nil { // старое сообщение — только подтвердить
		h.answer(ctx, cq, "", false)
		return
	}
	chatID := cq.Message.Message.Chat.ID
	data := cq.Data

	switch {
	case data == "cats":
		h.showCategories(ctx, chatID, lang, cq)
	case strings.HasPrefix(data, "cat:"):
		h.categoryPage(ctx, cq, chatID, lang)
	case strings.HasPrefix(data, "mdl:"):
		h.modelPage(ctx, cq, chatID, lang)
	case strings.HasPrefix(data, "var:"):
		h.variantCard(ctx, cq, chatID, lang)
	case strings.HasPrefix(data, "cart:"):
		h.cartCallback(ctx, cq, chatID, uid, lang)
	case strings.HasPrefix(data, "ord:"):
		h.orderCallback(ctx, cq, chatID, uid, lang)
	case strings.HasPrefix(data, "faq:"):
		h.faqAnswer(ctx, cq, chatID, lang)
	default:
		h.answer(ctx, cq, "", false)
	}
}

// parseIDs — "prefix:<id>[:<page>]" → id и страница (страница ≥ 0).
func parseIDs(data string) (int64, int, bool) {
	parts := strings.Split(data, ":")
	if len(parts) < 2 {
		return 0, 0, false
	}
	var id int64
	if _, err := fmt.Sscanf(parts[1], "%d", &id); err != nil {
		return 0, 0, false
	}
	page := 0
	if len(parts) > 2 {
		if _, err := fmt.Sscanf(parts[2], "%d", &page); err != nil || page < 0 {
			page = 0
		}
	}
	return id, page, true
}

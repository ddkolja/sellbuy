package main

import (
	"context"
	"fmt"
	"log"
	"strings"

	"github.com/go-telegram/bot"
	"github.com/go-telegram/bot/models"
)

type Bot struct {
	b   *bot.Bot
	cfg *Config
}

func NewBot(cfg *Config) (*Bot, error) {
	b, err := bot.New(cfg.BotToken)
	if err != nil {
		return nil, fmt.Errorf("failed to create bot: %w", err)
	}

	return &Bot{b: b, cfg: cfg}, nil
}

func (b *Bot) Start(ctx context.Context) error {
	log.Printf("Telegram bot starting...")

	b.b.RegisterHandler(bot.HandlerTypeMessageText, "/start", bot.MatchTypeExact, b.handleStart)
	b.b.RegisterHandler(bot.HandlerTypeMessageText, "/start ", bot.MatchTypePrefix, b.handleLoginCommand)
	b.b.RegisterHandler(bot.HandlerTypeMessageText, "/help", bot.MatchTypeExact, b.handleHelp)
	b.b.RegisterHandler(bot.HandlerTypeMessageText, "/stats", bot.MatchTypeExact, b.handleStats)
	b.b.RegisterHandler(bot.HandlerTypeMessageText, "/listings", bot.MatchTypeExact, b.handleListings)
	b.b.RegisterHandler(bot.HandlerTypeMessageText, "/pricelist", bot.MatchTypeExact, b.handlePricelist)
	b.b.RegisterHandler(bot.HandlerTypeMessageText, "/categories", bot.MatchTypeExact, b.handleCategories)

	log.Printf("Bot handlers registered, starting polling...")
	b.b.Start(ctx)
	return nil
}

func (b *Bot) handleStart(ctx context.Context, b_ *bot.Bot, update *models.Update) {
	if update.Message == nil {
		return
	}

	text := `🚀 SellBuy Bot

Бот для мониторинга объявлений и управления прайс-листом.

Команды:
/help - помощь
/stats - статистика
/listings - последние объявления
/pricelist - прайс-лист
/categories - категории`

	b_.SendMessage(ctx, &bot.SendMessageParams{
		ChatID: update.Message.Chat.ID,
		Text:   text,
	})
}

func (b *Bot) handleHelp(ctx context.Context, b_ *bot.Bot, update *models.Update) {
	if update.Message == nil {
		return
	}

	text := `SellBuy Bot - автоматизация торговли

Мониторинг объявлений и управление прайс-листом.

Технологии:
- Go 1.26
- PostgreSQL 17
- Telegram Bot API`

	b_.SendMessage(ctx, &bot.SendMessageParams{
		ChatID: update.Message.Chat.ID,
		Text:   text,
	})
}

func (b *Bot) handleStats(ctx context.Context, b_ *bot.Bot, update *models.Update) {
	if update.Message == nil {
		return
	}

	stats, err := GetStats(ctx)
	if err != nil {
		b_.SendMessage(ctx, &bot.SendMessageParams{
			ChatID: update.Message.Chat.ID,
			Text:   fmt.Sprintf("❌ Ошибка: %v", err),
		})
		return
	}

	text := fmt.Sprintf(`📊 Статистика

Всего объявлений: %d
WTB (куплю): %d
WTS (продам): %d
Спам: %d`, stats["total"], stats["wtb"], stats["wts"], stats["spam"])

	b_.SendMessage(ctx, &bot.SendMessageParams{
		ChatID: update.Message.Chat.ID,
		Text:   text,
	})
}

func (b *Bot) handleListings(ctx context.Context, b_ *bot.Bot, update *models.Update) {
	if update.Message == nil {
		return
	}

	listings, err := GetRecentListings(ctx, 5)
	if err != nil {
		b_.SendMessage(ctx, &bot.SendMessageParams{
			ChatID: update.Message.Chat.ID,
			Text:   fmt.Sprintf("❌ Ошибка: %v", err),
		})
		return
	}

	if len(listings) == 0 {
		b_.SendMessage(ctx, &bot.SendMessageParams{
			ChatID: update.Message.Chat.ID,
			Text:   "📭 Нет объявлений",
		})
		return
	}

	var sb strings.Builder
	sb.WriteString("📋 Последние объявления:\n\n")
	for i, l := range listings {
		text := l.RawText
		if len(text) > 100 {
			text = text[:100]
		}
		sb.WriteString(fmt.Sprintf("%d. [%s] %s\n", i+1, l.MsgType, text))
	}

	b_.SendMessage(ctx, &bot.SendMessageParams{
		ChatID: update.Message.Chat.ID,
		Text:   sb.String(),
	})
}

func (b *Bot) handlePricelist(ctx context.Context, b_ *bot.Bot, update *models.Update) {
	if update.Message == nil {
		return
	}

	items, err := GetPricelistItems(ctx, update.Message.From.ID, 10)
	if err != nil {
		b_.SendMessage(ctx, &bot.SendMessageParams{
			ChatID: update.Message.Chat.ID,
			Text:   fmt.Sprintf("❌ Ошибка: %v", err),
		})
		return
	}

	if len(items) == 0 {
		b_.SendMessage(ctx, &bot.SendMessageParams{
			ChatID: update.Message.Chat.ID,
			Text:   "📭 Ваш прайс-лист пуст",
		})
		return
	}

	var sb strings.Builder
	sb.WriteString("💰 Ваш прайс-лист:\n\n")
	for i, item := range items {
		sb.WriteString(fmt.Sprintf("%d. %s %s - %.2f %s\n", i+1, item.Brand, item.Product, item.Price, item.Currency))
	}

	b_.SendMessage(ctx, &bot.SendMessageParams{
		ChatID: update.Message.Chat.ID,
		Text:   sb.String(),
	})
}

func (b *Bot) handleCategories(ctx context.Context, b_ *bot.Bot, update *models.Update) {
	if update.Message == nil {
		return
	}

	cats, err := GetCategories(ctx)
	if err != nil {
		b_.SendMessage(ctx, &bot.SendMessageParams{
			ChatID: update.Message.Chat.ID,
			Text:   fmt.Sprintf("❌ Ошибка: %v", err),
		})
		return
	}

	if len(cats) == 0 {
		b_.SendMessage(ctx, &bot.SendMessageParams{
			ChatID: update.Message.Chat.ID,
			Text:   "📭 Нет категорий",
		})
		return
	}

	var sb strings.Builder
	sb.WriteString("📂 Категории:\n\n")
	for _, cat := range cats {
		sb.WriteString(fmt.Sprintf("• %s\n", cat.Name))
	}

	b_.SendMessage(ctx, &bot.SendMessageParams{
		ChatID: update.Message.Chat.ID,
		Text:   sb.String(),
	})
}

// handleLoginCommand обрабатывает команду /start с параметром login_
func (b *Bot) handleLoginCommand(ctx context.Context, b_ *bot.Bot, update *models.Update) {
	if update.Message == nil {
		return
	}

	text := update.Message.Text
	// Формат: /start login_abc123
	if len(text) < 8 || text[:7] != "/start " {
		return
	}

	param := text[7:]
	if len(param) < 7 || param[:6] != "login_" {
		return
	}

	challenge := param[6:]
	userID := update.Message.From.ID
	username := update.Message.From.Username
	if roleFor(userID, username) == "" {
		b_.SendMessage(ctx, &bot.SendMessageParams{
			ChatID: update.Message.Chat.ID,
			Text:   "❌ У этого аккаунта нет доступа к панели.",
		})
		return
	}

	if AuthenticateWebUser(challenge, userID, username) {
		b_.SendMessage(ctx, &bot.SendMessageParams{
			ChatID: update.Message.Chat.ID,
			Text:   "✅ Вход подтверждён! Вернитесь в браузер.",
		})
	} else {
		b_.SendMessage(ctx, &bot.SendMessageParams{
			ChatID: update.Message.Chat.ID,
			Text:   "❌ Ссылка устарела или неверна. Запросите новый вход.",
		})
	}
}

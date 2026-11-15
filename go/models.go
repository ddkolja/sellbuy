package main

import (
	"time"
)

// User представляет пользователя
type User struct {
	UserID    int64     `json:"user_id" db:"user_id"`
	Username  string    `json:"username" db:"username"`
	FirstName string    `json:"first_name" db:"first_name"`
	Plan      string    `json:"plan" db:"plan"`
	StartedAt time.Time `json:"started_at" db:"started_at"`
}

// RadarSettings представляет настройки радара
type RadarSettings struct {
	UserID            int64     `json:"user_id" db:"user_id"`
	Status            string    `json:"status" db:"status"`
	ShowWtb           bool      `json:"show_wtb" db:"show_wtb"`
	ShowWts           bool      `json:"show_wts" db:"show_wts"`
	ShowSpam          bool      `json:"show_spam" db:"show_spam"`
	ShowAds           bool      `json:"show_ads" db:"show_ads"`
	ShowOther         bool      `json:"show_other" db:"show_other"`
	ShowIgnored       bool      `json:"show_ignored" db:"show_ignored"`
	Categories        []string  `json:"categories"`
	ExcludeCategories []string  `json:"exclude_categories"`
	IncludeBrands     []string  `json:"include_brands"`
	ExcludeBrands     []string  `json:"exclude_brands"`
	PlusWords         string    `json:"plus_words" db:"plus_words"`
	MinusWords        string    `json:"minus_words" db:"minus_words"`
	ActivePresetIDs   []int64   `json:"active_preset_ids"`
	MonitorChats      []int64   `json:"monitor_chats"`
	WorkSchedule      WorkSched `json:"work_schedule"`
	CreatedAt         time.Time `json:"created_at" db:"created_at"`
	UpdatedAt         time.Time `json:"updated_at" db:"updated_at"`
}

// WorkSched представляет рабочий график
type WorkSched struct {
	Enabled bool   `json:"enabled"`
	Start   string `json:"start"`
	End     string `json:"end"`
}

// AutopostSettings представляет настройки автопостинга
type AutopostSettings struct {
	UserID     int64      `json:"user_id" db:"user_id"`
	Status     string     `json:"status" db:"status"`
	Interval   int        `json:"interval_min" db:"interval_min"`
	Chats      []int64    `json:"chats"`
	Categories []int      `json:"categories"`
	LastSentAt *time.Time `json:"last_sent_at" db:"last_sent_at"`
	CreatedAt  time.Time  `json:"created_at" db:"created_at"`
	UpdatedAt  time.Time  `json:"updated_at" db:"updated_at"`
}

// Listing представляет объявление
type Listing struct {
	ID             int64   `json:"id" db:"id"`
	ChatID         int64   `json:"chat_id" db:"chat_id"`
	MessageID      int64   `json:"message_id" db:"message_id"`
	SenderID       int64   `json:"sender_id" db:"sender_id"`
	SenderUsername string  `json:"sender_username" db:"sender_username"`
	MsgType        string  `json:"msg_type" db:"msg_type"`
	Brand          string  `json:"brand" db:"brand"`
	Product        string  `json:"product" db:"product"`
	Model          string  `json:"model" db:"model"`
	Price          float64 `json:"price" db:"price"`
	Currency       string  `json:"currency" db:"currency"`
	CategoryID     int     `json:"category_id" db:"category_id"`
	Breadcrumbs    string  `json:"breadcrumbs" db:"breadcrumbs"`
	RawText        string  `json:"raw_text" db:"raw_text"`
	IsSpam         bool    `json:"is_spam" db:"is_spam"`
	CreatedAt      time.Time `json:"created_at" db:"created_at"`
}

// PricelistItem представляет элемент прайс-листа
type PricelistItem struct {
	ID          int64   `json:"id" db:"id"`
	UserID      int64   `json:"user_id" db:"user_id"`
	Brand       string  `json:"brand" db:"brand"`
	Product     string  `json:"product" db:"product"`
	Model       string  `json:"model" db:"model"`
	Price       float64 `json:"price" db:"price"`
	Currency    string  `json:"currency" db:"currency"`
	Description string  `json:"description" db:"description"`
	CategoryID  int     `json:"category_id" db:"category_id"`
	CreatedAt   time.Time `json:"created_at" db:"created_at"`
	UpdatedAt   time.Time `json:"updated_at" db:"updated_at"`
}

// Template представляет шаблон сообщения
type Template struct {
	ID        int64     `json:"id" db:"id"`
	UserID    int64     `json:"user_id" db:"user_id"`
	Name      string    `json:"name" db:"name"`
	Text      string    `json:"text" db:"text"`
	CreatedAt time.Time `json:"created_at" db:"created_at"`
	UpdatedAt time.Time `json:"updated_at" db:"updated_at"`
}

// Category представляет категорию
type Category struct {
	ID        int    `json:"id" db:"id"`
	ParentID  int    `json:"parent_id" db:"parent_id"`
	Name      string `json:"name" db:"name"`
	Slug      string `json:"slug" db:"slug"`
	Approved  bool   `json:"approved" db:"approved"`
	SortOrder int    `json:"sort_order" db:"sort_order"`
}

// BlacklistItem представляет элемент чёрного списка
type BlacklistItem struct {
	ID              int64     `json:"id" db:"id"`
	UserID          int64     `json:"user_id" db:"user_id"`
	BlockedUserID   int64     `json:"blocked_user_id" db:"blocked_user_id"`
	BlockedUsername string    `json:"blocked_username" db:"blocked_username"`
	Reason          string    `json:"reason" db:"reason"`
	BlockTypes      string    `json:"block_types" db:"block_types"`
	CreatedAt       time.Time `json:"created_at" db:"created_at"`
}

// FilterPreset представляет пресет фильтра
type FilterPreset struct {
	ID               int64                  `json:"id" db:"id"`
	UserID           int64                  `json:"user_id" db:"user_id"`
	Name             string                 `json:"name" db:"name"`
	Data             map[string]interface{} `json:"data"`
	LinkedTemplateID int64                  `json:"linked_template_id" db:"linked_template_id"`
	CreatedAt        time.Time              `json:"created_at" db:"created_at"`
	UpdatedAt        time.Time              `json:"updated_at" db:"updated_at"`
}

// AutoreplyRule представляет правило автоответа
type AutoreplyRule struct {
	ID           int64     `json:"id" db:"id"`
	UserID       int64     `json:"user_id" db:"user_id"`
	PresetID     int64     `json:"preset_id" db:"preset_id"`
	TemplateID   int64     `json:"template_id" db:"template_id"`
	Enabled      bool      `json:"enabled" db:"enabled"`
	CreatedAt    time.Time `json:"created_at" db:"created_at"`
	UpdatedAt    time.Time `json:"updated_at" db:"updated_at"`
	PresetName   string    `json:"preset_name,omitempty"`
	TemplateName string    `json:"template_name,omitempty"`
	TemplateText string    `json:"template_text,omitempty"`
}

// ParserSource представляет источник парсера
type ParserSource struct {
	ID           int64     `json:"id" db:"id"`
	ChatID       int64     `json:"chat_id" db:"chat_id"`
	ChatTitle    string    `json:"chat_title" db:"chat_title"`
	ChatUsername string    `json:"chat_username" db:"chat_username"`
	IsActive     bool      `json:"is_active" db:"is_active"`
	AccessError  *string   `json:"access_error" db:"access_error"`
	IsGlobal     bool      `json:"is_global" db:"is_global"`
	CreatedAt    time.Time `json:"created_at" db:"created_at"`
	UpdatedAt    time.Time `json:"updated_at" db:"updated_at"`
}

package main

import (
	"context"
	"fmt"
	"log"
	"sort"
	"sync"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

// ─── Каталог из PostgreSQL ─────────────────────────────────
// Схему catalog создаёт другой процесс; бот только читает.
// Цены даёт представление catalog.current_offers (variant_id → розничная
// цена). Названия столбцов представления на старте выясняем через
// information_schema, чтобы не зависеть от мелких расхождений.

type Category struct {
	ID   int64
	Name string
}

type Model struct {
	ID       int64
	CatID    int64
	Brand    string
	Name     string
	MaxPrice int64 // максимум по позициям с ценой; 0 — цены нет
}

type Variant struct {
	ID     int64
	Model  int64
	Name   string // display_name
	Price  int64  // розничная цена; 0 — цены нет («уточняйте»)
	CatID  int64
	Brand  string
	ModelN string
}

type Catalog struct {
	Categories  []Category
	Models      []Model             // «дорогое выше»: сортировка по MaxPrice убыв.
	Variants    map[int64][]Variant // model_id → позиции, цена убыв.
	VariantByID map[int64]Variant
}

type Store struct {
	pool       *pgxpool.Pool
	salesReady bool // есть ли sales.customers/sales.orders
	retailCol  string
	variantCol string

	mu      sync.Mutex
	loaded  time.Time
	catalog *Catalog
}

func NewStore(ctx context.Context, pool *pgxpool.Pool) *Store {
	s := &Store{pool: pool}
	s.probe(ctx)
	return s
}

// probe — стартовые проверки: понятные ошибки в лог, но не падаем.
func (s *Store) probe(ctx context.Context) {
	for _, name := range []string{"catalog.categories", "catalog.models", "catalog.variants"} {
		var reg *string
		err := s.pool.QueryRow(ctx,
			`SELECT to_regclass($1)`, name).Scan(&reg)
		if err != nil || reg == nil {
			log.Printf("⚠️ Таблица %s не найдена — каталог будет недоступен, пока её не создаст другой процесс (%v)", name, err)
		}
	}
	// представление цен: подбираем знакомые имена столбцов
	rows, err := s.pool.Query(ctx, `
		SELECT column_name FROM information_schema.columns
		WHERE table_schema = 'catalog' AND table_name = 'current_offers'`)
	if err != nil {
		log.Printf("⚠️ Не удалось прочитать описание catalog.current_offers (%v) — цены показаны не будут", err)
	} else {
		cols, _ := pgx.CollectRows(rows, func(r pgx.CollectableRow) (string, error) {
			var c string
			return c, r.Scan(&c)
		})
		s.variantCol = pickCol(cols, "variant_id", "variantid", "id")
		s.retailCol = pickCol(cols, "retail_rub", "retail_price_rub", "retail", "price_rub", "price")
		if s.retailCol == "" {
			log.Printf("⚠️ В catalog.current_offers не найден столбец розничной цены (искали retail_rub/retail/price...) — цены показаны не будут")
		}
	}
	// схема продаж
	missing := ""
	for _, name := range []string{"sales.customers", "sales.orders"} {
		var reg *string
		err := s.pool.QueryRow(ctx, `SELECT to_regclass($1)`, name).Scan(&reg)
		if err != nil || reg == nil {
			if missing != "" {
				missing += ", "
			}
			missing += name
		}
	}
	if missing != "" {
		log.Printf("⚠️ Таблицы %s не найдены — оформление заказов будет отвечать ошибкой, пока их не создаст другой процесс", missing)
		s.salesReady = false
	} else {
		s.salesReady = true
	}
}

func pickCol(cols []string, candidates ...string) string {
	for _, want := range candidates {
		for _, c := range cols {
			if c == want {
				return c
			}
		}
	}
	return ""
}

// Catalog — снимок каталога с кэшем 2 минуты (как CACHE_TTL старого бота).
// force=true — перечитать немедленно (кнопка «Обновить»).
func (s *Store) Catalog(ctx context.Context, force bool) (*Catalog, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if !force && s.catalog != nil && time.Since(s.loaded) < 2*time.Minute {
		return s.catalog, nil
	}
	c, err := s.loadCatalog(ctx)
	if err != nil {
		if s.catalog != nil { // сбой чтения — отдаём прошлый снимок
			log.Printf("Ошибка чтения каталога: %v", err)
			return s.catalog, nil
		}
		return nil, err
	}
	s.catalog = c
	s.loaded = time.Now()
	return c, nil
}

func (s *Store) loadCatalog(ctx context.Context) (*Catalog, error) {
	c := &Catalog{Variants: map[int64][]Variant{}, VariantByID: map[int64]Variant{}}

	rows, err := s.pool.Query(ctx, `
		SELECT c.id, c.name FROM catalog.categories c
		WHERE EXISTS (SELECT 1 FROM catalog.models m
		              WHERE m.category_id = c.id AND m.status = 'active')
		ORDER BY c.name`)
	if err != nil {
		return nil, fmt.Errorf("categories: %w", err)
	}
	c.Categories, err = pgx.CollectRows(rows, func(r pgx.CollectableRow) (Category, error) {
		var x Category
		return x, r.Scan(&x.ID, &x.Name)
	})
	if err != nil {
		return nil, fmt.Errorf("categories: %w", err)
	}

	// позиции с ценами; цена 0/NULL → позиции в списки не попадают,
	// но карточка по id всё равно доступна с «уточняйте»
	q := catalogVariantsQuery(s.variantCol, s.retailCol)
	rows, err = s.pool.Query(ctx, q)
	if err != nil {
		return nil, fmt.Errorf("variants: %w", err)
	}
	variants, err := pgx.CollectRows(rows, func(r pgx.CollectableRow) (Variant, error) {
		var v Variant
		return v, r.Scan(&v.ID, &v.Model, &v.Name, &v.Price, &v.CatID, &v.Brand, &v.ModelN)
	})
	if err != nil {
		return nil, fmt.Errorf("variants: %w", err)
	}

	seenModels := map[int64]bool{}
	for _, v := range variants {
		if v.Price > 0 { // в списки — только с ценой
			c.Variants[v.Model] = append(c.Variants[v.Model], v)
			c.VariantByID[v.ID] = v
		}
		if !seenModels[v.Model] {
			seenModels[v.Model] = true
			c.Models = append(c.Models, Model{ID: v.Model, CatID: v.CatID, Brand: v.Brand, Name: v.ModelN})
		}
	}
	// «дорогое выше» внутри модели
	for id := range c.Variants {
		vs := c.Variants[id]
		sort.SliceStable(vs, func(i, j int) bool { return vs[i].Price > vs[j].Price })
	}
	// максимум цены модели — для сортировки списка моделей
	maxPrice := map[int64]int64{}
	for _, vs := range c.Variants {
		for _, v := range vs {
			if v.Price > maxPrice[v.Model] {
				maxPrice[v.Model] = v.Price
			}
		}
	}
	for i := range c.Models {
		c.Models[i].MaxPrice = maxPrice[c.Models[i].ID]
	}
	sort.SliceStable(c.Models, func(i, j int) bool {
		if c.Models[i].MaxPrice != c.Models[j].MaxPrice {
			return c.Models[i].MaxPrice > c.Models[j].MaxPrice
		}
		if c.Models[i].Brand != c.Models[j].Brand {
			return c.Models[i].Brand < c.Models[j].Brand
		}
		return c.Models[i].Name < c.Models[j].Name
	})
	return c, nil
}

func catalogVariantsQuery(variantCol, retailCol string) string {
	if variantCol == "" || retailCol == "" {
		return `SELECT v.id, v.model_id, v.display_name, 0,
			m.category_id, m.brand, m.name
			FROM catalog.variants v
			JOIN catalog.models m ON m.id = v.model_id AND m.status = 'active'
			WHERE v.status = 'active'
			ORDER BY v.display_name`
	}
	return fmt.Sprintf(`SELECT v.id, v.model_id, v.display_name,
		COALESCE(o.%s, 0) AS price, m.category_id, m.brand, m.name
		FROM catalog.variants v
		JOIN catalog.models m ON m.id = v.model_id AND m.status = 'active'
		LEFT JOIN catalog.current_offers o ON o.%s = v.id
			AND COALESCE(o.%s, 0) > 0
		WHERE v.status = 'active'
		ORDER BY v.display_name`, retailCol, variantCol, retailCol)
}

// ─── Клиенты и заказы (схема sales) ────────────────────────

// UpsertCustomer — обновляет телефон/имя, возвращает id покупателя.
func (s *Store) UpsertCustomer(ctx context.Context, telegramID int64, phone, name string) (int64, error) {
	if !s.salesReady {
		return 0, fmt.Errorf("таблицы sales.customers/sales.orders не созданы")
	}
	var id int64
	err := s.pool.QueryRow(ctx, `
		INSERT INTO sales.customers (telegram_id, phone, name)
		VALUES ($1, $2, $3)
		ON CONFLICT (telegram_id) DO UPDATE SET phone = EXCLUDED.phone, name = EXCLUDED.name
		RETURNING id`, telegramID, phone, name).Scan(&id)
	return id, err
}

// CreateOrder — заказ со статусом 'new'; items — jsonb-массив, total — в рублях.
func (s *Store) CreateOrder(ctx context.Context, customerID int64, items []byte, total int64) (int64, error) {
	if !s.salesReady {
		return 0, fmt.Errorf("таблицы sales.customers/sales.orders не созданы")
	}
	var id int64
	err := s.pool.QueryRow(ctx, `
		INSERT INTO sales.orders (customer_id, status, items, total_rub)
		VALUES ($1, 'new', $2::jsonb, $3)
		RETURNING id`, customerID, string(items), total).Scan(&id)
	return id, err
}

type OrderRow struct {
	ID        int64
	Status    string
	CreatedAt time.Time
	Items     int
	Total     int64
}

// CustomerOrders — последние заказы покупателя.
func (s *Store) CustomerOrders(ctx context.Context, telegramID int64, limit int) ([]OrderRow, error) {
	if !s.salesReady {
		return nil, fmt.Errorf("таблицы sales не созданы")
	}
	rows, err := s.pool.Query(ctx, `
		SELECT o.id, o.status, o.created_at,
		       COALESCE(jsonb_array_length(o.items), 0), o.total_rub
		FROM sales.orders o
		JOIN sales.customers c ON c.id = o.customer_id
		WHERE c.telegram_id = $1
		ORDER BY o.id DESC LIMIT $2`, telegramID, limit)
	if err != nil {
		return nil, err
	}
	return pgx.CollectRows(rows, func(r pgx.CollectableRow) (OrderRow, error) {
		var o OrderRow
		return o, r.Scan(&o.ID, &o.Status, &o.CreatedAt, &o.Items, &o.Total)
	})
}

// CustomerProfile — телефон и имя из sales.customers (для «Профиля»).
func (s *Store) CustomerProfile(ctx context.Context, telegramID int64) (phone, name string, ok bool) {
	if !s.salesReady {
		return "", "", false
	}
	err := s.pool.QueryRow(ctx,
		`SELECT phone, name FROM sales.customers WHERE telegram_id = $1`, telegramID).
		Scan(&phone, &name)
	if err != nil {
		return "", "", false
	}
	return phone, name, true
}

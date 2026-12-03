// sellbuy-migrate — разовый перенос данных из старых sqlite в PostgreSQL.
// Фотографии каталога, спрос (listings), пользователи. Go, без Python.
package main

import (
	"context"
	"database/sql"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"strings"

	"github.com/jackc/pgx/v5/pgxpool"
	_ "modernc.org/sqlite"
)

var colorList = []string{"Black", "White", "Blue", "Red", "Green", "Yellow", "Pink",
	"Purple", "Gray", "Grey", "Titanium", "Natural", "Desert", "Silver",
	"Deep Blue", "Cosmic Orange", "Ultramarine", "Mint", "Graphite",
	"Midnight", "Starlight", "Space Black", "Alpine Loop"}

func colorOf(name string) string {
	lower := strings.ToLower(name)
	for _, c := range colorList {
		if strings.Contains(lower, strings.ToLower(c)) {
			return c
		}
	}
	return ""
}

func main() {
	log.SetFlags(log.LstdFlags | log.Lshortfile)
	old := flag.String("old", "/root/sellbuybot/database.db", "старая sqlite")
	dsn := flag.String("dsn", "", "PostgreSQL DSN (обязателен)")
	photos := flag.Bool("photos", false, "перенести фотографии вариантов")
	demand := flag.Bool("demand", false, "перенести listings (спрос)")
	users := flag.Bool("users", false, "перенести пользователей")
	settings := flag.Bool("settings", false, "перенести настройки панели")
	radar := flag.Bool("radar-chats", false, "перенести чаты радара")
	flag.Parse()
	if *dsn == "" {
		log.Fatal("-dsn обязателен")
	}

	sdb, err := sql.Open("sqlite", "file:"+*old+"?mode=ro")
	if err != nil {
		log.Fatal(err)
	}
	defer sdb.Close()

	pool, err := pgxpool.New(context.Background(), *dsn)
	if err != nil {
		log.Fatal(err)
	}
	defer pool.Close()
	ctx := context.Background()

	if *photos {
		if err := importPhotos(ctx, sdb, pool); err != nil {
			log.Fatalf("фото: %v", err)
		}
	}
	if *demand {
		if err := importDemand(ctx, sdb, pool); err != nil {
			log.Fatalf("спрос: %v", err)
		}
	}
	if *radar {
		if err := importRadarChats(ctx, sdb, pool); err != nil {
			log.Fatalf("радар: %v", err)
		}
	}
	if *settings {
		if err := importSettings(ctx, sdb, pool); err != nil {
			log.Fatalf("настройки: %v", err)
		}
	}
	if *users {
		if err := importUsers(ctx, sdb, pool); err != nil {
			log.Fatalf("юззеры: %v", err)
		}
	}
	log.Print("готово")
}

// importPhotos: точные фото варианта, иначе фото позиции нужного цвета.
func importPhotos(ctx context.Context, sdb *sql.DB, pool *pgxpool.Pool) error {
	if _, err := pool.Exec(ctx, `
		CREATE TABLE IF NOT EXISTS catalog.variant_photos (
			variant_id bigint PRIMARY KEY REFERENCES catalog.variants(id),
			files      jsonb NOT NULL,
			updated_at timestamptz NOT NULL DEFAULT now()
		)`); err != nil {
		return err
	}

	// 1) точные привязки: variant_key -> files
	exact := map[string][]string{}
	rows, err := sdb.Query(`SELECT variant_key, files FROM variant_photos WHERE files IS NOT NULL AND files != ''`)
	if err != nil {
		return err
	}
	for rows.Next() {
		var key, raw string
		if err := rows.Scan(&key, &raw); err != nil {
			return err
		}
		var files []string
		if json.Unmarshal([]byte(raw), &files) == nil && len(files) > 0 {
			exact[key] = files
		}
	}
	rows.Close()

	// 2) фото по цвету: (brand, position, color) -> filename
	type pk struct{ brand, position, color string }
	byColor := map[pk]string{}
	rows, err = sdb.Query(`SELECT brand, position, COALESCE(color,''), filename FROM product_photos`)
	if err != nil {
		return err
	}
	for rows.Next() {
		var b, p, c, f string
		if err := rows.Scan(&b, &p, &c, &f); err != nil {
			return err
		}
		byColor[pk{strings.ToLower(b), strings.ToLower(p), strings.ToLower(c)}] = f
	}
	rows.Close()

	vrows, err := pool.Query(ctx, `
		SELECT v.id, v.canonical_key, v.display_name, m.brand, m.name
		FROM catalog.variants v JOIN catalog.models m ON m.id = v.model_id
		WHERE v.status IN ('active','draft')`)
	if err != nil {
		return err
	}
	type target struct {
		id                      int64
		key, brand, model, name string
	}
	var targets []target
	for vrows.Next() {
		var t target
		if err := vrows.Scan(&t.id, &t.key, &t.name, &t.brand, &t.model); err != nil {
			return err
		}
		targets = append(targets, t)
	}
	vrows.Close()

	nExact, nColor := 0, 0
	for _, t := range targets {
		files := exact[t.key]
		if len(files) == 0 {
			if f, ok := byColor[pk{strings.ToLower(t.brand), strings.ToLower(t.model), strings.ToLower(colorOf(t.name))}]; ok {
				files = []string{f}
				nColor++
			}
		} else {
			nExact++
		}
		if len(files) == 0 {
			continue
		}
		payload, _ := json.Marshal(files)
		if _, err := pool.Exec(ctx, `
			INSERT INTO catalog.variant_photos (variant_id, files)
			VALUES ($1, $2::jsonb)
			ON CONFLICT (variant_id) DO UPDATE SET files = EXCLUDED.files, updated_at = now()`,
			t.id, string(payload)); err != nil {
			return err
		}
	}
	log.Printf("фото: точных %d, по цвету %d, вариантов всего %d", nExact, nColor, len(targets))
	return nil
}

// importDemand — история спроса из старого монолита в public.listings.
// Схемы идентичны (миграция Go-бота писалась с этой sqlite).
func importDemand(ctx context.Context, sdb *sql.DB, pool *pgxpool.Pool) error {
	rows, err := sdb.Query(`
		SELECT chat_id, message_id, sender_id, COALESCE(sender_username,''),
		       msg_type, COALESCE(brand,''), COALESCE(product,''), COALESCE(model,''),
		       price, COALESCE(currency,''), category_id, COALESCE(breadcrumbs,''),
		       COALESCE(raw_text,''), COALESCE(is_spam,0) != 0, created_at
		FROM listings`)
	if err != nil {
		return err
	}
	defer rows.Close()
	tx, err := pool.Begin(ctx)
	if err != nil {
		return err
	}
	defer tx.Rollback(ctx)
	if _, err := tx.Exec(ctx, `TRUNCATE public.listings`); err != nil {
		return err
	}
	n := 0
	for rows.Next() {
		var chatID, msgID, senderID, categoryID, price int64
		var isSpam bool
		var senderUser, msgType, brand, product, model, currency, crumbs, raw, createdAt string
		if err := rows.Scan(&chatID, &msgID, &senderID, &senderUser, &msgType,
			&brand, &product, &model, &price, &currency, &categoryID, &crumbs,
			&raw, &isSpam, &createdAt); err != nil {
			return err
		}
		if _, err := tx.Exec(ctx, `
			INSERT INTO public.listings
			    (chat_id, message_id, sender_id, sender_username, msg_type, brand,
			     product, model, price, currency, category_id, breadcrumbs, raw_text, is_spam, created_at)
			VALUES ($1,$2,$3,NULLIF($4,''),$5,NULLIF($6,''),NULLIF($7,''),NULLIF($8,''),
			        NULLIF($9,0),NULLIF($10,''),NULLIF($11,0),NULLIF($12,''),$13,$14,$15::timestamptz)`,
			chatID, msgID, senderID, senderUser, msgType, brand, product, model,
			price, currency, categoryID, crumbs, raw, isSpam, createdAt); err != nil {
			return err
		}
		n++
		if n%20000 == 0 {
			if err := tx.Commit(ctx); err != nil {
				return err
			}
			tx, _ = pool.Begin(ctx)
			log.Printf("спрос: %d строк...", n)
		}
	}
	if err := tx.Commit(ctx); err != nil {
		return err
	}
	log.Printf("спрос: перенесено %d строк", n)
	return nil
}

func importUsers(ctx context.Context, sdb *sql.DB, pool *pgxpool.Pool) error {
	rows, err := sdb.Query(`SELECT user_id, COALESCE(username,''), COALESCE(first_name,''), COALESCE(plan,'free') FROM users`)
	if err != nil {
		return err
	}
	defer rows.Close()
	n := 0
	for rows.Next() {
		var uid int64
		var username, firstName, plan string
		if err := rows.Scan(&uid, &username, &firstName, &plan); err != nil {
			return err
		}
		if _, err := pool.Exec(ctx, `
			INSERT INTO public.users (user_id, username, first_name, plan)
			VALUES ($1,NULLIF($2,''),$3,$4)
			ON CONFLICT (user_id) DO NOTHING`, uid, username, firstName, plan); err != nil {
			return err
		}
		n++
	}
	log.Printf("пользователи: %d", n)
	return nil
}

// importSettings — побитовый перенос таблиц настроек панели из sqlite в public.*.
// Колонки выравниваются по имени; int 0/1 конвертируется в boolean, где в PG bool.
func importSettings(ctx context.Context, sdb *sql.DB, pool *pgxpool.Pool) error {
	tables := []string{"templates", "radar_settings", "radar_filter_presets",
		"autopost_settings", "autoreply_rules", "autoreply_settings",
		"blacklist", "chat_requests", "pricelist", "type_corrections", "categories"}
	for _, t := range tables {
		cols, err := sqliteCols(sdb, t)
		if err != nil || len(cols) == 0 {
			log.Printf("%s: в sqlite нет — пропускаю", t)
			continue
		}
		pgCols, pgBool, err := pgCols(ctx, pool, t)
		if err != nil {
			return fmt.Errorf("%s: %w", t, err)
		}
		shared := intersect(cols, pgCols)
		if len(shared) == 0 {
			log.Printf("%s: нет общих колонок", t)
			continue
		}
		rows, err := sdb.Query("SELECT " + quoteAll(shared) + " FROM " + t)
		if err != nil {
			return fmt.Errorf("%s: %w", t, err)
		}
		vals := make([]any, len(shared))
		ptrs := make([]any, len(shared))
		for i := range vals {
			ptrs[i] = &vals[i]
		}
		n := 0
		inserted := 0
		for rows.Next() {
			if err := rows.Scan(ptrs...); err != nil {
				rows.Close()
				return fmt.Errorf("%s: %w", t, err)
			}
			args := make([]any, len(shared))
			for i, c := range shared {
				v := vals[i]
				if pgBool[c] {
					args[i] = sqliteIntToBool(v)
				} else {
					args[i] = v
				}
			}
			tag, err := pool.Exec(ctx, insertSQL(t, shared), args...)
			if err != nil {
				rows.Close()
				return fmt.Errorf("%s: %w", t, err)
			}
			inserted += int(tag.RowsAffected())
			n++
		}
		rows.Close()
		if err := rows.Err(); err != nil {
			return err
		}
		log.Printf("%s: %d строк (вставлено %d)", t, n, inserted)
	}
	return nil
}

func sqliteIntToBool(v any) any {
	switch x := v.(type) {
	case int64:
		return x != 0
	case int:
		return x != 0
	}
	return v
}

func sqliteCols(sdb *sql.DB, table string) ([]string, error) {
	rows, err := sdb.Query("PRAGMA table_info(" + quoteIdentifier(table) + ")")
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []string
	for rows.Next() {
		var cid int
		var name, ctype string
		var notnull, pk int
		var dflt any
		if err := rows.Scan(&cid, &name, &ctype, &notnull, &dflt, &pk); err != nil {
			return nil, err
		}
		out = append(out, name)
	}
	return out, rows.Err()
}

func pgCols(ctx context.Context, pool *pgxpool.Pool, table string) ([]string, map[string]bool, error) {
	rows, err := pool.Query(ctx, `
		SELECT column_name, data_type FROM information_schema.columns
		WHERE table_schema = 'public' AND table_name = $1 ORDER BY ordinal_position`, table)
	if err != nil {
		return nil, nil, err
	}
	defer rows.Close()
	var out []string
	isBool := map[string]bool{}
	for rows.Next() {
		var name, dtype string
		if err := rows.Scan(&name, &dtype); err != nil {
			return nil, nil, err
		}
		out = append(out, name)
		isBool[name] = dtype == "boolean"
	}
	return out, isBool, rows.Err()
}

func intersect(a, b []string) []string {
	set := map[string]bool{}
	for _, x := range b {
		set[x] = true
	}
	var out []string
	for _, x := range a {
		if set[x] {
			out = append(out, x)
		}
	}
	return out
}

func quoteAll(cols []string) string {
	quoted := make([]string, len(cols))
	for i, c := range cols {
		quoted[i] = quoteIdentifier(c)
	}
	return strings.Join(quoted, ",")
}

func quoteIdentifier(name string) string {
	return `"` + strings.ReplaceAll(name, `"`, `""`) + `"`
}

func insertSQL(table string, cols []string) string {
	ph := make([]string, len(cols))
	for i := range ph {
		ph[i] = fmt.Sprintf("$%d", i+1)
	}
	return fmt.Sprintf(`INSERT INTO public.%s (%s) VALUES (%s) ON CONFLICT DO NOTHING`,
		quoteIdentifier(table), quoteAll(cols), strings.Join(ph, ","))
}

// importRadarChats — чаты радара спроса (kind='radar') отдельной меткой created_by='radar'.
func importRadarChats(ctx context.Context, sdb *sql.DB, pool *pgxpool.Pool) error {
	rows, err := sdb.Query(`
		SELECT chat_id, chat_title FROM parser_sources
		WHERE source_type = 'radar' AND chat_title != ''`)
	if err != nil {
		return err
	}
	defer rows.Close()
	n := 0
	for rows.Next() {
		var chatID int64
		var title string
		if err := rows.Scan(&chatID, &title); err != nil {
			return err
		}
		if _, err := pool.Exec(ctx, `
			INSERT INTO catalog.supplier_sources
			    (source_type, external_key, label, created_by, approved_by, approved_at, enabled)
			VALUES ('telegram', $1, $2, 'radar', 'migration', now(), true)
			ON CONFLICT DO NOTHING`,
			fmt.Sprintf("%d", chatID), title); err != nil {
			return err
		}
		n++
	}
	log.Printf("радар-чаты: %d", n)
	return nil
}

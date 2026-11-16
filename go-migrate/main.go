// sellbuy-migrate — разовый перенос данных из старых sqlite в PostgreSQL.
// Фотографии каталога, спрос (listings), пользователи. Go, без Python.
package main

import (
	"context"
	"database/sql"
	"encoding/json"
	"flag"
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
		id         int64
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

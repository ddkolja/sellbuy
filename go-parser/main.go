// sellbuy-parser — разбор сообщений поставщиков в цены каталога.
// Читает ingest.raw_messages, пишет catalog.source_messages + catalog.offers.
// Правило «цена живёт до 9:00» — через valid_until (завтрашние 09:00 Москвы).
package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"flag"
	"fmt"
	"log"
	"os"
	"os/signal"
	"path/filepath"
	"regexp"
	"strings"
	"syscall"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

var db *pgxpool.Pool

type markupRule struct {
	categorySlug *string
	brand        *string
	modelName    *string
	percent      float64
	roundTo      int64
}

func main() {
	log.SetFlags(log.LstdFlags | log.Lshortfile)
	dsn := flag.String("dsn", envStr("DATABASE_URL", "postgres://localhost:5432/sellbuy"), "PostgreSQL DSN")
	once := flag.Bool("once", false, "разобрать накопленное и выйти")
	dry := flag.Bool("dry", false, "пробный разбор: показать, что получилось, и откатить транзакцию")
	flag.Parse()

	var err error
	db, err = pgxpool.New(context.Background(), *dsn)
	if err != nil {
		log.Fatalf("база: %v", err)
	}
	defer db.Close()

	matcher := &Matcher{db: db}
	ctx, cancel := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer cancel()

	for {
		if err := matcher.refresh(ctx); err != nil {
			log.Printf("каталог: %v", err)
		}
		n, err := drain(ctx, matcher, *dry)
		if err != nil {
			log.Fatalf("конвейер: %v", err)
		}
		if n > 0 {
			log.Printf("разобрано сообщений: %d", n)
		}
		if *once {
			return
		}
		select {
		case <-ctx.Done():
			return
		case <-time.After(5 * time.Second):
		}
	}
}

type rawMessage struct {
	id, sourceID, chatID, messageID int64
	posted                          time.Time
	kind, text                      string
	filePath                        *string
}

// drain берёт порцию необработанных сообщений и превращает в offers.
// В пробном режиме транзакция откатывается: ни цены, ни отметки об обработке
// не сохраняются, поэтому прогон можно делать на боевой базе.
func drain(ctx context.Context, matcher *Matcher, dry bool) (int, error) {
	tx, err := db.Begin(ctx)
	if err != nil {
		return 0, err
	}
	defer tx.Rollback(ctx)

	rows, err := tx.Query(ctx, `
		SELECT id, source_id, chat_id, message_id, posted_at, kind, text, file_path
		FROM ingest.raw_messages WHERE processed_at IS NULL
		ORDER BY id LIMIT 50 FOR UPDATE SKIP LOCKED`)
	if err != nil {
		return 0, err
	}
	var batch []rawMessage
	for rows.Next() {
		var m rawMessage
		if err := rows.Scan(&m.id, &m.sourceID, &m.chatID, &m.messageID, &m.posted, &m.kind, &m.text, &m.filePath); err != nil {
			rows.Close()
			return 0, err
		}
		batch = append(batch, m)
	}
	rows.Close()
	if len(batch) == 0 {
		return 0, nil
	}

	rules, err := loadMarkupRules(ctx, tx)
	if err != nil {
		return 0, err
	}
	radarSources, err := loadRadarSources(ctx, tx)
	if err != nil {
		return 0, err
	}

	count := 0
	for _, m := range batch {
		if radarSources[m.sourceID] {
			if err := saveDemand(ctx, tx, m); err != nil {
				return 0, fmt.Errorf("спрос %d: %w", m.id, err)
			}
			if _, err := tx.Exec(ctx, `UPDATE ingest.raw_messages SET processed_at = now() WHERE id = $1`, m.id); err != nil {
				return 0, err
			}
			count++
			continue
		}
		stats, err := processMessage(ctx, tx, matcher, rules, m)
		if err != nil {
			return 0, fmt.Errorf("сообщение %d: %w", m.id, err)
		}
		if err := saveParseResult(ctx, tx, m.id, stats); err != nil {
			return 0, fmt.Errorf("результат разбора %d: %w", m.id, err)
		}
		if stats.offered+stats.unmatched+stats.ambiguous > 0 {
			log.Printf("чат %d сооб. %d: цены %d, без матча %d, двусмысленно %d",
				m.chatID, m.messageID, stats.offered, stats.unmatched, stats.ambiguous)
		}
		if _, err := tx.Exec(ctx, `UPDATE ingest.raw_messages SET processed_at = now() WHERE id = $1`, m.id); err != nil {
			return 0, err
		}
		count++
	}
	if dry {
		log.Printf("пробный прогон: %d сообщений, изменения не сохранены", count)
		return count, nil
	}
	if err := tx.Commit(ctx); err != nil {
		return 0, err
	}
	return count, nil
}

type parseStats struct {
	offered, unmatched, ambiguous, drafted int
	parseError                             string
}

func saveParseResult(ctx context.Context, tx pgx.Tx, rawID int64, stats parseStats) error {
	status := "parsed"
	if stats.parseError != "" {
		status = "error"
	} else if stats.unmatched+stats.ambiguous > 0 {
		status = "review"
	}
	_, err := tx.Exec(ctx, `
		INSERT INTO catalog.parse_results
		    (raw_message_id, status, offered_count, unmatched_count, ambiguous_count, error_text, parsed_at, attempt_count)
		VALUES ($1,$2,$3,$4,$5,$6,now(),1)
		ON CONFLICT (raw_message_id) DO UPDATE SET
		    status=EXCLUDED.status, offered_count=EXCLUDED.offered_count,
		    unmatched_count=EXCLUDED.unmatched_count, ambiguous_count=EXCLUDED.ambiguous_count,
		    error_text=EXCLUDED.error_text, parsed_at=now(),
		    attempt_count=catalog.parse_results.attempt_count+1`,
		rawID, status, stats.offered, stats.unmatched, stats.ambiguous, stats.parseError)
	return err
}

// loadRadarSources — источники-радары (created_by='radar'): их сообщения идут
// в спрос (public.listings), а не в цены.
func loadRadarSources(ctx context.Context, tx pgx.Tx) (map[int64]bool, error) {
	rows, err := tx.Query(ctx, `SELECT id FROM catalog.supplier_sources WHERE created_by = 'radar'`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := map[int64]bool{}
	for rows.Next() {
		var id int64
		if err := rows.Scan(&id); err != nil {
			return nil, err
		}
		out[id] = true
	}
	return out, rows.Err()
}

var wtbRE = regexp.MustCompile(`(?i)\bкуплю\b|\bкупим\b|\bищу\b|\bнадо\b|\bнуже[нн]|\bвопрос:\s*\d|\bспрос\b|wtb`)

// saveDemand — объявление из радар-чата в public.listings.
// Классификация v1 — по маркерам «куплю»; остальное считается предложением.
func saveDemand(ctx context.Context, tx pgx.Tx, m rawMessage) error {
	msgType := "wts"
	if wtbRE.MatchString(m.text) {
		msgType = "wtb"
	}
	_, err := tx.Exec(ctx, `
		INSERT INTO public.listings (chat_id, message_id, raw_text, msg_type, created_at)
		VALUES ($1,$2,$3,$4,$5)
		ON CONFLICT DO NOTHING`,
		m.chatID, m.messageID, m.text, msgType, m.posted)
	return err
}

func processMessage(ctx context.Context, tx pgx.Tx, matcher *Matcher, rules []markupRule, m rawMessage) (parseStats, error) {
	var stats parseStats
	if _, err := tx.Exec(ctx, `DELETE FROM catalog.parse_candidates WHERE raw_message_id = $1`, m.id); err != nil {
		return stats, err
	}
	var candidates []Candidate
	if m.kind == "document" && m.filePath != nil && strings.EqualFold(filepath.Ext(*m.filePath), ".xlsx") {
		parsed, err := parseExcelCandidates(*m.filePath)
		if err != nil {
			log.Printf("excel %s: %v", *m.filePath, err)
			stats.parseError = err.Error()
			return stats, nil
		}
		candidates = parsed
	} else if strings.TrimSpace(m.text) != "" {
		candidates = parseCandidates(m.text)
	}
	if len(candidates) == 0 {
		return stats, nil
	}
	matcher.match(candidates, m.sourceID)
	autoDraft(ctx, tx, candidates, &stats)
	for _, c := range candidates {
		var variantID any
		if c.VariantID > 0 {
			variantID = c.VariantID
		}
		if _, err := tx.Exec(ctx, `
			INSERT INTO catalog.parse_candidates
			    (raw_message_id, source_id, line_number, sheet_name, product_name, price_rub, match_status, variant_id)
			VALUES ($1,$2,$3,$4,$5,$6,$7,$8)`,
			m.id, m.sourceID, c.Line, c.Sheet, c.Name, c.PriceRUB, c.MatchStatus, variantID); err != nil {
			return stats, err
		}
	}

	// Сообщение-источник (идемпотентно).
	sum := sha256.Sum256([]byte(m.text + fmt.Sprint(m.filePath)))
	srcURL := fmt.Sprintf("https://t.me/c/%d/%d", -m.chatID-1000000000000, m.messageID)
	var srcMsgID int64
	err := tx.QueryRow(ctx, `
		INSERT INTO catalog.source_messages
		    (source_id, external_id, source_url, posted_at, received_at, content_hash)
		VALUES ($1, $2, $3, $4, now(), $5)
		ON CONFLICT (source_id, external_id) DO UPDATE SET content_hash = EXCLUDED.content_hash
		RETURNING id`,
		m.sourceID, fmt.Sprintf("%d", m.messageID), srcURL, m.posted, hex.EncodeToString(sum[:16]),
	).Scan(&srcMsgID)
	if err != nil {
		return stats, err
	}

	// Перепарсинг правленого сообщения: прежние офферы гасим, актуальные
	// строки ниже вернут себе accepted через ON CONFLICT DO UPDATE.
	if _, err := tx.Exec(ctx, `
		UPDATE catalog.offers SET state='expired', updated_at=now()
		WHERE message_id=$1 AND state='accepted'`, srcMsgID); err != nil {
		return stats, err
	}

	validUntil := nextNineMSKFrom(m.posted)
	for _, c := range candidates {
		if c.MatchStatus != "exact" || c.PriceRUB <= 0 || c.VariantID <= 0 {
			switch c.MatchStatus {
			case "unmatched":
				stats.unmatched++
			case "ambiguous":
				stats.ambiguous++
			}
			continue
		}
		// Защита от опечаток поставщика (191510 → 1915100): цена вне коридора
		// вокруг медианы этого варианта за 7 дней — в карантин, не в прайс.
		if bad, why, err := priceOutlier(ctx, tx, c.VariantID, srcMsgID, c.PriceRUB, m.posted); err != nil {
			return stats, err
		} else if bad {
			if _, err := tx.Exec(ctx, `
				INSERT INTO catalog.offers
				    (variant_id, message_id, source_line, supplier_price_rub, state, review_reason, observed_at)
				VALUES ($1, $2, $3, $4, 'quarantine', $5, $6)
				ON CONFLICT (message_id, source_line, variant_id) DO UPDATE SET
				    supplier_price_rub = EXCLUDED.supplier_price_rub, state = 'quarantine',
				    review_reason = EXCLUDED.review_reason, updated_at = now()`,
				c.VariantID, srcMsgID, c.Line, c.PriceRUB, why, m.posted); err != nil {
				return stats, err
			}
			log.Printf("карантин: вариант %d, цена %d — %s", c.VariantID, c.PriceRUB, why)
			stats.ambiguous++
			continue
		}
		rule, err := markupFor(ctx, tx, rules, c.VariantID)
		if err != nil {
			return stats, err
		}
		retail := applyMarkup(c.PriceRUB, rule)
		if retail <= int64(c.PriceRUB) {
			retail = int64(c.PriceRUB) + rule.roundTo // база требует retail > supplier
		}
		if _, err := tx.Exec(ctx, `
			INSERT INTO catalog.offers
			    (variant_id, message_id, source_line, supplier_price_rub, retail_price_rub,
			     state, observed_at, valid_until)
			VALUES ($1, $2, $3, $4, $5, 'accepted', $6, $7)
			ON CONFLICT (message_id, source_line, variant_id) DO UPDATE SET
			    supplier_price_rub = EXCLUDED.supplier_price_rub,
			    retail_price_rub   = EXCLUDED.retail_price_rub,
			    state              = 'accepted',
			    valid_until        = EXCLUDED.valid_until,
			    updated_at         = now()`,
			c.VariantID, srcMsgID, c.Line, c.PriceRUB, retail, m.posted, validUntil,
		); err != nil {
			return stats, err
		}
		stats.offered++
	}
	return stats, nil
}

func loadMarkupRules(ctx context.Context, tx pgx.Tx) ([]markupRule, error) {
	rows, err := tx.Query(ctx, `
		SELECT category_slug, brand, model_name, percent, round_to
		FROM catalog.markup_rules WHERE active ORDER BY percent`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var rules []markupRule
	for rows.Next() {
		var r markupRule
		if err := rows.Scan(&r.categorySlug, &r.brand, &r.modelName, &r.percent, &r.roundTo); err != nil {
			return nil, err
		}
		rules = append(rules, r)
	}
	return rules, rows.Err()
}

// markupFor выбирает правило: точная модель > бренд > категория > дефолт.
func markupFor(ctx context.Context, tx pgx.Tx, rules []markupRule, variantID int64) (markupRule, error) {
	var brand, cat string
	if err := tx.QueryRow(ctx, `
		SELECT m.brand, c.slug FROM catalog.variants v
		JOIN catalog.models m ON m.id = v.model_id
		JOIN catalog.categories c ON c.id = m.category_id
		WHERE v.id = $1`, variantID).Scan(&brand, &cat); err != nil {
		return markupRule{percent: 15, roundTo: 100}, err
	}
	def := markupRule{percent: 15, roundTo: 100}
	best, bestScore := def, -1
	for _, r := range rules {
		if r.modelName != nil && *r.modelName == "" {
			continue
		}
		score := 0
		if r.modelName != nil {
			score += 4
		}
		if r.brand != nil {
			score += 2
		}
		if r.categorySlug != nil {
			score++
		}
		if (r.categorySlug == nil || strings.EqualFold(*r.categorySlug, cat)) &&
			(r.brand == nil || strings.EqualFold(*r.brand, brand)) {
			if score > bestScore {
				best, bestScore = r, score
			}
		}
	}
	return best, nil
}

func applyMarkup(supplier int, r markupRule) int64 {
	raw := float64(supplier) * (1 + r.percent/100)
	if r.roundTo <= 0 {
		r.roundTo = 100
	}
	return int64((raw + float64(r.roundTo) - 1) / float64(r.roundTo) * float64(r.roundTo))
}

// nextNineMSK: цена живёт до ближайших 09:00 Москвы (сегодня до 9, после 9 — завтра).
func nextNineMSK() time.Time {
	return nextNineMSKFrom(time.Now())
}

func nextNineMSKFrom(at time.Time) time.Time {
	msk, err := time.LoadLocation("Europe/Moscow")
	if err != nil {
		msk = time.FixedZone("MSK", 3*3600)
	}
	now := at.In(msk)
	nine := time.Date(now.Year(), now.Month(), now.Day(), 9, 0, 0, 0, msk)
	if now.Before(nine) {
		return nine
	}
	return nine.AddDate(0, 0, 1)
}

func envStr(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

package main

import (
	"context"
	"encoding/json"
	"fmt"
	"time"

	"github.com/jackc/pgx/v5"
)

func saveShadowParse(conn *pgx.Conn, result Result, event Event) error {
	kind := event.Kind
	if kind == "" {
		kind = "text"
	}
	if kind != "text" && kind != "excel" {
		return fmt.Errorf("unsupported event kind %q", kind)
	}
	candidates, err := json.Marshal(result.Candidates)
	if err != nil {
		return err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	tx, err := conn.Begin(ctx)
	if err != nil {
		return err
	}
	defer tx.Rollback(ctx)
	_, err = tx.Exec(ctx, `
INSERT INTO catalog.shadow_parses
    (event_id, chat_id, message_id, kind, confirmed_at, python_count,
     go_count, prices_match, variants_match, candidates)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb)
ON CONFLICT (event_id) DO UPDATE SET
    python_count = EXCLUDED.python_count,
    go_count = EXCLUDED.go_count,
    prices_match = EXCLUDED.prices_match,
    variants_match = EXCLUDED.variants_match,
    candidates = EXCLUDED.candidates,
    processed_at = now()`,
		result.EventID, result.ChatID, result.MessageID, kind, result.ConfirmedAt,
		result.PythonPriceCount, result.GoPriceCount,
		result.SamePriceMultiset, result.SameVariantMultiset, string(candidates))
	if err != nil {
		return err
	}
	if _, err = tx.Exec(ctx, `DELETE FROM catalog.shadow_quotes WHERE event_id=$1`, result.EventID); err != nil {
		return err
	}
	rows := make([][]any, 0, result.MatchedVariantCount)
	for _, candidate := range result.Candidates {
		if candidate.MatchStatus != "exact" || candidate.VariantID <= 0 || candidate.PriceRUB <= 0 {
			continue
		}
		rows = append(rows, []any{
			result.EventID, result.ChatID, result.MessageID,
			candidate.Line, candidate.VariantID, candidate.PriceRUB, candidate.Region,
		})
	}
	if len(rows) > 0 {
		_, err = tx.CopyFrom(ctx, pgx.Identifier{"catalog", "shadow_quotes"},
			[]string{"event_id", "chat_id", "message_id", "line_number", "variant_id", "supplier_price_rub", "region"},
			pgx.CopyFromRows(rows))
		if err != nil {
			return err
		}
	}
	return tx.Commit(ctx)
}

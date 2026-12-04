package main

import (
	"context"
	"fmt"
	"time"

	"github.com/jackc/pgx/v5"
)

// Коридор допустимой цены вокруг медианы варианта: ниже половины или выше
// полутора с лишним раз — почти наверняка опечатка поставщика.
const (
	corridorLow     = 0.5
	corridorHigh    = 1.6
	corridorMinRefs = 2 // меньше опорных цен — нечем сверять, не блокируем
)

func outsideCorridor(price int, median float64) bool {
	return median > 0 && (float64(price) < median*corridorLow || float64(price) > median*corridorHigh)
}

// priceOutlier сверяет цену с принятыми и истёкшими офферами того же варианта
// за 7 дней до сообщения (кроме самого сообщения и карантина).
func priceOutlier(ctx context.Context, tx pgx.Tx, variantID, messageID int64, price int, at time.Time) (bool, string, error) {
	var median *float64
	var refs int
	err := tx.QueryRow(ctx, `
		SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY supplier_price_rub)::float8, count(*)
		FROM catalog.offers
		WHERE variant_id = $1 AND message_id <> $2
		  AND state IN ('accepted','expired')
		  AND observed_at > $3::timestamptz - interval '7 days' AND observed_at <= $3`,
		variantID, messageID, at).Scan(&median, &refs)
	if err != nil {
		return false, "", err
	}
	if median == nil || refs < corridorMinRefs || !outsideCorridor(price, *median) {
		return false, "", nil
	}
	return true, fmt.Sprintf("цена %d ₽ вне коридора вокруг медианы %.0f ₽ (%d предложений за 7 дней)", price, *median, refs), nil
}

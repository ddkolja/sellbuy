package main

import (
	"strings"
	"testing"
)

func TestCatalogVariantsQueryJoinBeforeWhere(t *testing.T) {
	q := catalogVariantsQuery("variant_id", "retail_price_rub")
	join := strings.Index(q, "LEFT JOIN catalog.current_offers")
	where := strings.Index(q, "WHERE v.status")
	if join < 0 || where < 0 || join > where {
		t.Fatalf("price join must precede WHERE: %s", q)
	}
	if !strings.Contains(q, "o.variant_id = v.id") || !strings.Contains(q, "COALESCE(o.retail_price_rub, 0)") {
		t.Fatalf("query does not use detected price columns: %s", q)
	}
}

func TestCatalogVariantsQueryWithoutPriceView(t *testing.T) {
	q := catalogVariantsQuery("", "retail_price_rub")
	if strings.Contains(q, "current_offers") || strings.Contains(q, "o.") {
		t.Fatalf("missing variant column must use fallback query: %s", q)
	}
}

package main

import (
	"strings"
	"testing"
)

func TestInsertSQLEscapesIdentifiers(t *testing.T) {
	query := insertSQL(`users";DROP TABLE sales.orders;--`, []string{`a"b`, "enabled"})
	if !strings.Contains(query, `public."users"";DROP TABLE sales.orders;--"`) ||
		!strings.Contains(query, `("a""b","enabled") VALUES ($1,$2)`) {
		t.Fatalf("identifiers were not quoted safely: %s", query)
	}
}

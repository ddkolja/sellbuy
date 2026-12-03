package main

import "testing"

func TestCartLimitsAndSnapshotIsolation(t *testing.T) {
	s := NewSessions()
	const user = int64(42)
	if s.CartAdd(user, 0) || s.CartAdd(user, -1) {
		t.Fatal("invalid variant ID entered cart")
	}
	for i := int64(1); i <= maxCartLines; i++ {
		if !s.CartAdd(user, i) {
			t.Fatalf("line %d rejected before limit", i)
		}
	}
	if s.CartAdd(user, maxCartLines+1) {
		t.Fatal("cart exceeded line limit")
	}
	for i := 1; i < maxCartQty+5; i++ {
		s.CartAdd(user, 1)
	}
	lines, count := s.CartSnapshot(user)
	if lines[0].Qty != maxCartQty || count != maxCartQty+maxCartLines-1 {
		t.Fatalf("quantity limit failed: qty=%d count=%d", lines[0].Qty, count)
	}
	lines[0].Qty = 0
	again, _ := s.CartSnapshot(user)
	if again[0].Qty != maxCartQty {
		t.Fatal("snapshot changed stored cart")
	}
	s.CartChange(user, 1, -maxCartQty)
	again, _ = s.CartSnapshot(user)
	if len(again) != maxCartLines-1 || again[0].VariantID != 2 {
		t.Fatal("zero quantity did not remove line")
	}
}

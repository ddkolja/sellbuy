package main

import (
	"net/http"
	"testing"
)

// TestFullMuxNoConflicts — initAPI регистрирует всё; паника = провал.
func TestFullMuxNoConflicts(t *testing.T) {
	_ = initAPI()
	_ = http.StatusOK
}

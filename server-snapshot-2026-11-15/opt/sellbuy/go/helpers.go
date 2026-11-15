package main

import (
	"encoding/json"
	"net/http"
)

func sendJSON(w http.ResponseWriter, status int, data interface{}) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(data)
}

func sendError(w http.ResponseWriter, status int, msg string) {
	sendJSON(w, status, map[string]interface{}{"ok": false, "error": msg})
}

func sendOK(w http.ResponseWriter, data interface{}) {
	sendJSON(w, http.StatusOK, data)
}

func sendOKSimple(w http.ResponseWriter, msg string) {
	sendJSON(w, http.StatusOK, map[string]interface{}{"ok": true, "data": msg})
}

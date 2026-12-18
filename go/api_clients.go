package main

// Раздел «Клиенты» веб-панели: список клиентов с сегментами и заметками.
// Данные персональные — всё только для роли admin. Таблица public.crm_clients
// создаётся миграцией migrations/005_crm_clients.sql, наполняется
// tools/import_clients_to_panel.py (через CSV).

import (
	"context"
	"encoding/json"
	"net/http"
	"os"
	"strings"
	"time"
)

type crmClient struct {
	TgID      int64  `json:"tg_id"`
	Name      string `json:"name"`
	Username  string `json:"username"`
	Phone     string `json:"phone"`
	Role      string `json:"role"`
	Stage     string `json:"stage"`
	Activity  string `json:"activity"`
	Interests string `json:"interests"`
	LastQuery string `json:"last_query"`
	Referral  int    `json:"referral"`
	Messages  int    `json:"messages"`
	FirstDate string `json:"first_date"`
	LastDate  string `json:"last_date"`
	Review    int    `json:"review"`
	Note      string `json:"note"`
}

type crmSummary struct {
	Total   int `json:"total"`
	Clients int `json:"clients"`
	Active  int `json:"active"`
	Bought  int `json:"bought"`
	Dormant int `json:"dormant"`
	Review  int `json:"review"`
}

func summarizeClients(rows []crmClient) crmSummary {
	s := crmSummary{Total: len(rows)}
	for _, c := range rows {
		if c.Review != 0 {
			s.Review++
		}
		if c.Role != "клиент" {
			continue
		}
		s.Clients++
		if strings.HasPrefix(c.Activity, "активный") {
			s.Active++
		}
		if c.Stage == "покупал" || c.Stage == "постоянный" {
			s.Bought++
		}
		if strings.HasPrefix(c.Activity, "спящий") {
			s.Dormant++
		}
	}
	return s
}

// clientsAdmin повторяет проверку protectedAPI и требует роль admin.
func clientsAdmin(r *http.Request) bool {
	var (
		id       int64
		username string
		ok       bool
	)
	if initData := r.Header.Get("X-Init-Data"); initData != "" {
		id, username, ok = telegramWebUser(initData, os.Getenv("BOT_TOKEN"), time.Now())
	} else {
		id, username, ok = validBrowserSession(r)
	}
	return ok && roleFor(id, username) == "admin"
}

func handleClients(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
		return
	}
	if !clientsAdmin(r) {
		sendError(w, http.StatusForbidden, "forbidden")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()
	rows, err := db.Pool.Query(ctx, `SELECT tg_id, name, username, phone, role, stage, activity,
		interests, last_query, referral, messages, first_date, last_date, review, note
		FROM public.crm_clients ORDER BY last_date DESC, tg_id`)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "db error")
		return
	}
	defer rows.Close()
	list := make([]crmClient, 0, 128)
	for rows.Next() {
		var c crmClient
		if err := rows.Scan(&c.TgID, &c.Name, &c.Username, &c.Phone, &c.Role, &c.Stage, &c.Activity,
			&c.Interests, &c.LastQuery, &c.Referral, &c.Messages, &c.FirstDate, &c.LastDate, &c.Review, &c.Note); err != nil {
			sendError(w, http.StatusInternalServerError, "db error")
			return
		}
		list = append(list, c)
	}
	if rows.Err() != nil {
		sendError(w, http.StatusInternalServerError, "db error")
		return
	}
	w.Header().Set("Cache-Control", "no-store")
	sendOK(w, map[string]interface{}{"clients": list, "summary": summarizeClients(list)})
}

func handleClientNote(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		sendError(w, http.StatusMethodNotAllowed, "Method not allowed")
		return
	}
	if !clientsAdmin(r) {
		sendError(w, http.StatusForbidden, "forbidden")
		return
	}
	var body struct {
		TgID int64  `json:"tg_id"`
		Note string `json:"note"`
	}
	if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 16<<10)).Decode(&body); err != nil || body.TgID == 0 {
		sendError(w, http.StatusBadRequest, "bad request")
		return
	}
	if rs := []rune(body.Note); len(rs) > 2000 {
		body.Note = string(rs[:2000])
	}
	tag, err := db.Pool.Exec(r.Context(), `UPDATE public.crm_clients SET note=$1 WHERE tg_id=$2`, body.Note, body.TgID)
	if err != nil {
		sendError(w, http.StatusInternalServerError, "db error")
		return
	}
	sendOK(w, map[string]interface{}{"ok": tag.RowsAffected() > 0})
}

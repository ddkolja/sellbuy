package main

import (
	"encoding/json"
	"net/http"
	"strconv"
	"strings"
	"time"
)

func templateRequestID(raw json.RawMessage) (int64, bool) {
	var id int64
	if json.Unmarshal(raw, &id) == nil && id > 0 {
		return id, true
	}
	var s string
	if json.Unmarshal(raw, &s) != nil {
		return 0, false
	}
	id, err := strconv.ParseInt(s, 10, 64)
	return id, err == nil && id > 0
}

func handleTemplateListOrDelete(w http.ResponseWriter, r *http.Request) {
	uid := authenticatedUserID(r)
	if uid <= 0 {
		sendError(w, http.StatusUnauthorized, "unauthorized")
		return
	}
	part := strings.Trim(strings.TrimPrefix(r.URL.Path, "/api/templates/"), "/")
	switch r.Method {
	case http.MethodGet:
		if part != "" {
			requested, err := strconv.ParseInt(part, 10, 64)
			if err != nil || requested != uid {
				sendError(w, http.StatusForbidden, "forbidden")
				return
			}
		}
		rows, err := db.Pool.Query(r.Context(), `SELECT id,name,text,created_at FROM templates WHERE user_id=$1 ORDER BY created_at DESC`, uid)
		if err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		defer rows.Close()
		items := []map[string]interface{}{}
		for rows.Next() {
			var id int64
			var name, text string
			var created time.Time
			if rows.Scan(&id, &name, &text, &created) != nil {
				sendError(w, http.StatusInternalServerError, "database error")
				return
			}
			items = append(items, map[string]interface{}{"id": id, "name": name, "text": text, "created_at": created.Format(time.RFC3339)})
		}
		sendOK(w, items)
	case http.MethodDelete:
		id, err := strconv.ParseInt(part, 10, 64)
		if err != nil || id <= 0 {
			sendError(w, http.StatusBadRequest, "invalid id")
			return
		}
		if claimed := r.URL.Query().Get("user_id"); claimed != "" && claimed != strconv.FormatInt(uid, 10) {
			sendError(w, http.StatusForbidden, "forbidden")
			return
		}
		_, err = db.Pool.Exec(r.Context(), `DELETE FROM templates WHERE id=$1 AND user_id=$2`, id, uid)
		if err != nil {
			sendError(w, http.StatusInternalServerError, "database error")
			return
		}
		sendOK(w, map[string]bool{"ok": true})
	default:
		sendError(w, http.StatusMethodNotAllowed, "method")
	}
}

func handleTemplateUpsert(w http.ResponseWriter, r *http.Request, update bool) {
	if r.Method != http.MethodPost {
		sendError(w, http.StatusMethodNotAllowed, "method")
		return
	}
	uid := authenticatedUserID(r)
	if uid <= 0 {
		sendError(w, http.StatusUnauthorized, "unauthorized")
		return
	}
	var body struct {
		UserID json.RawMessage `json:"user_id"`
		ID     json.RawMessage `json:"id"`
		Name   string          `json:"name"`
		Text   string          `json:"text"`
	}
	if json.NewDecoder(http.MaxBytesReader(w, r.Body, 16<<10)).Decode(&body) != nil {
		sendError(w, http.StatusBadRequest, "invalid body")
		return
	}
	claimed, ok := templateRequestID(body.UserID)
	if !ok || claimed != uid || len(body.Name) > 200 || len(body.Text) > 8000 || strings.TrimSpace(body.Text) == "" {
		sendError(w, http.StatusBadRequest, "invalid template")
		return
	}
	name := strings.TrimSpace(body.Name)
	if name == "" {
		name = strings.TrimSpace(body.Text)
		if len(name) > 30 {
			name = name[:30]
		}
	}
	var id int64
	var err error
	if update {
		id, ok = templateRequestID(body.ID)
		if !ok {
			sendError(w, http.StatusBadRequest, "invalid id")
			return
		}
		var tag interface{ RowsAffected() int64 }
		tag, err = db.Pool.Exec(r.Context(), `UPDATE templates SET name=$3,text=$4,updated_at=now() WHERE id=$1 AND user_id=$2`, id, uid, name, body.Text)
		if err == nil && tag.RowsAffected() == 0 {
			sendError(w, http.StatusNotFound, "template not found")
			return
		}
	} else {
		err = db.Pool.QueryRow(r.Context(), `INSERT INTO templates(user_id,name,text) VALUES($1,$2,$3) RETURNING id`, uid, name, body.Text).Scan(&id)
	}
	if err != nil {
		sendError(w, http.StatusInternalServerError, "database error")
		return
	}
	sendOK(w, map[string]interface{}{"ok": true, "id": id})
}

package main

import (
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net/http"
	"net/url"
	"os"
	"sort"
	"strconv"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
)

// Telegram Mini App supplies signed initData; initDataUnsafe and the browser's
// localStorage are never credentials for the server.
func telegramWebUser(raw, botToken string, now time.Time) (int64, string, bool) {
	if raw == "" || len(raw) > 16384 || botToken == "" {
		return 0, "", false
	}
	values, err := url.ParseQuery(raw)
	if err != nil || len(values["hash"]) != 1 || len(values["user"]) != 1 || len(values["auth_date"]) != 1 {
		return 0, "", false
	}
	authUnix, err := strconv.ParseInt(values.Get("auth_date"), 10, 64)
	if err != nil || authUnix > now.Unix()+60 || authUnix < now.Add(-24*time.Hour).Unix() {
		return 0, "", false
	}
	keys := make([]string, 0, len(values))
	for key, entries := range values {
		if len(entries) != 1 {
			return 0, "", false
		}
		if key != "hash" && key != "signature" {
			keys = append(keys, key)
		}
	}
	sort.Strings(keys)
	lines := make([]string, 0, len(keys))
	for _, key := range keys {
		lines = append(lines, key+"="+values.Get(key))
	}
	keyMAC := hmac.New(sha256.New, []byte("WebAppData"))
	keyMAC.Write([]byte(botToken))
	checkMAC := hmac.New(sha256.New, keyMAC.Sum(nil))
	checkMAC.Write([]byte(strings.Join(lines, "\n")))
	provided, err := hex.DecodeString(values.Get("hash"))
	if err != nil || !hmac.Equal(provided, checkMAC.Sum(nil)) {
		return 0, "", false
	}
	var user struct {
		ID       int64  `json:"id"`
		Username string `json:"username"`
	}
	if json.Unmarshal([]byte(values.Get("user")), &user) != nil || user.ID <= 0 {
		return 0, "", false
	}
	return user.ID, user.Username, true
}

func validBrowserSession(r *http.Request) (int64, string, bool) {
	cookie, err := r.Cookie("session")
	if err != nil || len(cookie.Value) != 32 {
		return 0, "", false
	}
	ctx, cancel := context.WithTimeout(r.Context(), 3*time.Second)
	defer cancel()
	var id int64
	var username string
	err = db.Pool.QueryRow(ctx, `SELECT user_id, COALESCE(username, '')
		FROM web_login_sessions WHERE session_cookie=$1 AND authenticated
		AND created_at > now() - interval '24 hours'`, cookie.Value).Scan(&id, &username)
	if errors.Is(err, pgx.ErrNoRows) || err != nil {
		return 0, "", false
	}
	return id, username, id > 0
}

type authUserIDKey struct{}

func authenticatedUserID(r *http.Request) int64 {
	id, _ := r.Context().Value(authUserIDKey{}).(int64)
	return id
}

func protectedAPI(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/api/web-login/start", "/api/web-login/claim", "/api/auth/start", "/api/me":
			next.ServeHTTP(w, r)
			return
		}
		if strings.HasPrefix(r.URL.Path, "/api/auth/status/") {
			next.ServeHTTP(w, r)
			return
		}
		var id int64
		var username string
		var ok bool
		if initData := r.Header.Get("X-Init-Data"); initData != "" {
			id, username, ok = telegramWebUser(initData, os.Getenv("BOT_TOKEN"), time.Now())
		} else {
			id, username, ok = validBrowserSession(r)
			if ok && r.Method != http.MethodGet && r.Method != http.MethodHead && r.Method != http.MethodOptions {
				// SameSite protects ordinary navigation; Origin protects state-changing API calls.
				if origin := r.Header.Get("Origin"); origin != "" {
					u, err := url.Parse(origin)
					if err != nil || u.Host != r.Host || u.Scheme != "https" {
						w.WriteHeader(http.StatusForbidden)
						return
					}
				}
			}
		}
		if !ok {
			sendError(w, http.StatusUnauthorized, "unauthorized")
			return
		}
		if roleFor(id, username) == "" {
			sendError(w, http.StatusForbidden, "forbidden")
			return
		}
		next.ServeHTTP(w, r.WithContext(context.WithValue(r.Context(), authUserIDKey{}, id)))
	})
}

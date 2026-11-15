package main

import (
	"context"
	"crypto/sha1"
	"database/sql"
	"fmt"
	"log"
	"os"
	"time"

	"github.com/gotd/td/session"
	_ "modernc.org/sqlite"
)

// importPyrogramSession достаёт auth_key из базы Pyrogram и собирает gotd-сессию.
func importPyrogramSession(pyroPath, outPath string) error {
	sdb, err := sql.Open("sqlite", pyroPath)
	if err != nil {
		return err
	}
	defer sdb.Close()
	var dcID int
	var authKey []byte
	var userID int64
	// Pyrogram хранит (dc_id, auth_key, user_id), Telethon — без user_id.
	if err := sdb.QueryRow(`SELECT dc_id, auth_key, user_id FROM sessions LIMIT 1`).
		Scan(&dcID, &authKey, &userID); err != nil {
		if err2 := sdb.QueryRow(`SELECT dc_id, auth_key FROM sessions LIMIT 1`).
			Scan(&dcID, &authKey); err2 != nil {
			return fmt.Errorf("в %s нет строки sessions: %w / %w", pyroPath, err, err2)
		}
	}
	if len(authKey) != 256 {
		return fmt.Errorf("auth_key длиной %d, ожидаю 256", len(authKey))
	}
	sum := sha1.Sum(authKey) // AuthKeyID = sha1(key)[12:20], не первые байты
	id := make([]byte, 8)
	copy(id, sum[12:20])
	data := session.Data{
		DC:        dcID,
		AuthKey:   authKey,
		AuthKeyID: id,
	}
	st := &session.FileStorage{Path: outPath}
	if err := (&session.Loader{Storage: st}).Save(context.Background(), &data); err != nil {
		return err
	}
	log.Printf("сконвертирована сессия пользователя %d (dc %d)", userID, dcID)
	return os.Chmod(outPath, 0o600)
}

// importSources переносит чаты поставщиков из старой database.db (parser_sources)
// в catalog.supplier_sources. Идемпотентно по external_key.
func importSources(oldDB string) error {
	sdb, err := sql.Open("sqlite", oldDB)
	if err != nil {
		return err
	}
	defer sdb.Close()
	rows, err := sdb.Query(`
		SELECT chat_id, chat_title FROM parser_sources
		WHERE is_active = 1 AND source_type IN ('new','updated') AND chat_title != ''`)
	if err != nil {
		return err
	}
	defer rows.Close()

	ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
	defer cancel()
	n := 0
	for rows.Next() {
		var chatID int64
		var title string
		if err := rows.Scan(&chatID, &title); err != nil {
			return err
		}
		tag, err := db.Exec(ctx, `
			INSERT INTO catalog.supplier_sources
			    (source_type, external_key, label, created_by, approved_by, approved_at, enabled)
			VALUES ('telegram', $1, $2, 'migration:parser_sources',
			        'migration:parser_sources', now(), true)
			ON CONFLICT DO NOTHING`,
			fmt.Sprintf("%d", chatID), title)
		if err != nil {
			return err
		}
		if tag.RowsAffected() == 1 {
			n++
		}
	}
	log.Printf("добавлено источников: %d", n)
	return rows.Err()
}

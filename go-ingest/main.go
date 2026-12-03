// sellbuy-ingest — сбор сообщений из чатов поставщиков в PostgreSQL.
// Новая система: Go + PostgreSQL, Pyrogram-сессия конвертируется на месте.
package main

import (
	"bytes"
	"context"
	"flag"
	"fmt"
	"log"
	"os"
	"os/signal"
	"path/filepath"
	"strconv"
	"syscall"
	"time"

	"github.com/gotd/td/session"
	"github.com/gotd/td/telegram"
	"github.com/gotd/td/tg"
	"github.com/jackc/pgx/v5/pgxpool"
)

var (
	db       *pgxpool.Pool
	filesDir string
	sources  = map[int64]int64{} // channelRaw -> catalog.supplier_sources.id
	rawAPI   *tg.Client
)

func main() {
	log.SetFlags(log.LstdFlags | log.Lshortfile)
	apiID := flag.Int("api-id", envInt("TG_API_ID", 0), "Telegram api_id")
	apiHash := flag.String("api-hash", os.Getenv("TG_API_HASH"), "Telegram api_hash")
	dsn := flag.String("dsn", envStr("DATABASE_URL", "postgres://localhost:5432/sellbuy"), "PostgreSQL DSN")
	sessionPath := flag.String("session", envStr("SESSION_PATH", "/var/lib/sellbuy-ingest/session.json"), "gotd-сессия")
	flag.StringVar(&filesDir, "files", envStr("FILES_DIR", "/var/lib/sellbuy-ingest/files"), "куда класть документы")
	pyro := flag.String("import-pyrogram", "", "путь к .session Pyrogram: сконвертировать и выйти")
	srcDB := flag.String("import-sources", "", "путь к старой database.db: перенести parser_sources и выйти")
	backfill := flag.Int("backfill", 0, "выгрузить последние N сообщений каждого чата и выйти")
	flag.Parse()

	if *pyro != "" {
		if err := importPyrogramSession(*pyro, *sessionPath); err != nil {
			log.Fatalf("конвертация сессии: %v", err)
		}
		log.Printf("сессия сохранена: %s", *sessionPath)
		return
	}

	var err error
	db, err = pgxpool.New(context.Background(), *dsn)
	if err != nil {
		log.Fatalf("база: %v", err)
	}
	defer db.Close()

	if *srcDB != "" {
		if err := importSources(*srcDB); err != nil {
			log.Fatalf("перенос источников: %v", err)
		}
		return
	}

	if err := loadSources(context.Background()); err != nil {
		log.Fatalf("источники: %v", err)
	}
	log.Printf("источников цен: %d", len(sources))
	if len(sources) == 0 {
		log.Fatal("нет активных источников — запусти -import-sources <старая database.db>")
	}

	ctx, cancel := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer cancel()

	client := telegram.NewClient(*apiID, *apiHash, telegram.Options{
		SessionStorage: &session.FileStorage{Path: *sessionPath},
		UpdateHandler:  telegram.UpdateHandlerFunc(handleUpdates),
	})

	if err := client.Run(ctx, func(ctx context.Context) error {
		rawAPI = client.API()
		self, err := client.Self(ctx)
		if err != nil {
			return fmt.Errorf("сессия не авторизована: %w", err)
		}
		log.Printf("ingest работает как @%s (id %d)", self.Username, self.ID)
		if *backfill > 0 {
			return backfillSources(ctx, *backfill)
		}
		// Telegram updates are not a durable queue. Reconcile recent history after a
		// restart and periodically, so missed updates still reach the price parser.
		reconcile := func() {
			if err := backfillSources(ctx, 50); err != nil && ctx.Err() == nil {
				log.Printf("сверка истории чатов: %v", err)
			}
		}
		reconcile()
		ticker := time.NewTicker(30 * time.Minute)
		defer ticker.Stop()
		for {
			select {
			case <-ctx.Done():
				log.Print("останавливаюсь по сигналу")
				return nil
			case <-ticker.C:
				reconcile()
			}
		}
	}); err != nil {
		log.Fatalf("клиент: %v", err)
	}
}

// backfillSources выгружает историю каждого чата-источника (первые N сообщений).
func backfillSources(ctx context.Context, limit int) error {
	hashes, err := channelAccessHashes(ctx)
	if err != nil {
		return err
	}
	total := 0
	for chanID, sourceID := range sources {
		hash, ok := hashes[chanID]
		if !ok {
			log.Printf("чат %d не найден в диалогах — пропускаю", chanID)
			continue
		}
		peer := &tg.InputPeerChannel{ChannelID: chanID, AccessHash: hash}
		var offset int
		for offset < limit {
			batch := 100
			if limit-offset < batch {
				batch = limit - offset
			}
			res, err := rawAPI.MessagesGetHistory(ctx, &tg.MessagesGetHistoryRequest{
				Peer: peer, OffsetID: 0, AddOffset: offset, Limit: batch,
			})
			if err != nil {
				log.Printf("история чата %d: %v", chanID, err)
				break
			}
			msgs, ok := res.(*tg.MessagesChannelMessages)
			if !ok {
				break
			}
			if len(msgs.Messages) == 0 {
				break
			}
			for _, mc := range msgs.Messages {
				if err := saveMessageAs(ctx, sourceID, mc); err != nil {
					return err
				}
				total++
			}
			if len(msgs.Messages) < batch {
				break
			}
			offset += batch
		}
		log.Printf("чат %d выгружен (всего %d)", chanID, total)
	}
	log.Printf("backflow готово: %d сообщений", total)
	return nil
}

// channelAccessHashes собирает access_hash каналов из диалогов аккаунта.
// Пагинация по offset_date/offset_id/offset_peer — иначе Telegram душит FLOOD_WAIT.
func channelAccessHashes(ctx context.Context) (map[int64]int64, error) {
	hashes := map[int64]int64{}
	var offDate, offID int
	offPeer := tg.InputPeerClass(&tg.InputPeerEmpty{})
	for page := 0; page < 50; page++ {
		res, err := rawAPI.MessagesGetDialogs(ctx, &tg.MessagesGetDialogsRequest{
			OffsetPeer: offPeer, OffsetDate: offDate, OffsetID: offID, Limit: 100,
		})
		if err != nil {
			return nil, err
		}
		slice, ok := res.(*tg.MessagesDialogsSlice)
		if !ok {
			if d, ok2 := res.(*tg.MessagesDialogs); ok2 {
				for _, c := range d.Chats {
					if ch, ok3 := c.(*tg.Channel); ok3 && ch.AccessHash != 0 {
						hashes[ch.ID] = ch.AccessHash
					}
				}
				break
			}
			break
		}
		for _, c := range slice.Chats {
			if ch, ok := c.(*tg.Channel); ok && ch.AccessHash != 0 {
				hashes[ch.ID] = ch.AccessHash
			}
		}
		if len(slice.Dialogs) < 100 {
			break
		}
		// Сместить окно: якорь — самое старое сообщение страницы
		// (стандартная пагинация getDialogs: offset_date/id от него,
		// offset_peer — владелец последнего диалога с его access_hash).
		last := slice.Dialogs[len(slice.Dialogs)-1]
		if dlg, ok := last.(*tg.Dialog); ok {
			offID = dlg.TopMessage
		}
		offPeer = dialogPeer(last, slice.Chats, slice.Users)
		// Дата: максимум из сообщений окна ниже уже взятых — берём последнего.
		for i := len(slice.Messages) - 1; i >= 0; i-- {
			if msg, ok := slice.Messages[i].(*tg.Message); ok {
				offDate = msg.Date
				break
			}
		}
	}
	return hashes, nil
}

func peerKey(p tg.PeerClass) string {
	switch v := p.(type) {
	case *tg.PeerChannel:
		return fmt.Sprintf("c%d", v.ChannelID)
	case *tg.PeerUser:
		return fmt.Sprintf("u%d", v.UserID)
	case *tg.PeerChat:
		return fmt.Sprintf("ch%d", v.ChatID)
	}
	return ""
}

func dialogPeer(d tg.DialogClass, chats []tg.ChatClass, users []tg.UserClass) tg.InputPeerClass {
	dlg, ok := d.(*tg.Dialog)
	if !ok || dlg.Peer == nil {
		return &tg.InputPeerEmpty{}
	}
	switch v := dlg.Peer.(type) {
	case *tg.PeerChannel:
		for _, c := range chats {
			if ch, ok := c.(*tg.Channel); ok && ch.ID == v.ChannelID {
				return &tg.InputPeerChannel{ChannelID: ch.ID, AccessHash: ch.AccessHash}
			}
		}
		return &tg.InputPeerChannel{ChannelID: v.ChannelID}
	case *tg.PeerUser:
		for _, u := range users {
			if usr, ok := u.(*tg.User); ok && usr.ID == v.UserID && usr.AccessHash != 0 {
				return &tg.InputPeerUser{UserID: usr.ID, AccessHash: usr.AccessHash}
			}
		}
		return &tg.InputPeerUser{UserID: v.UserID}
	case *tg.PeerChat:
		return &tg.InputPeerChat{ChatID: v.ChatID}
	}
	return &tg.InputPeerEmpty{}
}

// saveMessageAs — сохранение сообщения из истории (обход живых апдейтов).
func saveMessageAs(ctx context.Context, sourceID int64, mc tg.MessageClass) error {
	msg, ok := mc.(*tg.Message)
	if !ok {
		return nil
	}
	chatID := -(1000000000000 + sourceChat(ctx, msg))
	// Avoid downloading the same Excel document on every reconciliation pass.
	var exists bool
	if err := db.QueryRow(ctx, `SELECT EXISTS (SELECT 1 FROM ingest.raw_messages WHERE chat_id=$1 AND message_id=$2)`,
		chatID, msg.ID).Scan(&exists); err != nil {
		return err
	}
	if exists {
		return nil
	}
	kind, text, doc := "text", msg.Message, (*tg.Document)(nil)
	if msg.Media != nil {
		if md, ok := msg.Media.(*tg.MessageMediaDocument); ok {
			if d, ok := md.Document.(*tg.Document); ok {
				kind, doc = "document", d
			}
		}
	}
	posted := time.Unix(int64(msg.Date), 0).UTC()
	var path *string
	if doc != nil {
		p, err := download(ctx, chatID, int64(msg.ID), doc)
		if err != nil {
			log.Printf("файл %d не скачался: %v", msg.ID, err)
		} else {
			path = &p
		}
	}
	_, err := db.Exec(ctx, `
		INSERT INTO ingest.raw_messages (source_id, chat_id, message_id, posted_at, kind, text, file_path)
		VALUES ($1,$2,$3,$4,$5,$6,$7)
		ON CONFLICT (chat_id, message_id) DO NOTHING`,
		sourceID, chatID, msg.ID, posted, kind, text, path)
	return err
}

// sourceChat вычисляет id чата сообщения из peer.
func sourceChat(_ context.Context, msg *tg.Message) int64 {
	if p, ok := msg.PeerID.(*tg.PeerChannel); ok {
		return p.ChannelID
	}
	return 0
}

// handleUpdates разворачивает контейнеры апдейтов и складывает сообщения чатов.
func handleUpdates(ctx context.Context, upd tg.UpdatesClass) error {
	switch u := upd.(type) {
	case *tg.Updates:
		for _, sub := range u.Updates {
			if err := handleOne(ctx, sub); err != nil {
				return err
			}
		}
	case *tg.UpdatesCombined:
		for _, sub := range u.Updates {
			if err := handleOne(ctx, sub); err != nil {
				return err
			}
		}
	}
	return nil
}

func handleOne(ctx context.Context, upd tg.UpdateClass) error {
	switch u := upd.(type) {
	case *tg.UpdateNewChannelMessage:
		return saveMessage(ctx, u.Message)
	case *tg.UpdateNewMessage:
		return saveMessage(ctx, u.Message)
	case *tg.UpdateEditChannelMessage:
		return saveMessage(ctx, u.Message)
	case *tg.UpdateEditMessage:
		return saveMessage(ctx, u.Message)
	}
	return nil
}

// upsertRawMessageSQL: новое сообщение вставляется; правка с изменённым текстом
// или файлом обновляет строку и сбрасывает processed_at — парсер пересчитает цены.
const upsertRawMessageSQL = `
	INSERT INTO ingest.raw_messages (source_id, chat_id, message_id, posted_at, kind, text, file_path)
	VALUES ($1,$2,$3,$4,$5,$6,$7)
	ON CONFLICT (chat_id, message_id) DO UPDATE SET
	    text = EXCLUDED.text,
	    file_path = COALESCE(EXCLUDED.file_path, ingest.raw_messages.file_path),
	    edited_at = now(),
	    processed_at = NULL
	WHERE ingest.raw_messages.text IS DISTINCT FROM EXCLUDED.text
	   OR (EXCLUDED.file_path IS NOT NULL AND ingest.raw_messages.file_path IS DISTINCT FROM EXCLUDED.file_path)`

func saveMessage(ctx context.Context, mc tg.MessageClass) error {
	msg, ok := mc.(*tg.Message)
	if !ok || msg.PeerID == nil {
		return nil
	}
	peer, ok := msg.PeerID.(*tg.PeerChannel)
	if !ok {
		return nil
	}
	sourceID, ok := sources[peer.ChannelID]
	if !ok {
		return nil // чужой чат — не наш источник
	}
	chatID := -(1000000000000 + peer.ChannelID)
	kind, text, doc := "text", msg.Message, (*tg.Document)(nil)
	if msg.Media != nil {
		if md, ok := msg.Media.(*tg.MessageMediaDocument); ok {
			if d, ok := md.Document.(*tg.Document); ok {
				kind, doc = "document", d
			}
		}
	}
	posted := time.Unix(int64(msg.Date), 0).UTC()

	var path *string
	if doc != nil {
		p, err := download(ctx, chatID, int64(msg.ID), doc)
		if err != nil {
			log.Printf("файл сообщения %d не скачался: %v", msg.ID, err)
		} else {
			path = &p
		}
	}

	if _, err := db.Exec(ctx, upsertRawMessageSQL,
		sourceID, chatID, msg.ID, posted, kind, text, path,
	); err != nil {
		log.Printf("запись сообщения %d: %v", msg.ID, err)
	}
	if path != nil {
		log.Printf("документ сохранён: %s", *path)
	}
	return nil
}

// download тянет документ кусками через UploadGetFile (Excel-прайсы).
func download(ctx context.Context, chatID, msgID int64, doc *tg.Document) (string, error) {
	if err := os.MkdirAll(filesDir, 0o750); err != nil {
		return "", err
	}
	name := ""
	for _, a := range doc.Attributes {
		if f, ok := a.(*tg.DocumentAttributeFilename); ok {
			name = f.FileName
		}
	}
	if name == "" {
		name = fmt.Sprintf("doc_%d_%d.bin", chatID, msgID)
	}
	path := filepath.Join(filesDir, fmt.Sprintf("%d_%d_%s", chatID, msgID, filepath.Base(name)))
	var buf bytes.Buffer
	loc := &tg.InputDocumentFileLocation{
		ID:            doc.ID,
		AccessHash:    doc.AccessHash,
		FileReference: doc.FileReference,
	}
	var offset int64
	for {
		res, err := rawAPI.UploadGetFile(ctx, &tg.UploadGetFileRequest{
			Location: loc, Offset: offset, Limit: 512 * 1024,
		})
		if err != nil {
			return "", err
		}
		f, ok := res.(*tg.UploadFile)
		if !ok || len(f.Bytes) == 0 {
			break
		}
		buf.Write(f.Bytes)
		offset += int64(len(f.Bytes))
		if buf.Len() > 100*1024*1024 {
			return "", fmt.Errorf("файл больше 100 МБ — пропускаю")
		}
	}
	if buf.Len() == 0 {
		return "", fmt.Errorf("пустой файл")
	}
	if err := os.WriteFile(path, buf.Bytes(), 0o640); err != nil {
		return "", err
	}
	return path, nil
}

func loadSources(ctx context.Context) error {
	rows, err := db.Query(ctx, `
		SELECT (external_key)::bigint, id FROM catalog.supplier_sources
		WHERE enabled AND approved_at IS NOT NULL AND source_type = 'telegram'`)
	if err != nil {
		return err
	}
	defer rows.Close()
	for rows.Next() {
		var chatID, sourceID int64
		if err := rows.Scan(&chatID, &sourceID); err != nil {
			return err
		}
		sources[-chatID-1000000000000] = sourceID
	}
	return rows.Err()
}

func envStr(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

func envInt(k string, def int) int {
	if v := os.Getenv(k); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return def
}

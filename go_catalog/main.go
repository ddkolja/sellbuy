package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

type Variant struct {
	ID    int64  `json:"id"`
	Name  string `json:"name"`
	Key   string `json:"key"`
	Price *int   `json:"price"`
}

type Model struct {
	ID       int64     `json:"id"`
	Category string    `json:"category"`
	Brand    string    `json:"brand"`
	Name     string    `json:"model"`
	Variants []Variant `json:"variants"`
}

type Snapshot struct {
	GeneratedAt       string  `json:"generated_at"`
	SourceGeneratedAt string  `json:"source_generated_at"`
	Models            []Model `json:"models"`
}

type Store struct {
	mu      sync.RWMutex
	path    string
	modTime time.Time
	data    Snapshot
	byID    map[int64]Model
	readErr error
}

func NewStore(path string) *Store { return &Store{path: path} }

func (s *Store) Reload() error {
	stat, err := os.Stat(s.path)
	if err != nil {
		s.mu.Lock()
		s.readErr = err
		s.mu.Unlock()
		return err
	}
	s.mu.RLock()
	unchanged := !stat.ModTime().After(s.modTime) && s.byID != nil
	s.mu.RUnlock()
	if unchanged {
		return nil
	}
	raw, err := os.ReadFile(s.path)
	if err != nil {
		return err
	}
	var data Snapshot
	if err = json.Unmarshal(raw, &data); err != nil {
		return err
	}
	byID := make(map[int64]Model, len(data.Models))
	models := make([]Model, 0, len(data.Models))
	for _, model := range data.Models {
		if model.ID <= 0 || len(model.Variants) == 0 {
			continue
		}
		byID[model.ID] = model
		models = append(models, model)
	}
	data.Models = models
	s.mu.Lock()
	s.data, s.byID, s.modTime, s.readErr = data, byID, stat.ModTime(), nil
	s.mu.Unlock()
	return nil
}

func (s *Store) snapshot() Snapshot {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return s.data
}

func (s *Store) model(id int64) (Model, bool) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	m, ok := s.byID[id]
	return m, ok
}

func page(r *http.Request) (int, int) {
	limit, _ := strconv.Atoi(r.URL.Query().Get("limit"))
	offset, _ := strconv.Atoi(r.URL.Query().Get("offset"))
	if limit <= 0 {
		limit = 20
	}
	if limit > 50 {
		limit = 50
	}
	if offset < 0 {
		offset = 0
	}
	return limit, offset
}

func slice[T any](items []T, limit, offset int) []T {
	if offset >= len(items) {
		return []T{}
	}
	end := offset + limit
	if end > len(items) {
		end = len(items)
	}
	return items[offset:end]
}

func reply(w http.ResponseWriter, code int, data any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "private, max-age=10")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(data)
}

func serve(store *Store) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		if err := store.Reload(); err != nil {
			reply(w, 503, map[string]string{"status": "unavailable"})
			return
		}
		data := store.snapshot()
		reply(w, 200, map[string]any{"status": "ok", "generated_at": data.GeneratedAt, "source_generated_at": data.SourceGeneratedAt, "models": len(data.Models)})
	})
	mux.HandleFunc("GET /v1/catalog/categories", func(w http.ResponseWriter, r *http.Request) {
		if store.Reload() != nil {
			reply(w, 503, map[string]string{"error": "catalog unavailable"})
			return
		}
		counts := map[string]int{}
		for _, m := range store.snapshot().Models {
			counts[m.Category] += len(m.Variants)
		}
		type row struct {
			Name     string `json:"name"`
			Variants int    `json:"variants"`
		}
		rows := make([]row, 0, len(counts))
		for name, count := range counts {
			rows = append(rows, row{name, count})
		}
		sort.Slice(rows, func(i, j int) bool { return rows[i].Name < rows[j].Name })
		reply(w, 200, map[string]any{"categories": rows})
	})
	mux.HandleFunc("GET /v1/catalog/models", func(w http.ResponseWriter, r *http.Request) {
		if store.Reload() != nil {
			reply(w, 503, map[string]string{"error": "catalog unavailable"})
			return
		}
		q := r.URL.Query()
		category, brand := q.Get("category"), q.Get("brand")
		type row struct {
			ID       int64  `json:"id"`
			Category string `json:"category"`
			Brand    string `json:"brand"`
			Name     string `json:"model"`
			Variants int    `json:"variants"`
		}
		rows := make([]row, 0)
		for _, m := range store.snapshot().Models {
			if category != "" && m.Category != category || brand != "" && m.Brand != brand {
				continue
			}
			rows = append(rows, row{m.ID, m.Category, m.Brand, m.Name, len(m.Variants)})
		}
		limit, offset := page(r)
		reply(w, 200, map[string]any{"total": len(rows), "limit": limit, "offset": offset, "models": slice(rows, limit, offset)})
	})
	mux.HandleFunc("GET /v1/catalog/variants", func(w http.ResponseWriter, r *http.Request) {
		if store.Reload() != nil {
			reply(w, 503, map[string]string{"error": "catalog unavailable"})
			return
		}
		id, err := strconv.ParseInt(r.URL.Query().Get("model_id"), 10, 64)
		if err != nil || id <= 0 {
			reply(w, 400, map[string]string{"error": "model_id required"})
			return
		}
		m, ok := store.model(id)
		if !ok {
			reply(w, 404, map[string]string{"error": "model not found"})
			return
		}
		limit, offset := page(r)
		reply(w, 200, map[string]any{"model_id": id, "total": len(m.Variants), "limit": limit, "offset": offset, "variants": slice(m.Variants, limit, offset)})
	})
	mux.HandleFunc("GET /v1/catalog/search", func(w http.ResponseWriter, r *http.Request) {
		if store.Reload() != nil {
			reply(w, 503, map[string]string{"error": "catalog unavailable"})
			return
		}
		query := strings.ToLower(strings.TrimSpace(r.URL.Query().Get("q")))
		if len([]rune(query)) < 2 {
			reply(w, 400, map[string]string{"error": "q must contain at least 2 characters"})
			return
		}
		type hit struct {
			ModelID int64  `json:"model_id"`
			Model   string `json:"model"`
			Name    string `json:"name"`
			Key     string `json:"key"`
			Price   *int   `json:"price"`
		}
		hits := make([]hit, 0)
		for _, m := range store.snapshot().Models {
			for _, v := range m.Variants {
				if strings.Contains(strings.ToLower(v.Name), query) || strings.Contains(strings.ToLower(m.Name), query) {
					hits = append(hits, hit{m.ID, m.Name, v.Name, v.Key, v.Price})
				}
			}
		}
		limit, offset := page(r)
		reply(w, 200, map[string]any{"total": len(hits), "limit": limit, "offset": offset, "variants": slice(hits, limit, offset)})
	})
	return mux
}

func main() {
	path := flag.String("snapshot", "/var/lib/sellbuy-catalog/catalog.json", "PostgreSQL projection")
	addr := flag.String("listen", "127.0.0.1:8148", "private HTTP listen address")
	flag.Parse()
	store := NewStore(*path)
	if err := store.Reload(); err != nil {
		log.Fatal(err)
	}
	// Print a short fingerprint so deployment logs can identify the snapshot.
	raw, _ := os.ReadFile(*path)
	hash := sha256.Sum256(raw)
	log.Printf("catalog API ready: %d models, snapshot %s", len(store.snapshot().Models), hex.EncodeToString(hash[:4]))
	server := &http.Server{Addr: *addr, Handler: serve(store), ReadHeaderTimeout: 3 * time.Second, IdleTimeout: 30 * time.Second}
	if err := server.ListenAndServe(); err != nil {
		log.Fatal(fmt.Errorf("catalog API: %w", err))
	}
}

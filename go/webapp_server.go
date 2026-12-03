package main

import (
	"context"
	"errors"
	"log"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"
)

func StartWebApp(ctx context.Context, addr string) error {
	webappDir := os.Getenv("WEBAPP_DIR")
	if webappDir == "" {
		webappDir = "/opt/sellbuy/current/bots/sellbuy/webapp"
	}

	// Создаём API маршруты
	apiMux := initAPI()

	// Создаём сервер для статических файлов
	fileServer := http.FileServer(http.Dir(webappDir))

	mux := http.NewServeMux()

	// API маршруты
	mux.Handle("/api/", protectedAPI(apiMux))

	// Статические файлы
	mux.Handle("/static/", http.StripPrefix("/static/", http.FileServer(http.Dir(filepath.Join(webappDir, "static")))))

	// HTML страницы
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		cleanPath := filepath.Clean(r.URL.Path)
		if strings.Contains(cleanPath, "..") {
			http.Error(w, "Forbidden", http.StatusForbidden)
			return
		}

		filePath := filepath.Join(webappDir, cleanPath)

		if info, err := os.Stat(filePath); err == nil && info.IsDir() {
			indexFile := filepath.Join(filePath, "index.html")
			if _, err := os.Stat(indexFile); err == nil {
				http.ServeFile(w, r, indexFile)
				return
			}
		}

		if _, err := os.Stat(filePath); err == nil {
			fileServer.ServeHTTP(w, r)
			return
		}

		http.ServeFile(w, r, filepath.Join(webappDir, "index.html"))
	})

	server := &http.Server{
		Addr:              addr,
		Handler:           mux,
		ReadHeaderTimeout: 10 * time.Second,
		IdleTimeout:       120 * time.Second,
	}

	done := make(chan struct{})
	go func() {
		select {
		case <-ctx.Done():
			shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
			defer cancel()
			if err := server.Shutdown(shutdownCtx); err != nil {
				log.Printf("WebApp shutdown: %v", err)
			}
		case <-done:
		}
	}()

	log.Printf("🌐 WebApp server on %s", addr)
	err := server.ListenAndServe()
	close(done)
	if errors.Is(err, http.ErrServerClosed) {
		return nil
	}
	return err
}

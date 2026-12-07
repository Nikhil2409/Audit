package main

import (
	"api/internal/config"
	"api/internal/pipeline"
	"api/internal/server"
	"context"
	"errors"
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"syscall"
	"time"
)

func health(w http.ResponseWriter, r *http.Request) {
	fmt.Fprintln(w, "ok")
}

func main() {
	configPath := flag.String("config", "config.yaml", "path to the config file")
	flag.Parse()

	cfg, err := config.LoadConfig(*configPath)
	if err != nil {
		log.Fatal(err)
	}
	if err := cfg.ValidateProxy(); err != nil {
		log.Fatal(err)
	}

	p := &server.Proxy{
		UpstreamURL: strings.TrimRight(cfg.Upstream.BaseURL, "/") + "/chat/completions",
		ApiKey:      os.Getenv("UPSTREAM_API_KEY"), // never logged
		Client:      &http.Client{Timeout: cfg.Upstream.Timeout},
		Scanners: []pipeline.Scanner{
			pipeline.KeywordScanner{Word: "attack"},
			pipeline.EscalateScanner{Word: "maybe"},
		},
	}

	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", health)
	mux.HandleFunc("POST /v1/chat/completions", p.Chat)

	server := &http.Server{
		Addr:              cfg.Server.Listen,
		Handler:           mux,
		ReadHeaderTimeout: 5 * time.Second,
		WriteTimeout:      cfg.Upstream.Timeout + 5*time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	go func() {
		log.Printf("proxy listening on %s, forwarding to %s", cfg.Server.Listen, p.UpstreamURL)
		if err := server.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Fatalf("server error: %v", err)
		}
	}()

	<-ctx.Done()
	log.Println("shutting down")
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	if err := server.Shutdown(shutdownCtx); err != nil {
		log.Printf("shutdown error: %v", err)
	}
	log.Println("stopped")
}

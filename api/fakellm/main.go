package main

import (
	"api/internal/config"
	"api/internal/openai"
	"encoding/json"
	"errors"
	"flag"
	"log"
	"net/http"
	"time"
)

type Choice struct {
	Message openai.Message `json:"message"`
}
type ChatResponse struct {
	Choices []Choice
}

func handleRequest(w http.ResponseWriter, r *http.Request) {
	var req openai.ChatRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, "decoding failed"+err.Error(), http.StatusBadRequest)
		return
	}
	if len(req.Messages) == 0 {
		http.Error(w, "messages must not be empty", http.StatusBadRequest)
		return
	}

	curr := req.Messages[len(req.Messages)-1]

	c := Choice{
		openai.Message{
			Role:    "assistant",
			Content: "echo: " + curr.Content,
		},
	}
	res := ChatResponse{Choices: []Choice{c}}
	w.Header().Set("Content-Type", "application/json")
	if err := json.NewEncoder(w).Encode(&res); err != nil {
		http.Error(w, "encoding failed"+err.Error(), http.StatusBadRequest)
		return
	}
}

func main() {
	configPath := flag.String("config", "../config.yaml", "path to the config file")
	flag.Parse()

	cfg, err := config.LoadConfig(*configPath)
	if err != nil {
		log.Fatal(err)
	}

	mux := http.NewServeMux()
	mux.HandleFunc("POST /v1/chat/completions", handleRequest)

	server := &http.Server{
		Addr:              cfg.FakeLLM.Listen,
		Handler:           mux,
		ReadHeaderTimeout: 5 * time.Second,
	}

	log.Printf("listening on %s", cfg.FakeLLM.Listen)
	if err := server.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
		log.Fatalf("server error: %v", err)
	}
}

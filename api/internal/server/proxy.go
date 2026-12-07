package server

import (
	"api/internal/openai"
	"api/internal/pipeline"
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"log"
	"net/http"
)

const maxBodyBytes = 1 << 20 // 1 MB
type Proxy struct {
	UpstreamURL string
	ApiKey      string
	Client      *http.Client
	Scanners    []pipeline.Scanner
}

func (p *Proxy) Chat(w http.ResponseWriter, r *http.Request) {
	// 1. Read the whole body, but never more than 1 MB.
	r.Body = http.MaxBytesReader(w, r.Body, maxBodyBytes)
	body, err := io.ReadAll(r.Body)
	if err != nil {
		var tooBig *http.MaxBytesError
		if errors.As(err, &tooBig) {
			openai.WriteError(w, http.StatusRequestEntityTooLarge, "request_too_large", "request body exceeds 1 MB")
			return
		}
		openai.WriteError(w, http.StatusBadRequest, "invalid_request", "could not read request body")
		return
	}

	req := openai.ChatRequest{}
	if err := json.Unmarshal(body, &req); err != nil {
		openai.WriteError(w, http.StatusBadRequest, "invalid_request", "invalid JSON: "+err.Error())
		return
	}
	if req.Stream {
		openai.WriteError(w, http.StatusBadRequest, "unsupported", "streaming is not supported in v1")
		return
	}
	if len(req.Messages) == 0 {
		openai.WriteError(w, http.StatusBadRequest, "invalid_request", "messages must not be empty")
		return
	}
	segs := pipeline.FromMessages(req.Messages)
	result := pipeline.Run(r.Context(), p.Scanners, segs)

	switch result.Action {
	case pipeline.ActionBlock:
		log.Printf("request blocked: reason=%s", result.Reason)
		openai.WriteError(w, http.StatusForbidden, "blocked", "request blocked by guard policy: "+result.Reason)
		return
	case pipeline.ActionEscalate:
		// No Tier 2 yet: fail closed.
		log.Printf("request escalated, no judge available: reason=%s", result.Reason)
		openai.WriteError(w, http.StatusForbidden, "escalation_unavailable", "request needs review and no judge is configured: "+result.Reason)
		return
	}

	// 3. Build the upstream request. r.Context() means: if the caller
	//    disconnects, stop waiting on the upstream too.
	upReq, err := http.NewRequestWithContext(r.Context(), http.MethodPost, p.UpstreamURL, bytes.NewReader(body))
	if err != nil {
		openai.WriteError(w, http.StatusInternalServerError, "internal_error", "could not build upstream request")
		return
	}
	upReq.Header.Set("Content-Type", "application/json")
	if p.ApiKey != "" {
		upReq.Header.Set("Authorization", "Bearer "+p.ApiKey)
	}

	// 4. Send it. The client's timeout stops a slow upstream from hanging us.
	resp, err := p.Client.Do(upReq)
	if err != nil {
		log.Printf("upstream error: %v", err)
		openai.WriteError(w, http.StatusBadGateway, "upstream_unavailable", "the upstream LLM did not respond")
		return
	}
	defer resp.Body.Close()

	// 5. Pass the upstream's reply straight back.
	contentType := resp.Header.Get("Content-Type")
	if contentType == "" {
		contentType = "application/json"
	}
	w.Header().Set("Content-Type", contentType)
	w.WriteHeader(resp.StatusCode)
	if _, err := io.Copy(w, resp.Body); err != nil {
		log.Printf("copying upstream response: %v", err)
	}
}

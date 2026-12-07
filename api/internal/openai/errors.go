package openai

import (
	"encoding/json"
	"log"
	"net/http"
)

// errorBody is the JSON shape for every error we return.
type errorBody struct {
	Error struct {
		Type    string `json:"type"`
		Message string `json:"message"`
	} `json:"error"`
}

func WriteError(w http.ResponseWriter, status int, errType, msg string) {
	var body errorBody
	body.Error.Type = errType
	body.Error.Message = msg
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	if err := json.NewEncoder(w).Encode(body); err != nil {
		log.Printf("writing error response: %v", err)
	}
}

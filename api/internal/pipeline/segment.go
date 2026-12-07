package pipeline

import (
	"api/internal/openai"
)

type Source string

const (
	SourceUserPrompt Source = "user_prompt"
	SourceToolOutput Source = "tool_output"
	SourceSystem     Source = "system"
	SourceAssistant  Source = "assistant"
	SourceUnknown    Source = "unknown"
)

type Segment struct {
	Index  int
	Source Source
	Text   string
}

func FromMessages(msgs []openai.Message) []Segment {
	segments := make([]Segment, 0, len(msgs))
	for i, msg := range msgs {

		var src Source

		switch msg.Role {
		case "user":
			src = SourceUserPrompt
		case "tool":
			src = SourceToolOutput
		case "system", "developer":
			src = SourceSystem
		case "assistant":
			src = SourceAssistant
		default:
			src = SourceUnknown
		}

		segments = append(segments, Segment{
			Index:  i,
			Source: src,
			Text:   msg.Content,
		})
	}
	return segments
}

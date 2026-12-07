package pipeline

import (
	"context"
	"errors"
	"strings"
)

type KeywordScanner struct {
	Word string
}

func (k KeywordScanner) Name() string {
	return "keyword"
}

func (k KeywordScanner) Scan(ctx context.Context, segs []Segment) ([]Verdict, error) {
	verdicts := []Verdict{}
	for _, segment := range segs {
		if strings.Contains(strings.ToLower(segment.Text), strings.ToLower(k.Word)) {
			verdicts = append(verdicts, Verdict{
				Index:   segment.Index,
				Action:  ActionBlock,
				Scanner: k.Name(),
				Reason:  "keyword_" + k.Word,
			})
		} else {
			verdicts = append(verdicts, Verdict{
				Index:   segment.Index,
				Action:  ActionAllow,
				Scanner: k.Name(),
			})
		}
	}
	return verdicts, nil
}

type EscalateScanner struct {
	Word string
}

func (k EscalateScanner) Name() string {
	return "escalate"
}

func (k EscalateScanner) Scan(ctx context.Context, segs []Segment) ([]Verdict, error) {
	verdicts := []Verdict{}
	for _, segment := range segs {
		if strings.Contains(strings.ToLower(segment.Text), strings.ToLower(k.Word)) {
			verdicts = append(verdicts, Verdict{
				Index:   segment.Index,
				Action:  ActionEscalate,
				Scanner: k.Name(),
				Reason:  "unsure_" + k.Word,
			})
		} else {
			verdicts = append(verdicts, Verdict{
				Index:   segment.Index,
				Action:  ActionAllow,
				Scanner: k.Name(),
			})
		}
	}
	return verdicts, nil
}

type ErrorScanner struct{}

func (e ErrorScanner) Name() string { return "error" }

func (e ErrorScanner) Scan(ctx context.Context, segs []Segment) ([]Verdict, error) {
	return nil, errors.New("simulated failure")
}

var (
	_ Scanner = KeywordScanner{}
	_ Scanner = EscalateScanner{}
	_ Scanner = ErrorScanner{}
)

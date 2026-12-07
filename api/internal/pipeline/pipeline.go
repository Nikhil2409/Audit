package pipeline

import (
	"context"
	"log"
)

type Action string

const (
	ActionAllow    Action = "allow"
	ActionBlock    Action = "block"
	ActionEscalate Action = "escalate"
)

type Verdict struct {
	Index   int
	Action  Action
	Scanner string
	Reason  string
}

type Scanner interface {
	Name() string
	Scan(ctx context.Context, segs []Segment) ([]Verdict, error)
}

type Result struct {
	Action   Action
	Reason   string
	Verdicts []Verdict
}

func Run(ctx context.Context, scanners []Scanner, segs []Segment) Result {
	verdicts := make([]Verdict, 0, len(segs))
	escalate := false
	var escalateReason string
	for _, scanner := range scanners {
		scan, err := scanner.Scan(ctx, segs)
		log.Printf("scanner %s failed: %v", scanner.Name(), err)
		if err != nil {
			return Result{
				Action:   ActionBlock,
				Reason:   scanner.Name() + "_failed",
				Verdicts: verdicts,
			}
		}
		verdicts = append(verdicts, scan...)
		for _, v := range scan {
			if v.Action == ActionBlock {
				return Result{
					Action:   ActionBlock,
					Reason:   v.Reason,
					Verdicts: verdicts,
				}
			} else if v.Action == ActionEscalate && escalateReason == "" {
				escalate = true
				escalateReason = v.Reason
			}
		}
	}

	if escalate {
		return Result{
			Action:   ActionEscalate,
			Reason:   escalateReason,
			Verdicts: verdicts,
		}
	}
	return Result{
		Action:   ActionAllow,
		Verdicts: verdicts,
	}

}

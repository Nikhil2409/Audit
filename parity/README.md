# Parity suite for the Go proxy (contract v2)

Go knows routes, not models: the proxy sends `{route, texts}` to the sidecar and gets `{label, score, model, obfuscated, band_position, normalised_text}` back (`docs/SIDECAR_CONTRACT.md`).

**Go-side parity** (what the proxy must reproduce): `config.yaml` (policy only: audit rate, disagreement rule and upper_band_frac, budget behaviour, route names; no models, no thresholds), `items.jsonl` (309 items; each carries the sidecar's canned answer in `sidecar`, or `{"error": ...}` for a failed call; system/assistant items carry none because the proxy does not call the sidecar), `expected.jsonl`. Compare `action, reason, route, escalated, audit, judge_calls, obfuscated` per item id. A fake sidecar returns the canned answer; a fake judge returns `judge_replies` in order (`{"error": ...}` = judge failure). Also check the route the proxy SENDS: the item's route key if it is in `config.yaml` `routes`, else `default` (that is the `route` field of `expected.jsonl`).
**Sidecar-side parity** (Python only): `sidecar_config.yaml`, `sidecar_items.jsonl`, `normalise_cases.jsonl`, run by `sidecar/tests/`.
`masking_cases.jsonl`: 23 masking/de-masking fixtures (`reference/masking.py`).
Regenerate only when the reference logic changes: `python -m reference.export_parity` (deterministic); `python -m pytest -q` re-derives and checks every file.

All fixture text is synthetic, written in the generator scripts. No third-party dataset text is included.

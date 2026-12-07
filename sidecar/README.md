# Sidecar

A small FastAPI service with three endpoints:

- `POST /analyze`: Presidio PII detection (unchanged shape).
- `POST /classify`: route-based injection scoring with Prompt Guard 2. Body `{"route", "texts"}`; the sidecar looks up per-route thresholds in `config/sidecar.yaml` and returns `allow | uncertain | block` per text. Full contract: `docs/SIDECAR_CONTRACT.md`.
- `GET /health`.

```bash
python -m sidecar.export_onnx --name promptguard2 --src meta-llama/Llama-Prompt-Guard-2-86M   # once, after accepting Meta's licence
python -m sidecar.app             # SIDECAR_PORT (default 8700)
python -m pytest sidecar/tests -q
```

Optional environment knobs: `SIDECAR_ORT_THREADS`, `SIDECAR_ORT_ARENA`, `SIDECAR_INFER_BATCH`. `normalised_text` in a response is never logged by the sidecar and must not be logged by callers.

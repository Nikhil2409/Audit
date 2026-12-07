# Sidecar

A FastAPI service with `POST /analyze` (PII spans), `POST /classify` (route-based injection screening) and `GET /health`. Setup and run steps are in the top-level `README.md`; the contract is `docs/SIDECAR_CONTRACT.md`.

Optional environment variables: `SIDECAR_PORT`, `SIDECAR_CONFIG`, `SIDECAR_MODELS_DIR`, `SIDECAR_ORT_THREADS`, `SIDECAR_ORT_ARENA`, `SIDECAR_INFER_BATCH`. `normalised_text` is never logged by the sidecar and must not be logged by callers.

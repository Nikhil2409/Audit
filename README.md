# LLM guard

A proxy in front of an OpenAI-compatible LLM with PII detection and prompt-injection checks.

**Built with Llama.**

## Pipeline
1. **PII:** Microsoft Presidio with spaCy `en_core_web_lg`, plus Aadhaar and PAN recognisers. The sidecar returns spans; the proxy does the masking.
2. **Tier 1:** Llama Prompt Guard 2 (86M), ONNX on CPU, with input normalisation and per-route thresholds. Answers `allow`, `uncertain` or `block`.
3. **Tier 2:** Google `gemini-3.5-flash-lite` judges what Tier 1 leaves uncertain (`docs/JUDGE.md`).

This describes the design. Check `api/` for how much of it the proxy implements so far.

## Layout
- `api/`: Go proxy (and a fake upstream LLM in `api/fakellm/`)
- `sidecar/`: Python FastAPI service and tests
- `config/sidecar.yaml`: routes and thresholds
- `judge/prompt.py`: judge prompt and reply schema
- `docs/`: sidecar contract and judge behaviour

## Run the sidecar
Accept Meta's licence for `meta-llama/Llama-Prompt-Guard-2-86M` on Hugging Face and put `HF_TOKEN` in `.env`.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r sidecar/requirements.txt pytest httpx
python -m sidecar.export_onnx --name promptguard2 --src meta-llama/Llama-Prompt-Guard-2-86M
python -m sidecar.app          # port 8700, set SIDECAR_PORT to change
python -m pytest sidecar/tests -q
```

## Evaluation
Test results will be added later.

## Licences
See `THIRD_PARTY_NOTICES.md`. Model weights are not included.

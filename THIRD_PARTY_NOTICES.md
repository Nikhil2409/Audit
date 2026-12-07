# Third-party notices

**Built with Llama.**

No third-party model weights, language models, libraries or datasets are stored in this repository. You fetch each one yourself, from the source below, under its own terms.

## Models and services

| Component | Fetched from | Terms |
|---|---|---|
| Llama Prompt Guard 2 (86M), Meta | https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-86M (revision `a8ded8e697ce7c355e395a0df51f94adb4a2fd27`), downloaded by `sidecar/export_onnx.py` | Llama 4 Community License and Meta's Acceptable Use Policy; the licence text is on the model page. Gated: request access with your own account. If you redistribute the weights, an export of them, or a product built on them, follow that licence, including its "Built with Llama" attribution. |
| spaCy `en_core_web_lg` 3.7.1, Explosion | https://github.com/explosion/spacy-models/releases/tag/en_core_web_lg-3.7.1 | MIT. Its training data has its own sources, listed on the release page. |
| Gemini API, model `gemini-3.5-flash-lite`, Google | https://ai.google.dev/gemini-api (key from https://aistudio.google.com/apikey) | https://ai.google.dev/gemini-api/terms. Check what your tier lets Google do with submitted text. |

## Python packages (from https://pypi.org/project/NAME/, versions in `requirements.txt`)

| Package | Licence |
|---|---|
| fastapi, pydantic, presidio-analyzer, spacy, onnxruntime, PyYAML, pytest | MIT |
| uvicorn, python-dotenv, httpx, torch, numpy | BSD-3-Clause (some of these bundle components under other permissive licences) |
| onnx, transformers, tokenizers | Apache-2.0 |

These pull in further dependencies, each under its own licence.

## Go modules

| Module | Fetched from | Licence |
|---|---|---|
| gopkg.in/yaml.v3 v3.0.1 | https://github.com/go-yaml/yaml (via the Go module proxy) | MIT and Apache-2.0 |

This is a good-faith summary, not legal advice.

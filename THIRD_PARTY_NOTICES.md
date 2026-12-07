# Third-party notices

**Built with Llama.**

This project is a screening layer around third-party components. Nothing below is modified or redistributed by this repository: models and datasets are downloaded by the user from their own sources, under their own terms.

| Component | Used for | Licence / terms |
|---|---|---|
| **Llama Prompt Guard 2 (86M)** (Meta) | prompt-injection scoring, used unmodified, exported to ONNX locally by `sidecar/export_onnx.py` | **Llama 4 Community License** and Meta's Acceptable Use Policy. "Built with Llama". Anyone redistributing the weights or a product built on them must follow that licence (attribution, licence copy, the 700M monthly-active-user clause). The weights are gated on Hugging Face: you must accept the licence yourself to download them. This repository does not contain them. |
| Google Gemini API (`gemini-3.5-flash-lite`) | Tier 2 judge, called over the network | Google's Gemini API terms. Check what your tier allows Google to do with submitted data before sending anything. |
| Microsoft Presidio (`presidio-analyzer`) | PII detection and masking | MIT |
| spaCy and `en_core_web_lg` | named-entity recognition for Presidio | MIT |
| ONNX Runtime, `onnx` | CPU inference | MIT |
| Hugging Face `transformers`, `torch` | tokenisation, model export | Apache-2.0 / BSD-3-Clause |
| FastAPI, uvicorn, pydantic | the sidecar HTTP service | MIT / BSD-3-Clause |
| Faker | synthetic names, emails and records for tests | MIT |

Licence texts are those of each upstream project; check them before redistributing anything. This file is a good-faith summary, not legal advice.

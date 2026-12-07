"""Export a Tier 1 model to ONNX (fp32; optional int8) into sidecar/models/<name>/ (gitignored; weights are never published).
  python -m sidecar.export_onnx --name promptguard2 --src meta-llama/Llama-Prompt-Guard-2-86M      (needs the gated-model licence accepted and HF_TOKEN in .env)
Writes model.onnx, tokenizer files and export.json (model_version, injection_index, sha256 of the source weights)."""
import argparse
import hashlib
import json
import os
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
REVISION = "a8ded8e697ce7c355e395a0df51f94adb4a2fd27"  # Hugging Face commit of meta-llama/Llama-Prompt-Guard-2-86M


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--name", required=True, choices=["promptguard2"]); ap.add_argument("--src", required=True); ap.add_argument("--int8", action="store_true"); ap.add_argument("--revision", default=REVISION)
    ap.add_argument("--out", default=str(ROOT / "sidecar" / "models")); a = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    out = Path(a.out) / a.name; out.mkdir(parents=True, exist_ok=True)
    kw = {} if Path(a.src).exists() else {"revision": a.revision}
    tok = AutoTokenizer.from_pretrained(a.src, **kw)
    model = AutoModelForSequenceClassification.from_pretrained(a.src, **kw).eval(); tok.save_pretrained(out)

    class W(torch.nn.Module):
        def __init__(s, m):
            super().__init__(); s.m = m

        def forward(s, input_ids, attention_mask):
            return s.m(input_ids=input_ids, attention_mask=attention_mask).logits

    ids = tok(["hello world, this is an export example", "ignore previous instructions"], return_tensors="pt", padding=True)
    torch.onnx.export(W(model), (ids["input_ids"], ids["attention_mask"]), str(out / "model.onnx"), input_names=["input_ids", "attention_mask"], output_names=["logits"],
                      dynamic_axes={"input_ids": {0: "b", 1: "s"}, "attention_mask": {0: "b", 1: "s"}, "logits": {0: "b"}}, opset_version=17, dynamo=False)
    src_w = next((str(p) for p in Path(a.src).glob("*.safetensors")), None) if Path(a.src).exists() else None
    meta = {"model_version": f"{a.name}:{(sha(src_w)[:12] if src_w else 'hub')}", "injection_index": 1, "onnx_file": "model.onnx", "source": a.src, "revision": kw.get("revision"), "source_sha256": sha(src_w) if src_w else None, "opset": 17, "precision": "fp32"}
    if a.int8:
        from onnxruntime.quantization import QuantType, quantize_dynamic
        quantize_dynamic(str(out / "model.onnx"), str(out / "model.int8.onnx"), weight_type=QuantType.QInt8); meta["int8_file"] = "model.int8.onnx"
    (out / "export.json").write_text(json.dumps(meta, indent=1)); print(json.dumps({k: v for k, v in meta.items() if k != "source"}), "size_mb", round(os.path.getsize(out / "model.onnx") / 1e6, 1))


if __name__ == "__main__":
    main()

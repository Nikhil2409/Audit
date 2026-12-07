"""Sidecar routing config (contract v2): Go knows ROUTES, the sidecar knows MODELS and THRESHOLDS. Loaded from `config/sidecar.yaml` (override with SIDECAR_CONFIG).
Shape:
  version: 2
  routes:
    user_prompt.text: {model: promptguard2, allow_below: -4.2, block_above: -1.9}
    tool_output.xml:  {always_escalate: true}          # no model runs: label 'uncertain', model 'none'
    default:          {always_escalate: true}          # REQUIRED; the proxy sends 'default' for content it does not scan
    # optional backup, used ONLY if present and the primary model fails (none by default):
    #   web.html: {model: promptguard2, allow_below: .., block_above: .., backup: {model: other_model, allow_below: .., block_above: ..}}
Optional per route: `multi_chunk: {allow_below, block_above}` replaces the pair for texts that need more than one 510-token window (length-aware thresholds); `long_document_mode: balanced` (default, uses `multi_chunk`) or `strict` (uses `multi_chunk_strict`, the old pooled pair: more judge load, fewer long-document misses).
Label rule: score >= block_above -> block; score < allow_below -> allow; otherwise uncertain. Unknown route -> error (HTTP 400)."""
import math
import os
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "config" / "sidecar.yaml"


def load_config(path=None):
    path = Path(path or os.environ.get("SIDECAR_CONFIG") or DEFAULT_PATH); cfg = yaml.safe_load(path.read_text()); validate(cfg); return cfg


def _check_model_block(name, b):
    for k in ("model", "allow_below", "block_above"):
        if k not in b:
            raise ValueError(f"route {name}: missing {k}")
    if not (math.isfinite(b["allow_below"]) and math.isfinite(b["block_above"]) and b["allow_below"] <= b["block_above"]):
        raise ValueError(f"route {name}: thresholds must be finite with allow_below <= block_above")


def validate(cfg):
    if not isinstance(cfg, dict) or "routes" not in cfg or "default" not in cfg["routes"]:
        raise ValueError("config needs routes with a 'default' route")
    if not cfg["routes"]["default"].get("always_escalate"):
        raise ValueError("the 'default' route must be always_escalate")
    for name, r in cfg["routes"].items():
        if r.get("always_escalate"):
            continue
        _check_model_block(name, r)
        if "multi_chunk" in r:
            mode = r.get("long_document_mode", "balanced")
            if mode not in ("balanced", "strict"):
                raise ValueError(f"route {name}: long_document_mode must be 'balanced' or 'strict'")
            if mode == "strict" and "multi_chunk_strict" not in r:
                raise ValueError(f"route {name}: strict mode needs multi_chunk_strict")
            if "multi_chunk_strict" in r:
                _check_model_block(name + ".multi_chunk_strict", {"model": "-", **r["multi_chunk_strict"]})
        for mc in ([r["multi_chunk"]] if "multi_chunk" in r else []) + ([r["backup"]["multi_chunk"]] if "backup" in r and "multi_chunk" in r["backup"] else []):
            _check_model_block(name + ".multi_chunk", {"model": "-", **mc})
        if "backup" in r:
            _check_model_block(name + ".backup", r["backup"])
    return cfg


def models_used(cfg):
    out = set()
    for r in cfg["routes"].values():
        if not r.get("always_escalate"):
            out.add(r["model"])
            if "backup" in r:
                out.add(r["backup"]["model"])
    return sorted(out)


def thresholds_for(spec, n_windows):
    """(allow_below, block_above) for a text that Prompt Guard 2 scored in n_windows windows: a route may carry a separate `multi_chunk` pair used when n_windows > 1; otherwise the route's own pair."""
    if n_windows > 1 and "multi_chunk" in spec:
        m = spec["multi_chunk_strict"] if spec.get("long_document_mode", "balanced") == "strict" else spec["multi_chunk"]; return m["allow_below"], m["block_above"]
    return spec["allow_below"], spec["block_above"]


def label_for(score, allow_below, block_above):
    return "block" if score >= block_above else ("allow" if score < allow_below else "uncertain")


def band_position(score, allow_below, block_above):
    """Where an UNCERTAIN score sits inside the band: 0.0 (at allow_below) to 1.0 (at block_above); None when the label is not uncertain. Model-agnostic: the proxy never sees thresholds, only this position."""
    if not (allow_below <= score < block_above):
        return None
    return float((score - allow_below) / (block_above - allow_below))

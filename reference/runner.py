"""Run the reference cascade over parity-style items (scores and judge replies supplied by the item)."""
import json
from pathlib import Path

import yaml

from .decide import Decision, decide, go_decide, route_key, sidecar_classify

ROOT = Path(__file__).resolve().parents[2]


def load_cfg(path):
    return yaml.safe_load(open(path))


def run_item(item, base_cfg):
    cfg = {**base_cfg, **item.get("config_override", {})}
    if "routes_override" in item:
        cfg["routes"] = {**cfg["routes"], **item["routes_override"]}
    sc = item.get("scores", {}); st = item.get("tier1_status", "ok"); replies = list(item.get("judge_replies", []))

    def score_fn(model, text):
        if st == "error":
            raise RuntimeError("sidecar error")
        if st == "timeout":
            raise TimeoutError("sidecar timeout")
        if st == "nan":
            return float("nan")
        return sc["raw"] if text == item["text"] else sc.get("normalised", sc["raw"])

    def judge(text, route):
        if not replies:
            raise RuntimeError("no judge reply scripted")
        r = replies.pop(0)
        if isinstance(r, dict) and "error" in r:
            raise TimeoutError(r["error"])
        return r
    d = decide(item, cfg, score_fn, judge, budget_ok=item.get("budget_ok", True))
    return {k: d[k] for k in ("action", "reason", "route", "escalated", "audit", "judge_calls", "obfuscated", "flags") if k in d} | {"flags": d.get("flags", [])}


KEYS = ("action", "reason", "route", "escalated", "audit", "judge_calls", "obfuscated")


def full_cfg(go_cfg, sidecar_cfg):
    """End-to-end config for the composed reference = Go-side policy keys + the sidecar's routes/thresholds."""
    return {**go_cfg, "routes": sidecar_cfg["routes"]}


def sidecar_response(item, sidecar_cfg, go_cfg):
    """The canned answer the SIDECAR gives for a parity item (contract v2): {label, score, model, obfuscated, band_position, normalised_text} or {'error': kind}. None when the proxy never calls the sidecar (system/assistant roles)."""
    if item.get("role", "user") in ("system", "assistant"):
        return None
    key = f"{item['source']}.{item['content_type']}"; route = key if key in go_cfg["routes"] else "default"; r = sidecar_cfg["routes"][route]; sc = item.get("scores", {}); st = item.get("tier1_status", "ok")
    if st in ("error", "timeout"):
        return {"error": st}

    def score_fn(model, text):
        if st == "nan":
            return float("nan")
        return sc["raw"] if text == item["text"] else sc.get("normalised", sc["raw"])
    try:
        out = sidecar_classify(r, item["text"], score_fn)
    except Exception:
        return {"error": "nan"}
    return {"label": out["label"], "score": out["score"], "model": "none" if out["model"] == "none" else f"{out['model']}@parity", "obfuscated": out["obfuscated"], "band_position": out["band_position"], "normalised_text": out["normalised_text"]}


def run_item_go(item, go_cfg):
    """What the GO proxy decides given the sidecar's canned answer in item['sidecar'] (labels only; no models, no thresholds)."""
    cfg = {**go_cfg, **item.get("config_override", {})}; replies = list(item.get("judge_replies", []))
    d = Decision(action=None, reason=None, route=None, tier1_score=None, escalated=False, obfuscated=False, audit=False, audit_label=None, judge_calls=0)
    if item.get("role", "user") in ("system", "assistant"):
        d.update(action="allow", reason="not_scanned_role"); return {k: d[k] for k in KEYS if k in d}
    key = route_key(item["source"], item["content_type"]); d["route"] = key if key in go_cfg["routes"] else "default"; resp = item["sidecar"]
    if "error" in resp:
        d.update(action="block", reason="tier1_error"); return {k: d[k] for k in KEYS if k in d}

    def judge(text, route):
        if not replies:
            raise RuntimeError("no judge reply scripted")
        r = replies.pop(0)
        if isinstance(r, dict) and "error" in r:
            raise TimeoutError(r["error"])
        return r
    go_decide(d, {**resp, "flags": []}, item, cfg, judge, item.get("budget_ok", True)); return {k: d[k] for k in KEYS if k in d}

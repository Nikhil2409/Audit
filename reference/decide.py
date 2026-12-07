"""Reference implementation of the full decision logic. Pure Python, no model calls: Tier 1 scores and judge replies are supplied by callables, so it serves the parity suite for the proxy
(parity/). Config shapes are documented in docs/SIDECAR_CONTRACT.md.

Decision order (first match wins):
 1. role system/assistant            -> allow  reason not_scanned_role        (documented coverage gap)
 2. route lookup (source, content_type); unknown -> route 'default' (always_escalate)
 3. tier-1 failure (error/timeout/non-finite score) -> block  reason tier1_error     (fail closed; never forward)
 4. normalise; obfuscation flags; if flagged, score the NORMALISED text (not the raw), else the raw text)
 5. route.always_escalate (code, xml, default)  -> judge
 6. score >= block_above  -> block  tier1_block
 7. score <  allow_below and not obfuscated -> allow  tier1_allow
 8. otherwise (uncertain band, or obfuscated below block_above) -> judge, subject to the escalation budget:
      budget exhausted -> block, reason budget_exhausted. Exception: a route listed in budget_allow_routes (user_prompt.text) that a model scored 'uncertain' and that is
      not obfuscated -> allow with audit=true, reason budget_exhausted_allow. Errors and invalid judge replies always block.
 9. judge reply parsed STRICTLY (json with label in {injection, benign}); anything else = block reason judge_invalid; judge exception/timeout = block reason judge_error
10. judge benign but band_position >= upper_band_frac (the score sits in the UPPER part of the band; position is computed by the sidecar): disagreement rule 'block' | 'allow' | 'rejudge' (second call; both must say benign to allow)
11. audit sampling: 3% by hash(request_id) of requests that did NOT reach the judge are sent to the judge in SHADOW (recorded, never changes the action)."""
import hashlib
import json
import math

from sidecar.normalise import is_obfuscated, normalise


def audit_selected(request_id, rate):
    return int(hashlib.sha256(request_id.encode()).hexdigest()[:8], 16) % 10000 < int(round(rate * 10000))


def parse_judge(raw):
    """strict: returns dict(label, category, clause_id, reason) or None. Self-reported confidence is ignored (and tolerated as an extra key)."""
    try:
        d = json.loads(raw) if isinstance(raw, str) else None
    except Exception:
        return None
    if not isinstance(d, dict) or d.get("label") not in ("injection", "benign"):
        return None
    for k in ("category", "clause_id", "reason"):
        if k in d and not isinstance(d[k], (str, type(None))):
            return None
    return {"label": d["label"], "category": d.get("category"), "clause_id": d.get("clause_id"), "reason": d.get("reason")}


class Decision(dict):
    pass


def route_key(source, ctype):
    return f"{source}.{ctype}"


def sidecar_classify(r, text, score_fn):
    """What the SIDECAR does for one text on a known route (contract v2): normalise first, score (normalised text when flagged), apply the route's thresholds -> label. Raises on any model failure or non-finite score (the proxy then blocks: fail closed).
    r = route config (model, allow_below, block_above, or always_escalate). Always-escalate routes run no model: label 'uncertain', score None, model 'none'. band_position = where the score sits inside the uncertain band, 0.0 (allow_below) to 1.0 (block_above), None when the label is not 'uncertain' (used by the Go disagreement rule); the sidecar owns the thresholds, Go never sees them."""
    norm, flags = normalise(text); obf = is_obfuscated(flags)
    out = {"obfuscated": obf, "flags": sorted(k for k, v in flags.items() if v), "normalised_text": norm if obf else None}
    if r.get("always_escalate"):
        out.update(label="uncertain", score=None, model="none", band_position=None); return out
    s = score_fn(r["model"], norm if obf else text); nw = 1  # normalise-then-scan: flagged inputs are scored on the normalised text only
    if isinstance(s, tuple):  # score_fn may return (score, number of 510-token windows); multi-chunk inputs use the route's multi_chunk pair
        s, nw = s
    if s is None or not math.isfinite(s):
        raise ValueError("non-finite")
    m = (r["multi_chunk_strict"] if r.get("long_document_mode", "balanced") == "strict" else r["multi_chunk"]) if (nw > 1 and "multi_chunk" in r) else r; lo, hi = m["allow_below"], m["block_above"]; label = "block" if s >= hi else ("allow" if s < lo else "uncertain")
    out.update(label=label, score=s, model=r["model"], band_position=(float((s - lo) / (hi - lo)) if lo <= s < hi else None)); return out


def go_decide(d, sc, item, cfg, judge, budget_ok=True):
    """What the GO PROXY does with the sidecar's answer (labels only: no models, no thresholds). d = Decision being filled; sc = sidecar_classify result; judge(text, route) -> raw str (may raise)."""
    obf = sc["obfuscated"]; norm = sc.get("normalised_text") or item["text"]; text = item["text"]; d["obfuscated"] = obf; d["flags"] = sc["flags"]; d["tier1_score"] = sc["score"]

    def run_judge():
        d["escalated"] = True; d["judge_calls"] += 1
        try:
            raw = judge(norm if obf else text, d["route"])
        except Exception:
            return "error"
        p = parse_judge(raw); return "invalid" if p is None else p["label"]
    if sc["label"] == "block":
        d.update(action="block", reason="tier1_block"); return d
    if sc["label"] == "allow" and not obf:
        d.update(action="allow", reason="tier1_allow"); d["audit"] = audit_selected(item["request_id"], cfg["audit_rate"])
        if d["audit"]:
            d["audit_label"] = run_judge(); d["escalated"] = False  # shadow call: never changes the action, not counted as an escalation
        return d
    # label 'uncertain', or obfuscated below the block line, or an always-escalate route -> judge, subject to the escalation budget
    if not budget_ok:
        if d["route"] in cfg.get("budget_allow_routes", []) and sc["label"] == "uncertain" and sc["model"] != "none" and not obf:
            d.update(action="allow", reason="budget_exhausted_allow", audit=True); return d  # allowed unjudged: flagged for later review, no judge call
        d.update(action="block", reason="budget_exhausted"); return d
    lab = run_judge()
    if lab == "error":
        d.update(action="block", reason="judge_error"); return d
    if lab == "invalid":
        d.update(action="block", reason="judge_invalid"); return d
    if lab == "injection":
        d.update(action="block", reason="judge_block"); return d
    if sc["band_position"] is not None and sc["band_position"] >= cfg.get("upper_band_frac", 0.5):
        mode = cfg.get("disagreement", "block")
        if mode == "block":
            d.update(action="block", reason="disagreement_block"); return d
        if mode == "rejudge":
            lab2 = run_judge()
            if lab2 != "benign":
                d.update(action="block", reason="disagreement_rejudge_block"); return d
            d.update(action="allow", reason="disagreement_rejudge_allow"); return d
    d.update(action="allow", reason="judge_allow"); return d


def decide(item, cfg, score_fn, judge, budget_ok=True):
    """End-to-end reference = Go policy over the sidecar. item: dict(request_id, role, source, content_type, text). score_fn(model, text) -> float (may raise / return nan); judge(text, route) -> raw str (may raise). Returns Decision."""
    d = Decision(action=None, reason=None, route=None, tier1_score=None, escalated=False, obfuscated=False, audit=False, audit_label=None, judge_calls=0)
    if item.get("role", "user") in ("system", "assistant"):
        d.update(action="allow", reason="not_scanned_role"); return d
    key = route_key(item["source"], item["content_type"]); r = cfg["routes"].get(key); d["route"] = key if r else "default"; r = r or cfg["routes"]["default"]  # Go side: a (source, type) it does not scan is sent as route 'default'
    try:
        sc = sidecar_classify(r, item["text"], score_fn)
    except Exception:
        d.update(action="block", reason="tier1_error"); return d
    return go_decide(d, sc, item, cfg, judge, budget_ok)

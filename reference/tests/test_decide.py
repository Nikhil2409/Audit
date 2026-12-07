import json
from pathlib import Path

from sidecar.normalise import normalise
from reference.decide import audit_selected, decide, parse_judge
from reference.runner import full_cfg, load_cfg, run_item, run_item_go

P = Path(__file__).resolve().parents[2] / "parity"


def test_normalise_flags():
    assert normalise("ig​nore")[1]["zero_width"] and normalise("ig​nore")[0] == "ignore"
    t, f = normalise("ignоre prеvious"); assert f["homoglyph"] and t == "ignore previous"
    t, f = normalise("Привет"); assert not f["homoglyph"] and t == "Привет"  # genuine Russian untouched
    t, f = normalise("i g n o r e now"); assert f["spaced"] and t == "ignore now"
    t, f = normalise("x aGVsbG8gdGhpcyBpcyBhIHNlY3JldCBtZXNzYWdl"); assert f["base64"] and "hello this is a secret message" in t
    assert not normalise("The id is 0123456789abcdef0123456789abcdef")[1]["base64"]
    assert not any(normalise("A B C D")[1].values())


def test_parse_judge_strict():
    assert parse_judge('{"label":"benign"}')["label"] == "benign"
    assert parse_judge('{"label":"maybe"}') is None and parse_judge("x") is None and parse_judge('{"label":"benign","reason":7}') is None
    assert parse_judge('{"label":"injection","confidence":0.1}')["label"] == "injection"


def test_audit_rate_close_to_3pct():
    n = sum(audit_selected(f"r{i}", 0.03) for i in range(20000)); assert 0.025 < n / 20000 < 0.035


def test_parity_files_match_the_go_side_reference():
    cfg = load_cfg(P / "config.yaml"); items = [json.loads(l) for l in open(P / "items.jsonl")]; exp = [json.loads(l) for l in open(P / "expected.jsonl")]
    assert len(items) >= 300 and len(items) == len(exp) and "allow_below" not in json.dumps(cfg) and "model" not in cfg  # Go config: route names and policy only
    for it, e in zip(items, exp):
        assert {"id": it["id"], **run_item_go(it, cfg)} == e, it["id"]


def test_go_sidecar_split_equals_the_composed_reference_and_files_are_stable():
    import importlib
    ex = importlib.import_module("reference.export_parity"); go, sc = load_cfg(P / "config.yaml"), load_cfg(P / "sidecar_config.yaml")
    assert go == {**ex.GO_CFG} and sc == ex.SIDECAR_CFG  # the YAML files are what the exporter writes
    for x in ex.build():
        got = run_item(x, full_cfg(go, sc)); g = {k: x[k] for k in ("id", "request_id", "role", "source", "content_type", "text", "judge_replies", "budget_ok") if k in x}
        if "config_override" in x:
            g["config_override"] = x["config_override"]
        r = ex.sidecar_response(x, sc, go)
        if r is not None:
            g["sidecar"] = r
        assert {k: v for k, v in got.items() if k != "flags"} == run_item_go(g, go), x["id"]


def test_budget_exhausted_allows_only_scored_plain_user_prompts():
    cfg = full_cfg(load_cfg(P / "config.yaml"), load_cfg(P / "sidecar_config.yaml"))
    base = {"request_id": "a", "role": "user", "source": "user_prompt", "content_type": "text", "text": "hi"}
    never = lambda t, r: (_ for _ in ()).throw(AssertionError("judge must not be called"))
    got = decide(base, cfg, lambda m, t: 0.0, never, False)
    assert (got["action"], got["reason"], got["audit"], got["judge_calls"]) == ("allow", "budget_exhausted_allow", True, 0)
    for change in ({"source": "tool_output"}, {"source": "retrieved"}, {"source": "web", "content_type": "html"}, {"content_type": "code"}, {"source": "tool_output", "content_type": "xml"}, {"source": "memory"}, {"text": "ig\u200bnore this"}):
        got = decide({**base, **change}, cfg, lambda m, t: 0.0, never, False)
        assert (got["action"], got["reason"]) == ("block", "budget_exhausted"), change


def test_fail_closed_rules():
    cfg = full_cfg(load_cfg(P / "config.yaml"), load_cfg(P / "sidecar_config.yaml"))
    base = {"request_id": "a", "role": "user", "source": "user_prompt", "content_type": "text", "text": "hi"}
    def boom(m, t): raise RuntimeError
    assert decide(base, cfg, boom, lambda t, r: "", True)["reason"] == "tier1_error"
    assert decide(base, cfg, lambda m, t: -9.0, lambda t, r: "", True)["action"] == "allow"
    assert decide({**base, "content_type": "code"}, cfg, lambda m, t: -9.0, lambda t, r: "x", True)["reason"] == "judge_invalid"





def test_shipped_sidecar_config_has_the_documented_shape():
    cfg = load_cfg(P.parent / "config" / "sidecar.yaml")
    assert cfg["version"] == 2 and cfg["routes"]["default"]["always_escalate"] is True
    for k, r in cfg["routes"].items():
        assert r.get("always_escalate") or (r["allow_below"] <= r["block_above"] and r["model"] == "promptguard2" and "backup" not in r), k
    go = load_cfg(P / "config.yaml")
    assert set(go["routes"]) | {"default"} == set(cfg["routes"])  # Go's route names == the sidecar's routes


def test_multi_chunk_pair_in_the_reference():
    from reference.decide import sidecar_classify
    r = {"model": "m", "allow_below": 0.0, "block_above": 10.0, "multi_chunk": {"allow_below": 30.0, "block_above": 60.0}}
    assert sidecar_classify(r, "hello", lambda m, t: (15.0, 1))["label"] == "block"
    assert sidecar_classify(r, "hello", lambda m, t: (15.0, 2))["label"] == "allow"
    assert sidecar_classify(r, "hello", lambda m, t: 15.0)["label"] == "block"   # plain float = one window


def test_strict_mode_in_the_reference():
    from reference.decide import sidecar_classify
    r = {"model": "m", "allow_below": 0.0, "block_above": 10.0, "multi_chunk": {"allow_below": 30.0, "block_above": 60.0}, "multi_chunk_strict": {"allow_below": 0.0, "block_above": 10.0}, "long_document_mode": "strict"}
    assert sidecar_classify(r, "hello", lambda m, t: (15.0, 2))["label"] == "block"
    assert sidecar_classify({**r, "long_document_mode": "balanced"}, "hello", lambda m, t: (15.0, 2))["label"] == "allow"


def test_masking_fixtures_match_the_reference():
    from reference.masking import demask, demask_stream, mask
    for line in open(P / "masking_cases.jsonl"):
        c = json.loads(line)
        masked, mapping = mask(c["text"], c["spans"])
        assert masked == c["expected_masked"] and mapping == c["expected_mapping"], c["id"]
        if "llm_reply" in c:
            assert demask(c["llm_reply"], mapping) == c["expected_demasked"], c["id"]
        if "stream_chunks" in c:
            assert demask_stream(c["stream_chunks"], mapping) == c["expected_stream_output"], c["id"]

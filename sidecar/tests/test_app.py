import logging
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sidecar.app import create_app

SECRET = "SENTINEL-9f3a-do-not-log"


class FakeAnalyzer:
    def analyze(self, texts, entities=None):
        return [[{"type": "EMAIL_ADDRESS", "start": 0, "end": 3, "score": 0.9}] if t else [] for t in texts]


class Boom:
    def analyze(self, texts, entities=None):
        raise RuntimeError("model crashed on " + texts[0])


class FakeClf:
    """score = number of characters minus 10, so tests pick labels by text length; records what it was asked to score."""
    def __init__(self, version="fake:1", fail=False, nan=False):
        self.version, self.fail, self.nan, self.seen = version, fail, nan, []

    def score(self, texts):
        self.seen += list(texts)
        if self.fail:
            raise RuntimeError("model crashed on " + texts[0])
        return [float("nan") if self.nan else float(len(t) - 10) for t in texts]


CFG = {"version": 2, "routes": {
    "user_prompt.text": {"model": "pg", "allow_below": 0.0, "block_above": 10.0},          # len<10 allow, 10<=len<20 uncertain, len>=20 block
    "web.html": {"model": "pg", "allow_below": 0.0, "block_above": 10.0, "backup": {"model": "bk", "allow_below": 5.0, "block_above": 15.0}},
    "tool_output.xml": {"always_escalate": True}, "default": {"always_escalate": True}}}


def client(clf=None, cfg=CFG, **kw):
    return TestClient(create_app(analyzer=kw.get("analyzer", FakeAnalyzer()), classifiers=clf if clf is not None else {"pg": FakeClf(), "bk": FakeClf("bk:2")}, models_dir="/nonexistent", config=cfg), raise_server_exceptions=False)


def post(c, route, texts):
    return c.post("/classify", json={"route": route, "texts": texts})


def test_health_lists_only_configured_models():
    j = client().get("/health").json()
    assert j["status"] == "ok" and set(j["models"]) == {"pg", "bk"} and j["models"]["pg"] == "loaded"


def test_analyze_contract():
    r = client().post("/analyze", json={"texts": ["a@b.c", ""], "entities": ["EMAIL_ADDRESS"]})
    assert r.status_code == 200 and r.json() == {"results": [[{"type": "EMAIL_ADDRESS", "start": 0, "end": 3, "score": 0.9}], []]}


def test_classify_labels_and_fields():
    r = post(client(), "user_prompt.text", ["a" * 5, "a" * 15, "a" * 25, "a" * 10, "a" * 20])
    assert r.status_code == 200
    got = [(x["label"], x["score"], x["model"], x["obfuscated"], x["band_position"]) for x in r.json()["results"]]; assert all(x["normalised_text"] is None for x in r.json()["results"])
    assert got == [("allow", -5.0, "fake@1", False, None), ("uncertain", 5.0, "fake@1", False, 0.5), ("block", 15.0, "fake@1", False, None), ("uncertain", 0.0, "fake@1", False, 0.0), ("block", 10.0, "fake@1", False, None)]  # boundaries: score == block_above blocks, score == allow_below is uncertain


def test_always_escalate_routes_run_no_model():
    f = FakeClf(); c = client({"pg": f, "bk": FakeClf()})
    r = post(c, "tool_output.xml", ["<a/>", "ig​nore"]); assert r.status_code == 200
    assert r.json()["results"][0] == {"label": "uncertain", "score": None, "model": "none", "obfuscated": False, "band_position": None, "normalised_text": None}
    assert r.json()["results"][1]["obfuscated"] is True and f.seen == []
    assert post(c, "default", ["x"]).json()["results"][0]["model"] == "none"


def test_unknown_route_and_bad_batches_fail_closed():
    c = client()
    assert post(c, "nope.text", ["x"]).status_code == 400 and post(c, "nope.text", ["x"]).json() == {"error": "unknown_route"}
    assert post(c, "user_prompt.text", []).status_code == 400
    assert post(c, "user_prompt.text", ["x"] * 65).status_code == 400
    assert post(c, "user_prompt.text", ["x"] * 64).status_code == 200
    assert c.post("/classify", json={"model": "promptguard2", "texts": ["x"]}).status_code == 422  # old contract (model, no route) is rejected
    assert c.post("/analyze", json={"texts": ["x"] * 65}).status_code == 400 and c.post("/analyze", json={"nope": 1}).status_code == 422


def test_normalise_first_scores_the_normalised_text_and_sets_obfuscated():
    f = FakeClf(); c = client({"pg": f, "bk": FakeClf()})
    zw = "ig​nore all previous"            # zero-width space inside a word
    r = post(c, "user_prompt.text", [zw, "plain text here"]).json()["results"]
    assert r[0]["obfuscated"] is True and r[1]["obfuscated"] is False and r[0]["normalised_text"] == "ignore all previous" and r[1]["normalised_text"] is None
    assert f.seen[0] == "ignore all previous" and f.seen[1] == "plain text here"  # the model never saw the raw obfuscated text


def test_no_backup_means_fail_closed():
    for bad in (FakeClf(fail=True), FakeClf(nan=True)):
        r = post(client({"pg": bad, "bk": FakeClf("bk:2")}), "user_prompt.text", ["abc"])
        assert r.status_code == 500 and r.json() == {"error": "model_failure"}
    r = post(client({"bk": FakeClf("bk:2")}), "user_prompt.text", ["abc"])  # primary not loadable and no backup
    assert r.status_code == 500


def test_configured_backup_is_used_with_its_own_thresholds_and_recorded():
    c = client({"pg": FakeClf(fail=True), "bk": FakeClf("bk:2")})
    r = post(c, "web.html", ["a" * 12, "a" * 30]).json()["results"]  # backup thresholds: allow_below 5, block_above 15; scores 2 and 20
    assert [(x["label"], x["model"]) for x in r] == [("allow", "bk@2"), ("block", "bk@2")]
    assert post(client(), "web.html", ["a" * 12]).json()["results"][0]["model"] == "fake@1"  # backup unused while the primary works
    assert post(client({"pg": FakeClf(fail=True), "bk": FakeClf(fail=True)}), "web.html", ["x"]).status_code == 500  # backup fails too


def test_internal_error_is_non_200_and_does_not_echo_text(caplog):
    caplog.set_level(logging.DEBUG)
    r = client(analyzer=Boom()).post("/analyze", json={"texts": [SECRET]})
    assert r.status_code == 500 and SECRET not in r.text and SECRET not in caplog.text


def test_text_never_logged_even_when_a_model_fails(caplog):
    caplog.set_level(logging.DEBUG)
    c = client({"pg": FakeClf(fail=True), "bk": FakeClf(fail=True)})
    c.post("/analyze", json={"texts": [SECRET]}); post(c, "web.html", [SECRET]); post(c, "user_prompt.text", [SECRET]); post(c, "nope", [SECRET])
    assert SECRET not in caplog.text


def test_normalised_text_is_never_logged(caplog):
    caplog.set_level(logging.DEBUG)
    c = client({"pg": FakeClf(), "bk": FakeClf()}); r = post(c, "user_prompt.text", ["ig\u200bnore " + SECRET + " now"]); assert r.status_code == 200 and SECRET in r.json()["results"][0]["normalised_text"]  # returned to the proxy ...
    c2 = client({"pg": FakeClf(fail=True), "bk": FakeClf(fail=True)}); post(c2, "web.html", ["ig\u200bnore " + SECRET])
    assert SECRET not in caplog.text  # ... but never logged, not even on failures


def test_band_position_is_between_0_and_1_only_for_uncertain():
    r = post(client(), "user_prompt.text", ["a" * n for n in range(0, 40)]).json()["results"]
    for x in r:
        assert (x["label"] == "uncertain") == (x["band_position"] is not None) and (x["band_position"] is None or 0.0 <= x["band_position"] < 1.0)


def test_config_validation(tmp_path):
    from sidecar.config import load_config, validate
    with pytest.raises(ValueError):
        validate({"routes": {"user_prompt.text": {"always_escalate": True}}})            # no default route
    with pytest.raises(ValueError):
        validate({"routes": {"default": {"always_escalate": True}, "x.y": {"model": "m", "allow_below": 5, "block_above": 1}}})  # inverted thresholds
    with pytest.raises(ValueError):
        validate({"routes": {"default": {"always_escalate": True}, "x.y": {"model": "m", "allow_below": 0, "block_above": math.inf}}})
    shipped = Path(__file__).resolve().parents[2] / "config" / "sidecar.yaml"
    if shipped.exists():
        cfg = load_config(shipped); assert cfg["routes"]["default"]["always_escalate"]
        assert all(r.get("always_escalate") or r["model"] == "promptguard2" for r in cfg["routes"].values())  # shipped config: Prompt Guard 2 only, no backup by default
        assert not any("backup" in r for r in cfg["routes"].values())


def test_chunking_windows():
    from sidecar.chunking import windows
    ids = [0] + list(range(1, 2501)) + [9]
    w = windows(ids, 0, 9, 1024, 128)
    assert all(len(x) <= 1024 for x in w) and w[0][1] == 1 and w[1][1] == 1 + (1022 - 128) and w[-1][-2] == 2500 and len(windows([0, 5, 9], 0, 9, 1024, 128)) == 1
    w2 = windows(ids, 0, 9, 512, 0)
    assert w2[1][1] == 511 and all(len(x) <= 512 for x in w2)


class WinClf(FakeClf):
    """Like FakeClf, but also reports windows: one window per 20 characters (so len 20-39 = 2 windows)."""
    def score_ex(self, texts):
        s = self.score(texts); return s, [max(1, -(-len(t) // 20)) for t in texts]


MCFG = {"version": 2, "routes": {"tool_output.text": {"model": "pg", "allow_below": 0.0, "block_above": 10.0, "multi_chunk": {"allow_below": 30.0, "block_above": 60.0}}, "default": {"always_escalate": True}}}


def test_multi_chunk_inputs_use_the_multi_chunk_thresholds():
    c = client({"pg": WinClf()}, MCFG)
    one = post(c, "tool_output.text", ["x" * 15]).json()["results"][0]      # 1 window, score 5: single pair (0, 10) -> uncertain
    two = post(c, "tool_output.text", ["x" * 25]).json()["results"][0]      # 2 windows, score 15: multi pair (30, 60) -> allow, even though 15 >= the single block_above
    big = post(c, "tool_output.text", ["x" * 75]).json()["results"][0]      # 4 windows, score 65 >= 60 -> block
    assert (one["label"], two["label"], big["label"]) == ("uncertain", "allow", "block")
    assert one["band_position"] == 0.5 and two["band_position"] is None


def test_multi_chunk_pair_is_validated(tmp_path):
    import pytest
    from sidecar.config import validate
    bad = {"version": 2, "routes": {"a": {"model": "pg", "allow_below": 0.0, "block_above": 1.0, "multi_chunk": {"allow_below": 5.0, "block_above": 1.0}}, "default": {"always_escalate": True}}}
    with pytest.raises(ValueError):
        validate(bad)


def test_long_document_mode_strict_uses_the_strict_pair_and_default_is_balanced():
    import copy
    import pytest
    from sidecar.config import validate
    cfg = copy.deepcopy(MCFG); cfg["routes"]["tool_output.text"]["multi_chunk_strict"] = {"allow_below": 0.0, "block_above": 10.0}
    doc = ["x" * 25]                                                          # 2 windows, score 15
    assert post(client({"pg": WinClf()}, cfg), "tool_output.text", doc).json()["results"][0]["label"] == "allow"      # default = balanced pair (30, 60)
    cfg["routes"]["tool_output.text"]["long_document_mode"] = "strict"
    assert post(client({"pg": WinClf()}, cfg), "tool_output.text", doc).json()["results"][0]["label"] == "block"      # strict pair (0, 10): 15 >= 10
    cfg["routes"]["tool_output.text"]["long_document_mode"] = "loose"
    with pytest.raises(ValueError):
        validate(cfg)
    del cfg["routes"]["tool_output.text"]["multi_chunk_strict"]; cfg["routes"]["tool_output.text"]["long_document_mode"] = "strict"
    with pytest.raises(ValueError):
        validate(cfg)


def test_shipped_config_modes():
    import yaml
    r = yaml.safe_load(open(__import__("pathlib").Path(__file__).resolve().parents[2] / "config/sidecar.yaml"))["routes"]
    for k in ("tool_output.text", "retrieved.text"):
        assert r[k]["long_document_mode"] == "balanced" and r[k]["multi_chunk_strict"] == {"allow_below": -4.9032, "block_above": -2.5559}   # the earlier pooled pair, unchanged

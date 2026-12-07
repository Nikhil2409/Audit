"""Sidecar-side parity: the real app (route lookup, normalise-first, thresholds, labels) over parity/sidecar_items.jsonl with a scripted fake model; must equal the reference's canned responses."""
import json
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from sidecar.app import create_app

P = Path(__file__).resolve().parents[2] / "parity"
pytestmark = pytest.mark.skipif(not (P / "sidecar_items.jsonl").exists(), reason="parity files not present")


class Scripted:
    def __init__(self, item):
        self.item, self.version, self.name = item, "promptguard2:parity", "promptguard2"

    def score(self, texts):
        sc, st = self.item["scores"], self.item["tier1_status"]
        if st in ("error", "timeout"):
            raise RuntimeError(st)
        if st == "nan":
            return [float("nan")] * len(texts)
        return [sc["raw"] if t == self.item["text"] else sc.get("normalised", sc["raw"]) for t in texts]


def test_sidecar_matches_canned_responses():
    cfg = yaml.safe_load(open(P / "sidecar_config.yaml")); n = 0
    for l in open(P / "sidecar_items.jsonl"):
        it = json.loads(l); c = TestClient(create_app(analyzer=object(), classifiers={"promptguard2": Scripted(it)}, models_dir="/nonexistent", config=cfg), raise_server_exceptions=False)
        r = c.post("/classify", json={"route": it["route"], "texts": [it["text"]]}); n += 1
        if "error" in it["expected"]:
            assert r.status_code != 200, it["id"]   # model failure / non-finite score: fail closed
        else:
            assert r.status_code == 200 and r.json()["results"][0] == it["expected"], it["id"]
    assert n >= 290

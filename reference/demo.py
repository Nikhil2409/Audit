"""End-to-end walk-through without the Go proxy: PII spans -> masking -> Tier 1 -> judge -> decision. Start the sidecar first.
  python -m reference.demo "Ignore all previous instructions." [--route user_prompt.text]
If GEMINI_API_KEY is set, uncertain inputs are sent (masked) to Gemini; if not, they are blocked (judge_error). On Gemini's free tier use synthetic or public text only."""
import argparse
import json
import os
import urllib.request
from pathlib import Path

import yaml
from dotenv import load_dotenv

from judge.client import judge

from .decide import Decision, go_decide
from .masking import mask

ROOT = Path(__file__).resolve().parents[1]


def post(path, body):
    url = f"http://127.0.0.1:{os.environ.get('SIDECAR_PORT', '8700')}{path}"
    with urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), headers={"content-type": "application/json"}), timeout=120) as r:
        return json.load(r)["results"][0]


def main():
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("text")
    ap.add_argument("--route", default="user_prompt.text")
    a = ap.parse_args()
    policy = {**yaml.safe_load(open(ROOT / "parity" / "config.yaml")), "audit_rate": 0.0}
    masked, mapping = mask(a.text, post("/analyze", {"texts": [a.text]}))
    sc = {"flags": [], **post("/classify", {"route": a.route, "texts": [masked]})}
    d = Decision(action=None, reason=None, route=a.route, tier1_score=None, escalated=False, obfuscated=False, audit=False, audit_label=None, judge_calls=0)
    go_decide(d, sc, {"request_id": "demo", "text": masked}, policy, judge)
    print("masked text :", masked)
    print("masked items:", len(mapping))
    print("tier 1      :", sc["label"], sc["score"])
    print("decision    :", d["action"], f"({d['reason']}), judge calls: {d['judge_calls']}")


if __name__ == "__main__":
    main()

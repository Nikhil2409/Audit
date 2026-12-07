"""Python sidecar (DETECTION ONLY) for the Go proxy. Contract v2 (route in, label out): docs/SIDECAR_CONTRACT.md. Loopback only. Never logs or stores request text; any internal error returns a non-200 (the proxy blocks on it)."""
import logging
import math
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .config import band_position, label_for, load_config, models_used, thresholds_for, validate
from .normalise import is_obfuscated, normalise

MAX_BATCH = 64
log = logging.getLogger("sidecar")


class AnalyzeReq(BaseModel):
    texts: list[str]
    entities: list[str] = []


class ClassifyReq(BaseModel):
    route: str
    texts: list[str]


def err(status, code):
    return JSONResponse(status_code=status, content={"error": code})  # fixed strings only: never echo input


def model_tag(c):
    v = str(c.version); return v.replace(":", "@", 1) if ":" in v else f"{getattr(c, 'name', 'model')}@{v}"


def create_app(analyzer=None, classifiers=None, models_dir=None, config=None):
    """analyzer / classifiers / config can be injected (tests). classifiers: {name: object with .score(texts), .version and optionally .name}. config: dict (see sidecar/config.py)."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None); cfg = config if config is not None else load_config(); validate(cfg)
    state = {"analyzer": analyzer, "clf": dict(classifiers or {}), "dir": models_dir or os.environ.get("SIDECAR_MODELS_DIR", os.path.join(os.path.dirname(__file__), "models"))}

    def get_analyzer():
        if state["analyzer"] is None:
            from .analyze import Analyzer
            state["analyzer"] = Analyzer(os.environ.get("SIDECAR_SPACY_MODEL", "en_core_web_lg"))
        return state["analyzer"]

    def get_clf(name):
        if name not in state["clf"]:
            folder = os.path.join(state["dir"], name)
            if not os.path.exists(os.path.join(folder, "export.json")):
                return None
            from .classify import OnnxClassifier
            state["clf"][name] = OnnxClassifier(name, folder)
        return state["clf"][name]

    def run_model(name, texts):
        c = get_clf(name)
        if c is None:
            raise RuntimeError("model_unavailable")
        if hasattr(c, "score_ex"):
            scores, nw = c.score_ex(texts)
        else:  # test doubles: no window count (single window)
            scores = c.score(texts); nw = [1] * len(scores)
        if len(scores) != len(texts) or any(not math.isfinite(x) for x in scores):
            raise RuntimeError("bad_scores")
        return scores, model_tag(c), nw

    @app.exception_handler(Exception)
    async def boom(request: Request, exc: Exception):
        log.error("internal error type=%s path=%s", type(exc).__name__, request.url.path)  # type and path only, never the payload
        return err(500, "internal_error")

    @app.get("/health")
    def health():
        ms = {n: ("loaded" if n in state["clf"] else ("available" if os.path.exists(os.path.join(state["dir"], n, "export.json")) else "unavailable")) for n in models_used(cfg)}
        return {"status": "ok", "models": ms}

    @app.post("/analyze")
    def analyze(req: AnalyzeReq):
        if not req.texts or len(req.texts) > MAX_BATCH:
            return err(400, "bad_batch_size")
        return {"results": get_analyzer().analyze(req.texts, req.entities or None)}

    @app.post("/classify")
    def classify(req: ClassifyReq):
        r = cfg["routes"].get(req.route)
        if r is None:
            return err(400, "unknown_route")  # fail closed: the proxy must not guess a route
        if not req.texts or len(req.texts) > MAX_BATCH:
            return err(400, "bad_batch_size")
        prep = [normalise(t) for t in req.texts]; obf = [is_obfuscated(f) for _, f in prep]; scan = [n if o else t for t, (n, _), o in zip(req.texts, prep, obf)]  # flagged inputs are scored on their NORMALISED text
        if r.get("always_escalate"):
            return {"results": [{"label": "uncertain", "score": None, "model": "none", "obfuscated": o, "band_position": None, "normalised_text": n if o else None} for o, (n, _) in zip(obf, prep)]}
        spec = r
        try:
            scores, tag, nw = run_model(r["model"], scan)
        except Exception as e:
            if "backup" not in r:
                log.error("model failure route=%s model=%s type=%s (no backup configured: failing closed)", req.route, r["model"], type(e).__name__)
                return err(500, "model_failure")
            spec = r["backup"]  # explicitly configured backup, with its OWN thresholds; its name is recorded in every result
            try:
                scores, tag, nw = run_model(spec["model"], scan)
            except Exception as e2:
                log.error("backup model failure route=%s type=%s", req.route, type(e2).__name__); return err(500, "model_failure")
        out = []
        for s, o, (n, _), w in zip(scores, obf, prep, nw):
            lo, hi = thresholds_for(spec, w)  #: multi-chunk inputs use the route's multi_chunk pair when it has one
            out.append({"label": label_for(s, lo, hi), "score": float(s), "model": tag, "obfuscated": o, "band_position": band_position(s, lo, hi), "normalised_text": n if o else None})
        return {"results": out}

    def preload():  # fail fast at start-up: every model named in the config must be exported and loadable
        for n in models_used(cfg):
            if get_clf(n) is None:
                raise RuntimeError(f"model {n} named in the config is not exported")
    app.state.preload = preload
    return app


def main():
    import uvicorn
    app = create_app(); app.state.preload(); uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("SIDECAR_PORT", "8700")), access_log=False, log_level="warning")


if __name__ == "__main__":
    main()

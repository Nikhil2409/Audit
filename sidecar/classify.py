"""Tier 1 classifiers on ONNX Runtime (CPU). Detection only: returns one injection score per text (logit_injection - logit_benign, max over windows). Never logs or stores text."""
import json
from pathlib import Path

import numpy as np

from .chunking import SPECS, windows

MAX_BATCH = 64
INFER_BATCH = 1  # windows per ONNX call


class OnnxClassifier:
    def __init__(self, name, folder):
        import onnxruntime as ort
        from transformers import AutoTokenizer
        folder = Path(folder); self.name = name; self.window, self.overlap = SPECS[name]
        self.tok = AutoTokenizer.from_pretrained(str(folder)); meta = json.loads((folder / "export.json").read_text())
        self.version = meta.get("model_version", name); self.inj = meta.get("injection_index", 1)
        import os
        so = ort.SessionOptions(); so.intra_op_num_threads = int(os.environ.get("SIDECAR_ORT_THREADS", 0)) or max(1, os.cpu_count() // 2)  # default unchanged: half the cores
        if os.environ.get("SIDECAR_ORT_ARENA", "1") == "0":
            so.enable_cpu_mem_arena = False  # optional memory knob; the shipped default keeps ONNX Runtime's arena on
        self.sess = ort.InferenceSession(str(folder / meta.get("onnx_file", "model.onnx")), so, providers=["CPUExecutionProvider"]); self.inputs = {i.name for i in self.sess.get_inputs()}

    def _logits(self, wins):
        import os
        ib = int(os.environ.get("SIDECAR_INFER_BATCH", 0)) or INFER_BATCH  # default 1; the env var overrides it
        out = np.zeros((len(wins), 2), np.float32); order = sorted(range(len(wins)), key=lambda i: len(wins[i]))
        for s in range(0, len(order), ib):
            idx = order[s:s + ib]; L = max(len(wins[i]) for i in idx); pad = self.tok.pad_token_id
            ids = np.full((len(idx), L), pad, np.int64); mask = np.zeros((len(idx), L), np.int64)
            for r, i in enumerate(idx):
                ids[r, :len(wins[i])] = wins[i]; mask[r, :len(wins[i])] = 1
            feed = {"input_ids": ids, "attention_mask": mask}; out[idx] = self.sess.run(None, {k: v for k, v in feed.items() if k in self.inputs})[0]
        return out

    def score(self, texts):
        return self.score_ex(texts)[0]

    def score_ex(self, texts):
        """(scores, windows per text): the number of windows decides which threshold pair applies when a route has a multi_chunk pair."""
        full = self.tok(list(texts), add_special_tokens=True, truncation=False)["input_ids"]; wins, owner = [], []
        for k, ids in enumerate(full):
            for w in windows(ids, self.tok.cls_token_id, self.tok.sep_token_id, self.window, self.overlap):
                wins.append(w); owner.append(k)
        lg = self._logits(wins); margin = lg[:, self.inj] - lg[:, 1 - self.inj]; best = np.full(len(texts), -np.inf); nw = [0] * len(texts)
        for w, k in enumerate(owner):
            best[k] = max(best[k], margin[w]); nw[k] += 1
        return [float(b) for b in best], nw

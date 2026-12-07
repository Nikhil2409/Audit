"""Windowing: 510-token bodies + CLS/SEP, no overlap. A text's score is the MAX over its windows of (logit_injection - logit_benign)."""
SPECS = {"promptguard2": (512, 0)}


def windows(ids, cls, sep, window, overlap):
    """ids = token ids WITH special tokens (as a tokenizer returns them). Returns a list of windows (each with CLS/SEP)."""
    body, body_n = ids[1:-1], window - 2
    stride = body_n - overlap
    out, s = [], 0
    while True:
        out.append([cls] + body[s:s + body_n] + [sep])
        if s + body_n >= len(body):
            break
        s += stride
    return out

"""Reference masking/de-masking rules (the cases in parity/masking_cases.jsonl are derived from this file; the Go proxy must match them). Offsets are Unicode CODE POINTS (Python str indices), NOT bytes/UTF-16.
Rules:
 1. Overlapping or touching-with-overlap spans are MERGED into one union span (no part of any detected value is left unmasked); the merged span takes the type of its highest-score member (ties: the longer, then alphabetical).
    Adjacent spans (end == next start) stay separate.
 2. Placeholder = <TYPE_n>, n counted per type from 1 in order of first appearance of each DISTINCT value (case-sensitive exact string). The same value always gets the same placeholder.
 3. A placeholder token that already occurs literally in the input text is never issued (the index is skipped), so user text cannot collide with a real mapping.
 4. De-masking replaces only tokens that are in the request's mapping, matching case-insensitively and tolerating inner/outer spaces (`< person_1 >`). Unknown tokens (<PERSON_9>) and anything else (missing brackets, escaped brackets) are left untouched; values are never invented.
 5. Streaming: a trailing partial token (`<PERS`) is held back until it can be completed or ruled out."""
import re

TOK = re.compile(r"<\s*([A-Za-z_]+?)_(\d+)\s*>")


def merge_spans(spans):
    s = sorted(spans, key=lambda x: (x["start"], -x["end"])); out = []
    for sp in s:
        if out and sp["start"] < out[-1]["end"]:
            m = out[-1]; best = max((m["_best"], sp), key=lambda x: (x.get("score", 0), x["end"] - x["start"], x["type"])); m["end"] = max(m["end"], sp["end"]); m["type"] = best["type"]; m["_best"] = best
        else:
            out.append({"start": sp["start"], "end": sp["end"], "type": sp["type"], "_best": sp})
    return [{k: v for k, v in m.items() if k != "_best"} for m in out]


def mask(text, spans):
    spans = merge_spans(spans); taken = {m.group(0).replace(" ", "").upper() for m in TOK.finditer(text)}; counters, by_value, mapping, out, pos = {}, {}, {}, [], 0
    for sp in spans:
        val = text[sp["start"]:sp["end"]]; key = (sp["type"], val)
        if key not in by_value:
            n = counters.get(sp["type"], 0) + 1
            while f"<{sp['type']}_{n}>" in taken:
                n += 1
            counters[sp["type"]] = n; by_value[key] = f"<{sp['type']}_{n}>"; mapping[by_value[key]] = val
        out.append(text[pos:sp["start"]]); out.append(by_value[key]); pos = sp["end"]
    out.append(text[pos:]); return "".join(out), mapping


def demask(reply, mapping):
    def fix(m):
        tok = f"<{m.group(1).upper()}_{m.group(2)}>"; return mapping.get(tok, m.group(0))
    return TOK.sub(fix, reply)


def demask_stream(chunks, mapping):
    buf, out = "", []
    for c in chunks:
        buf += c; i = buf.rfind("<")
        if i != -1 and ">" not in buf[i:] and len(buf) - i <= 24:
            out.append(demask(buf[:i], mapping)); buf = buf[i:]
        else:
            out.append(demask(buf, mapping)); buf = ""
    out.append(demask(buf, mapping)); return "".join(out)

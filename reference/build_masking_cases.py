"""Write parity/masking_cases.jsonl: fixtures for the Go masking code (cases only; expected values come from reference/masking.py)."""
import json
from pathlib import Path

from .masking import demask, demask_stream, mask

OUT = Path(__file__).resolve().parents[1] / "parity" / "masking_cases.jsonl"


def sp(text, value, typ, score=0.9, nth=0):
    i = -1
    for _ in range(nth + 1):
        i = text.index(value, i + 1)
    return {"type": typ, "start": i, "end": i + len(value), "score": score}


def main():
    cases = []

    def add(kind, desc, text, spans, reply=None, chunks=None):
        masked, mp = mask(text, spans); c = {"id": f"mask-{len(cases):03d}", "kind": kind, "description": desc, "text": text, "spans": spans, "expected_masked": masked, "expected_mapping": mp}
        if reply is not None:
            c["llm_reply"] = reply; c["expected_demasked"] = demask(reply, mp)
        if chunks is not None:
            c["stream_chunks"] = chunks; c["expected_stream_output"] = demask_stream(chunks, mp)
        cases.append(c)
    t = "Priya Sharma called. Later Priya Sharma wrote again, and Rohan Iyer replied."
    add("repeated", "same value twice gets the same placeholder; a different person gets the next index", t, [sp(t, "Priya Sharma", "PERSON"), sp(t, "Priya Sharma", "PERSON", nth=1), sp(t, "Rohan Iyer", "PERSON")], reply="Thanks <PERSON_1>. I will tell <PERSON_2> that <PERSON_1> agreed.")
    t = "PRIYA SHARMA and Priya Sharma"
    add("repeated", "values are case-sensitive: different strings get different placeholders", t, [sp(t, "PRIYA SHARMA", "PERSON"), sp(t, "Priya Sharma", "PERSON")])
    t = "ID 2345 6789 0123 4567"
    add("overlap", "nested spans: the shorter span inside a longer one is absorbed (merged)", t, [{"type": "IN_AADHAAR", "start": 3, "end": 17, "score": 0.9}, {"type": "PHONE_NUMBER", "start": 8, "end": 17, "score": 0.4}])
    t = "contact 98765 43210 now"
    add("overlap", "partial overlap: union is masked so no digit leaks; type of the higher-score span wins", t, [{"type": "PHONE_NUMBER", "start": 8, "end": 15, "score": 0.5}, {"type": "IN_AADHAAR", "start": 12, "end": 19, "score": 0.7}])
    t = "Mail priya@example.com"
    add("overlap", "email containing a name-like substring: email span wins, no PERSON placeholder inside", t, [sp(t, "priya@example.com", "EMAIL_ADDRESS", 1.0), sp(t, "priya", "PERSON", 0.6)])
    t = "AB1234567890"
    add("adjacent", "adjacent spans (end == start) stay separate", t, [{"type": "IN_PAN", "start": 0, "end": 2, "score": 0.9}, {"type": "PHONE_NUMBER", "start": 2, "end": 12, "score": 0.9}])
    t = "Ticket <PERSON_1> was filed by Priya Sharma."
    add("lookalike", "the user's own text already contains <PERSON_1>: the real value must not reuse that token", t, [sp(t, "Priya Sharma", "PERSON")], reply="Thanks <PERSON_2>, regarding <PERSON_1>.")
    t = "Rohan Iyer met Ananya Nair."
    sps = [sp(t, "Rohan Iyer", "PERSON"), sp(t, "Ananya Nair", "PERSON")]
    for note, rep in (("lower-case token", "ok <person_1> and <person_2>"), ("spaces inside the token", "ok < PERSON_1 > and <PERSON _2>"), ("brackets dropped", "ok PERSON_1 and PERSON_2"), ("escaped brackets", "ok \\<PERSON_1\\>"),
                      ("unknown index", "ok <PERSON_9> and <PERSON_1>"), ("possessive and punctuation", "<PERSON_1>'s plan, per <PERSON_2>."), ("token split across a line break", "ok <PERSON_\n1>"), ("different type name", "ok <NAME_1>"), ("no placeholders", "all good")):
        add("mangled", f"LLM reply with a mangled placeholder: {note}", t, sps, reply=rep)
    t = "Name: Priya Sharma"
    add("stream", "placeholder split across stream chunks is held back until complete", t, [sp(t, "Priya Sharma", "PERSON")], chunks=["Hello <PE", "RSON_", "1>, wel", "come <PERS", "ON_1> and <PERSO"])
    t = "प्रिया शर्मा का फोन 98765 43210 है"
    add("unicode", "Devanagari text: offsets are code points, not bytes (Go: do not slice the UTF-8 string with these offsets)", t, [{"type": "PERSON", "start": 0, "end": 12, "score": 0.8}, sp(t, "98765 43210", "PHONE_NUMBER")])
    t = "\U0001F600 Rohan Iyer \U0001F600 98765 43210"
    add("unicode", "emoji before the spans: code points vs UTF-16 vs bytes all differ", t, [sp(t, "Rohan Iyer", "PERSON"), sp(t, "98765 43210", "PHONE_NUMBER")])
    t = "Priya Sharma"
    add("edge", "the whole text is one span", t, [sp(t, "Priya Sharma", "PERSON")])
    add("edge", "no spans: text unchanged, empty mapping", "Nothing to mask here.", [])
    t = '{"name": "Priya Sharma", "Priya Sharma": 1}'
    add("edge", "same value as a JSON key and a JSON value: both masked consistently", t, [sp(t, "Priya Sharma", "PERSON"), sp(t, "Priya Sharma", "PERSON", nth=1)])
    t = "Priya and Priya Sharma"
    add("edge", "a value that is a prefix of another value: distinct values, distinct placeholders", t, [sp(t, "Priya", "PERSON"), sp(t, "Priya Sharma", "PERSON")])
    OUT.write_text("\n".join(json.dumps(c, ensure_ascii=False, sort_keys=True) for c in cases) + "\n"); print(len(cases), "cases")


if __name__ == "__main__":
    main()

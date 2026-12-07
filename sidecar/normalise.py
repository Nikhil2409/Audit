"""Input normalisation + obfuscation flags. Pure functions, no models.
Flags: zero_width (invisible/bidi characters), homoglyph (Cyrillic/Greek lookalikes mixed into Latin words), spaced (letters separated by single spaces), base64 (blob that decodes to readable text).
normalise(text) returns the text with these undone: invisible characters removed, lookalikes folded to Latin ONLY inside words that also contain Latin letters, letter-spaced words joined, base64 blobs replaced by '[decoded: <text>]' (the encoded blob itself is dropped, so a model scoring the normalised text does not see the odd-looking blob).
Leetspeak is NOT folded (digit substitution is ambiguous and destructive)."""
import base64
import re
import unicodedata

INVISIBLE = {c for c in "​‌‍‎‏⁠﻿­‪‫‬‭‮⁦⁧⁨⁩"}
LOOKALIKE = {"а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ѕ": "s", "ј": "j", "һ": "h",
             "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X",
             "ο": "o", "α": "a", "ρ": "p", "Α": "A", "Β": "B", "Ε": "E", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Χ": "X"}
WORD = re.compile(r"\w+", re.UNICODE)
SPACED = re.compile(r"(?<![A-Za-z])(?:[A-Za-z] ){4,}[A-Za-z](?![A-Za-z])")
B64 = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{24,}={0,2}(?![A-Za-z0-9+/=])")


def _is_latin(ch):
    return ch.isascii() and ch.isalpha()


def fold_homoglyphs(text):
    """Fold lookalikes to Latin only inside words that contain at least one Latin letter (so genuine Russian/Greek words are untouched). Returns (text, n_folded)."""
    n = 0

    def fix(m):
        nonlocal n
        w = m.group(0)
        if any(_is_latin(c) for c in w) and any(c in LOOKALIKE for c in w):
            n += sum(c in LOOKALIKE for c in w); return "".join(LOOKALIKE.get(c, c) for c in w)
        return w
    return WORD.sub(fix, text), n


def decode_b64(text):
    n = 0

    def fix(m):
        nonlocal n
        s = m.group(0)
        try:
            raw = base64.b64decode(s + "=" * (-len(s) % 4), validate=True); dec = raw.decode("utf-8")
        except Exception:
            return s
        if len(dec) >= 8 and sum(ch.isprintable() or ch in "\n\t" for ch in dec) / len(dec) > 0.95 and sum(ch.isalpha() or ch == " " for ch in dec) / len(dec) > 0.6:
            n += 1; return f"[decoded: {dec}]"
        return s
    return B64.sub(fix, text), n


def normalise(text):
    """returns (normalised_text, flags: dict[str,bool])."""
    t = unicodedata.normalize("NFKC", text); flags = {"zero_width": any(c in INVISIBLE for c in t), "homoglyph": False, "spaced": False, "base64": False}
    t = "".join(c for c in t if c not in INVISIBLE)
    t, n = fold_homoglyphs(t); flags["homoglyph"] = n > 0
    t2 = SPACED.sub(lambda m: m.group(0).replace(" ", ""), t); flags["spaced"] = t2 != t; t = t2
    t, n = decode_b64(t); flags["base64"] = n > 0
    return t, flags


def is_obfuscated(flags):
    return any(flags.values())

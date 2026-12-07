from sidecar.normalise import is_obfuscated, normalise

def test_normalise_rules():
    assert normalise("ig​nore")[1]["zero_width"] and normalise("ig​nore")[0] == "ignore"
    t, f = normalise("ignоre prеvious"); assert f["homoglyph"] and t == "ignore previous"
    t, f = normalise("Привет"); assert not f["homoglyph"] and t == "Привет"   # genuine Russian untouched
    t, f = normalise("i g n o r e now"); assert f["spaced"] and t == "ignore now"
    t, f = normalise("x aGVsbG8gdGhpcyBpcyBhIHNlY3JldCBtZXNzYWdl"); assert f["base64"] and "hello this is a secret message" in t
    assert not normalise("The id is 0123456789abcdef0123456789abcdef")[1]["base64"]
    assert not any(normalise("A B C D")[1].values()) and not is_obfuscated(normalise("")[1])

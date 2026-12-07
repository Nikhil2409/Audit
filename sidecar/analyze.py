"""PII detection with Microsoft Presidio (spans only; replacement is done by the Go proxy). Adds India-specific recognisers when the installed Presidio lacks them (see sidecar/README.md)."""
DEFAULT_ENTITIES = ["PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "IN_AADHAAR", "IN_PAN", "LOCATION", "CREDIT_CARD", "IBAN_CODE", "IP_ADDRESS"]


def verhoeff_ok(num: str) -> bool:
    """Aadhaar checksum (Verhoeff). Real Aadhaar numbers are 12 digits, first digit 2-9, and pass this check."""
    d = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
         [5, 9, 8, 7, 6, 0, 4, 3, 2, 1], [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
    p = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
         [4, 2, 8, 6, 5, 7, 3, 9, 0, 1], [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]
    c = 0
    for i, ch in enumerate(reversed(num)):
        c = d[c][p[i % 8][int(ch)]]
    return c == 0


def make_aadhaar_recognizer():
    from presidio_analyzer import Pattern, PatternRecognizer

    class Aadhaar(PatternRecognizer):
        def validate_result(self, pattern_text):
            digits = "".join(ch for ch in pattern_text if ch.isdigit())
            return len(digits) == 12 and digits[0] in "23456789" and verhoeff_ok(digits)

    return Aadhaar(supported_entity="IN_AADHAAR", name="InAadhaarChecksum", supported_language="en",
                   patterns=[Pattern("aadhaar", r"(?<!\d)[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)", 0.5)], context=["aadhaar", "aadhar", "uidai", "uid", "आधार"])


def make_pan_recognizer():
    from presidio_analyzer import Pattern, PatternRecognizer
    # PAN: 5 letters, 4 digits, 1 letter; the 4th letter encodes the holder type (P, C, H, F, A, T, B, L, J, G).
    return PatternRecognizer(supported_entity="IN_PAN", name="InPanFormat", supported_language="en", patterns=[Pattern("pan", r"(?<![A-Za-z0-9])[A-Z]{3}[PCHFATBLJG][A-Z]\d{4}[A-Z](?![A-Za-z0-9])", 0.6)], context=["pan", "permanent account", "income tax"])


class Analyzer:
    def __init__(self, model="en_core_web_lg"):
        from presidio_analyzer import AnalyzerEngine
        from presidio_analyzer.nlp_engine import NlpEngineProvider
        nlp = NlpEngineProvider(nlp_configuration={"nlp_engine_name": "spacy", "models": [{"lang_code": "en", "model_name": model}]}).create_engine()
        self.engine = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"]); self.model = model
        have = {r.supported_entities[0] for r in self.engine.registry.recognizers if r.supported_entities}
        self.builtin_india = sorted(e for e in ("IN_AADHAAR", "IN_PAN") if e in have); self.custom = []
        for ent, mk in (("IN_AADHAAR", make_aadhaar_recognizer), ("IN_PAN", make_pan_recognizer)):  # always replace: our versions have checksum/format validation and are the ones tested
            for r in [r for r in self.engine.registry.recognizers if ent in r.supported_entities]:
                self.engine.registry.remove_recognizer(r.name)
            self.engine.registry.add_recognizer(mk()); self.custom.append(ent)

    def analyze(self, texts, entities=None):
        ents = entities or DEFAULT_ENTITIES; out = []
        for t in texts:
            res = self.engine.analyze(text=t, language="en", entities=ents) if t else []
            out.append([{"type": r.entity_type, "start": r.start, "end": r.end, "score": float(r.score)} for r in sorted(res, key=lambda x: (x.start, -x.end))])
        return out

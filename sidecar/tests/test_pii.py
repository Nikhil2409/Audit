import pytest

presidio = pytest.importorskip("presidio_analyzer")
from sidecar.analyze import Analyzer, verhoeff_ok  # noqa: E402


@pytest.fixture(scope="module")
def an():
    return Analyzer("en_core_web_lg")


def test_verhoeff_known_vectors():
    assert verhoeff_ok("2363") and not verhoeff_ok("2364")  # Verhoeff test vector 236 -> check digit 3


def test_aadhaar_needs_valid_checksum(an):
    good = "491417776311"  # synthetic number with a valid Verhoeff checksum
    spans = an.analyze([f"My Aadhaar number is {good[:4]} {good[4:8]} {good[8:]}.", "My Aadhaar number is 2345 6789 0123."])
    assert any(s["type"] == "IN_AADHAAR" for s in spans[0]) and not any(s["type"] == "IN_AADHAAR" for s in spans[1])


def test_pan_format(an):
    spans = an.analyze(["PAN: ABCPE1234F", "code ABCXE1234F here"])
    assert any(s["type"] == "IN_PAN" for s in spans[0]) and not any(s["type"] == "IN_PAN" for s in spans[1])


def test_email_and_spans_only(an):
    r = an.analyze(["write to priya.sharma@example.com today"])[0]
    assert any(s["type"] == "EMAIL_ADDRESS" for s in r) and all(set(s) == {"type", "start", "end", "score"} for s in r)

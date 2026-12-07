import pytest

from judge import client


def test_request_body_is_zero_temperature_json():
    b = client.request_body("hello", "user_prompt.text")
    assert b["generationConfig"]["temperature"] == 0 and b["generationConfig"]["responseMimeType"] == "application/json"
    assert "hello" in b["contents"][0]["parts"][0]["text"]


def test_missing_key_raises(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(client.JudgeError):
        client.judge("hello")

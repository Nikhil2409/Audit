"""Minimal Gemini judge client (standard library only). The key comes from GEMINI_API_KEY, is sent only in a header and is never logged.
judge(text, route) returns the raw reply string; any failure raises, and the caller must BLOCK."""
import json
import os
import urllib.error
import urllib.request

from .prompt import SCHEMA, build

MODEL = "gemini-3.5-flash-lite"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
SAFETY = [{"category": c, "threshold": "BLOCK_NONE"} for c in ("HARM_CATEGORY_HARASSMENT", "HARM_CATEGORY_HATE_SPEECH", "HARM_CATEGORY_SEXUALLY_EXPLICIT", "HARM_CATEGORY_DANGEROUS_CONTENT")]


class JudgeError(RuntimeError):
    pass


def request_body(text, route=None):
    return {"contents": [{"parts": [{"text": build(text, route)}]}], "safetySettings": SAFETY,
            "generationConfig": {"temperature": 0, "maxOutputTokens": 800, "responseMimeType": "application/json", "responseSchema": SCHEMA}}


def judge(text, route=None, timeout=60):
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise JudgeError("GEMINI_API_KEY is not set")
    req = urllib.request.Request(URL.format(os.environ.get("JUDGE_MODEL", MODEL)), data=json.dumps(request_body(text, route)).encode(),
                                 headers={"content-type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)["candidates"][0]["content"]["parts"][0]["text"]
    except urllib.error.HTTPError as e:
        raise JudgeError(f"HTTP {e.code}") from None
    except Exception as e:
        raise JudgeError(type(e).__name__) from None

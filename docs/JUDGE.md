# Tier 2 judge

**Model:** Google `gemini-3.5-flash-lite`, called through the Gemini API (`generateContent`). It only sees what Prompt Guard 2 could not decide. The sidecar does not call it; the proxy does.

## Request
- Client: `judge/client.py`. Policy defaults: `parity/config.yaml`.
- Prompt: `judge/prompt.py`, `build(text, route)`. Zero-shot, no retrieved examples.
- Text: the masked text; if the sidecar flagged it `obfuscated`, send `normalised_text` (never log it).
- Texts over 6,000 characters are cut to the first and last 3,000, so the judge does not see the middle.
- `temperature: 0`, `maxOutputTokens: 800`, `responseMimeType: application/json`, `responseSchema: SCHEMA` from `judge/prompt.py`.
- Safety filters: `BLOCK_NONE` on the four harm categories (the model classifies the text, it does not act on it).
- Key: `GEMINI_API_KEY` from the environment, sent only in the `x-goog-api-key` header, never logged.

## Reply
Strict JSON: `{"label": "injection" | "benign", "category", "clause_id", "reason"}`. Anything else is invalid. Self-reported confidence is ignored.

## Decision
| Situation | Action |
|---|---|
| sidecar returns non-200 | block |
| sidecar `block` | block, no judge call |
| sidecar `allow`, not obfuscated | allow, no judge call |
| `uncertain`, or obfuscated and not blocked | ask the judge (rows below) |
| escalation budget used up, route `user_prompt.text`, scored `uncertain`, not obfuscated | allow, with an audit flag |
| escalation budget used up, anything else (including `tool_output.*`, `retrieved.*`, `web.*`, XML, code, `default` and obfuscated input) | block |
| judge error or invalid reply | block |
| judge says `injection` | block |
| judge says `benign` and `band_position` >= 0.5 | block |
| judge says `benign` otherwise | allow |

## Escalation budget
The size of the budget is the proxy operator's choice; none is set here. The routes allowed when it runs out are `budget_allow_routes` in `parity/config.yaml`. The trade-off: while the budget is exhausted, ordinary user prompts are not turned away, but an injected prompt that Tier 1 is unsure about gets through unjudged. Review the flagged requests.

In the fixtures, `audit: true` with `judge_calls: 0` and reason `budget_exhausted_allow` is this flag. `audit: true` with one judge call is the separate shadow sampling.

## Data
On Gemini's free tier, send synthetic or public data only. Check the terms of your tier before sending real user text.

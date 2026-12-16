"""Gemini through its API (GEMINI_API_KEY, GEMINI_MODEL): structured JSON, no tools. Raises AIError."""
import json
import urllib.error
import urllib.request

from . import config
from .llm import AIError

URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"


def available() -> str | None:
    return None if config.GEMINI_API_KEY else "GEMINI_API_KEY is missing"


def body(system: str, prompt: str, schema: dict) -> dict:
    return {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema}}


def _why(e: urllib.error.HTTPError) -> str:
    if e.code == 429:
        return "Gemini: the limit of requests is reached, try later"
    if e.code in (500, 503):
        return "Gemini is overloaded, try later"
    try:
        return f"Gemini error: {json.loads(e.read())['error']['message'][:200]}"
    except (ValueError, KeyError, TypeError):
        return f"Gemini error {e.code}"


def ask(system: str, prompt: str, schema: dict, timeout: int) -> dict:
    req = urllib.request.Request(URL.format(config.GEMINI_MODEL), json.dumps(body(system, prompt, schema)).encode(),
                                 {"x-goog-api-key": config.GEMINI_API_KEY, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise AIError(_why(e)) from e
    except TimeoutError as e:
        raise AIError("Gemini did not answer in time") from e
    except (OSError, ValueError) as e:
        raise AIError("Gemini does not answer") from e
    cand = (out.get("candidates") or [{}])[0]
    text = "".join(p.get("text") or "" for p in (cand.get("content") or {}).get("parts") or [] if not p.get("thought"))
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise AIError(f"Gemini did not return the requested JSON ({cand.get('finishReason') or 'empty answer'})")
    return data

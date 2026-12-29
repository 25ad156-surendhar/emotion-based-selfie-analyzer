"""
Zero-dependency Gemini REST API client for the Emotion AI Assistant.

Uses Python's stdlib `urllib.request` so no extra pip packages are required.
Never logs or exposes `GEMINI_API_KEY`. Returns `None` cleanly on network/API
errors so the caller can fall back gracefully to the built-in support engine.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from config import Config


def is_gemini_configured() -> bool:
    """Return True when a non-placeholder GEMINI_API_KEY is configured."""
    key = (Config.GEMINI_API_KEY or "").strip()
    return bool(key) and "your_gemini_api_key" not in key.lower()


def ask_gemini(
    question: str,
    system_prompt: str,
    recent_history: list[dict] | None = None,
    timeout_seconds: int = 20,
) -> str | None:
    """
    Send a multi-turn prompt to Google Gemini and return the plain text reply,
    or `None` if unconfigured or unreachable.
    """
    if not is_gemini_configured():
        return None

    model = Config.GEMINI_MODEL or "gemini-2.5-flash"
    api_key = Config.GEMINI_API_KEY
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    contents: list[dict] = []
    for msg in (recent_history or [])[-10:]:
        role = "user" if msg.get("role") == "user" else "model"
        text = str(msg.get("text") or "").strip()
        if text:
            contents.append({"role": role, "parts": [{"text": text}]})

    # Ensure current user question is the final turn
    if not contents or contents[-1]["role"] != "user" or contents[-1]["parts"][0]["text"] != question:
        contents.append({"role": "user", "parts": [{"text": question}]})

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.65,
            "maxOutputTokens": 900,
        },
    }

    req = urllib.request.Request(
        url=endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            raw = resp.read().decode("utf-8")
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
        return None

    try:
        data = json.loads(raw)
        candidates = data.get("candidates") or []
        if not candidates:
            return None
        parts = candidates[0].get("content", {}).get("parts") or []
        texts = [str(p.get("text", "")) for p in parts if p.get("text")]
        reply = "\n".join(texts).strip()
        return reply or None
    except (ValueError, KeyError, IndexError, TypeError):
        return None

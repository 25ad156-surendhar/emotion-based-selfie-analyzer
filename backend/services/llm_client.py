"""
Zero-dependency Gemini REST API client for the Emotion AI Assistant.

Uses Python's stdlib `urllib.request` so no extra pip packages are required.
Never logs or exposes `GEMINI_API_KEY`. Returns `None` cleanly on network/API
errors so the caller can fall back gracefully to the built-in support engine.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from config import Config


_TOPIC_PREFIX_RE = re.compile(
    r"^(?:hey\s+|hi\s+|please\s+|can you\s+|could you\s+)?"
    r"(?:tell me about|explain|define|what is the|what is a|what is an|what is|what are|"
    r"who is the|who is|who was|who were|where is the|where is|when was|when did|"
    r"meaning of|summary of|info about|search for|look up|give me info on)\s+",
    re.IGNORECASE,
)


def _extract_search_query(question: str) -> str:
    cleaned = question.strip().rstrip("?.! ")
    cleaned = _TOPIC_PREFIX_RE.sub("", cleaned).strip()
    return cleaned[:120]


def lookup_wikipedia_summary(question: str, timeout_seconds: int = 4) -> tuple[str, str] | None:
    """
    Free, zero-API-key factual summary lookup using Wikipedia's public REST API.
    Returns `(summary_text, source_url)` or `None` if offline/unavailable/ambiguous.
    """
    query = _extract_search_query(question)
    if len(query) < 2 or len(query.split()) > 12:
        return None

    headers = {"User-Agent": "EmotionBasedSelfieAnalyzer/1.0 (local-student-project)"}
    try:
        search_url = (
            "https://en.wikipedia.org/w/api.php?"
            + urllib.parse.urlencode(
                {
                    "action": "query",
                    "list": "search",
                    "srsearch": query,
                    "format": "json",
                    "srlimit": 1,
                    "utf8": 1,
                }
            )
        )
        req = urllib.request.Request(search_url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            sdata = json.loads(resp.read().decode("utf-8"))
        hits = (sdata.get("query") or {}).get("search") or []
        if not hits:
            return None
        title = str(hits[0].get("title") or "").strip()
        if not title:
            return None

        encoded_title = urllib.parse.quote(title.replace(" ", "_"), safe="")
        summary_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{encoded_title}"
        req2 = urllib.request.Request(summary_url, headers=headers)
        with urllib.request.urlopen(req2, timeout=timeout_seconds) as resp2:
            pdata = json.loads(resp2.read().decode("utf-8"))
        extract = str(pdata.get("extract") or "").strip()
        if not extract or pdata.get("type") == "disambiguation":
            return None
        if len(extract) > 620:
            extract = extract[:620].rsplit(".", 1)[0].strip() + "."
        page_url = (
            (pdata.get("content_urls") or {}).get("desktop", {}).get("page")
            or f"https://en.wikipedia.org/wiki/{encoded_title}"
        )
        return f"**{pdata.get('title', title)}**\n{extract}", page_url
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, ValueError, KeyError):
        return None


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

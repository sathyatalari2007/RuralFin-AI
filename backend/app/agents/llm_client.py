"""Configurable LLM provider adapter (Gemini with persistent HTTP connection pooling).

Security & compliance notes:
- API key is read strictly from environment variables (never hardcoded, never sent to frontend).
- Transmits key via `x-goog-api-key` header (not in URL query strings).
- Strips any `thought` parts so private model reasoning is never shown or stored in SQLite.
"""
from __future__ import annotations

import httpx
from typing import Any

from app.config import GEMINI_API_KEY, GEMINI_MODEL, LLM_PROVIDER

# Persistent pooled AsyncClient avoids repeated TCP/TLS handshakes on every chat turn.
_HTTP_CLIENT: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _HTTP_CLIENT
    if _HTTP_CLIENT is None or _HTTP_CLIENT.is_closed:
        _HTTP_CLIENT = httpx.AsyncClient(
            timeout=12.0,
            limits=httpx.Limits(max_keepalive_connections=10, max_connections=20),
        )
    return _HTTP_CLIENT


def get_llm_status() -> dict[str, Any]:
    live_ready = bool(GEMINI_API_KEY) and LLM_PROVIDER.lower() == "gemini"
    return {
        "provider": LLM_PROVIDER,
        "model": GEMINI_MODEL if live_ready else "local-deterministic-evidence-engine",
        "live_llm_configured": live_ready,
        "mode_label": (
            f"Live ({LLM_PROVIDER}/{GEMINI_MODEL})"
            if live_ready
            else f"Local Deterministic Fallback (set GEMINI_API_KEY in ruralfin-ai/.env for {GEMINI_MODEL})"
        ),
    }


async def generate_grounded_text(
    system_instruction: str,
    user_prompt: str,
    fallback_text: str,
    conversation_turns: list[dict[str, str]] | None = None,
) -> tuple[str, str]:
    """Call Gemini generateContent API if GEMINI_API_KEY is configured; else return labelled fallback."""
    if not GEMINI_API_KEY or LLM_PROVIDER.lower() != "gemini":
        return fallback_text, "local_deterministic_fallback"

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY,
    }

    contents: list[dict[str, Any]] = []
    for turn in (conversation_turns or [])[-2:]:
        role = "model" if turn.get("role") == "assistant" else "user"
        text = (turn.get("content") or "").strip()
        if text:
            contents.append({"role": role, "parts": [{"text": text[:450]}]})
    contents.append({"role": "user", "parts": [{"text": user_prompt}]})

    payload = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 450,
            "thinkingConfig": {"thinkingLevel": "MINIMAL"},
        },
    }
    try:
        client = _get_client()
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code != 200:
            return fallback_text, f"local_fallback_http_{resp.status_code}"
        data = resp.json()
        candidates = data.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(
                p.get("text", "")
                for p in parts
                if not p.get("thought", False)
            ).strip()
            if text:
                return text, f"live_gemini:{GEMINI_MODEL}"
    except Exception:
        return fallback_text, "local_fallback_network_error"
    return fallback_text, "local_fallback_empty_response"

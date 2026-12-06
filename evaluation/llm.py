"""JSON structured generation through the Gemini REST API."""

from __future__ import annotations

import json
import os
import re
import time

import httpx

from app.llm import chat_model_name, model_settings

TIMEOUT = httpx.Timeout(30.0, connect=5.0)
ATTEMPTS = 3
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class ModelResponseError(RuntimeError):
    pass


def _config() -> tuple[str, str, str]:
    endpoint, key = model_settings()
    return endpoint, key, os.getenv("EVALUATION_JUDGE_MODEL", chat_model_name())


def _parse_json(text: str) -> dict:
    """Extract a JSON object from the model output."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL)
    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            result = json.loads(text[start:end + 1])
        else:
            raise
    if not isinstance(result, dict):
        raise TypeError("Expected a JSON object from the model.")
    return result


def _response_text(payload: dict) -> str:
    for candidate in payload.get("candidates") or []:
        parts = (candidate.get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    return ""


def generate_json(system_prompt: str, user_prompt: str) -> dict:
    """Request structured output with temperature zero."""
    endpoint, key, model = _config()
    url = f"{endpoint}/v1beta/models/{model}:generateContent"
    body = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    headers = {"x-goog-api-key": key, "content-type": "application/json"}

    with httpx.Client(timeout=TIMEOUT) as client:
        for attempt in range(ATTEMPTS):
            delay = 2 ** attempt
            try:
                response = client.post(url, json=body, headers=headers)
            except (httpx.TimeoutException, httpx.NetworkError):
                failure = "Gemini connection failed."
            else:
                if response.is_success:
                    try:
                        return _parse_json(_response_text(response.json()))
                    except (AttributeError, TypeError, ValueError):
                        raise ModelResponseError("Gemini response was invalid.") from None
                failure = f"Gemini returned HTTP {response.status_code}."
                if response.status_code not in RETRYABLE_STATUS:
                    raise ModelResponseError(failure)
                retry_after = response.headers.get("Retry-After", "")
                if retry_after.isascii() and retry_after.isdecimal() and len(retry_after) < 4:
                    delay = max(delay, int(retry_after))
                elif retry_after:
                    # Defer to the caller when the server supplies a date or an invalid delay.
                    raise ModelResponseError(failure)
            if attempt == ATTEMPTS - 1 or delay > 10:
                raise ModelResponseError(failure)
            time.sleep(delay)

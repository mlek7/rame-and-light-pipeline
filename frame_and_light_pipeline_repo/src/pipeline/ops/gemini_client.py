"""Resilient Gemini helper with automatic 503/429 retry + free Flash model fallback chain."""

from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

FALLBACK_MODELS = (
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
)


def _is_transient_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(code in msg for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "OVERLOADED", "DEADLINE"))


def generate_json_text(
    *,
    api_key: str,
    contents: Any,
    preferred_model: str,
    temperature: float = 0.7,
) -> str:
    """Call Gemini generate_content expecting JSON, retrying transient 503/429 spikes across free Flash models."""
    from google import genai  # type: ignore
    from google.genai import types  # type: ignore

    client = genai.Client(api_key=api_key)
    models: list[str] = []
    for m in (preferred_model, *FALLBACK_MODELS):
        if m and m not in models:
            models.append(m)

    last_exc: Exception | None = None
    for m_idx, model_name in enumerate(models):
        for attempt in range(2):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=temperature,
                    ),
                )
                return resp.text or ""
            except Exception as exc:
                last_exc = exc
                if _is_transient_error(exc):
                    if attempt == 0:
                        wait_s = 1.5 * (m_idx + 1)
                        logger.warning(
                            "Gemini %s transient error (%s); retrying in %.1fs...",
                            model_name,
                            str(exc)[:100],
                            wait_s,
                        )
                        time.sleep(wait_s)
                        continue
                    logger.warning(
                        "Gemini %s still unavailable (%s); trying next fallback model...",
                        model_name,
                        str(exc)[:100],
                    )
                    break
                # Non-transient (e.g. 404 model not found) -> move immediately to next fallback model
                if "404" in str(exc) or "NOT_FOUND" in str(exc).upper():
                    logger.warning("Gemini model %s not found; trying next fallback model.", model_name)
                    break
                raise
    if last_exc is not None:
        raise last_exc
    return ""

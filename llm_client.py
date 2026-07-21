"""Groq LLM wrapper with retry + exponential backoff and fallback-on-exhaustion.

This module is the home of the assignment's mandatory engineering improvement:
Retry & Fallback Logic. Every LLM call (planning and content generation) goes
through `call_llm`, which retries transient failures with exponential backoff
and, only after exhausting retries, raises `LLMUnavailableError` so callers can
apply a deterministic fallback instead of the request failing outright.
"""

import time
from typing import Optional

from groq import Groq

from config import settings
from utils import get_logger

logger = get_logger("llm_client")

_BACKOFF_SCHEDULE = [0.5, 1.5, 3.0]

_client: Optional[Groq] = None


class LLMUnavailableError(Exception):
    """Raised when the LLM could not be reached after all retries were exhausted."""


def _get_client() -> Groq:
    global _client
    if _client is None:
        if not settings.groq_api_key:
            raise LLMUnavailableError("GROQ_API_KEY is not configured")
        _client = Groq(api_key=settings.groq_api_key)
    return _client


def call_llm(system_prompt: str, user_prompt: str, *, temperature: float = 0.4) -> str:
    """Call the LLM with retry + exponential backoff.

    Raises LLMUnavailableError once all retry attempts are exhausted so the
    caller (planner/executor) can fall back to deterministic content.
    """
    max_attempts = max(1, settings.llm_max_retries)
    last_error: Optional[Exception] = None

    for attempt in range(1, max_attempts + 1):
        try:
            client = _get_client()
            response = client.chat.completions.create(
                model=settings.groq_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
                timeout=settings.llm_timeout_seconds,
            )
            content = response.choices[0].message.content
            if not content or not content.strip():
                raise ValueError("LLM returned empty content")
            logger.info("LLM call succeeded on attempt %d/%d", attempt, max_attempts)
            return content.strip()
        except Exception as exc:  # noqa: BLE001 - broad on purpose, this is the retry boundary
            last_error = exc
            logger.warning(
                "LLM call attempt %d/%d failed: %s", attempt, max_attempts, exc
            )
            if attempt < max_attempts:
                backoff = _BACKOFF_SCHEDULE[min(attempt - 1, len(_BACKOFF_SCHEDULE) - 1)]
                time.sleep(backoff)

    raise LLMUnavailableError(f"LLM unavailable after {max_attempts} attempts: {last_error}")

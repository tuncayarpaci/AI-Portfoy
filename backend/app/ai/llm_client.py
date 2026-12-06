from __future__ import annotations

import logging
import re
import time
from typing import Any

import httpx
import orjson

from app.ai.schemas import AIDecisionResponse, LLMCallResult
from app.config import Settings

logger = logging.getLogger(__name__)

GEMINI_DEFAULT_MODEL = "gemini-2.5-flash"
OPENAI_DEFAULT_MODEL = "gpt-4o-mini"

GEMINI_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
OPENAI_URL = "https://api.openai.com/v1/chat/completions"

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.DOTALL)


class LLMClientError(Exception):
    """Raised when an LLM HTTP call or JSON parse fails (triggers quant fallback)."""


def strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = _FENCE_RE.sub("", cleaned).strip()
    # Extract outermost JSON object if model wrapped extra prose
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def parse_llm_decision(raw_text: str) -> AIDecisionResponse:
    cleaned = strip_json_fences(raw_text)
    try:
        data = orjson.loads(cleaned)
    except Exception as exc:
        raise LLMClientError(f"JSON ayrıştırma hatası: {exc}") from exc
    if not isinstance(data, dict):
        raise LLMClientError("LLM çıktısı JSON nesnesi değil")
    try:
        return AIDecisionResponse.model_validate(data)
    except Exception as exc:
        raise LLMClientError(f"Şema doğrulama hatası: {exc}") from exc


async def call_gemini(
    *,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_sec: float = 20.0,
) -> LLMCallResult:
    url = GEMINI_URL_TEMPLATE.format(model=model)
    payload: dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 600,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }
    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=timeout_sec) as client:
            resp = await client.post(url, content=orjson.dumps(payload), headers=headers)
    except httpx.TimeoutException as exc:
        raise LLMClientError(f"Gemini zaman aşımı ({timeout_sec:.0f}sn)") from exc
    except Exception as exc:
        raise LLMClientError(f"Gemini bağlantı hatası: {type(exc).__name__}") from exc

    latency_ms = int((time.monotonic() - t0) * 1000)
    if resp.status_code != 200:
        raise LLMClientError(f"Gemini HTTP {resp.status_code}")

    try:
        body = orjson.loads(resp.content)
        candidates = body.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        raw_text = "".join(str(p.get("text") or "") for p in parts).strip()
        usage = body.get("usageMetadata") or {}
        prompt_tokens = usage.get("promptTokenCount")
        completion_tokens = usage.get("candidatesTokenCount")
    except Exception as exc:
        raise LLMClientError(f"Gemini yanıt okuma hatası: {exc}") from exc

    if not raw_text:
        raise LLMClientError("Gemini boş içerik döndürdü")

    return LLMCallResult(
        raw_text=raw_text,
        provider="gemini",
        model_name=model,
        latency_ms=latency_ms,
        prompt_tokens=int(prompt_tokens) if prompt_tokens is not None else None,
        completion_tokens=int(completion_tokens) if completion_tokens is not None else None,
    )


async def call_openai(
    *,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_sec: float = 20.0,
) -> LLMCallResult:
    payload: dict[str, Any] = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": 600,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=timeout_sec) as client:
            resp = await client.post(OPENAI_URL, content=orjson.dumps(payload), headers=headers)
    except httpx.TimeoutException as exc:
        raise LLMClientError(f"OpenAI zaman aşımı ({timeout_sec:.0f}sn)") from exc
    except Exception as exc:
        raise LLMClientError(f"OpenAI bağlantı hatası: {type(exc).__name__}") from exc

    latency_ms = int((time.monotonic() - t0) * 1000)
    if resp.status_code != 200:
        raise LLMClientError(f"OpenAI HTTP {resp.status_code}")

    try:
        body = orjson.loads(resp.content)
        choices = body.get("choices") or []
        raw_text = str(((choices[0].get("message") or {}).get("content")) or "").strip() if choices else ""
        usage = body.get("usage") or {}
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
    except Exception as exc:
        raise LLMClientError(f"OpenAI yanıt okuma hatası: {exc}") from exc

    if not raw_text:
        raise LLMClientError("OpenAI boş içerik döndürdü")

    return LLMCallResult(
        raw_text=raw_text,
        provider="openai",
        model_name=model,
        latency_ms=latency_ms,
        prompt_tokens=int(prompt_tokens) if prompt_tokens is not None else None,
        completion_tokens=int(completion_tokens) if completion_tokens is not None else None,
    )


async def request_llm_decision(
    *,
    settings: Settings,
    system_prompt: str,
    user_prompt: str,
) -> tuple[AIDecisionResponse, LLMCallResult]:
    provider = (settings.llm_provider or "gemini").strip().lower()
    api_key = (settings.llm_api_key or "").strip()
    if not api_key:
        raise LLMClientError("LLM_API_KEY tanımlı değil")

    timeout_sec = max(2.0, float(settings.llm_timeout_sec))
    if provider == "openai":
        model = (settings.llm_model or "").strip() or OPENAI_DEFAULT_MODEL
        call_res = await call_openai(
            api_key=api_key,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_sec=timeout_sec,
        )
    else:
        model = (settings.llm_model or "").strip() or GEMINI_DEFAULT_MODEL
        call_res = await call_gemini(
            api_key=api_key,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_sec=timeout_sec,
        )

    decision = parse_llm_decision(call_res.raw_text)
    return decision, call_res

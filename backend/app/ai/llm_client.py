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
ANTHROPIC_DEFAULT_MODEL = "claude-sonnet-4-20250514"
DEEPSEEK_DEFAULT_MODEL = "deepseek-chat"
GROK_DEFAULT_MODEL = "grok-3-mini"
OPENROUTER_DEFAULT_MODEL = "qwen/qwen3-235b-a22b"

GEMINI_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
DEEPSEEK_URL = "https://api.deepseek.com/v1/chat/completions"
GROK_URL = "https://api.x.ai/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

ANTHROPIC_VERSION = "2023-06-01"

OPENAI_COMPAT_URLS: dict[str, str] = {
    "openai": OPENAI_URL,
    "deepseek": DEEPSEEK_URL,
    "grok": GROK_URL,
    "openrouter": OPENROUTER_URL,
}

PROVIDER_LABELS: dict[str, str] = {
    "gemini": "Google Gemini",
    "openai": "OpenAI",
    "anthropic": "Anthropic Claude",
    "deepseek": "DeepSeek",
    "grok": "xAI Grok",
    "openrouter": "OpenRouter",
}

SUPPORTED_LLM_PROVIDERS: list[dict[str, Any]] = [
    {
        "id": "gemini",
        "name": "Google Gemini",
        "description_tr": "Hızlı ve düşük maliyetli Google Gemini modelleri; yapılandırılmış JSON kararları için optimize.",
        "default_model": GEMINI_DEFAULT_MODEL,
        "models": [
            {
                "id": "gemini-2.5-flash",
                "label": "Gemini 2.5 Flash",
                "note_tr": "Hızlı, ekonomik ve varsayılan portföy motoru.",
            },
            {
                "id": "gemini-2.5-pro",
                "label": "Gemini 2.5 Pro",
                "note_tr": "Derin çoklu varlık analizi ve yüksek doğruluk.",
            },
        ],
    },
    {
        "id": "openai",
        "name": "OpenAI",
        "description_tr": "GPT-4o ailesi ve akıl yürütme odaklı o3-mini modelleri.",
        "default_model": OPENAI_DEFAULT_MODEL,
        "models": [
            {
                "id": "gpt-4o-mini",
                "label": "GPT-4o mini",
                "note_tr": "Düşük gecikmeli ve ekonomik günlük karar motoru.",
            },
            {
                "id": "gpt-4o",
                "label": "GPT-4o",
                "note_tr": "Yüksek muhakeme gücüyle dengeli portföy analizi.",
            },
            {
                "id": "o3-mini",
                "label": "o3-mini (Reasoning)",
                "note_tr": "Adım adım akıl yürütme ile stratejik risk analizi.",
            },
        ],
    },
    {
        "id": "anthropic",
        "name": "Anthropic Claude",
        "description_tr": "Disiplinli risk yönetimi ve tutarlı Türkçe gerekçe üretimiyle öne çıkan Claude modelleri.",
        "default_model": ANTHROPIC_DEFAULT_MODEL,
        "models": [
            {
                "id": "claude-sonnet-4-20250514",
                "label": "Claude Sonnet 4",
                "note_tr": "Güçlü portföy muhakemesi ve yüksek talimat uyumu.",
            },
            {
                "id": "claude-3-5-haiku-20241022",
                "label": "Claude 3.5 Haiku",
                "note_tr": "Çok hızlı ve düşük maliyetli karar turları.",
            },
        ],
    },
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "description_tr": "Yüksek maliyet-verimlilik oranına sahip DeepSeek sohbet ve akıl yürütme modelleri.",
        "default_model": DEEPSEEK_DEFAULT_MODEL,
        "models": [
            {
                "id": "deepseek-chat",
                "label": "DeepSeek Chat",
                "note_tr": "Hızlı ve çok ekonomik genel portföy analizi.",
            },
            {
                "id": "deepseek-reasoner",
                "label": "DeepSeek Reasoner",
                "note_tr": "Derin zincirleme akıl yürütme ile karar üretimi.",
            },
        ],
    },
    {
        "id": "grok",
        "name": "xAI Grok",
        "description_tr": "xAI tarafından geliştirilen hızlı ve güncel piyasa analizine uygun Grok modelleri.",
        "default_model": GROK_DEFAULT_MODEL,
        "models": [
            {
                "id": "grok-3-mini",
                "label": "Grok 3 Mini",
                "note_tr": "Hızlı, verimli ve akıl yürütme destekli model.",
            },
            {
                "id": "grok-3",
                "label": "Grok 3",
                "note_tr": "Kapsamlı piyasa değerlendirmesi için amiral gemisi.",
            },
        ],
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "description_tr": "Tek API anahtarıyla Qwen, DeepSeek, Claude ve Gemini dahil çoklu model erişimi.",
        "default_model": OPENROUTER_DEFAULT_MODEL,
        "models": [
            {
                "id": "qwen/qwen3-235b-a22b",
                "label": "Qwen3 235B A22B",
                "note_tr": "Güçlü açık ağırlıklı büyük dil modeli.",
            },
            {
                "id": "deepseek/deepseek-r1",
                "label": "DeepSeek R1",
                "note_tr": "OpenRouter üzerinden akıl yürütme odaklı R1 modeli.",
            },
            {
                "id": "anthropic/claude-sonnet-4",
                "label": "Claude Sonnet 4 (OR)",
                "note_tr": "OpenRouter üzerinden Anthropic Claude Sonnet 4.",
            },
            {
                "id": "google/gemini-2.5-pro",
                "label": "Gemini 2.5 Pro (OR)",
                "note_tr": "OpenRouter üzerinden Google Gemini 2.5 Pro.",
            },
        ],
    },
]

_PROVIDER_BY_ID: dict[str, dict[str, Any]] = {p["id"]: p for p in SUPPORTED_LLM_PROVIDERS}

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.DOTALL)


class LLMClientError(Exception):
    """Raised when an LLM HTTP call or JSON parse fails (triggers quant fallback)."""


def get_default_model(provider: str) -> str:
    pid = (provider or "gemini").strip().lower()
    entry = _PROVIDER_BY_ID.get(pid)
    if entry is not None:
        return str(entry["default_model"])
    return GEMINI_DEFAULT_MODEL


def is_supported_provider(provider: str) -> bool:
    return (provider or "").strip().lower() in _PROVIDER_BY_ID


def _sanitize_error_message(message: str, api_key: str) -> str:
    cleaned = message
    key = (api_key or "").strip()
    if key and key in cleaned:
        cleaned = cleaned.replace(key, "[REDACTED]")
    return cleaned


def _is_openai_reasoning_model(provider: str, model: str) -> bool:
    if provider != "openai":
        return False
    m = model.strip().lower()
    return m.startswith(("o1", "o3", "o4"))


def _is_reasoning_no_temp_model(provider: str, model: str) -> bool:
    m = model.strip().lower()
    if _is_openai_reasoning_model(provider, m):
        return True
    if m == "deepseek-reasoner" or "deepseek-r1" in m:
        return True
    return False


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
    json_mode: bool = True,
    max_output_tokens: int = 600,
) -> LLMCallResult:
    url = GEMINI_URL_TEMPLATE.format(model=model)
    gen_config: dict[str, Any] = {
        "temperature": 0.2,
        "maxOutputTokens": max_output_tokens,
        "thinkingConfig": {"thinkingBudget": 0},
    }
    if json_mode:
        gen_config["responseMimeType"] = "application/json"

    payload: dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": gen_config,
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
        raise LLMClientError(f"Gemini yanıt okuma hatası: {type(exc).__name__}") from exc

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


async def call_anthropic(
    *,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_sec: float = 20.0,
    max_tokens: int = 800,
) -> LLMCallResult:
    payload: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": 0.2,
        "system": system_prompt,
        "messages": [
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
    }
    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=timeout_sec) as client:
            resp = await client.post(ANTHROPIC_URL, content=orjson.dumps(payload), headers=headers)
    except httpx.TimeoutException as exc:
        raise LLMClientError(f"Anthropic zaman aşımı ({timeout_sec:.0f}sn)") from exc
    except Exception as exc:
        raise LLMClientError(f"Anthropic bağlantı hatası: {type(exc).__name__}") from exc

    latency_ms = int((time.monotonic() - t0) * 1000)
    if resp.status_code != 200:
        raise LLMClientError(f"Anthropic HTTP {resp.status_code}")

    try:
        body = orjson.loads(resp.content)
        blocks = body.get("content") or []
        raw_text = "".join(
            str(b.get("text") or "")
            for b in blocks
            if isinstance(b, dict) and b.get("type") == "text"
        ).strip()
        usage = body.get("usage") or {}
        prompt_tokens = usage.get("input_tokens")
        completion_tokens = usage.get("output_tokens")
    except Exception as exc:
        raise LLMClientError(f"Anthropic yanıt okuma hatası: {type(exc).__name__}") from exc

    if not raw_text:
        raise LLMClientError("Anthropic boş içerik döndürdü")

    return LLMCallResult(
        raw_text=raw_text,
        provider="anthropic",
        model_name=model,
        latency_ms=latency_ms,
        prompt_tokens=int(prompt_tokens) if prompt_tokens is not None else None,
        completion_tokens=int(completion_tokens) if completion_tokens is not None else None,
    )


async def call_openai_compatible(
    *,
    provider: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_sec: float = 20.0,
    json_mode: bool = True,
    max_tokens: int = 600,
) -> LLMCallResult:
    pid = provider.strip().lower()
    url = OPENAI_COMPAT_URLS.get(pid)
    if not url:
        raise LLMClientError(f"Desteklenmeyen OpenAI-uyumlu sağlayıcı: {pid}")
    label = PROVIDER_LABELS.get(pid, pid)

    is_oai_reasoning = _is_openai_reasoning_model(pid, model)
    omit_temp = _is_reasoning_no_temp_model(pid, model)

    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    if is_oai_reasoning:
        payload["max_completion_tokens"] = max(max_tokens, 1200)
    else:
        payload["max_tokens"] = max(max_tokens, 1200) if omit_temp else max_tokens

    if not omit_temp:
        payload["temperature"] = 0.2

    # OpenRouter and reasoning models may reject response_format=json_object
    if json_mode and not omit_temp and pid != "openrouter":
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    if pid == "openrouter":
        headers["X-Title"] = "QuantPaperTerminal"

    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=timeout_sec) as client:
            resp = await client.post(url, content=orjson.dumps(payload), headers=headers)
    except httpx.TimeoutException as exc:
        raise LLMClientError(f"{label} zaman aşımı ({timeout_sec:.0f}sn)") from exc
    except Exception as exc:
        raise LLMClientError(f"{label} bağlantı hatası: {type(exc).__name__}") from exc

    latency_ms = int((time.monotonic() - t0) * 1000)
    if resp.status_code != 200:
        raise LLMClientError(f"{label} HTTP {resp.status_code}")

    try:
        body = orjson.loads(resp.content)
        choices = body.get("choices") or []
        raw_text = (
            str(((choices[0].get("message") or {}).get("content")) or "").strip()
            if choices
            else ""
        )
        usage = body.get("usage") or {}
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
    except Exception as exc:
        raise LLMClientError(f"{label} yanıt okuma hatası: {type(exc).__name__}") from exc

    if not raw_text:
        raise LLMClientError(f"{label} boş içerik döndürdü")

    return LLMCallResult(
        raw_text=raw_text,
        provider=pid,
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
    return await call_openai_compatible(
        provider="openai",
        api_key=api_key,
        model=model,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        timeout_sec=timeout_sec,
    )


async def _dispatch_provider_call(
    *,
    provider: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_sec: float,
    json_mode: bool = True,
    max_tokens: int = 600,
) -> LLMCallResult:
    pid = (provider or "gemini").strip().lower()
    if pid == "gemini":
        return await call_gemini(
            api_key=api_key,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_sec=timeout_sec,
            json_mode=json_mode,
            max_output_tokens=max_tokens,
        )
    if pid == "anthropic":
        return await call_anthropic(
            api_key=api_key,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_sec=timeout_sec,
            max_tokens=max(max_tokens, 64),
        )
    if pid in OPENAI_COMPAT_URLS:
        return await call_openai_compatible(
            provider=pid,
            api_key=api_key,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_sec=timeout_sec,
            json_mode=json_mode,
            max_tokens=max_tokens,
        )
    raise LLMClientError(f"Desteklenmeyen LLM sağlayıcısı: {pid}")


async def request_llm_decision(
    *,
    settings: Settings,
    system_prompt: str,
    user_prompt: str,
    provider_override: str | None = None,
    model_override: str | None = None,
    api_key_override: str | None = None,
) -> tuple[AIDecisionResponse, LLMCallResult]:
    provider = (provider_override or settings.llm_provider or "gemini").strip().lower()
    if not is_supported_provider(provider):
        raise LLMClientError(f"Desteklenmeyen LLM sağlayıcısı: {provider}")

    api_key = (api_key_override if api_key_override is not None else settings.llm_api_key or "").strip()
    if not api_key:
        raise LLMClientError("LLM API anahtarı tanımlı değil")

    model = (model_override or settings.llm_model or "").strip() or get_default_model(provider)
    timeout_sec = max(2.0, float(settings.llm_timeout_sec))

    call_res = await _dispatch_provider_call(
        provider=provider,
        api_key=api_key,
        model=model,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        timeout_sec=timeout_sec,
        json_mode=True,
        max_tokens=600,
    )

    decision = parse_llm_decision(call_res.raw_text)
    return decision, call_res


async def test_llm_connection(
    *,
    provider: str,
    model: str,
    api_key: str,
    timeout_sec: float = 12.0,
) -> dict[str, Any]:
    pid = (provider or "gemini").strip().lower()
    eff_model = (model or "").strip() or get_default_model(pid)
    eff_key = (api_key or "").strip()

    if not is_supported_provider(pid):
        return {
            "ok": False,
            "provider": pid,
            "model": eff_model,
            "latency_ms": 0,
            "message": f"Desteklenmeyen sağlayıcı: {pid}",
        }

    if not eff_key:
        return {
            "ok": False,
            "provider": pid,
            "model": eff_model,
            "latency_ms": 0,
            "message": "API anahtarı tanımlı değil",
        }

    t0 = time.monotonic()
    try:
        call_res = await _dispatch_provider_call(
            provider=pid,
            api_key=eff_key,
            model=eff_model,
            system_prompt="You are a connectivity test endpoint. Reply with OK only.",
            user_prompt="Ping. Reply with OK.",
            timeout_sec=max(2.0, float(timeout_sec)),
            json_mode=False,
            max_tokens=32,
        )
        return {
            "ok": True,
            "provider": pid,
            "model": eff_model,
            "latency_ms": call_res.latency_ms,
            "message": f"Bağlantı başarılı ({PROVIDER_LABELS.get(pid, pid)} / {eff_model})",
        }
    except LLMClientError as exc:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        return {
            "ok": False,
            "provider": pid,
            "model": eff_model,
            "latency_ms": elapsed_ms,
            "message": _sanitize_error_message(str(exc), eff_key),
        }
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        return {
            "ok": False,
            "provider": pid,
            "model": eff_model,
            "latency_ms": elapsed_ms,
            "message": f"Beklenmeyen bağlantı hatası: {type(exc).__name__}",
        }

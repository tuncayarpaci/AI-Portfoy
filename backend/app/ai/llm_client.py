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

GEMINI_DEFAULT_MODEL = "gemini-flash-latest"
OPENAI_DEFAULT_MODEL = "gpt-4o-mini"
ANTHROPIC_DEFAULT_MODEL = "claude-sonnet-5-5"
DEEPSEEK_DEFAULT_MODEL = "deepseek-chat"
GROK_DEFAULT_MODEL = "grok-3-mini"
OPENROUTER_DEFAULT_MODEL = "qwen/qwen3-235b-a22b"

GEMINI_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
GEMINI_MODELS_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models?pageSize=100"
)
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_MODELS_URL = "https://api.anthropic.com/v1/models?limit=100"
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

OPENAI_COMPAT_MODELS_URLS: dict[str, str] = {
    "openai": "https://api.openai.com/v1/models",
    "deepseek": "https://api.deepseek.com/v1/models",
    "grok": "https://api.x.ai/v1/models",
    "openrouter": "https://openrouter.ai/api/v1/models",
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
                "id": "gemini-flash-latest",
                "label": "Gemini Flash (En Güncel)",
                "note_tr": "Otomatik en güncel hızlı Gemini Flash sürümü.",
            },
            {
                "id": "gemini-3.8-flash",
                "label": "Gemini 3.8 Flash",
                "note_tr": "Yüksek hızlı, gelişmiş finansal akıl yürütme.",
            },
            {
                "id": "gemini-2.5-flash",
                "label": "Gemini 2.5 Flash",
                "note_tr": "Kararlı ve ekonomik Flash modeli.",
            },
            {
                "id": "gemini-pro-latest",
                "label": "Gemini Pro (En Güncel)",
                "note_tr": "Derin çoklu varlık analizi.",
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
                "id": "claude-sonnet-5-5",
                "label": "Claude Sonnet 5.5",
                "note_tr": "Güçlü portföy muhakemesi ve yüksek talimat uyumu.",
            },
            {
                "id": "claude-haiku-5-5",
                "label": "Claude Haiku 5.5",
                "note_tr": "Çok hızlı ve düşük maliyetli karar turları.",
            },
            {
                "id": "claude-opus-5-5",
                "label": "Claude Opus 5.5",
                "note_tr": "En derin stratejik risk ve çoklu varlık muhakemesi.",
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

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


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
    max_output_tokens: int = 1500,
    temperature: float = 0.2,
) -> LLMCallResult:
    url = GEMINI_URL_TEMPLATE.format(model=model)
    gen_config: dict[str, Any] = {
        "temperature": temperature,
        "maxOutputTokens": max_output_tokens,
    }
    m_lower = model.lower()
    if "2.5" in m_lower or "flash-latest" in m_lower:
        gen_config["thinkingConfig"] = {"thinkingBudget": 0}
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
        raise LLMClientError(f"Gemini HTTP {resp.status_code}", status_code=resp.status_code)

    try:
        body = orjson.loads(resp.content)
        candidates = body.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        normal_text = "".join(
            str(p.get("text") or "")
            for p in parts
            if isinstance(p, dict) and p.get("thought") is not True
        ).strip()
        raw_text = normal_text or "".join(
            str(p.get("text") or "")
            for p in parts
            if isinstance(p, dict)
        ).strip()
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
    temperature: float = 0.2,
) -> LLMCallResult:
    payload: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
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
        raise LLMClientError(f"Anthropic HTTP {resp.status_code}", status_code=resp.status_code)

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
    max_tokens: int = 750,
    temperature: float = 0.2,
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
        payload["temperature"] = temperature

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
        raise LLMClientError(f"{label} HTTP {resp.status_code}", status_code=resp.status_code)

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
    max_tokens: int = 750,
    temperature: float = 0.2,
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
            temperature=temperature,
        )
    if pid == "anthropic":
        return await call_anthropic(
            api_key=api_key,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_sec=timeout_sec,
            max_tokens=max(max_tokens, 64),
            temperature=temperature,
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
            temperature=temperature,
        )
    raise LLMClientError(f"Desteklenmeyen LLM sağlayıcısı: {pid}")


async def request_llm_text(
    *,
    settings: Settings,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 750,
    temperature: float = 0.25,
    timeout_sec: float | None = None,
    provider_override: str | None = None,
    model_override: str | None = None,
    api_key_override: str | None = None,
) -> LLMCallResult:
    """Request a plain-text Turkish analysis from the configured LLM provider."""
    provider = (provider_override or settings.llm_provider or "gemini").strip().lower()
    if not is_supported_provider(provider):
        raise LLMClientError(f"Desteklenmeyen LLM sağlayıcısı: {provider}")

    api_key = (api_key_override if api_key_override is not None else settings.llm_api_key or "").strip()
    if not api_key:
        raise LLMClientError("LLM API anahtarı tanımlı değil")

    model = (model_override or settings.llm_model or "").strip() or get_default_model(provider)
    eff_timeout = min(20.0, max(2.0, float(timeout_sec if timeout_sec is not None else settings.llm_timeout_sec)))

    return await _dispatch_provider_call(
        provider=provider,
        api_key=api_key,
        model=model,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        timeout_sec=eff_timeout,
        json_mode=False,
        max_tokens=max_tokens,
        temperature=temperature,
    )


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
        max_tokens=1500 if provider == "gemini" else 750,
    )

    decision = parse_llm_decision(call_res.raw_text)
    return decision, call_res


_GEMINI_EXCLUDE_TOKENS = (
    "tts",
    "image",
    "embedding",
    "imagen",
    "veo",
    "aqa",
    "lyria",
    "nano-banana",
    "transcribe",
    "antigravity",
    "deep-research",
    "robotics",
    "computer",
    "audio",
    "gemma",
)
_OPENAI_COMPAT_EXCLUDE_TOKENS = (
    "embedding",
    "whisper",
    "tts",
    "dall-e",
    "moderation",
    "audio",
    "realtime",
    "transcribe",
    "image",
    "sora",
    "davinci",
    "babbage",
    "curie",
    "ada",
)
_VERSION_RE = re.compile(r"(\d+)(?:\.(\d+))?")


def _gemini_model_sort_key(item: dict[str, str]) -> tuple[int, int, int, int, str]:
    mid = item["id"].lower()
    is_gemini = 1 if mid.startswith("gemini") else 0
    m = _VERSION_RE.search(mid)
    major = int(m.group(1)) if m else 0
    minor = int(m.group(2) or 0) if m else 0
    is_stable = 0 if any(tok in mid for tok in ("exp", "preview", "experimental")) else 1
    return (-is_gemini, -major, -minor, -is_stable, mid)


async def fetch_live_models(
    provider: str,
    api_key: str,
    timeout_sec: float = 12.0,
) -> list[dict[str, str]]:
    pid = (provider or "gemini").strip().lower()
    if not is_supported_provider(pid):
        raise LLMClientError(f"Desteklenmeyen LLM sağlayıcısı: {pid}")

    eff_key = (api_key or "").strip()
    if not eff_key:
        raise LLMClientError("LLM API anahtarı tanımlı değil")

    timeout = max(2.0, float(timeout_sec))
    label = PROVIDER_LABELS.get(pid, pid)

    if pid == "gemini":
        url = GEMINI_MODELS_URL
        headers = {"x-goog-api-key": eff_key}
    elif pid == "anthropic":
        url = ANTHROPIC_MODELS_URL
        headers = {
            "x-api-key": eff_key,
            "anthropic-version": ANTHROPIC_VERSION,
        }
    else:
        url = OPENAI_COMPAT_MODELS_URLS[pid]
        headers = {"Authorization": f"Bearer {eff_key}"}
        if pid == "openrouter":
            headers["X-Title"] = "QuantPaperTerminal"

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url, headers=headers)
    except httpx.TimeoutException as exc:
        raise LLMClientError(f"{label} model listesi zaman aşımı ({timeout:.0f}sn)") from exc
    except Exception as exc:
        msg = _sanitize_error_message(f"{label} model listesi bağlantı hatası: {type(exc).__name__}", eff_key)
        raise LLMClientError(msg) from exc

    if resp.status_code != 200:
        raise LLMClientError(
            _sanitize_error_message(f"{label} model listesi HTTP {resp.status_code}", eff_key),
            status_code=resp.status_code,
        )

    try:
        body = orjson.loads(resp.content)
    except Exception as exc:
        raise LLMClientError(f"{label} model listesi yanıt okuma hatası: {type(exc).__name__}") from exc

    if not isinstance(body, dict):
        raise LLMClientError(f"{label} model listesi geçersiz yanıt döndürdü")

    models: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    if pid == "gemini":
        raw_items = body.get("models") or []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            methods = item.get("supportedGenerationMethods") or []
            if "generateContent" not in methods:
                continue
            raw_name = str(item.get("name") or "").strip()
            model_id = raw_name[7:] if raw_name.startswith("models/") else raw_name
            if not model_id or model_id in seen_ids:
                continue
            lower_id = model_id.lower()
            if any(tok in lower_id for tok in _GEMINI_EXCLUDE_TOKENS):
                continue
            seen_ids.add(model_id)
            display = str(item.get("displayName") or model_id).strip() or model_id
            models.append(
                {
                    "id": model_id,
                    "label": display,
                    "note_tr": "Google Gemini canlı model",
                }
            )
        models.sort(key=_gemini_model_sort_key)
        return models[:60]

    if pid == "anthropic":
        raw_items = body.get("data") or []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            model_id = str(item.get("id") or "").strip()
            if not model_id or model_id in seen_ids:
                continue
            seen_ids.add(model_id)
            display = str(item.get("display_name") or model_id).strip() or model_id
            models.append(
                {
                    "id": model_id,
                    "label": display,
                    "note_tr": "Anthropic canlı model",
                }
            )
        return models[:60]

    # OpenAI-compatible (openai, deepseek, grok, openrouter)
    raw_items = body.get("data") or []
    sortable: list[tuple[int, str, dict[str, str]]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id") or "").strip()
        if not model_id or model_id in seen_ids:
            continue
        lower_id = model_id.lower()
        if any(tok in lower_id for tok in _OPENAI_COMPAT_EXCLUDE_TOKENS):
            continue
        if pid == "openai" and not lower_id.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-")):
            continue
        seen_ids.add(model_id)
        display = str(item.get("name") or model_id).strip() or model_id
        created_val = item.get("created")
        try:
            created_ts = int(created_val) if created_val is not None else 0
        except (TypeError, ValueError):
            created_ts = 0
        sortable.append(
            (
                -created_ts,
                lower_id,
                {
                    "id": model_id,
                    "label": display,
                    "note_tr": f"{label} canlı model",
                },
            )
        )
    sortable.sort(key=lambda t: (t[0], t[1]))
    return [entry for _, _, entry in sortable[:60]]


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
            max_tokens=256 if pid == "gemini" else 32,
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
        is_not_found = exc.status_code == 404 or "HTTP 404" in str(exc)
        if is_not_found:
            available_models: list[dict[str, str]] = []
            try:
                live_models = await fetch_live_models(
                    provider=pid,
                    api_key=eff_key,
                    timeout_sec=max(2.0, float(timeout_sec)),
                )
                available_models = live_models[:10]
            except Exception:
                available_models = []
            if available_models:
                return {
                    "ok": False,
                    "provider": pid,
                    "model": eff_model,
                    "latency_ms": elapsed_ms,
                    "message": (
                        "Seçili model bulunamadı (404). Anahtarınızla çalışan güncel modeller getirildi "
                        "— listeden birini seçip tekrar deneyin."
                    ),
                    "available_models": available_models,
                }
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

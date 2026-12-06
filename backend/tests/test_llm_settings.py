from __future__ import annotations

import base64
import sqlite3
from pathlib import Path
from typing import Any

import httpx
import orjson
import pytest

from app.ai.crypto import CryptoError, decrypt_secret, encrypt_secret, mask_api_key
from app.ai.llm_client import (
    ANTHROPIC_URL,
    ANTHROPIC_VERSION,
    DEEPSEEK_URL,
    GROK_URL,
    OPENAI_URL,
    OPENROUTER_URL,
    request_llm_decision,
)
from app.config import Settings
from app.db.database import Database


@pytest.mark.asyncio
async def test_migration_004_creates_singleton_and_expands_engine_mode(app_client) -> None:
    _, app = app_client
    db: Database = app.state.db

    row = await db.fetchone("SELECT * FROM ai_llm_settings WHERE id = 1")
    assert row is not None
    assert row["provider"] == "gemini"
    assert row["model"] == "gemini-2.5-flash"
    assert row["api_key_enc"] is None
    assert row["api_key_hint"] is None

    # Singleton CHECK (id = 1) rejects id = 2
    with pytest.raises(sqlite3.IntegrityError):
        async with db.transaction() as conn:
            await conn.execute(
                "INSERT INTO ai_llm_settings (id, provider, model, updated_at) VALUES (2, 'openai', 'gpt-4o', '2026-01-01T00:00:00Z')"
            )

    # Invalid provider rejected by CHECK
    with pytest.raises(sqlite3.IntegrityError):
        async with db.transaction() as conn:
            await conn.execute("UPDATE ai_llm_settings SET provider = 'invalid_llm' WHERE id = 1")

    # Expanded engine_mode CHECK accepts all 6 LLM provider modes + quant modes
    for mode in (
        "LLM",
        "LLM_GEMINI",
        "LLM_OPENAI",
        "LLM_ANTHROPIC",
        "LLM_DEEPSEEK",
        "LLM_GROK",
        "LLM_OPENROUTER",
        "QUANT_BUILTIN",
        "QUANT_FALLBACK",
    ):
        async with db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO ai_decision_logs (
                    portfolio_id, engine_mode, provider, model_name, risk_profile,
                    market_regime, summary_tr, actions_json, executed_json, rejected_json,
                    equity_before_usd, equity_after_usd, latency_ms, created_at
                ) VALUES ('AI', ?, 'test', 'test-model', 'BALANCED', 'NEUTRAL', 'test', '[]', '[]', '[]', 1000.0, 1000.0, 10, '2026-01-01T00:00:00Z')
                """,
                (mode,),
            )

    with pytest.raises(sqlite3.IntegrityError):
        async with db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO ai_decision_logs (
                    portfolio_id, engine_mode, provider, model_name, risk_profile,
                    market_regime, summary_tr, actions_json, executed_json, rejected_json,
                    equity_before_usd, equity_after_usd, latency_ms, created_at
                ) VALUES ('AI', 'LLM_UNKNOWN', 'test', 'test-model', 'BALANCED', 'NEUTRAL', 'test', '[]', '[]', '[]', 1000.0, 1000.0, 10, '2026-01-01T00:00:00Z')
                """
            )

    fk = await db.fetchall("PRAGMA foreign_key_check;")
    assert fk == []


def test_crypto_encrypt_decrypt_tamper_and_mask(tmp_path: Path) -> None:
    db_file = str(tmp_path / "crypto_test.db")
    secret = "sk-ant-api03-super-secret-value-9876"

    # File-based key generation alongside DB
    enc1 = encrypt_secret(secret, database_path=db_file, env_key="")
    enc2 = encrypt_secret(secret, database_path=db_file, env_key="")
    assert enc1.startswith("v1:")
    assert enc2.startswith("v1:")
    assert enc1 != enc2  # random salt & nonce
    assert secret not in enc1
    assert (tmp_path / ".llm_secret.key").exists()
    assert decrypt_secret(enc1, database_path=db_file, env_key="") == secret
    assert decrypt_secret(enc2, database_path=db_file, env_key="") == secret

    # Env-key override
    enc_env = encrypt_secret(secret, env_key="master-passphrase-for-test")
    assert decrypt_secret(enc_env, env_key="master-passphrase-for-test") == secret
    with pytest.raises(CryptoError):
        decrypt_secret(enc_env, env_key="wrong-passphrase")

    # Tamper detection (flip a bit in ciphertext)
    raw = bytearray(base64.urlsafe_b64decode(enc1[3:].encode("ascii")))
    raw[-1] ^= 0x01
    tampered = "v1:" + base64.urlsafe_b64encode(bytes(raw)).decode("ascii")
    with pytest.raises(CryptoError):
        decrypt_secret(tampered, database_path=db_file, env_key="")

    # Invalid prefix / short payload
    with pytest.raises(CryptoError):
        decrypt_secret("v2:abc", database_path=db_file, env_key="")

    # Masking
    assert mask_api_key("sk-ant-api03-9876") == "••••9876"
    assert mask_api_key("abcd") == "••••abcd"
    assert mask_api_key("abc") == "••••"
    assert mask_api_key("") == "••••"


@pytest.mark.asyncio
async def test_llm_settings_crud_key_protection_and_clear(app_client) -> None:
    client, app = app_client
    db: Database = app.state.db

    # 1. Initial GET: no key, 6 supported providers
    r0 = await client.get("/api/ai/llm-settings")
    assert r0.status_code == 200
    d0 = r0.json()
    assert d0["provider"] == "gemini"
    assert d0["model"] == "gemini-2.5-flash"
    assert d0["has_api_key"] is False
    assert d0["api_key_hint"] is None
    assert d0["source"] == "none"
    assert {p["id"] for p in d0["providers"]} == {
        "gemini",
        "openai",
        "anthropic",
        "deepseek",
        "grok",
        "openrouter",
    }

    # 2. PUT with provider + model + API key
    raw_secret = "sk-ant-secret-key-never-return-9876"
    r1 = await client.put(
        "/api/ai/llm-settings",
        json={
            "provider": "anthropic",
            "model": "claude-sonnet-4-20250514",
            "api_key": raw_secret,
        },
    )
    assert r1.status_code == 200
    assert raw_secret not in r1.text
    d1 = r1.json()
    assert d1["provider"] == "anthropic"
    assert d1["model"] == "claude-sonnet-4-20250514"
    assert d1["has_api_key"] is True
    assert d1["api_key_hint"] == "••••9876"
    assert d1["source"] == "db"
    assert "api_key" not in d1

    # DB stores encrypted token only
    db_row = await db.fetchone("SELECT * FROM ai_llm_settings WHERE id = 1")
    assert db_row is not None
    assert str(db_row["api_key_enc"]).startswith("v1:")
    assert raw_secret not in str(db_row["api_key_enc"])

    # GET /api/ai/llm-settings & GET /api/ai/config never return raw key
    r_get = await client.get("/api/ai/llm-settings")
    assert r_get.status_code == 200
    assert raw_secret not in r_get.text
    assert "api_key" not in r_get.json()

    r_cfg = await client.get("/api/ai/config")
    assert r_cfg.status_code == 200
    assert raw_secret not in r_cfg.text
    cfg = r_cfg.json()
    assert cfg["llm_provider"] == "anthropic"
    assert cfg["llm_model"] == "claude-sonnet-4-20250514"
    assert cfg["engine_mode_configured"] == "LLM_ANTHROPIC"
    assert cfg["has_api_key"] is True
    assert cfg["api_key_hint"] == "••••9876"

    # 3. Update only model (api_key omitted or empty) -> existing encrypted key preserved
    r2 = await client.put(
        "/api/ai/llm-settings",
        json={
            "provider": "anthropic",
            "model": "claude-3-5-haiku-20241022",
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["model"] == "claude-3-5-haiku-20241022"
    assert d2["has_api_key"] is True
    assert d2["api_key_hint"] == "••••9876"
    assert d2["source"] == "db"

    r2_empty = await client.put(
        "/api/ai/llm-settings",
        json={
            "provider": "anthropic",
            "model": "claude-sonnet-4-20250514",
            "api_key": "   ",
        },
    )
    assert r2_empty.status_code == 200
    assert r2_empty.json()["has_api_key"] is True
    assert r2_empty.json()["api_key_hint"] == "••••9876"

    # 4. clear_api_key=True deletes key from DB
    r3 = await client.put(
        "/api/ai/llm-settings",
        json={
            "provider": "gemini",
            "model": "gemini-2.5-flash",
            "clear_api_key": True,
        },
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["has_api_key"] is False
    assert d3["api_key_hint"] is None
    assert d3["source"] == "none"

    # 5. Env fallback works when DB has no key
    app.state.settings.llm_api_key = "env-secret-key-4321"
    app.state.settings.llm_provider = "deepseek"
    r_env = await client.get("/api/ai/llm-settings")
    assert r_env.status_code == 200
    assert "env-secret-key-4321" not in r_env.text
    d_env = r_env.json()
    assert d_env["source"] == "env"
    assert d_env["has_api_key"] is True
    assert d_env["api_key_hint"] == "••••4321"
    assert d_env["provider"] == "deepseek"


@pytest.mark.asyncio
async def test_multi_provider_llm_calls_and_reasoning_compat(monkeypatch) -> None:
    captured: list[dict[str, Any]] = []
    valid_decision_json = orjson.dumps(
        {
            "summary_tr": "Piyasa dengeli, mevcut pozisyonlar korunuyor.",
            "market_regime": "NEUTRAL",
            "actions": [
                {
                    "action_type": "HOLD",
                    "symbol": "CASH",
                    "currency": "USD",
                    "amount_usd": 0.0,
                    "reason_tr": "Bekle-gör stratejisi.",
                }
            ],
        }
    ).decode("utf-8")

    async def fake_post(self, url: str, *, content: bytes, headers: dict[str, str]):
        body = orjson.loads(content)
        captured.append({"url": url, "headers": dict(headers), "body": body})
        if url == ANTHROPIC_URL:
            resp_payload = {
                "content": [{"type": "text", "text": valid_decision_json}],
                "usage": {"input_tokens": 111, "output_tokens": 44},
            }
        else:
            resp_payload = {
                "choices": [{"message": {"content": valid_decision_json}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 55},
            }
        return httpx.Response(200, content=orjson.dumps(resp_payload))

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    # 1. Anthropic
    dec, res = await request_llm_decision(
        settings=Settings(llm_provider="anthropic", llm_model="claude-sonnet-4-20250514", llm_api_key="ant-key-1"),
        system_prompt="SYS",
        user_prompt="USR",
    )
    assert dec.market_regime == "NEUTRAL"
    assert res.provider == "anthropic"
    assert res.prompt_tokens == 111 and res.completion_tokens == 44
    c_ant = captured[-1]
    assert c_ant["url"] == ANTHROPIC_URL
    assert c_ant["headers"]["x-api-key"] == "ant-key-1"
    assert c_ant["headers"]["anthropic-version"] == ANTHROPIC_VERSION
    assert c_ant["body"]["system"] == "SYS"

    # 2. DeepSeek Reasoner (no temperature / no response_format)
    _, res_ds = await request_llm_decision(
        settings=Settings(llm_provider="deepseek", llm_model="deepseek-reasoner", llm_api_key="ds-key-2"),
        system_prompt="SYS",
        user_prompt="USR",
    )
    assert res_ds.provider == "deepseek"
    c_ds = captured[-1]
    assert c_ds["url"] == DEEPSEEK_URL
    assert "temperature" not in c_ds["body"]
    assert "response_format" not in c_ds["body"]

    # 3. OpenAI o3-mini (max_completion_tokens, no temperature, no max_tokens)
    _, res_o3 = await request_llm_decision(
        settings=Settings(llm_provider="openai", llm_model="o3-mini", llm_api_key="oai-key-3"),
        system_prompt="SYS",
        user_prompt="USR",
    )
    assert res_o3.provider == "openai"
    c_o3 = captured[-1]
    assert c_o3["url"] == OPENAI_URL
    assert "max_completion_tokens" in c_o3["body"]
    assert "max_tokens" not in c_o3["body"]
    assert "temperature" not in c_o3["body"]

    # 4. xAI Grok
    _, res_grok = await request_llm_decision(
        settings=Settings(llm_provider="grok", llm_model="grok-3-mini", llm_api_key="grok-key-4"),
        system_prompt="SYS",
        user_prompt="USR",
    )
    assert res_grok.provider == "grok"
    assert captured[-1]["url"] == GROK_URL

    # 5. OpenRouter (no response_format, X-Title present)
    _, res_or = await request_llm_decision(
        settings=Settings(llm_provider="openrouter", llm_model="qwen/qwen3-235b-a22b", llm_api_key="or-key-5"),
        system_prompt="SYS",
        user_prompt="USR",
    )
    assert res_or.provider == "openrouter"
    c_or = captured[-1]
    assert c_or["url"] == OPENROUTER_URL
    assert c_or["headers"].get("X-Title") == "QuantPaperTerminal"
    assert "response_format" not in c_or["body"]


@pytest.mark.asyncio
async def test_llm_test_endpoint_success_failure_and_no_key_leak(app_client, monkeypatch) -> None:
    client, _ = app_client
    orig_post = httpx.AsyncClient.post

    # 1. No key configured -> ok=False
    r_none = await client.post("/api/ai/llm-test", json={})
    assert r_none.status_code == 200
    assert r_none.json()["ok"] is False

    # 2. Inline key with mocked 200 OK
    async def fake_post_ok(self, url: str, *args: Any, **kwargs: Any):
        if not str(url).startswith("https://"):
            return await orig_post(self, url, *args, **kwargs)
        return httpx.Response(
            200,
            content=orjson.dumps({"choices": [{"message": {"content": "OK"}}]}),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post_ok)
    test_secret = "sk-grok-inline-secret-5555"
    r_ok = await client.post(
        "/api/ai/llm-test",
        json={"provider": "grok", "model": "grok-3-mini", "api_key": test_secret},
    )
    assert r_ok.status_code == 200
    assert test_secret not in r_ok.text
    d_ok = r_ok.json()
    assert d_ok["ok"] is True
    assert d_ok["provider"] == "grok"
    assert d_ok["model"] == "grok-3-mini"
    assert d_ok["latency_ms"] >= 0

    # 3. Save key to DB, then call /api/ai/llm-test with empty body -> uses decrypted DB key
    saved_secret = "sk-deepseek-saved-7777"
    r_save = await client.put(
        "/api/ai/llm-settings",
        json={"provider": "deepseek", "model": "deepseek-chat", "api_key": saved_secret},
    )
    assert r_save.status_code == 200

    seen_auth: list[str] = []

    async def fake_post_capture(self, url: str, *args: Any, **kwargs: Any):
        if not str(url).startswith("https://"):
            return await orig_post(self, url, *args, **kwargs)
        headers = kwargs.get("headers") or {}
        seen_auth.append(headers.get("Authorization", ""))
        return httpx.Response(
            200,
            content=orjson.dumps({"choices": [{"message": {"content": "OK"}}]}),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post_capture)
    r_saved_test = await client.post("/api/ai/llm-test", json={})
    assert r_saved_test.status_code == 200
    assert r_saved_test.json()["ok"] is True
    assert seen_auth[-1] == f"Bearer {saved_secret}"
    assert saved_secret not in r_saved_test.text

    # 4. Upstream 401 failure -> ok=False and secret never leaked
    async def fake_post_401(self, url: str, *args: Any, **kwargs: Any):
        if not str(url).startswith("https://"):
            return await orig_post(self, url, *args, **kwargs)
        return httpx.Response(401, content=b'{"error": "invalid api key"}')

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post_401)
    r_fail = await client.post(
        "/api/ai/llm-test",
        json={"provider": "openai", "model": "gpt-4o-mini", "api_key": "sk-never-leak-9999"},
    )
    assert r_fail.status_code == 200
    assert "sk-never-leak-9999" not in r_fail.text
    d_fail = r_fail.json()
    assert d_fail["ok"] is False
    assert "401" in d_fail["message"]

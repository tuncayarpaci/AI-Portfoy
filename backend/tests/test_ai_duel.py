from __future__ import annotations

import math
import time

import pytest

from app.ai.guardrails import validate_and_sanitize_decision
from app.ai.llm_client import LLMClientError
from app.ai.schemas import AIAction, AIDecisionResponse, LLMCallResult
from app.db.database import Database
from app.market.yahoo_feed import StockQuote


@pytest.mark.asyncio
async def test_migration_002_seeds_23_symbols_and_dual_portfolios(app_client) -> None:
    client, app = app_client
    db: Database = app.state.db

    portfolios = await db.fetchall("SELECT * FROM portfolios ORDER BY id")
    assert {p["id"] for p in portfolios} == {"USER", "AI"}
    for p in portfolios:
        assert p["cash_usd"] == 1000.0
        assert p["initial_balance_usd"] == 1000.0

    wl = await db.fetchall("SELECT symbol, asset_type, data_source FROM watchlist_symbols")
    assert len(wl) == 43
    by_sym = {r["symbol"]: r for r in wl}
    assert by_sym["KCHOL.IS"]["asset_type"] == "BIST_STOCK"
    assert by_sym["AKBNK.IS"]["data_source"] == "YAHOO"
    assert by_sym["EWG"]["asset_type"] == "WORLD_STOCK"
    assert by_sym["SLV"]["asset_type"] == "COMMODITY"
    assert by_sym["USO"]["asset_type"] == "COMMODITY"
    assert by_sym["XAUUSD"]["data_source"] == "BINANCE"
    assert by_sym["BTCUSDT"]["asset_type"] == "CRYPTO_SPOT"
    assert by_sym["BTCUSDT"]["data_source"] == "BINANCE"

    ia = await db.fetchall("SELECT portfolio_id, currency FROM interest_accounts")
    assert len(ia) == 4
    assert {(r["portfolio_id"], r["currency"]) for r in ia} == {
        ("USER", "USD"),
        ("USER", "TRY"),
        ("AI", "USD"),
        ("AI", "TRY"),
    }

    fk = await db.fetchall("PRAGMA foreign_key_check;")
    assert fk == []

    # /api/spot/quotes returns all 43 assets with required fields
    quotes = (await client.get("/api/spot/quotes")).json()
    assert len(quotes["assets"]) == 43
    assert len(quotes["crypto"]) == 4
    btc = next(a for a in quotes["assets"] if a["symbol"] == "BTCUSDT")
    assert btc["asset_type"] == "CRYPTO_SPOT"
    assert btc["price_usd"] == 100000.0
    assert btc["source"] == "Binance 7/24"
    assert btc["is_stale"] is False


@pytest.mark.asyncio
async def test_user_and_ai_portfolio_isolation(app_client) -> None:
    client, app = app_client

    # USER buys $200 of BTCUSDT and deposits $100 into USD vault
    r_user_buy = await client.post(
        "/api/spot/order",
        json={"symbol": "BTCUSDT", "action": "BUY", "amount_usd": 200.0},
    )
    assert r_user_buy.status_code == 201
    assert r_user_buy.json()["asset_type"] == "CRYPTO_SPOT"
    assert math.isclose(r_user_buy.json()["cash_after_usd"], 800.0, abs_tol=0.01)

    r_user_dep = await client.post(
        "/api/interest/deposit",
        json={"currency": "USD", "amount_usd": 100.0},
    )
    assert r_user_dep.status_code == 200
    assert math.isclose(r_user_dep.json()["cash_after_usd"], 700.0, abs_tol=0.01)

    # AI portfolio must be completely untouched ($1000 cash, 0 positions, 0 trades)
    ai_summary = (await client.get("/api/portfolio/summary?portfolio_id=AI")).json()
    assert ai_summary["portfolio_id"] == "AI"
    assert ai_summary["cash_usd"] == 1000.0
    assert ai_summary["equity_usd"] == 1000.0
    assert ai_summary["crypto_spot_usd"] == 0.0
    assert (await client.get("/api/positions?portfolio_id=AI")).json()["positions"] == []
    assert (await client.get("/api/trades?portfolio_id=AI")).json()["total"] == 0
    ai_interest = (await client.get("/api/interest/accounts?portfolio_id=AI")).json()
    assert all(a["total_usd"] == 0.0 for a in ai_interest["accounts"])

    # Execute spot buy directly on AI portfolio -> USER cash stays $700
    ai_buy = await app.state.spot_service.execute_order(
        symbol="ETHUSDT",
        action="BUY",
        amount_usd=250.0,
        portfolio_id="AI",
    )
    assert ai_buy["portfolio_id"] == "AI"
    assert math.isclose(ai_buy["cash_after_usd"], 750.0, abs_tol=0.01)

    user_summary = (await client.get("/api/portfolio/summary?portfolio_id=USER")).json()
    assert math.isclose(user_summary["cash_usd"], 700.0, abs_tol=0.01)
    assert math.isclose(user_summary["crypto_spot_usd"], 199.8, abs_tol=0.5)
    settings_row = await app.state.db.get_settings()
    assert math.isclose(float(settings_row["cash_usd"]), 700.0, abs_tol=0.01)

    # Reset only AI -> USER stays intact
    reset_ai = await client.post(
        "/api/portfolio/reset",
        json={"initial_balance_usd": 1000.0, "confirm": True, "scope": "AI"},
    )
    assert reset_ai.status_code == 200
    assert (await client.get("/api/portfolio/summary?portfolio_id=AI")).json()["cash_usd"] == 1000.0
    assert math.isclose(
        (await client.get("/api/portfolio/summary?portfolio_id=USER")).json()["cash_usd"],
        700.0,
        abs_tol=0.01,
    )


@pytest.mark.asyncio
async def test_crypto_world_etf_and_commodity_trading_and_yahoo_type_preservation(app_client) -> None:
    client, app = app_client
    yahoo = app.state.yahoo_feed

    # Seed WORLD_STOCK (EWG) and COMMODITY (SLV) quotes
    yahoo.set_quote(
        StockQuote(
            symbol="EWG",
            asset_type="WORLD_STOCK",
            display_name="iShares MSCI Germany ETF",
            currency="USD",
            price_local=32.0,
            prev_close=31.0,
            change_pct=3.23,
            sparkline=[31.0, 31.5, 32.0],
            market_closed=False,
            is_stale=False,
            fetched_at_mono=time.monotonic(),
        )
    )
    yahoo.set_quote(
        StockQuote(
            symbol="SLV",
            asset_type="COMMODITY",
            display_name="iShares Silver Trust",
            currency="USD",
            price_local=28.0,
            prev_close=27.5,
            change_pct=1.82,
            sparkline=[27.5, 27.8, 28.0],
            market_closed=False,
            is_stale=False,
            fetched_at_mono=time.monotonic(),
        )
    )

    # Buy EWG, SLV, SOLUSDT
    r_ewg = await client.post("/api/spot/order", json={"symbol": "EWG", "action": "BUY", "amount_usd": 100.0})
    assert r_ewg.status_code == 201
    assert r_ewg.json()["asset_type"] == "WORLD_STOCK"

    r_slv = await client.post("/api/spot/order", json={"symbol": "SLV", "action": "BUY", "amount_usd": 100.0})
    assert r_slv.status_code == 201
    assert r_slv.json()["asset_type"] == "COMMODITY"

    r_sol = await client.post("/api/spot/order", json={"symbol": "SOLUSDT", "action": "BUY", "amount_usd": 100.0})
    assert r_sol.status_code == 201
    assert r_sol.json()["asset_type"] == "CRYPTO_SPOT"

    summary = (await client.get("/api/portfolio/summary")).json()
    assert summary["crypto_spot_usd"] > 99.0
    assert summary["commodities_usd"] > 99.0
    assert summary["stocks_world_usd"] > 99.0
    alloc_keys = {seg["key"] for seg in summary["allocation"]}
    assert {"crypto_spot", "commodities", "stocks_world"}.issubset(alloc_keys)

    # Yahoo parse_chart_payload preserves asset_type_override (COMMODITY)
    sample = {
        "chart": {
            "result": [
                {
                    "meta": {
                        "regularMarketPrice": 29.0,
                        "chartPreviousClose": 28.0,
                        "currency": "USD",
                        "shortName": "iShares Silver Trust",
                        "marketState": "REGULAR",
                    },
                    "indicators": {"quote": [{"close": [28.0, 29.0]}]},
                }
            ]
        }
    }
    parsed = yahoo.parse_chart_payload("SLV", sample, asset_type_override="COMMODITY")
    assert parsed is not None
    assert parsed.asset_type == "COMMODITY"


@pytest.mark.asyncio
async def test_hybrid_ai_quant_turn_logs_and_guardrails(app_client) -> None:
    client, app = app_client

    # Configure AI profile to AGGRESSIVE
    cfg_put = await client.put(
        "/api/ai/config",
        json={"ai_enabled": True, "ai_risk_profile": "AGGRESSIVE", "ai_schedule_minutes": 30},
    )
    assert cfg_put.status_code == 200
    assert cfg_put.json()["ai_risk_profile"] == "AGGRESSIVE"
    assert cfg_put.json()["ai_schedule_minutes"] == 30

    # Trigger AI turn (no LLM_API_KEY -> QUANT_BUILTIN / quant-rules-v1)
    run_resp = await client.post("/api/ai/run")
    assert run_resp.status_code == 200
    turn = run_resp.json()
    assert turn["engine_mode"] == "QUANT_BUILTIN"
    assert turn["model_name"] == "quant-rules-v1"
    assert turn["risk_profile"] == "AGGRESSIVE"
    assert len(turn["actions"]) >= 1
    assert len(turn["executed"]) >= 1
    assert turn["summary_tr"]

    # AI portfolio cash should have decreased and positions/vaults opened
    ai_sum = (await client.get("/api/portfolio/summary?portfolio_id=AI")).json()
    assert ai_sum["cash_usd"] < 1000.0
    assert ai_sum["equity_usd"] > 990.0

    # Decisions log persisted
    dec_resp = await client.get("/api/ai/decisions?limit=10")
    assert dec_resp.status_code == 200
    assert dec_resp.json()["count"] >= 1
    assert dec_resp.json()["decisions"][0]["id"] == turn["decision_id"]

    # Lock test -> 429 AI_BUSY
    await app.state.ai_manager._lock.acquire()
    try:
        busy = await client.post("/api/ai/run")
        assert busy.status_code == 429
        assert busy.json()["code"] == "AI_BUSY"
    finally:
        app.state.ai_manager._lock.release()

    # Guardrail unit test: hallucinated symbol rejected, risk cap clamped, XSS stripped, unheld sell rejected
    raw = AIDecisionResponse(
        summary_tr="<script>alert(1)</script>Piyasa değerlendirmesi tamamlandı.",
        market_regime="RISK_ON",
        actions=[
            AIAction(
                action_type="SPOT_BUY",
                symbol="FAKECOIN",
                currency="USD",
                amount_usd=100.0,
                reason_tr="Uydurma coin",
            ),
            AIAction(
                action_type="SPOT_BUY",
                symbol="BTCUSDT",
                currency="USD",
                amount_usd=600.0,  # > 30% of $1000 -> clamped to $300
                reason_tr="<b>BTC</b> güçlü momentum",
            ),
            AIAction(
                action_type="SPOT_SELL",
                symbol="AAPL",
                currency="USD",
                amount_usd=100.0,  # Not held -> rejected
                reason_tr="Elde olmayan hisse satışı",
            ),
        ],
    )
    sanitized = validate_and_sanitize_decision(
        raw,
        risk_profile="BALANCED",
        total_equity_usd=1000.0,
        cash_usd=1000.0,
        allowed_symbols={
            "BTCUSDT": {"symbol": "BTCUSDT", "currency": "USD", "price_usd": 100000.0},
            "AAPL": {"symbol": "AAPL", "currency": "USD", "price_usd": 200.0},
        },
        positions_by_symbol={},
        vault_usd_by_currency={"USD": 0.0, "TRY": 0.0},
    )
    assert "<script>" not in sanitized.decision.summary_tr
    assert len(sanitized.decision.actions) == 1
    btc_act = sanitized.decision.actions[0]
    assert btc_act.symbol == "BTCUSDT"
    assert btc_act.amount_usd == 300.0
    assert "<b>" not in btc_act.reason_tr
    assert "Risk tavanına göre tutar sınırlandı" in btc_act.reason_tr
    assert len(sanitized.rejected_actions) == 2


@pytest.mark.asyncio
async def test_llm_mock_json_and_fallback_resilience(app_client, monkeypatch) -> None:
    client, app = app_client
    from app.ai import manager as ai_manager_mod

    # Enable LLM key in settings for this test (mocked, no external HTTP)
    app.state.settings.llm_api_key = "test-mock-key-never-logged"
    app.state.settings.llm_provider = "gemini"

    # 1. Valid mocked LLM response
    async def mock_llm_ok(*, settings, system_prompt, user_prompt):
        dec = AIDecisionResponse(
            summary_tr="DENGELI profil için Bitcoin ve Altın ağırlığı kademeli artırıldı.",
            market_regime="RISK_ON",
            actions=[
                AIAction(
                    action_type="SPOT_BUY",
                    symbol="BTCUSDT",
                    currency="USD",
                    amount_usd=150.0,
                    reason_tr="BTC pozitif momentumla portföye eklendi.",
                ),
                AIAction(
                    action_type="INTEREST_DEPOSIT",
                    symbol="VAULT_USD",
                    currency="USD",
                    amount_usd=100.0,
                    reason_tr="Boş nakit USD faiz kasasında değerlendirildi.",
                ),
            ],
        )
        call_res = LLMCallResult(
            raw_text="{}",
            provider="gemini",
            model_name="gemini-2.5-flash",
            latency_ms=420,
            prompt_tokens=980,
            completion_tokens=210,
        )
        return dec, call_res

    monkeypatch.setattr(ai_manager_mod, "request_llm_decision", mock_llm_ok)
    r_ok = await client.post("/api/ai/run")
    assert r_ok.status_code == 200
    d_ok = r_ok.json()
    assert d_ok["engine_mode"] == "LLM"
    assert d_ok["provider"] == "gemini"
    assert d_ok["model_name"] == "gemini-2.5-flash"
    assert d_ok["prompt_tokens"] == 980
    assert d_ok["completion_tokens"] == 210
    assert len(d_ok["executed"]) == 2

    # 2. Failed LLM (timeout/500/bad JSON) -> automatic QUANT_FALLBACK
    async def mock_llm_fail(*, settings, system_prompt, user_prompt):
        raise LLMClientError("Gemini HTTP 500")

    monkeypatch.setattr(ai_manager_mod, "request_llm_decision", mock_llm_fail)
    r_fb = await client.post("/api/ai/run")
    assert r_fb.status_code == 200
    d_fb = r_fb.json()
    assert d_fb["engine_mode"] == "QUANT_FALLBACK"
    assert d_fb["model_name"] == "quant-rules-v1"
    assert "Gemini HTTP 500" in (d_fb["fallback_reason"] or "")


@pytest.mark.asyncio
async def test_duel_overview_equity_curve_quick_allocate_and_ws_brief(app_client) -> None:
    client, _ = app_client

    # Initial overview: TIE at $1000 vs $1000
    ov0 = (await client.get("/api/duel/overview")).json()
    assert ov0["leader"] == "TIE"
    assert ov0["spread_usd"] == 0.0
    assert ov0["user"]["equity_usd"] == 1000.0
    assert ov0["ai"]["equity_usd"] == 1000.0
    assert "ai_config" in ov0

    # Quick allocate with preset DEFENSIVE_GOLD_FAIZ
    qa = await client.post(
        "/api/duel/quick-allocate",
        json={"preset": "DEFENSIVE_GOLD_FAIZ", "amount_usd": 400.0},
    )
    assert qa.status_code == 200
    qa_data = qa.json()
    assert qa_data["executed_count"] == 4
    assert math.isclose(qa_data["cash_after_usd"], 600.0, abs_tol=0.5)

    # Quick allocate with custom allocations
    qa_custom = await client.post(
        "/api/duel/quick-allocate",
        json={
            "amount_usd": 200.0,
            "allocations": [
                {"symbol": "BTCUSDT", "weight_pct": 50.0},
                {"symbol": "VAULT_USD", "weight_pct": 50.0},
            ],
        },
    )
    assert qa_custom.status_code == 200
    assert qa_custom.json()["executed_count"] == 2

    # Run AI turn so both curves have snapshots
    assert (await client.post("/api/ai/run")).status_code == 200

    # Duel equity curve
    curve = (await client.get("/api/duel/equity-curve?range=7d")).json()
    assert curve["range"] == "7d"
    assert len(curve["user"]) >= 1
    assert len(curve["ai"]) >= 1
    assert "ts_ms" in curve["user"][0] and "equity_usd" in curve["user"][0]

    # Market snapshot includes lightweight duel brief and AI portfolio allocation
    snap = (await client.get("/api/market/snapshot")).json()
    assert "duel" in snap
    assert {"user_equity_usd", "ai_equity_usd", "leader", "spread_pct"}.issubset(snap["duel"].keys())
    assert "ai_portfolio" in snap
    assert snap["ai_portfolio"]["portfolio_id"].endswith("AI")
    assert isinstance(snap["ai_portfolio"].get("allocation"), list)
    assert len(snap["ai_portfolio"]["allocation"]) >= 1


@pytest.mark.asyncio
async def test_duel_top_up_equal_for_both(app_client) -> None:
    client, app = app_client

    # Below minimum ($10) rejected with 422
    bad = await client.post("/api/duel/top-up", json={"amount_usd": 5.0})
    assert bad.status_code == 422

    # Top up $5,000 for both USER and AI without resetting
    resp = await client.post("/api/duel/top-up", json={"amount_usd": 5000.0})
    assert resp.status_code == 200
    data = resp.json()
    assert data["added_usd"] == 5000.0
    assert data["leader"] == "TIE"
    assert data["spread_usd"] == 0.0
    assert data["spread_pct"] == 0.0

    for side in ("user", "ai"):
        assert data[side]["cash_usd"] == 6000.0
        assert data[side]["initial_balance_usd"] == 6000.0
        assert data[side]["equity_usd"] == 6000.0
        assert data[side]["total_return_usd"] == 0.0
        assert data[side]["total_return_pct"] == 0.0

    # portfolio_settings stays synchronized with USER
    settings_row = await app.state.db.get_settings()
    assert float(settings_row["cash_usd"]) == 6000.0
    assert float(settings_row["initial_balance_usd"]) == 6000.0


@pytest.mark.asyncio
async def test_quick_allocate_ai_portfolio_and_risk_profile_update(app_client) -> None:
    client, app = app_client
    app.state.yahoo_feed.set_quote(
        StockQuote(
            symbol="NVDA",
            asset_type="US_STOCK",
            display_name="NVIDIA Corp.",
            currency="USD",
            price_local=140.0,
            prev_close=135.0,
            change_pct=3.7,
            sparkline=[135.0, 138.0, 140.0],
            market_closed=False,
            is_stale=False,
            fetched_at_mono=time.monotonic(),
        )
    )

    # Allocate all AI cash ($1,000) with AGGRESSIVE_CRYPTO_TECH preset
    resp = await client.post(
        "/api/duel/quick-allocate",
        json={"portfolio_id": "AI", "preset": "AGGRESSIVE_CRYPTO_TECH"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["portfolio_id"] == "AI"
    assert data["risk_profile"] == "AGGRESSIVE"
    assert data["executed_count"] == 5
    assert data["cash_after_usd"] < 10.0

    # USER portfolio remains untouched ($1,000 cash, 0 positions)
    ov = (await client.get("/api/duel/overview")).json()
    assert ov["user"]["cash_usd"] == 1000.0
    assert ov["ai"]["cash_usd"] < 10.0
    assert ov["ai_config"]["ai_risk_profile"] == "AGGRESSIVE"

    # When AI cash < $10, quick-allocate on AI updates ai_risk_profile without raising InsufficientFundsError
    resp_low = await client.post(
        "/api/duel/quick-allocate",
        json={"portfolio_id": "AI", "preset": "DEFENSIVE_GOLD_FAIZ"},
    )
    assert resp_low.status_code == 200
    low_data = resp_low.json()
    assert low_data["portfolio_id"] == "AI"
    assert low_data["risk_profile"] == "CONSERVATIVE"
    assert low_data["executed_count"] == 0
    assert low_data["budget_usd"] == 0.0

    ov2 = (await client.get("/api/duel/overview")).json()
    assert ov2["ai_config"]["ai_risk_profile"] == "CONSERVATIVE"

    # USER portfolio still raises InsufficientFundsError when cash < $10
    await client.post("/api/duel/quick-allocate", json={"preset": "DEFENSIVE_GOLD_FAIZ"})
    user_low = await client.post("/api/duel/quick-allocate", json={"preset": "DEFENSIVE_GOLD_FAIZ"})
    assert user_low.status_code == 400
    assert user_low.json()["code"] == "INSUFFICIENT_FUNDS"

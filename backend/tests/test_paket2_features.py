from __future__ import annotations

import time
from datetime import date

import pytest

from app.market import calendar_feed
from app.market.yahoo_feed import StockQuote


# --- Feature 4: Hazır Strateji Kartları (Discover momentum + near_52w_low + strategies) ---


async def test_discover_strategies_momentum_and_near_52w_low(app_client) -> None:
    client, app = app_client

    # Seed quotes with 52W ranges and varied momentum
    app.state.yahoo_feed.set_quote(
        StockQuote(
            symbol="NVDA",
            asset_type="US_STOCK",
            display_name="NVIDIA Corp.",
            currency="USD",
            price_local=130.0,
            prev_close=120.0,
            change_pct=8.33,
            sparkline=[120.0, 125.0, 130.0],
            market_closed=False,
            is_stale=False,
            fetched_at_mono=time.monotonic(),
            week_52_low=80.0,
            week_52_high=140.0,  # pos = 83% -> NOT near 52w low
        )
    )
    app.state.yahoo_feed.set_quote(
        StockQuote(
            symbol="EREGL.IS",
            asset_type="BIST_STOCK",
            display_name="Ereğli Demir Çelik",
            currency="TRY",
            price_local=45.0,
            prev_close=46.0,
            change_pct=-2.17,
            sparkline=[46.0, 45.5, 45.0],
            market_closed=True,
            is_stale=False,
            fetched_at_mono=time.monotonic(),
            week_52_low=40.0,
            week_52_high=80.0,  # pos = 5/40 = 12.5% -> near 52w low!
        )
    )
    app.state.yahoo_feed.set_quote(
        StockQuote(
            symbol="SISE.IS",
            asset_type="BIST_STOCK",
            display_name="Şişecam",
            currency="TRY",
            price_local=50.0,
            prev_close=51.0,
            change_pct=-1.96,
            sparkline=[51.0, 50.0],
            market_closed=True,
            is_stale=False,
            fetched_at_mono=time.monotonic(),
            week_52_low=40.0,
            week_52_high=70.0,  # pos = 10/30 = 33.3% -> near 52w low!
        )
    )

    # 1. Default (all) includes strategies meta list with 4 cards
    resp_all = await client.get("/api/market/discover")
    assert resp_all.status_code == 200
    body_all = resp_all.json()
    assert body_all["category"] == "all"
    assert isinstance(body_all["items"], list)
    assert len(body_all["items"]) > 0
    assert "strategies" in body_all
    strategies = body_all["strategies"]
    assert len(strategies) == 4
    strat_ids = [s["id"] for s in strategies]
    assert strat_ids == ["tefas_top", "bist_value", "momentum", "near_52w_low"]
    for s in strategies:
        assert s["title_tr"]
        assert s["subtitle_tr"]
        assert s["risk_level"] in ("Düşük", "Orta", "Yüksek")
        assert isinstance(s["count"], int) and s["count"] >= 0

    # 2. Momentum category returns positive-change leaders sorted by strongest momentum
    resp_mom = await client.get("/api/market/discover?category=momentum")
    assert resp_mom.status_code == 200
    body_mom = resp_mom.json()
    assert body_mom["category"] == "momentum"
    mom_syms = [it["symbol"] for it in body_mom["items"]]
    assert "NVDA" in mom_syms
    assert mom_syms[0] == "NVDA"
    assert "EREGL.IS" not in mom_syms
    assert "SISE.IS" not in mom_syms

    # 3. Near 52W low returns only assets in bottom 35% of 52W range, sorted closest to low
    resp_low = await client.get("/api/market/discover?category=near_52w_low")
    assert resp_low.status_code == 200
    body_low = resp_low.json()
    assert body_low["category"] == "near_52w_low"
    low_syms = [it["symbol"] for it in body_low["items"]]
    assert low_syms == ["EREGL.IS", "SISE.IS"]
    assert "NVDA" not in low_syms
    assert body_low["items"][0]["range_52w_pos_pct"] == 12.5
    assert body_low["items"][0]["week_52_low"] == 40.0
    assert body_low["items"][0]["week_52_high"] == 80.0

    # 4. Invalid category returns 400
    resp_bad = await client.get("/api/market/discover?category=invalid_cat")
    assert resp_bad.status_code == 400


# --- Feature 5: Fiyat & Teknik Sinyal Alarmları ---


async def test_alerts_crud_price_trigger_and_ack(app_client) -> None:
    client, app = app_client

    # Create PRICE_ABOVE alert for AAPL (currently 200.0 in fixture) with target 210.0
    r_create = await client.post(
        "/api/alerts",
        json={
            "symbol": "aapl",
            "condition": "PRICE_ABOVE",
            "target_value": 210.0,
            "note": "Hedef\x00 direnç " + ("x" * 150),
        },
    )
    assert r_create.status_code == 201
    created = r_create.json()
    assert created["symbol"] == "AAPL"
    assert created["condition"] == "PRICE_ABOVE"
    assert created["target_value"] == 210.0
    assert created["status"] == "ACTIVE"
    assert len(created["note"]) <= 120
    assert "\x00" not in created["note"]
    alert_id = created["id"]

    # Before price crosses target -> still ACTIVE
    r_list1 = await client.get("/api/alerts")
    assert r_list1.status_code == 200
    d1 = r_list1.json()
    assert d1["active_count"] == 1
    assert d1["triggered_count"] == 0

    # Price rises above target (215.0 >= 210.0) -> GET /api/alerts evaluates & triggers immediately
    app.state.yahoo_feed.set_quote(
        StockQuote(
            symbol="AAPL",
            asset_type="US_STOCK",
            display_name="Apple Inc.",
            currency="USD",
            price_local=215.0,
            prev_close=200.0,
            change_pct=7.5,
            fetched_at_mono=time.monotonic(),
        )
    )
    r_list2 = await client.get("/api/alerts")
    assert r_list2.status_code == 200
    d2 = r_list2.json()
    assert d2["active_count"] == 0
    assert d2["triggered_count"] == 1
    trig_alert = d2["alerts"][0]
    assert trig_alert["id"] == alert_id
    assert trig_alert["status"] == "TRIGGERED"
    assert trig_alert["triggered_price"] == 215.0
    assert trig_alert["triggered_at"] is not None

    # Acknowledge triggered alert -> ACKNOWLEDGED
    r_ack = await client.post(f"/api/alerts/{alert_id}/ack")
    assert r_ack.status_code == 200
    assert r_ack.json()["status"] == "ACKNOWLEDGED"

    r_list3 = await client.get("/api/alerts")
    assert r_list3.json()["triggered_count"] == 0

    # Delete alert -> 200, then 404 on repeat
    r_del = await client.delete(f"/api/alerts/{alert_id}")
    assert r_del.status_code == 200
    assert r_del.json()["deleted"] is True

    r_del_404 = await client.delete(f"/api/alerts/{alert_id}")
    assert r_del_404.status_code == 404

    r_ack_404 = await client.post(f"/api/alerts/{alert_id}/ack")
    assert r_ack_404.status_code == 404


async def test_alerts_tech_strong_buy_trigger(app_client) -> None:
    client, app = app_client

    r_create = await client.post(
        "/api/alerts",
        json={
            "symbol": "BTCUSDT",
            "condition": "TECH_STRONG_BUY",
            "note": "Günlük güçlü al sinyali",
        },
    )
    assert r_create.status_code == 201
    created = r_create.json()
    assert created["target_value"] is None
    assert created["status"] == "ACTIVE"

    # Without cached technical signal -> stays ACTIVE
    r1 = await client.get("/api/alerts")
    assert r1.json()["active_count"] == 1
    assert r1.json()["triggered_count"] == 0

    # Inject STRONG_BUY into technical_service RAM cache for (BTCUSDT, 1d)
    app.state.technical_service._set_cache(
        ("BTCUSDT", "1d"),
        {
            "symbol": "BTCUSDT",
            "timeframe": "1d",
            "overall": {"signal": "STRONG_BUY", "label_tr": "Güçlü Al", "buy": 10, "sell": 1, "neutral": 2},
            "insufficient_data": False,
        },
    )

    r2 = await client.get("/api/alerts")
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["active_count"] == 0
    assert d2["triggered_count"] == 1
    assert d2["alerts"][0]["status"] == "TRIGGERED"
    assert d2["alerts"][0]["triggered_price"] == 100000.0


async def test_alerts_validation_and_max_limit(app_client) -> None:
    client, _app = app_client

    # Invalid symbol -> 400
    r_bad_sym = await client.post(
        "/api/alerts",
        json={"symbol": "BAD SYMBOL!!", "condition": "PRICE_ABOVE", "target_value": 10.0},
    )
    assert r_bad_sym.status_code == 400
    assert r_bad_sym.json()["code"] == "INVALID_SYMBOL"

    # Invalid condition -> 400
    r_bad_cond = await client.post(
        "/api/alerts",
        json={"symbol": "AAPL", "condition": "UNKNOWN_COND", "target_value": 10.0},
    )
    assert r_bad_cond.status_code == 400
    assert r_bad_cond.json()["code"] == "INVALID_CONDITION"

    # Missing or non-positive target_value for price condition -> 400
    r_no_target = await client.post(
        "/api/alerts",
        json={"symbol": "AAPL", "condition": "PRICE_BELOW"},
    )
    assert r_no_target.status_code == 400
    assert r_no_target.json()["code"] == "INVALID_TARGET_VALUE"

    r_zero_target = await client.post(
        "/api/alerts",
        json={"symbol": "AAPL", "condition": "PRICE_BELOW", "target_value": 0},
    )
    assert r_zero_target.status_code == 400

    # Create 50 active alerts -> all succeed; 51st fails with 400 ALERT_LIMIT_REACHED
    for i in range(50):
        resp = await client.post(
            "/api/alerts",
            json={"symbol": "AAPL", "condition": "PRICE_ABOVE", "target_value": 500.0 + i},
        )
        assert resp.status_code == 201

    r_51 = await client.post(
        "/api/alerts",
        json={"symbol": "AAPL", "condition": "PRICE_ABOVE", "target_value": 999.0},
    )
    assert r_51.status_code == 400
    assert r_51.json()["code"] == "ALERT_LIMIT_REACHED"


# --- Feature 6: Kritik Ekonomik Takvim ---


async def test_economic_calendar_scopes_validation_and_live_tufe(app_client, monkeypatch: pytest.MonkeyPatch) -> None:
    client, app = app_client

    # Pin calendar reference date to 2026-04-05 so 2026-04-03 TÜİK TÜFE is RELEASED (within last 7d)
    # and 2026-05-04 (May 3 is Sunday -> shifted to Monday May 4) TÜİK TÜFE is UPCOMING (within next 45d)
    monkeypatch.setattr(calendar_feed, "_utc_today", lambda: date(2026, 4, 5))

    # Inject live TCMB TÜFE into fundamentals_service macro RAM cache
    app.state.fundamentals_service._macro_mem = (
        time.monotonic(),
        {
            "tufe_yoy_pct": 38.1,
            "tufe_mom_pct": 2.46,
            "tr_bond_2y_pct": 42.5,
            "tr_bond_10y_pct": 31.2,
            "period": "03-2026",
            "source": "TCMB",
            "updated_at": "2026-04-03T07:05:00Z",
            "is_stale": False,
        },
    )

    # 1. scope=all returns both TR and US events sorted chronologically
    r_all = await client.get("/api/market/calendar?scope=all")
    assert r_all.status_code == 200
    d_all = r_all.json()
    assert d_all["scope"] == "all"
    assert d_all["count"] == len(d_all["events"])
    assert d_all["count"] >= 4
    assert d_all["updated_at"] is not None

    dates = [(e["date"], e["time_tr"]) for e in d_all["events"]]
    assert dates == sorted(dates)
    countries = {e["country"] for e in d_all["events"]}
    assert countries == {"TR", "US"}

    # Check live TÜFE reflected in RELEASED actual and UPCOMING previous
    tufe_events = [e for e in d_all["events"] if e["id"].startswith("tr-tufe-")]
    assert len(tufe_events) == 2
    released_tufe = next(e for e in tufe_events if e["status"] == "RELEASED")
    upcoming_tufe = next(e for e in tufe_events if e["status"] == "UPCOMING")
    assert released_tufe["date"] == "2026-04-03"
    assert released_tufe["actual"] == "%38.10 Yıllık / %2.46 Aylık"
    assert upcoming_tufe["date"] == "2026-05-04"  # Weekend shift (May 3 2026 is Sunday -> May 4 Monday)
    assert upcoming_tufe["previous"] == "%38.10 Yıllık / %2.46 Aylık"
    assert upcoming_tufe["actual"] is None

    # Validate required fields on all events
    for ev in d_all["events"]:
        assert ev["importance"] == 3
        assert ev["currency"] in ("TRY", "USD")
        assert ev["status"] in ("UPCOMING", "RELEASED")
        assert ev["title_tr"]
        assert ev["impact_hint_tr"]

    # 2. scope=TR returns only TR events
    r_tr = await client.get("/api/market/calendar?scope=TR")
    assert r_tr.status_code == 200
    d_tr = r_tr.json()
    assert d_tr["scope"] == "TR"
    assert d_tr["count"] > 0
    assert all(e["country"] == "TR" and e["currency"] == "TRY" for e in d_tr["events"])

    # 3. scope=US returns only US events
    r_us = await client.get("/api/market/calendar?scope=US")
    assert r_us.status_code == 200
    d_us = r_us.json()
    assert d_us["scope"] == "US"
    assert d_us["count"] > 0
    assert all(e["country"] == "US" and e["currency"] == "USD" for e in d_us["events"])

    # 4. Invalid scope returns 400
    r_bad = await client.get("/api/market/calendar?scope=EU")
    assert r_bad.status_code == 400
    assert r_bad.json()["code"] == "INVALID_SCOPE"

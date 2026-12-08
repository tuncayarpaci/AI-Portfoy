"""Faz 2 testleri: Auth, RBAC, Çoklu Kullanıcı İzolasyonu, IDOR, AI Günlük Limit ve /ws/market Auth."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.auth.oauth import upsert_google_user
from app.auth.session import SESSION_COOKIE_NAME, create_session_token
from app.config import Settings
from app.db.database import utc_now_iso
from app.errors import AppError
from app.main import create_app
from app.market.store import current_window_bounds
from app.market.yahoo_feed import StockQuote

TEST_SESSION_SECRET = "phase2-test-session-secret-key-32-bytes-min!!"


def _seed_market(app: Any) -> None:
    now_ms = int(time.time() * 1000)
    start_ms, _, _ = current_window_bounds(now_ms)
    store = app.state.market_store
    store.ws_status = "CONNECTED"
    store.update_book_ticker("BTCUSDT", 99990.0, 100010.0, now_ms=now_ms)
    store.set_window_strike("BTCUSDT", start_ms, 100000.0)
    store.update_book_ticker("ETHUSDT", 2999.0, 3001.0, now_ms=now_ms)
    store.set_window_strike("ETHUSDT", start_ms, 3000.0)
    store.update_book_ticker("SOLUSDT", 199.9, 200.1, now_ms=now_ms)
    store.set_window_strike("SOLUSDT", start_ms, 200.0)
    store.update_book_ticker("XRPUSDT", 2.499, 2.501, now_ms=now_ms)
    store.set_window_strike("XRPUSDT", start_ms, 2.5)
    store.update_book_ticker("PAXGUSDT", 3110.34768, 3110.34768, now_ms=now_ms)
    store.update_book_ticker("USDTTRY", 35.0, 35.0, now_ms=now_ms)

    app.state.yahoo_feed.set_quote(
        StockQuote(
            symbol="AAPL",
            asset_type="US_STOCK",
            display_name="Apple Inc.",
            currency="USD",
            price_local=200.0,
            prev_close=195.0,
            change_pct=2.56,
            sparkline=[195.0, 198.0, 200.0],
            market_closed=False,
            is_stale=False,
            fetched_at_mono=time.monotonic(),
        )
    )
    app.state.yahoo_feed.set_quote(
        StockQuote(
            symbol="THYAO.IS",
            asset_type="BIST_STOCK",
            display_name="Türk Hava Yolları",
            currency="TRY",
            price_local=350.0,
            prev_close=340.0,
            change_pct=2.94,
            sparkline=[340.0, 345.0, 350.0],
            market_closed=True,
            is_stale=False,
            fetched_at_mono=time.monotonic(),
        )
    )


def _auth_headers(user_id: int, email: str, role: str) -> dict[str, str]:
    token = create_session_token(
        user_id=user_id,
        email=email,
        role=role,
        secret=TEST_SESSION_SECRET,
    )
    return {"Cookie": f"{SESSION_COOKIE_NAME}={token}"}


async def _create_user(
    app: Any,
    *,
    email: str,
    name: str,
    role: str = "user",
    status: str = "active",
) -> int:
    now = utc_now_iso()
    db = app.state.db
    async with db.transaction() as conn:
        cur = await conn.execute(
            """
            INSERT INTO users (google_sub, email, name, avatar_url, role, status, created_at, approved_at)
            VALUES (?, ?, ?, NULL, ?, ?, ?, ?)
            """,
            (
                f"sub-{email}",
                email,
                name,
                role,
                status,
                now,
                now if status == "active" else None,
            ),
        )
        uid = int(cur.lastrowid)
        if status == "active":
            await db.ensure_user_portfolios_in_tx(conn, uid, initial_balance_usd=1000.0)
    return uid


@pytest.fixture
async def multiuser_app(tmp_path: Path):
    db_file = tmp_path / "test_multiuser.db"
    settings = Settings(
        app_env="test",
        database_path=str(db_file),
        static_dir=str(tmp_path / "no_static"),
        enable_live_feeds=False,
        auth_enabled=True,
        session_secret=TEST_SESSION_SECRET,
        admin_email="tuncay.arpaci@gmail.com",
        ai_daily_manual_limit=2,
        ws_broadcast_interval_ms=200,
    )
    app = create_app(settings_override=settings)
    async with app.router.lifespan_context(app):
        _seed_market(app)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client, app


async def test_unauthenticated_access_matrix(multiuser_app) -> None:
    client, _app = multiuser_app

    # Girişsiz açık uçlar
    r_health = await client.get("/api/health")
    assert r_health.status_code == 200

    r_me = await client.get("/auth/me")
    assert r_me.status_code == 200
    assert r_me.json()["authenticated"] is False

    # Girişsiz engellenen API uçları -> 401
    for method, url, payload in (
        ("GET", "/api/portfolio/summary", None),
        ("GET", "/api/duel/overview", None),
        ("GET", "/api/alerts", None),
        ("POST", "/api/ai/ask", {"question": "Portföyüm nasıl?"}),
        ("GET", "/api/spot/quotes", None),
        ("GET", "/api/interest/accounts", None),
        ("GET", "/api/backtest/runs", None),
        ("GET", "/api/market/snapshot", None),
        ("GET", "/api/admin/users", None),
    ):
        resp = await client.request(method, url, json=payload)
        assert resp.status_code == 401, f"{method} {url} -> {resp.status_code}"
        assert resp.json()["code"] == "AUTH_REQUIRED"


async def test_pending_and_rejected_users_forbidden(multiuser_app) -> None:
    client, app = multiuser_app
    pending_id = await _create_user(app, email="pending@example.com", name="Bekleyen", status="pending")
    rejected_id = await _create_user(app, email="rejected@example.com", name="Reddedilen", status="rejected")

    r_pend = await client.get(
        "/api/portfolio/summary",
        headers=_auth_headers(pending_id, "pending@example.com", "user"),
    )
    assert r_pend.status_code == 403
    assert r_pend.json()["code"] == "ACCOUNT_PENDING"

    r_rej = await client.get(
        "/api/portfolio/summary",
        headers=_auth_headers(rejected_id, "rejected@example.com", "user"),
    )
    assert r_rej.status_code == 403
    assert r_rej.json()["code"] == "ACCOUNT_REJECTED"


async def test_rbac_normal_user_blocked_from_admin_endpoints(multiuser_app) -> None:
    client, app = multiuser_app
    user2_id = await _create_user(app, email="user2@example.com", name="Normal Kullanıcı", status="active")
    user2_headers = _auth_headers(user2_id, "user2@example.com", "user")
    admin_headers = _auth_headers(1, "tuncay.arpaci@gmail.com", "admin")

    # Tüm admin-only uçlar normal kullanıcıya 403 ADMIN_REQUIRED dönmeli
    admin_only_calls = [
        ("GET", "/api/ai/llm-settings", None),
        ("PUT", "/api/ai/llm-settings", {"provider": "gemini", "model": "gemini-2.5-flash"}),
        ("POST", "/api/ai/llm-test", {}),
        ("POST", "/api/ai/llm-models", {"provider": "gemini"}),
        ("PUT", "/api/ai/config", {"ai_enabled": False}),
        ("GET", "/api/portfolio/settings", None),
        ("PUT", "/api/portfolio/settings", {"spot_fee_pct": 0.2}),
        ("PUT", "/api/options/auto-trade", {"enabled": True}),
        ("DELETE", "/api/spot/watchlist/AAPL", None),
        ("GET", "/api/admin/users", None),
    ]
    for method, url, payload in admin_only_calls:
        resp = await client.request(method, url, json=payload, headers=user2_headers)
        assert resp.status_code == 403, f"{method} {url} -> {resp.status_code}: {resp.text}"
        assert resp.json()["code"] == "ADMIN_REQUIRED"

    # Normal kullanıcı summary içinden spot_fee_pct okuyabilir
    r_sum = await client.get("/api/portfolio/summary", headers=user2_headers)
    assert r_sum.status_code == 200
    assert "spot_fee_pct" in r_sum.json()
    assert r_sum.json()["spot_fee_pct"] == pytest.approx(0.10)

    # Normal kullanıcı GET /api/ai/config erişebilir ama sır/hint sızmaz
    r_cfg = await client.get("/api/ai/config", headers=user2_headers)
    assert r_cfg.status_code == 200
    assert r_cfg.json()["api_key_hint"] is None

    # Yönetici aynı uçlara 200 ile erişebilir
    assert (await client.get("/api/portfolio/settings", headers=admin_headers)).status_code == 200
    assert (await client.get("/api/ai/llm-settings", headers=admin_headers)).status_code == 200
    assert (await client.put("/api/options/auto-trade", json={"enabled": True}, headers=admin_headers)).status_code == 200
    assert (await client.get("/api/admin/users", headers=admin_headers)).status_code == 200


async def test_multiuser_portfolio_and_idor_isolation(multiuser_app) -> None:
    client, app = multiuser_app
    user2_id = await _create_user(app, email="alice@example.com", name="Alice", status="active")
    admin_headers = _auth_headers(1, "tuncay.arpaci@gmail.com", "admin")
    u2_headers = _auth_headers(user2_id, "alice@example.com", "user")

    # 1. Her iki kullanıcı da ayrı $1000 nakitle başlar
    s1 = (await client.get("/api/portfolio/summary", headers=admin_headers)).json()
    s2 = (await client.get("/api/portfolio/summary", headers=u2_headers)).json()
    assert s1["portfolio_id"] == "USER"
    assert s2["portfolio_id"] == f"U{user2_id}:USER"
    assert s1["cash_usd"] == pytest.approx(1000.0)
    assert s2["cash_usd"] == pytest.approx(1000.0)

    # 2. User 1 spot, faiz, opsiyon, alarm ve AI turu yapar
    r_spot1 = await client.post(
        "/api/spot/order",
        json={"symbol": "AAPL", "action": "BUY", "amount_usd": 200.0},
        headers=admin_headers,
    )
    assert r_spot1.status_code == 201

    r_int1 = await client.post(
        "/api/interest/deposit",
        json={"currency": "USD", "amount_usd": 150.0},
        headers=admin_headers,
    )
    assert r_int1.status_code == 200

    r_opt1 = await client.post(
        "/api/options/order",
        json={"symbol": "BTCUSDT", "side": "UP", "stake_usd": 50.0},
        headers=admin_headers,
    )
    assert r_opt1.status_code == 201
    opt1_id = r_opt1.json()["position_id"]

    r_alert1 = await client.post(
        "/api/alerts",
        json={"symbol": "AAPL", "condition": "PRICE_ABOVE", "target_value": 250.0, "note": "Admin alarm"},
        headers=admin_headers,
    )
    assert r_alert1.status_code == 201
    alert1_id = r_alert1.json()["id"]

    r_ai1 = await client.post("/api/ai/run", json={"force_quant": True}, headers=admin_headers)
    assert r_ai1.status_code == 200

    # 3. User 2, User 1'in hiçbir verisini göremez ve IDOR yapamaz
    s2_after_u1 = (await client.get("/api/portfolio/summary", headers=u2_headers)).json()
    assert s2_after_u1["cash_usd"] == pytest.approx(1000.0)

    pos2 = (await client.get("/api/positions", headers=u2_headers)).json()
    assert pos2["positions"] == []

    trades2 = (await client.get("/api/trades", headers=u2_headers)).json()
    assert trades2["total"] == 0

    int2 = (await client.get("/api/interest/accounts", headers=u2_headers)).json()
    assert all(a["principal_local"] == 0.0 for a in int2["accounts"])

    alerts2 = (await client.get("/api/alerts", headers=u2_headers)).json()
    assert alerts2["alerts"] == []

    # IDOR: User 2, User 1'in alarmını silemez / onaylayamaz ve opsiyonunu kapatamaz
    assert (await client.delete(f"/api/alerts/{alert1_id}", headers=u2_headers)).status_code == 404
    assert (await client.post(f"/api/alerts/{alert1_id}/ack", headers=u2_headers)).status_code == 404
    assert (await client.post(f"/api/options/close/{opt1_id}", headers=u2_headers)).status_code == 404

    # AI karar günlüğü izole
    dec2 = (await client.get("/api/ai/decisions", headers=u2_headers)).json()
    assert dec2["count"] == 0

    # 4. User 2'nin spot emri ve portföy reseti User 1'i etkilemez
    s1_before_u2 = (await client.get("/api/portfolio/summary", headers=admin_headers)).json()
    r_spot2 = await client.post(
        "/api/spot/order",
        json={"symbol": "THYAO.IS", "action": "BUY", "amount_usd": 300.0},
        headers=u2_headers,
    )
    assert r_spot2.status_code == 201
    assert r_spot2.json()["cash_after_usd"] == pytest.approx(700.0)

    s1_after_u2_spot = (await client.get("/api/portfolio/summary", headers=admin_headers)).json()
    assert s1_after_u2_spot["cash_usd"] == pytest.approx(s1_before_u2["cash_usd"])

    r_reset2 = await client.post(
        "/api/portfolio/reset",
        json={"initial_balance_usd": 2500.0, "confirm": True, "scope": "BOTH"},
        headers=u2_headers,
    )
    assert r_reset2.status_code == 200

    s2_after_reset = (await client.get("/api/portfolio/summary", headers=u2_headers)).json()
    assert s2_after_reset["cash_usd"] == pytest.approx(2500.0)

    # User 1'in tüm varlıkları ve alarmı sağlam duruyor
    s1_final = (await client.get("/api/portfolio/summary", headers=admin_headers)).json()
    assert s1_final["cash_usd"] == pytest.approx(s1_before_u2["cash_usd"])
    pos1_final = (await client.get("/api/positions", headers=admin_headers)).json()
    assert len(pos1_final["positions"]) == 2  # AAPL spot + BTCUSDT option
    alerts1_final = (await client.get("/api/alerts", headers=admin_headers)).json()
    assert len(alerts1_final["alerts"]) == 1


async def test_ai_daily_manual_limit_for_normal_user_and_unlimited_for_admin(multiuser_app) -> None:
    client, app = multiuser_app
    user2_id = await _create_user(app, email="bob@example.com", name="Bob", status="active")
    u2_headers = _auth_headers(user2_id, "bob@example.com", "user")
    admin_headers = _auth_headers(1, "tuncay.arpaci@gmail.com", "admin")

    # Fixture ai_daily_manual_limit=2 -> Normal kullanıcı 2 kez çalıştırır, 3. denemede 429 AI_DAILY_LIMIT alır
    r1 = await client.post("/api/ai/run", json={"force_quant": True}, headers=u2_headers)
    assert r1.status_code == 200
    r2 = await client.post("/api/ai/run", json={"force_quant": True}, headers=u2_headers)
    assert r2.status_code == 200
    r3 = await client.post("/api/ai/run", json={"force_quant": True}, headers=u2_headers)
    assert r3.status_code == 429
    assert r3.json()["code"] == "AI_DAILY_LIMIT"

    # Yönetici sınırsızdır (3. kez de 200 döner)
    for _ in range(3):
        ra = await client.post("/api/ai/run", json={"force_quant": True}, headers=admin_headers)
        assert ra.status_code == 200


def test_ws_market_auth_and_per_user_payload(tmp_path: Path) -> None:
    db_file = tmp_path / "test_ws_auth.db"
    settings = Settings(
        app_env="test",
        database_path=str(db_file),
        static_dir=str(tmp_path / "no_static"),
        enable_live_feeds=False,
        auth_enabled=True,
        session_secret=TEST_SESSION_SECRET,
        admin_email="tuncay.arpaci@gmail.com",
        ws_broadcast_interval_ms=200,
    )
    app = create_app(settings_override=settings)

    with TestClient(app) as tc:
        _seed_market(app)

        # 1. Çerezsiz bağlantı 4401 ile kapatılır
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with tc.websocket_connect("/ws/market") as ws:
                ws.receive_text()
        assert exc_info.value.code == 4401

        # 2. Aktif admin çereziyle bağlanınca kendi portföy tick'ini alır
        admin_token = create_session_token(
            user_id=1,
            email="tuncay.arpaci@gmail.com",
            role="admin",
            secret=TEST_SESSION_SECRET,
        )
        tc.cookies.set(SESSION_COOKIE_NAME, admin_token)
        with tc.websocket_connect("/ws/market") as ws:
            msg = json.loads(ws.receive_text())
            assert msg["type"] == "market_tick"
            assert msg["portfolio"]["portfolio_id"] == "USER"
            assert msg["duel"]["user_equity_usd"] == pytest.approx(1000.0)


async def test_upsert_google_user_rejects_mismatched_google_sub(multiuser_app) -> None:
    _client, app = multiuser_app
    db = app.state.db

    user_row, is_pending = await upsert_google_user(
        db,
        google_sub="sub-original-123",
        email="owner@example.com",
        name="Owner",
        avatar_url=None,
        admin_email="tuncay.arpaci@gmail.com",
    )
    assert user_row["google_sub"] == "sub-original-123"
    assert is_pending is True

    with pytest.raises(AppError) as exc_info:
        await upsert_google_user(
            db,
            google_sub="sub-hijack-999",
            email="owner@example.com",
            name="Attacker",
            avatar_url=None,
            admin_email="tuncay.arpaci@gmail.com",
        )
    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "GOOGLE_SUB_MISMATCH"


async def test_ai_daily_limit_persists_across_portfolio_reset(multiuser_app) -> None:
    client, app = multiuser_app
    user2_id = await _create_user(app, email="quota@example.com", name="Quota User", status="active")
    u2_headers = _auth_headers(user2_id, "quota@example.com", "user")

    # ai_daily_manual_limit=2 -> 2 kez çalışır, 3. denemede 429
    assert (await client.post("/api/ai/run", json={"force_quant": True}, headers=u2_headers)).status_code == 200
    assert (await client.post("/api/ai/run", json={"force_quant": True}, headers=u2_headers)).status_code == 200
    r3 = await client.post("/api/ai/run", json={"force_quant": True}, headers=u2_headers)
    assert r3.status_code == 429
    assert r3.json()["code"] == "AI_DAILY_LIMIT"

    # Portföy reset sonrası da günlük AI kotası sıfırlanmaz
    r_reset = await client.post(
        "/api/portfolio/reset",
        json={"initial_balance_usd": 1000.0, "confirm": True, "scope": "BOTH"},
        headers=u2_headers,
    )
    assert r_reset.status_code == 200

    r4 = await client.post("/api/ai/run", json={"force_quant": True}, headers=u2_headers)
    assert r4.status_code == 429
    assert r4.json()["code"] == "AI_DAILY_LIMIT"


async def test_csrf_origin_mismatch_blocks_state_changing_post(multiuser_app) -> None:
    client, app = multiuser_app
    pending_id = await _create_user(app, email="csrf@example.com", name="CSRF Target", status="pending")
    admin_headers = {
        **_auth_headers(1, "tuncay.arpaci@gmail.com", "admin"),
        "Origin": "https://evil.appcook.store",
    }

    resp = await client.post(f"/api/admin/users/{pending_id}/approve", headers=admin_headers)
    assert resp.status_code == 403
    assert resp.json()["code"] == "CSRF_ORIGIN_MISMATCH"


def test_ws_market_rejects_disallowed_origin(tmp_path: Path) -> None:
    db_file = tmp_path / "test_ws_origin.db"
    settings = Settings(
        app_env="test",
        database_path=str(db_file),
        static_dir=str(tmp_path / "no_static"),
        enable_live_feeds=False,
        auth_enabled=True,
        session_secret=TEST_SESSION_SECRET,
        app_base_url="https://portfoy.appcook.store",
        cors_origins="https://portfoy.appcook.store",
        admin_email="tuncay.arpaci@gmail.com",
        ws_broadcast_interval_ms=200,
    )
    app = create_app(settings_override=settings)

    with TestClient(app) as tc:
        _seed_market(app)
        admin_token = create_session_token(
            user_id=1,
            email="tuncay.arpaci@gmail.com",
            role="admin",
            secret=TEST_SESSION_SECRET,
        )
        tc.cookies.set(SESSION_COOKIE_NAME, admin_token)
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with tc.websocket_connect(
                "/ws/market",
                headers={"Origin": "https://evil.appcook.store"},
            ) as ws:
                ws.receive_text()
        assert exc_info.value.code == 4403


def test_create_app_rejects_wildcard_cors_and_weak_prod_session_secret(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        create_app(
            settings_override=Settings(
                app_env="test",
                database_path=str(tmp_path / "cors.db"),
                static_dir=str(tmp_path / "no_static"),
                enable_live_feeds=False,
                cors_origins="*",
            )
        )

    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        create_app(
            settings_override=Settings(
                app_env="production",
                database_path=str(tmp_path / "prod_secret.db"),
                static_dir=str(tmp_path / "no_static"),
                enable_live_feeds=False,
                auth_enabled=True,
                session_secret="too-short",
                cors_origins="https://portfoy.appcook.store",
            )
        )

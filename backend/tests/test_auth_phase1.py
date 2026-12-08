"""Faz 1 testleri: Migration 007, Google OAuth 2.0, imzalı oturum çerezi ve Yönetici Onay API."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.auth.session import (
    OAUTH_STATE_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    create_session_token,
    verify_session_token,
)
from app.config import Settings
from app.db.database import resolve_portfolio_id
from app.main import create_app


@pytest.fixture
async def auth_app_client(tmp_path: Path):
    db_file = tmp_path / "test_auth.db"
    settings = Settings(
        app_env="test",
        database_path=str(db_file),
        static_dir=str(tmp_path / "no_static"),
        enable_live_feeds=False,
        auth_enabled=True,
        google_client_id="test-google-client-id",
        google_client_secret="test-google-client-secret",
        app_base_url="http://testserver",
        session_secret="test-super-secret-key-32-bytes-minimum!!",
        admin_email="tuncay.arpaci@gmail.com",
    )
    app = create_app(settings_override=settings)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client, app


def test_resolve_portfolio_id() -> None:
    assert resolve_portfolio_id(1, "USER") == "USER"
    assert resolve_portfolio_id(1, "ai") == "AI"
    assert resolve_portfolio_id(2, "USER") == "U2:USER"
    assert resolve_portfolio_id(2, "ai") == "U2:AI"
    with pytest.raises(ValueError):
        resolve_portfolio_id(1, "INVALID")
    with pytest.raises(ValueError):
        resolve_portfolio_id(0, "USER")


def test_session_token_roundtrip_and_tamper() -> None:
    secret = "unit-test-secret-key-1234567890"
    token = create_session_token(user_id=7, email="alice@example.com", role="user", secret=secret)
    claims = verify_session_token(token, secret)
    assert claims == {"user_id": 7, "email": "alice@example.com", "role": "user"}

    # Yanlış secret
    assert verify_session_token(token, "wrong-secret") is None

    # Bozulmuş imza
    payload_part, sig_part = token.split(".")
    tampered_sig = ("A" if sig_part[0] != "A" else "B") + sig_part[1:]
    assert verify_session_token(f"{payload_part}.{tampered_sig}", secret) is None

    # Süresi dolmuş token
    expired = create_session_token(
        user_id=7, email="alice@example.com", role="user", secret=secret, ttl_seconds=-10
    )
    assert verify_session_token(expired, secret) is None


async def test_google_login_unconfigured_returns_503(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        database_path=str(tmp_path / "unconf.db"),
        static_dir=str(tmp_path / "no_static"),
        enable_live_feeds=False,
        auth_enabled=True,
        google_client_id="",
        google_client_secret="",
    )
    app = create_app(settings_override=settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
            me = await client.get("/auth/me")
            assert me.status_code == 200
            body = me.json()
            assert body["auth_enabled"] is True
            assert body["authenticated"] is False
            assert body["google_configured"] is False
            assert body["user"] is None

            resp = await client.get("/auth/google/login", follow_redirects=False)
            assert resp.status_code == 503


async def test_google_oauth_flow_pending_and_admin_approval(auth_app_client) -> None:
    client, app = auth_app_client
    db = app.state.db

    # 1. Girişsiz /api/admin/users -> 401
    r_unauth = await client.get("/api/admin/users")
    assert r_unauth.status_code == 401
    assert r_unauth.json()["code"] == "AUTH_REQUIRED"

    # 2. /auth/google/login -> 302 + state çerezi
    r_login = await client.get("/auth/google/login", follow_redirects=False)
    assert r_login.status_code == 302
    assert "accounts.google.com/o/oauth2/v2/auth" in r_login.headers["location"]
    state_cookie = r_login.cookies.get(OAUTH_STATE_COOKIE_NAME)
    assert state_cookie

    # 3. Yanlış state -> 400
    r_bad_state = await client.get(
        "/auth/google/callback?code=abc&state=wrong-state",
        follow_redirects=False,
    )
    assert r_bad_state.status_code == 400
    assert r_bad_state.json()["code"] == "INVALID_OAUTH_STATE"

    # 4. Normal yeni kullanıcı callback -> pending + oturum çerezi
    fake_user_info = {
        "sub": "google-sub-alice-001",
        "email": "alice@example.com",
        "email_verified": True,
        "name": "Alice Tester",
        "picture": "https://example.com/alice.png",
    }
    with patch(
        "app.routers.auth.exchange_code_for_userinfo",
        new=AsyncMock(return_value=fake_user_info),
    ):
        r_cb = await client.get(
            f"/auth/google/callback?code=valid-code&state={state_cookie}",
            follow_redirects=False,
        )
    assert r_cb.status_code == 302
    assert r_cb.headers["location"] == "/"
    assert SESSION_COOKIE_NAME in r_cb.cookies

    # /auth/me -> authenticated=True, status='pending'
    r_me = await client.get("/auth/me")
    assert r_me.status_code == 200
    me_data = r_me.json()
    assert me_data["authenticated"] is True
    assert me_data["user"]["email"] == "alice@example.com"
    assert me_data["user"]["role"] == "user"
    assert me_data["user"]["status"] == "pending"
    assert me_data["pending_count"] == 0
    alice_id = me_data["user"]["id"]

    # Pending kullanıcı /api/admin/users -> 403 ACCOUNT_PENDING
    r_pending_admin = await client.get("/api/admin/users")
    assert r_pending_admin.status_code == 403
    assert r_pending_admin.json()["code"] == "ACCOUNT_PENDING"

    # Çıkış yap
    r_logout = await client.post("/auth/logout")
    assert r_logout.status_code == 200
    assert (await client.get("/auth/me")).json()["authenticated"] is False

    # 5. Admin girişi (bootstrap admin e-postası)
    r_login2 = await client.get("/auth/google/login", follow_redirects=False)
    state_cookie2 = r_login2.cookies.get(OAUTH_STATE_COOKIE_NAME)
    fake_admin_info = {
        "sub": "google-sub-admin-001",
        "email": "tuncay.arpaci@gmail.com",
        "email_verified": True,
        "name": "Tuncay Arpacı",
        "picture": "https://example.com/admin.png",
    }
    with patch(
        "app.routers.auth.exchange_code_for_userinfo",
        new=AsyncMock(return_value=fake_admin_info),
    ):
        r_cb2 = await client.get(
            f"/auth/google/callback?code=admin-code&state={state_cookie2}",
            follow_redirects=False,
        )
    assert r_cb2.status_code == 302

    r_admin_me = await client.get("/auth/me")
    admin_me = r_admin_me.json()
    assert admin_me["user"]["role"] == "admin"
    assert admin_me["user"]["status"] == "active"
    assert admin_me["user"]["is_admin"] is True
    assert admin_me["pending_count"] == 1

    # 6. Admin kullanıcı listesi: pending üstte
    r_list = await client.get("/api/admin/users")
    assert r_list.status_code == 200
    list_data = r_list.json()
    assert list_data["pending_count"] == 1
    assert list_data["users"][0]["id"] == alice_id
    assert list_data["users"][0]["status"] == "pending"

    # 7. Admin kendi kendini reddedemez -> 400
    r_self_reject = await client.post(f"/api/admin/users/{admin_me['user']['id']}/reject")
    assert r_self_reject.status_code == 400
    assert r_self_reject.json()["code"] == "CANNOT_REJECT_SELF"

    # 8. Admin Alice'i onaylar -> active + U{id}:USER & U{id}:AI + 4 interest_accounts + portfolio_settings
    r_approve = await client.post(f"/api/admin/users/{alice_id}/approve")
    assert r_approve.status_code == 200
    app_data = r_approve.json()
    assert app_data["user"]["status"] == "active"
    user_pid = resolve_portfolio_id(alice_id, "USER")
    ai_pid = resolve_portfolio_id(alice_id, "AI")
    assert app_data["portfolios"] == {"user": user_pid, "ai": ai_pid}

    p_user = await db.get_portfolio(user_pid)
    p_ai = await db.get_portfolio(ai_pid)
    assert p_user["cash_usd"] == 1000.0
    assert p_ai["cash_usd"] == 1000.0
    assert p_ai["ai_enabled"] == 0

    settings_row = await db.get_settings(user_id=alice_id)
    assert settings_row["user_id"] == alice_id

    interest_rows = await db.fetchall(
        "SELECT * FROM interest_accounts WHERE portfolio_id IN (?, ?)",
        (user_pid, ai_pid),
    )
    assert len(interest_rows) == 4

    # İdempotency: ikinci approve çağrısı hata vermez
    r_approve2 = await client.post(f"/api/admin/users/{alice_id}/approve")
    assert r_approve2.status_code == 200

    # 9. Onaylı normal kullanıcı /api/admin/users -> 403 ADMIN_REQUIRED
    alice_token = create_session_token(
        user_id=alice_id,
        email="alice@example.com",
        role="user",
        secret=app.state.settings.session_secret,
    )
    client.cookies.set(SESSION_COOKIE_NAME, alice_token)
    r_user_admin = await client.get("/api/admin/users")
    assert r_user_admin.status_code == 403
    assert r_user_admin.json()["code"] == "ADMIN_REQUIRED"

    # 10. Admin Alice'i reddeder -> rejected; Alice sonraki istekte 403 ACCOUNT_REJECTED alır
    admin_token = create_session_token(
        user_id=admin_me["user"]["id"],
        email=admin_me["user"]["email"],
        role="admin",
        secret=app.state.settings.session_secret,
    )
    client.cookies.set(SESSION_COOKIE_NAME, admin_token)
    r_reject = await client.post(f"/api/admin/users/{alice_id}/reject")
    assert r_reject.status_code == 200
    assert r_reject.json()["user"]["status"] == "rejected"

    client.cookies.set(SESSION_COOKIE_NAME, alice_token)
    r_rejected_req = await client.get("/api/admin/users")
    assert r_rejected_req.status_code == 403
    assert r_rejected_req.json()["code"] == "ACCOUNT_REJECTED"


async def test_migration_007_preserves_existing_v6_data(tmp_path: Path) -> None:
    """v6 veritabanına 007 uygulandığında mevcut tüm portföy/ayar/alarm/backtest verileri 0 kayıpla korunur."""
    import aiosqlite

    from app.db.database import MIGRATIONS_DIR, Database

    db_file = tmp_path / "upgrade_v6_to_v7.db"

    # Yalnızca 001..006 migration'larını uygula ve örnek veri ekle
    async with aiosqlite.connect(str(db_file), isolation_level=None) as conn:
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys = ON;")
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            ver = int(path.name.split("_", 1)[0])
            if ver >= 7:
                continue
            await conn.executescript(path.read_text(encoding="utf-8"))
            await conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, '2026-01-01T00:00:00Z')",
                (ver, path.name),
            )

        await conn.execute(
            """
            INSERT INTO portfolio_settings (
                id, initial_balance_usd, cash_usd, spot_fee_pct, auto_trade_enabled,
                max_open_positions, max_window_risk_usd, kelly_fraction,
                tp_pct, sl_pct, min_edge_bps, max_spread_pct, default_trade_usd, updated_at
            ) VALUES (1, 2500.0, 1750.5, 0.15, 1, 5, 200.0, 0.30, 40.0, 20.0, 300.0, 6.0, 50.0, '2026-01-01T00:00:00Z')
            """
        )
        await conn.execute(
            """
            INSERT OR REPLACE INTO portfolios (
                id, display_name, initial_balance_usd, cash_usd,
                ai_enabled, ai_risk_profile, ai_schedule_minutes, created_at, updated_at
            ) VALUES
                ('USER', 'Senin Portföyün', 2500.0, 1750.5, 0, 'BALANCED', 60, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
                ('AI', 'Yapay Zekâ Portföyü', 2500.0, 2123.4, 1, 'AGGRESSIVE', 30, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """
        )
        await conn.execute(
            """
            INSERT INTO price_alerts (symbol, condition, target_value, status, note, created_at)
            VALUES ('BTCUSDT', 'PRICE_ABOVE', 120000.0, 'ACTIVE', 'hedef', '2026-01-01T00:00:00Z')
            """
        )

    # Database.connect() 007 migration'ını otomatik uygular ve PRAGMA foreign_key_check yapar
    db = Database(str(db_file))
    await db.connect()
    try:
        admin = await db.fetchone("SELECT * FROM users WHERE id = 1")
        assert admin is not None
        assert admin["email"] == "tuncay.arpaci@gmail.com"
        assert admin["role"] == "admin"
        assert admin["status"] == "active"

        p_user = await db.get_portfolio("USER")
        p_ai = await db.get_portfolio("AI")
        assert p_user["user_id"] == 1 and p_user["slot"] == "USER" and p_user["cash_usd"] == 1750.5
        assert p_ai["user_id"] == 1 and p_ai["slot"] == "AI" and p_ai["cash_usd"] == 2123.4

        ps = await db.get_settings(user_id=1)
        assert ps["initial_balance_usd"] == 2500.0
        assert ps["spot_fee_pct"] == 0.15
        assert ps["auto_trade_enabled"] == 1

        alert = await db.fetchone("SELECT * FROM price_alerts WHERE symbol = 'BTCUSDT'")
        assert alert is not None
        assert alert["user_id"] == 1
    finally:
        await db.close()


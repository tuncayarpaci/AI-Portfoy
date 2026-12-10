from __future__ import annotations

import asyncio
import math
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.db.database import Database, utc_now_iso
from app.main import create_app
from app.market.tefas_catalog import (
    TEFAS_BULK_PRICE_URL,
    TEFAS_RETURNS_URL,
    TefasCatalogEntry,
    TefasCatalogService,
    normalize_tr_search_key,
)


def _make_entry(
    symbol: str,
    *,
    fund_type: str = "YAT",
    title: str | None = None,
    category: str | None = "Hisse Senedi Şemsiye Fonu",
    tefas_traded: bool = True,
    risk_level: int | None = 6,
    price_try: float | None = 10.0,
    prev_price_try: float | None = 9.8,
    daily_change_pct: float | None = 2.04,
    price_date: str | None = "2026-12-10",
    aum_try: float | None = 500_000_000.0,
    investor_count: int | None = 12000,
    return_1m_pct: float | None = 5.0,
    return_3m_pct: float | None = 12.0,
    return_6m_pct: float | None = 25.0,
    return_ytd_pct: float | None = 40.0,
    return_1y_pct: float | None = 60.0,
    return_3y_pct: float | None = 180.0,
    return_5y_pct: float | None = 400.0,
    updated_at: str | None = None,
) -> TefasCatalogEntry:
    t = title or f"{symbol} Test Fonu"
    return TefasCatalogEntry(
        symbol=symbol.upper(),
        fund_type=fund_type.upper(),
        title=t,
        search_key=normalize_tr_search_key(f"{symbol} {t} {category or ''}"),
        category=category,
        tefas_traded=tefas_traded,
        risk_level=risk_level,
        price_try=price_try,
        prev_price_try=prev_price_try,
        daily_change_pct=daily_change_pct,
        price_date=price_date,
        aum_try=aum_try,
        investor_count=investor_count,
        return_1m_pct=return_1m_pct,
        return_3m_pct=return_3m_pct,
        return_6m_pct=return_6m_pct,
        return_ytd_pct=return_ytd_pct,
        return_1y_pct=return_1y_pct,
        return_3y_pct=return_3y_pct,
        return_5y_pct=return_5y_pct,
        updated_at=updated_at or utc_now_iso(),
    )


async def _seed_catalog_db(app: Any, entries: list[TefasCatalogEntry]) -> None:
    catalog: TefasCatalogService = app.state.tefas_catalog
    await catalog._persist_entries(entries)
    await catalog.load_from_db()


# --- Issue #1: Migration ve Ayarlar ---


@pytest.mark.asyncio
async def test_migration_008_creates_table_indexes_and_is_idempotent(tmp_path: Path) -> None:
    db_file = tmp_path / "mig008.db"
    db = Database(str(db_file))
    await db.connect()
    try:
        assert await db.get_journal_mode() == "wal"

        tbl = await db.fetchone(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'tefas_fund_catalog'"
        )
        assert tbl is not None

        idx_rows = await db.fetchall(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'tefas_fund_catalog'"
        )
        idx_names = {r["name"] for r in idx_rows}
        for expected in (
            "idx_tefas_cat_type_traded",
            "idx_tefas_cat_category",
            "idx_tefas_cat_ret1y",
            "idx_tefas_cat_risk",
        ):
            assert expected in idx_names

        # Idempotent tekrar uygulama
        mig_path = Path(__file__).resolve().parent.parent / "app" / "db" / "migrations" / "008_tefas_catalog.sql"
        await db.conn.executescript(mig_path.read_text(encoding="utf-8"))
        fk = await db.fetchall("PRAGMA foreign_key_check;")
        assert fk == []
    finally:
        await db.close()

    s = Settings(app_env="test", enable_live_feeds=False)
    assert s.tefas_catalog_enabled is True
    assert s.tefas_catalog_ttl_sec == 7200
    assert math.isclose(s.tefas_catalog_request_delay_sec, 2.0)


# --- Issue #2: TefasCatalogService ---


def test_normalize_tr_search_key() -> None:
    assert normalize_tr_search_key("İŞ PORTFÖY ALTIN FONU") == "is portfoy altin fonu"
    assert normalize_tr_search_key("İSTANBUL   IŞIK   ÇĞÖŞÜ") == "istanbul isik cgosu"
    assert normalize_tr_search_key("  Altın  ") == "altin"
    assert normalize_tr_search_key(None) == ""


@pytest.mark.asyncio
async def test_catalog_merge_holiday_lookback_and_sqlite_persistence(tmp_path: Path) -> None:
    db = Database(str(tmp_path / "cat_merge.db"))
    await db.connect()
    try:
        settings = Settings(
            app_env="test",
            database_path=str(tmp_path / "cat_merge.db"),
            enable_live_feeds=False,
            tefas_catalog_request_delay_sec=0.0,
        )
        svc = TefasCatalogService(settings, db)
        svc._retry_base_delay_sec = 0.001

        calls: list[tuple[str, dict[str, Any]]] = []

        async def mock_http_post_raw(url: str, payload: dict[str, Any], _headers: dict[str, str], session=None):
            calls.append((url, dict(payload)))
            if url == TEFAS_RETURNS_URL:
                ft = payload["fonTipi"]
                islem = payload["islem"]
                if ft == "YAT" and islem == 1:
                    return 200, {
                        "resultList": [
                            {
                                "fonKodu": "AU1",
                                "fonUnvan": "A1 CAPİTAL PORTFÖY ALTIN FONU",
                                "fonTurAciklama": "Kıymetli Madenler Şemsiye Fonu",
                                "tefasDurum": True,
                                "getiri1a": 4.5,
                                "getiri3a": 11.2,
                                "getiri6a": 22.0,
                                "getiriyb": 35.1,
                                "getiri1y": 55.5,
                                "getiri3y": None,
                                "getiri5y": None,
                                "riskDegeri": "6",
                            }
                        ]
                    }, False
                if ft == "EMK" and islem == 1:
                    return 200, {
                        "resultList": [
                            {
                                "fonKodu": "AEB",
                                "fonUnvan": "AGESA HAYAT EMEKLİLİK BORÇLANMA FONU",
                                "fonTurAciklama": "Borçlanma Araçları",
                                "tefasDurum": True,
                                "getiri1a": 2.1,
                                "getiri1y": 42.0,
                                "riskDegeri": "3",
                            }
                        ]
                    }, False
                if ft == "BYF" and islem == 1:
                    return 200, {
                        "resultList": [
                            {
                                "fonKodu": "ZPX",
                                "fonUnvan": "ZİRAAT PORTFÖY BIST 30 BYF",
                                "fonTurAciklama": "Borsa Yatırım Fonu",
                                "tefasDurum": True,
                                "getiri1a": 3.0,
                                "getiri1y": 38.0,
                                "riskDegeri": "7",
                            }
                        ]
                    }, False
                if ft == "YAT" and islem == 0:
                    return 200, {
                        "resultList": [
                            {
                                "fonKodu": "OZL",
                                "fonUnvan": "ÖZEL SERBEST YATIRIM FONU",
                                "fonTurAciklama": "Serbest Şemsiye Fonu",
                                "tefasDurum": False,
                                "getiri1y": 80.0,
                                "riskDegeri": "7",
                            }
                        ]
                    }, False
                return 200, {"resultList": []}, False

            if url == TEFAS_BULK_PRICE_URL:
                # Ilk gunde tatil ("Index 0 out of bounds") don, sonraki 2 is gununde fiyat don
                ft = payload["fonTipi"]
                if not hasattr(mock_http_post_raw, "day_counter"):
                    mock_http_post_raw.day_counter = {}
                c = mock_http_post_raw.day_counter.get(ft, 0)
                mock_http_post_raw.day_counter[ft] = c + 1
                if c == 0:
                    return 200, {
                        "errorMessage": "Index 0 out of bounds for length 0",
                        "resultList": None,
                    }, False
                if ft == "YAT":
                    price = 10.50 if c == 1 else 10.00
                    date_iso = "2026-12-09" if c == 1 else "2026-12-08"
                    return 200, {
                        "resultList": [
                            {
                                "fonKodu": "AU1",
                                "tarih": date_iso,
                                "fiyat": price,
                                "kisiSayisi": 4500,
                                "portfoyBuyukluk": 950_000_000.0,
                            },
                            {
                                "fonKodu": "OZL",
                                "tarih": date_iso,
                                "fiyat": 20.0 if c == 1 else 19.0,
                                "kisiSayisi": 25,
                                "portfoyBuyukluk": 100_000_000.0,
                            },
                        ]
                    }, False
                if ft == "EMK":
                    price = 5.10 if c == 1 else 5.00
                    date_iso = "2026-12-09" if c == 1 else "2026-12-08"
                    return 200, {
                        "resultList": [
                            {
                                "fonKodu": "AEB",
                                "tarih": date_iso,
                                "fiyat": price,
                                "kisiSayisi": 12000,
                                "portfoyBuyukluk": 300_000_000.0,
                            }
                        ]
                    }, False
                if ft == "BYF":
                    price = 102.0 if c == 1 else 100.0
                    date_iso = "2026-12-09" if c == 1 else "2026-12-08"
                    return 200, {
                        "resultList": [
                            {
                                "fonKodu": "ZPX",
                                "tarih": date_iso,
                                "fiyat": price,
                                "kisiSayisi": 800,
                                "portfoyBuyukluk": 400_000_000.0,
                            }
                        ]
                    }, False
            return 404, None, False

        svc._http_post_raw = mock_http_post_raw  # type: ignore[method-assign]
        res = await svc.refresh_now(force=True)
        assert res["status"] == "refreshed"
        assert res["count"] == 4
        assert res["is_stale"] is False

        au1 = svc.get_entry("AU1")
        assert au1 is not None
        assert au1.fund_type == "YAT"
        assert au1.tefas_traded is True
        assert au1.risk_level == 6
        assert math.isclose(au1.price_try or 0.0, 10.50)
        assert math.isclose(au1.prev_price_try or 0.0, 10.00)
        assert math.isclose(au1.daily_change_pct or 0.0, 5.0)
        assert au1.investor_count == 4500
        assert au1.return_1y_pct == 55.5
        assert au1.is_tradable() is True

        aeb = svc.get_entry("AEB")
        assert aeb is not None
        assert aeb.fund_type == "EMK"
        assert aeb.is_tradable() is False

        ozl = svc.get_entry("OZL")
        assert ozl is not None
        assert ozl.tefas_traded is False

        # Yeni servis ornegi SQLite'tan aninda yuklemeli
        svc2 = TefasCatalogService(settings, db)
        loaded = await svc2.load_from_db()
        assert loaded == 4
        assert svc2.get_entry("AU1") is not None
        assert svc2.get_fund_type("AEB") == "EMK"
        assert svc2.get_fund_type("ZPX") == "BYF"
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_catalog_akamai_challenge_429_backoff_and_stale_preservation(tmp_path: Path) -> None:
    db = Database(str(tmp_path / "cat_challenge.db"))
    await db.connect()
    try:
        settings = Settings(
            app_env="test",
            database_path=str(tmp_path / "cat_challenge.db"),
            enable_live_feeds=False,
            tefas_catalog_request_delay_sec=0.0,
        )
        svc = TefasCatalogService(settings, db)
        svc._retry_base_delay_sec = 0.001
        svc._max_retries = 3

        # Once mevcut gecerli bir kayit koyalim
        existing = [_make_entry("MAC", title="Marmara Capital")]
        await svc._persist_entries(existing)
        await svc.load_from_db()
        assert svc.count == 1

        warmup_called = 0
        attempts = 0

        async def mock_warmup(session=None):
            nonlocal warmup_called
            warmup_called += 1

        async def mock_failing_post(_url, _payload, _headers, session=None):
            nonlocal attempts
            attempts += 1
            if attempts % 2 == 1:
                # Akamai bos HTML challenge
                return 200, None, True
            # 429 rate-limit
            return 429, None, False

        svc._warmup_cookies = mock_warmup  # type: ignore[method-assign]
        svc._http_post_raw = mock_failing_post  # type: ignore[method-assign]

        res = await svc.refresh_now(force=True)
        assert res["status"] == "failed_kept_stale"
        assert res["is_stale"] is True
        assert warmup_called >= 1
        # Mevcut katalog verisi silinmemis olmali!
        assert svc.count == 1
        assert svc.get_entry("MAC") is not None
        assert svc.is_stale is True
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_catalog_single_flight_prevents_parallel_duplicate_fetches(tmp_path: Path) -> None:
    db = Database(str(tmp_path / "cat_sf.db"))
    await db.connect()
    try:
        settings = Settings(
            app_env="test",
            database_path=str(tmp_path / "cat_sf.db"),
            enable_live_feeds=False,
            tefas_catalog_request_delay_sec=0.0,
        )
        svc = TefasCatalogService(settings, db)
        fetch_count = 0

        async def slow_fetch():
            nonlocal fetch_count
            fetch_count += 1
            await asyncio.sleep(0.05)
            return [_make_entry("AFT")]

        svc._fetch_full_catalog = slow_fetch  # type: ignore[method-assign]

        r1, r2, r3 = await asyncio.gather(
            svc.refresh_now(force=False),
            svc.refresh_now(force=False),
            svc.refresh_now(force=False),
        )
        assert fetch_count == 1
        statuses = {r1["status"], r2["status"], r3["status"]}
        assert "refreshed" in statuses
        assert svc.count == 1
    finally:
        await db.close()


# --- Issue #3: Screener API & Admin Refresh ---


@pytest.mark.asyncio
async def test_screener_api_filters_sorting_turkish_search_and_leaders(app_client) -> None:
    client, app = app_client
    entries = [
        _make_entry(
            "AFT",
            fund_type="YAT",
            title="AK PORTFÖY YENİ TEKNOLOJİLER YABANCI HİSSE FONU",
            category="Hisse Senedi Şemsiye Fonu",
            risk_level=6,
            price_try=3.50,
            daily_change_pct=1.80,
            return_1m_pct=8.5,
            return_1y_pct=72.4,
            aum_try=2_500_000_000.0,
            investor_count=45000,
        ),
        _make_entry(
            "TI1",
            fund_type="YAT",
            title="İŞ PORTFÖY PARA PİYASASI FONU",
            category="Para Piyasası Şemsiye Fonu",
            risk_level=1,
            price_try=2.10,
            daily_change_pct=0.14,
            return_1m_pct=4.1,
            return_1y_pct=52.0,
            aum_try=8_000_000_000.0,
            investor_count=90000,
        ),
        _make_entry(
            "AU1",
            fund_type="YAT",
            title="A1 CAPİTAL PORTFÖY ALTIN FONU",
            category="Kıymetli Madenler Şemsiye Fonu",
            risk_level=6,
            price_try=10.50,
            daily_change_pct=-0.50,
            return_1m_pct=-1.2,
            return_1y_pct=65.0,
            aum_try=900_000_000.0,
            investor_count=15000,
        ),
        _make_entry(
            "DBZ",
            fund_type="YAT",
            title="DENİZ PORTFÖY BORÇLANMA ARAÇLARI FONU",
            category="Borçlanma Araçları Şemsiye Fonu",
            risk_level=3,
            price_try=None,  # Fiyati yok -> tradable=False ve siralamada sonda olmali
            daily_change_pct=None,
            return_1m_pct=3.0,
            return_1y_pct=None,
            aum_try=300_000_000.0,
            investor_count=2000,
        ),
        _make_entry(
            "OZL",
            fund_type="YAT",
            title="ÖZEL SERBEST HİSSE FONU",
            category="Serbest Şemsiye Fonu",
            tefas_traded=False,
            risk_level=7,
            price_try=15.0,
            return_1y_pct=120.0,
        ),
        _make_entry(
            "AEB",
            fund_type="EMK",
            title="AGESA EMEKLİLİK ALTIN FONU",
            category="Kıymetli Madenler",
            risk_level=5,
            price_try=5.0,
            return_1y_pct=62.0,
        ),
        _make_entry(
            "ZPX",
            fund_type="BYF",
            title="ZİRAAT BIST 30 BORSA YATIRIM FONU",
            category="Borsa Yatırım Fonu",
            risk_level=7,
            price_try=100.0,
            return_1y_pct=48.0,
        ),
    ]
    await _seed_catalog_db(app, entries)

    # 1. Varsayilan: YAT + tefas_traded=1 + return_1y desc (None sonda)
    r = await client.get("/api/market/tefas/screener")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 4
    assert body["total_count"] == 4
    assert [it["symbol"] for it in body["items"]] == ["AFT", "AU1", "TI1", "DBZ"]
    assert body["type_counts"] == {"YAT": 4, "EMK": 1, "BYF": 1, "KATILIM": 0}
    assert body["meta"]["tefas_traded_count"] == 6
    assert body["meta"]["non_tefas_count"] == 1
    assert len(body["category_leaders"]) == 4

    # in_watchlist & tradable dogrulamasi
    aft_item = body["items"][0]
    assert aft_item["in_watchlist"] is True  # AFT varsayilan izleme listesinde
    assert aft_item["tradable"] is True
    dbz_item = body["items"][-1]
    assert dbz_item["symbol"] == "DBZ"
    assert dbz_item["tradable"] is False  # price_try is None

    # 2. return_1y asc -> None hala en sonda olmali!
    r_asc = await client.get("/api/market/tefas/screener?sort_by=return_1y_pct&sort_dir=asc")
    assert r_asc.status_code == 200
    assert [it["symbol"] for it in r_asc.json()["items"]] == ["TI1", "AU1", "AFT", "DBZ"]

    # 3. include_non_tefas=true -> OZL dahil ve 120% ile birinci
    r_non = await client.get("/api/market/tefas/screener?include_non_tefas=true")
    assert r_non.status_code == 200
    assert r_non.json()["total"] == 5
    assert r_non.json()["items"][0]["symbol"] == "OZL"
    assert r_non.json()["items"][0]["tefas_traded"] is False

    # 4. Turkce duyarsiz arama: "is portfoy" -> TI1, "altin" -> AU1 + AEB (ALL'da)
    r_tr = await client.get("/api/market/tefas/screener?q=is+portfoy")
    assert r_tr.status_code == 200
    assert [it["symbol"] for it in r_tr.json()["items"]] == ["TI1"]

    r_altin = await client.get("/api/market/tefas/screener?fund_type=ALL&q=altin")
    assert r_altin.status_code == 200
    syms_altin = {it["symbol"] for it in r_altin.json()["items"]}
    assert syms_altin == {"AU1", "AEB"}

    # 5. EMK tradable=False, BYF tradable=True
    r_emk = await client.get("/api/market/tefas/screener?fund_type=EMK")
    assert r_emk.status_code == 200
    assert r_emk.json()["items"][0]["symbol"] == "AEB"
    assert r_emk.json()["items"][0]["tradable"] is False

    r_byf = await client.get("/api/market/tefas/screener?fund_type=BYF")
    assert r_byf.status_code == 200
    assert r_byf.json()["items"][0]["symbol"] == "ZPX"
    assert r_byf.json()["items"][0]["tradable"] is True

    # 6. Risk filtresi ve sayfalama
    r_risk = await client.get("/api/market/tefas/screener?min_risk=1&max_risk=3")
    assert r_risk.status_code == 200
    assert {it["symbol"] for it in r_risk.json()["items"]} == {"TI1", "DBZ"}

    r_page = await client.get("/api/market/tefas/screener?page=2&page_size=2")
    assert r_page.status_code == 200
    assert r_page.json()["total_pages"] == 2
    assert len(r_page.json()["items"]) == 2

    # 7. Hata yollari
    r_bad_risk = await client.get("/api/market/tefas/screener?min_risk=5&max_risk=2")
    assert r_bad_risk.status_code == 400
    assert r_bad_risk.json()["code"] == "INVALID_RISK_RANGE"

    r_bad_sort = await client.get("/api/market/tefas/screener?sort_by=not_a_column")
    assert r_bad_sort.status_code == 400
    assert r_bad_sort.json()["code"] == "INVALID_SORT_BY"


@pytest.mark.asyncio
async def test_screener_refresh_admin_only_and_cooldown(tmp_path: Path) -> None:
    db_file = tmp_path / "auth_refresh.db"
    settings = Settings(
        app_env="test",
        database_path=str(db_file),
        static_dir=str(tmp_path / "no_static"),
        enable_live_feeds=False,
        auth_enabled=True,
        session_secret="x" * 40,
        tefas_catalog_refresh_cooldown_sec=60,
    )
    app = create_app(settings_override=settings)
    async with app.router.lifespan_context(app):
        # Mock refresh
        async def mock_fetch():
            return [_make_entry("AFT")]

        app.state.tefas_catalog._fetch_full_catalog = mock_fetch  # type: ignore[method-assign]

        # Normal kullanici + oturum olustur
        from app.auth.session import SESSION_COOKIE_NAME, create_session_token

        db = app.state.db
        now = utc_now_iso()
        async with db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO users (id, google_sub, email, name, role, status, created_at, approved_at)
                VALUES (2, 'sub-u2', 'user2@example.com', 'Normal User', 'user', 'active', ?, ?)
                """,
                (now, now),
            )
        user_token = create_session_token(
            user_id=2,
            email="user2@example.com",
            role="user",
            secret=settings.session_secret,
        )
        admin_token = create_session_token(
            user_id=1,
            email=settings.admin_email,
            role="admin",
            secret=settings.session_secret,
        )

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Admin olmayan -> 403
            r_user = await client.post(
                "/api/market/tefas/screener/refresh",
                cookies={SESSION_COOKIE_NAME: user_token},
            )
            assert r_user.status_code == 403

            # Admin -> 200 refreshed
            r_admin = await client.post(
                "/api/market/tefas/screener/refresh",
                cookies={SESSION_COOKIE_NAME: admin_token},
            )
            assert r_admin.status_code == 200
            assert r_admin.json()["status"] == "refreshed"
            assert r_admin.json()["count"] == 1

            # Hemen ardindan tekrar -> 429 cooldown
            r_cool = await client.post(
                "/api/market/tefas/refresh",
                cookies={SESSION_COOKIE_NAME: admin_token},
            )
            assert r_cool.status_code == 429
            assert r_cool.json()["code"] == "REFRESH_COOLDOWN"


# --- Issue #4: Mevcut Entegrasyonlar & EMK Kurali ---


@pytest.mark.asyncio
async def test_catalog_integrations_fundamentals_history_watchlist_and_emk_block(app_client) -> None:
    client, app = app_client
    long_title = "YAPI KREDİ PORTFÖY YABANCI TEKNOLOJİ SEKTÖRÜ HİSSE SENEDİ SERBEST VE ÖZEL UZUN UNVANLI YATIRIM FONU TEST 2026"
    assert len(long_title) > 80

    entries = [
        _make_entry(
            "KTF",
            fund_type="YAT",
            title=long_title,
            category="Hisse Senedi Şemsiye Fonu",
            price_try=7.0,  # fx=35 -> $0.20/pay
            prev_price_try=6.8,
            return_1m_pct=9.1,
            return_3m_pct=21.4,
            return_6m_pct=34.0,
            return_ytd_pct=48.2,
            return_1y_pct=88.5,
            risk_level=6,
            aum_try=1_200_000_000.0,
            investor_count=18500,
        ),
        _make_entry(
            "ZPX",
            fund_type="BYF",
            title="ZİRAAT PORTFÖY BIST 30 BYF",
            category="Borsa Yatırım Fonu",
            price_try=35.0,  # fx=35 -> $1.00/pay
            prev_price_try=34.0,
            return_1y_pct=50.0,
            risk_level=7,
        ),
        _make_entry(
            "AEB",
            fund_type="EMK",
            title="AGESA HAYAT EMEKLİLİK ALTIN FONU",
            category="Kıymetli Madenler",
            price_try=5.0,
            prev_price_try=4.9,
            return_1y_pct=61.0,
            risk_level=5,
        ),
    ]
    await _seed_catalog_db(app, entries)

    # 1. Izleme listesi disi EMK ve BYF icin fundamentals -> allow_fetch=True, asset_class=TEFAS_FUND, dogru fonTipi
    captured_detail_types: list[tuple[str, str]] = []

    async def mock_tefas_post(_url: str, payload: dict[str, Any], _headers: dict[str, str]):
        captured_detail_types.append((str(payload.get("fonKodu")), str(payload.get("fonTipi"))))
        return 200, {
            "resultList": [
                {"fonKodu": payload["fonKodu"], "tarih": "2026-12-01", "fiyat": 4.5, "hs": 80.0, "km": 20.0},
                {"fonKodu": payload["fonKodu"], "tarih": "2026-12-10", "fiyat": 5.0, "hs": 80.0, "km": 20.0},
            ]
        }

    app.state.tefas_feed._http_post_json = mock_tefas_post
    app.state.fundamentals_service.settings.enable_live_feeds = True

    f_emk = await client.get("/api/market/fundamentals/AEB")
    assert f_emk.status_code == 200
    f_body = f_emk.json()
    assert f_body["asset_class"] == "TEFAS_FUND"
    assert f_body["fund_type"] == "EMK"
    assert f_body["risk_level"] == 5
    assert f_body["return_1y_pct"] == 61.0
    assert any(code == "AEB" and ftype == "EMK" for code, ftype in captured_detail_types)

    # 2. Izleme listesi disi BYF ve EMK icin history -> Yahoo'ya dusmeden dogru fonTipi ile TEFAS
    hist_types: list[tuple[str, str]] = []

    async def mock_hist_post(_url: str, payload: dict[str, Any], _headers: dict[str, str]):
        hist_types.append((str(payload.get("fonKodu")), str(payload.get("fonTipi"))))
        return 200, {
            "resultList": [
                {"fonKodu": payload["fonKodu"], "tarih": "2026-12-08", "fiyat": 34.0},
                {"fonKodu": payload["fonKodu"], "tarih": "2026-12-09", "fiyat": 34.5},
                {"fonKodu": payload["fonKodu"], "tarih": "2026-12-10", "fiyat": 35.0},
            ]
        }

    app.state.history_service._http_post_json = mock_hist_post
    h_byf = await client.get("/api/market/history/ZPX?range=1m")
    assert h_byf.status_code == 200
    h_body = h_byf.json()
    assert h_body["asset_class"] == "TEFAS_FUND"
    assert h_body["currency"] == "TRY"
    assert h_body["source"] == "tefas"
    assert len(h_body["points"]) == 3
    assert any(code == "ZPX" and ftype == "BYF" for code, ftype in hist_types)

    # 3. Izleme listesinde OLMAYAN YAT (KTF) ve BYF (ZPX) dogrudan satin alinabilir + portfoy ozetinde degerlenir
    app.state.tefas_feed.settings.enable_live_feeds = False  # Katalog fallback'ini de test et!
    buy_yat = await client.post(
        "/api/spot/order",
        json={"symbol": "KTF", "action": "BUY", "amount_usd": 100.0},
    )
    assert buy_yat.status_code == 201
    assert buy_yat.json()["asset_type"] == "TEFAS_FUND"
    assert buy_yat.json()["currency"] == "TRY"

    buy_byf = await client.post(
        "/api/spot/order",
        json={"symbol": "ZPX", "action": "BUY", "amount_usd": 50.0},
    )
    assert buy_byf.status_code == 201
    assert buy_byf.json()["asset_type"] == "TEFAS_FUND"

    summary = (await client.get("/api/portfolio/summary")).json()
    assert summary["funds_usd"] > 149.0

    # Screener'da held_quantity > 0 gorunmeli
    sc_after = (await client.get("/api/market/tefas/screener?fund_type=ALL&q=KTF")).json()
    assert sc_after["items"][0]["held_quantity"] > 0

    # 4. Uzun unvanli (>80 karakter) YAT ve EMK fonu izleme listesine eklenebilir
    wl_ktf = await client.post(
        "/api/spot/watchlist",
        json={"symbol": "KTF", "display_name": long_title, "market_hint": "TEFAS"},
    )
    assert wl_ktf.status_code == 201
    assert wl_ktf.json()["display_name"] == long_title

    wl_emk = await client.post(
        "/api/spot/watchlist",
        json={"symbol": "AEB", "market_hint": "TEFAS"},
    )
    assert wl_emk.status_code == 201
    assert wl_emk.json()["symbol"] == "AEB"

    # 5. EMK fonu — izleme listesinde OLSA BILE — BUY ve SELL ile 400 EMK_TRADE_NOT_ALLOWED doner!
    emk_buy = await client.post(
        "/api/spot/order",
        json={"symbol": "AEB", "action": "BUY", "amount_usd": 50.0},
    )
    assert emk_buy.status_code == 400
    assert emk_buy.json()["code"] == "EMK_TRADE_NOT_ALLOWED"

    emk_sell = await client.post(
        "/api/spot/order",
        json={"symbol": "AEB", "action": "SELL", "quantity": 1.0},
    )
    assert emk_sell.status_code == 400
    assert emk_sell.json()["code"] == "EMK_TRADE_NOT_ALLOWED"


# --- Issue #5: TEFAS 1-Ay Tarih Araligi Siniri, Chunking & 429 Backoff ---


def test_tefas_history_chunk_limits_and_windows() -> None:
    from datetime import datetime, timezone

    from app.market.history_service import (
        TEFAS_CHUNK_DAYS,
        TEFAS_MAX_CHUNKS,
        TEFAS_RANGE_DAYS,
        VALID_HISTORY_RANGES,
        build_tefas_date_windows,
    )

    assert TEFAS_CHUNK_DAYS <= 28
    assert TEFAS_RANGE_DAYS["1m"] <= 28

    ref = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    for rng in VALID_HISTORY_RANGES:
        windows, truncated = build_tefas_date_windows(TEFAS_RANGE_DAYS[rng], ref)
        assert 1 <= len(windows) <= TEFAS_MAX_CHUNKS
        for start_dt, end_dt in windows:
            span_days = (end_dt - start_dt).days
            assert 0 <= span_days <= 28, f"{rng} penceresi 28 gunu asti: {span_days}"
        # Pencereler ortusmemeli (yeniden eskiye)
        for prev_win, next_win in zip(windows, windows[1:]):
            assert next_win[1] < prev_win[0]
        if rng == "1m":
            assert len(windows) == 1
            assert truncated is False
        elif rng == "3m":
            assert len(windows) == 4
            assert truncated is False
        elif rng == "5y":
            assert len(windows) == TEFAS_MAX_CHUNKS
            assert truncated is True


@pytest.mark.asyncio
async def test_tefas_history_service_chunks_sequential_and_429_backoff(app_client) -> None:
    from datetime import datetime

    client, app = app_client
    await _seed_catalog_db(app, [_make_entry("AFT", fund_type="YAT")])

    svc = app.state.history_service
    svc._tefas_chunk_delay_sec = 0.0
    svc._tefas_retry_base_delay_sec = 0.001
    svc._tefas_max_retries = 2

    recorded_spans_1m: list[int] = []

    async def mock_post_1m(_url: str, payload: dict[str, Any], _headers: dict[str, str]):
        d1 = datetime.strptime(payload["basTarih"], "%Y%m%d")
        d2 = datetime.strptime(payload["bitTarih"], "%Y%m%d")
        span = (d2 - d1).days
        recorded_spans_1m.append(span)
        assert span <= 28
        return 200, {
            "resultList": [
                {"fonKodu": "AFT", "tarih": payload["basTarih"], "fiyat": 3.10},
                {"fonKodu": "AFT", "tarih": payload["bitTarih"], "fiyat": 3.50},
            ]
        }

    svc._http_post_json = mock_post_1m
    r_1m = await client.get("/api/market/history/AFT?range=1m")
    assert r_1m.status_code == 200
    b_1m = r_1m.json()
    assert b_1m["source"] == "tefas"
    assert len(recorded_spans_1m) == 1
    assert recorded_spans_1m[0] == 28
    assert len(b_1m["points"]) == 2

    # 3m -> 4 sirali chunk, her biri <= 28 gun, 1 kez 429 gelirse backoff ile basarili donmeli
    active_calls = 0
    max_concurrency = 0
    recorded_spans_3m: list[int] = []
    injected_429 = False

    async def mock_post_3m(_url: str, payload: dict[str, Any], _headers: dict[str, str]):
        nonlocal active_calls, max_concurrency, injected_429
        active_calls += 1
        max_concurrency = max(max_concurrency, active_calls)
        try:
            await asyncio.sleep(0.005)
            d1 = datetime.strptime(payload["basTarih"], "%Y%m%d")
            d2 = datetime.strptime(payload["bitTarih"], "%Y%m%d")
            span = (d2 - d1).days
            assert span <= 28
            if not injected_429 and len(recorded_spans_3m) == 1:
                injected_429 = True
                return 429, None
            recorded_spans_3m.append(span)
            return 200, {
                "resultList": [
                    {"fonKodu": "AFT", "tarih": payload["basTarih"], "fiyat": 2.90 + len(recorded_spans_3m) * 0.1},
                    {"fonKodu": "AFT", "tarih": payload["bitTarih"], "fiyat": 3.00 + len(recorded_spans_3m) * 0.1},
                ]
            }
        finally:
            active_calls -= 1

    svc._http_post_json = mock_post_3m
    r_3m = await client.get("/api/market/history/AFT?range=3m")
    assert r_3m.status_code == 200
    b_3m = r_3m.json()
    assert max_concurrency == 1  # Paralel degil, sirali cekim
    assert injected_429 is True
    assert len(recorded_spans_3m) == 4
    assert all(s <= 28 for s in recorded_spans_3m)
    assert len(b_3m["points"]) >= 4


@pytest.mark.asyncio
async def test_tefas_fetch_fund_detail_uses_catalog_and_respects_1m_limit(app_client) -> None:
    from datetime import datetime

    from app.market.tefas_feed import TEFAS_ALLOCATION_URL, TEFAS_API_URL

    _client, app = app_client
    await _seed_catalog_db(
        app,
        [_make_entry("YAY", return_1m_pct=6.5, return_3m_pct=15.0, return_1y_pct=78.0)],
    )

    calls: list[tuple[str, dict[str, Any]]] = []

    async def mock_post(url: str, payload: dict[str, Any], _headers: dict[str, str]):
        calls.append((url, dict(payload)))
        d1 = datetime.strptime(payload["basTarih"], "%Y%m%d")
        d2 = datetime.strptime(payload["bitTarih"], "%Y%m%d")
        assert (d2 - d1).days <= 28
        if url == TEFAS_ALLOCATION_URL:
            return 200, {"resultList": [{"tarih": "2026-12-10", "yhs": 90.0, "d": 10.0}]}
        return 200, {
            "resultList": [
                {"fonKodu": payload["fonKodu"], "tarih": payload["basTarih"], "fiyat": 10.0},
                {"fonKodu": payload["fonKodu"], "tarih": payload["bitTarih"], "fiyat": 11.0},
            ]
        }

    app.state.tefas_feed._http_post_json = mock_post

    # 1. Katalogda kayitli fon -> TEFAS_API_URL cagrilmadan katalog getirileri + allocation donmeli
    detail_yay = await app.state.tefas_feed.fetch_fund_detail("YAY")
    assert detail_yay is not None
    assert detail_yay["return_1m_pct"] == 6.5
    assert detail_yay["return_3m_pct"] == 15.0
    assert detail_yay["return_1y_pct"] == 78.0
    assert detail_yay["allocation"][0]["label"] == "Yabancı Hisse"
    assert [u for u, _ in calls] == [TEFAS_ALLOCATION_URL]

    # 2. Katalogda olmayan fon -> fallback TEFAS_API_URL <= 28 gun ile cagrilmali
    calls.clear()
    detail_xyz = await app.state.tefas_feed.fetch_fund_detail("XYZ")
    assert detail_xyz is not None
    assert detail_xyz["return_1m_pct"] == 10.0
    assert any(u == TEFAS_API_URL for u, _ in calls)
    for _u, pl in calls:
        d1 = datetime.strptime(pl["basTarih"], "%Y%m%d")
        d2 = datetime.strptime(pl["bitTarih"], "%Y%m%d")
        assert (d2 - d1).days <= 28

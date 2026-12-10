from __future__ import annotations

import time
from typing import Any

import pytest

from app.market.bist_participation import (
    BistParticipationService,
    normalize_bist_symbol,
    parse_bist_index_csv,
)
from app.market.tefas_catalog import TefasCatalogEntry, is_participation_fund, normalize_tr_search_key
from app.market.yahoo_feed import StockQuote


def _make_entry(
    symbol: str,
    *,
    fund_type: str = "YAT",
    title: str = "Ornek Fon",
    category: str | None = "Hisse Senedi Şemsiye Fonu",
    tefas_traded: bool = True,
    price_try: float = 10.0,
    return_1y_pct: float = 45.0,
) -> TefasCatalogEntry:
    return TefasCatalogEntry(
        symbol=symbol,
        fund_type=fund_type,
        title=title,
        search_key=normalize_tr_search_key(f"{symbol} {title} {category or ''}"),
        category=category,
        tefas_traded=tefas_traded,
        risk_level=5,
        price_try=price_try,
        prev_price_try=price_try * 0.99,
        daily_change_pct=1.01,
        price_date="2026-04-10",
        aum_try=100_000_000.0,
        investor_count=1250,
        return_1m_pct=4.5,
        return_3m_pct=12.0,
        return_6m_pct=24.0,
        return_ytd_pct=18.0,
        return_1y_pct=return_1y_pct,
        return_3y_pct=140.0,
        return_5y_pct=310.0,
        updated_at="2026-04-10T12:00:00Z",
        is_participation=is_participation_fund(title, category),
    )


class TestTefasParticipationHelper:
    @pytest.mark.parametrize(
        ("title", "category", "expected"),
        [
            ("Kuveyt Türk Portföy Katılım Hisse Senedi Fonu", "Hisse Senedi Şemsiye Fonu", True),
            ("Ziraat Portföy Altın Fonu", "Katılım Şemsiye Fonu", True),
            ("Albaraka Portföy FAİZSİZ Kısa Vadeli Kira Sertifikası Fonu", "Katılım Şemsiye Fonu", True),
            ("Türkiye Hayat Emeklilik KATILIM Dengeli Emeklilik Yatırım Fonu", "Emeklilik", True),
            ("Ziraat Portföy Katılım 30 Borsa Yatırım Fonu", "Borsa Yatırım Fonları", True),
            ("Ak Portföy Yeni Teknolojiler Yabancı Hisse Fonu", "Hisse Senedi Şemsiye Fonu", False),
            ("İş Portföy BIST Banka Endeksi Hisse Senedi Fonu", "Hisse Senedi Şemsiye Fonu", False),
            ("Garanti Portföy Para Piyasası Fonu", "Para Piyasası Şemsiye Fonu", False),
            ("Örnek Katılımcı Özel Fonu", "Serbest Şemsiye Fonu", False),
            (None, None, False),
            ("", "", False),
        ],
    )
    def test_is_participation_fund(self, title: str | None, category: str | None, expected: bool) -> None:
        assert is_participation_fund(title, category) is expected


class TestBistParticipationCsvParser:
    def test_parse_bist_index_csv_two_headers_and_dot_e_conversion(self) -> None:
        sample_csv = (
            "\ufeffBÜLTEN KODU;BÜLTEN ADI;ENDEKS KODU;ENDEKS ADI;TARİH\n"
            "STOCK CODE;STOCK NAME;INDEX CODE;INDEX NAME;DATE\n"
            "ASELS.E;ASELSAN;XKTUM;BIST KATILIM TUM;2026-04-10\n"
            "ASELS.E;ASELSAN;XK100;BIST KATILIM 100;2026-04-10\n"
            "ASELS.E;ASELSAN;XK050;BIST KATILIM 50;2026-04-10\n"
            "ASELS.E;ASELSAN;XK030;BIST KATILIM 30;2026-04-10\n"
            "BIMAS.E;BIM MAGAZALAR;XKTUM;BIST KATILIM TUM;2026-04-10\n"
            "BIMAS.E;BIM MAGAZALAR;XK030;BIST KATILIM 30;2026-04-10\n"
            "GARAN.E;GARANTI BANKASI;XU100;BIST 100;2026-04-10\n"
            "GARAN.E;GARANTI BANKASI;XBANK;BIST BANKA;2026-04-10\n"
        )
        indices, as_of_date = parse_bist_index_csv(sample_csv)
        assert as_of_date == "2026-04-10"
        assert set(indices.keys()) == {"XKTUM", "XK100", "XK050", "XK030"}
        assert "ASELS.IS" in indices["XKTUM"]
        assert "ASELS.IS" in indices["XK030"]
        assert "BIMAS.IS" in indices["XKTUM"]
        assert "BIMAS.IS" in indices["XK030"]
        assert "GARAN.IS" not in indices["XKTUM"]

    def test_normalize_bist_symbol(self) -> None:
        assert normalize_bist_symbol("ASELS.E") == "ASELS.IS"
        assert normalize_bist_symbol("asels") == "ASELS.IS"
        assert normalize_bist_symbol("ASELS.IS") == "ASELS.IS"
        assert normalize_bist_symbol("") == ""

    async def test_service_fallback_and_sqlite_persistence(self, app_client: tuple[Any, Any]) -> None:
        _, app = app_client
        svc: BistParticipationService = app.state.bist_participation

        # Empty DB initially -> static fallback active & stale
        assert svc.using_fallback is True
        assert svc.is_stale is True
        assert svc.is_participation_stock("ASELS.IS") is True
        assert svc.is_participation_stock("ASELS") is True
        assert svc.is_participation_stock("GARAN.IS") is False

        # Mock live CSV fetch & persist to SQLite
        sample_csv = (
            "BÜLTEN KODU;ENDEKS KODU;TARİH\n"
            "STOCK CODE;INDEX CODE;DATE\n"
            "ASELS.E;XKTUM;2026-04-10\n"
            "ASELS.E;XK030;2026-04-10\n"
            "KRDMD.E;XKTUM;2026-04-10\n"
        )

        async def _fake_fetch() -> str:
            return sample_csv

        svc._fetch_csv_text = _fake_fetch  # type: ignore[method-assign]
        res = await svc.refresh_now(force=True)
        assert res["status"] == "refreshed"
        assert res["is_stale"] is False
        assert svc.using_fallback is False
        assert svc.is_participation_stock("ASELS.IS") is True
        assert svc.get_participation_indices("ASELS") == ["XKTUM", "XK030"]
        assert svc.is_participation_stock("BIMAS.IS") is False  # static fallback replaced

        # New instance loads from SQLite with 0 network calls
        svc2 = BistParticipationService(app.state.settings, app.state.db)
        loaded = await svc2.load_from_db()
        assert loaded == 2
        assert svc2.using_fallback is False
        assert svc2.is_stale is False
        assert svc2.get_participation_indices("ASELS.IS") == ["XKTUM", "XK030"]
        assert svc2.is_participation_stock("KRDMD") is True


class TestParticipationApiEndpoints:
    async def test_tefas_screener_katilim_filter_and_counts(self, app_client: tuple[Any, Any]) -> None:
        client, app = app_client
        entries = [
            _make_entry(
                "KZL",
                fund_type="YAT",
                title="Kuveyt Türk Portföy Altın Katılım Fonu",
                category="Katılım Şemsiye Fonu",
                tefas_traded=True,
                return_1y_pct=72.0,
            ),
            _make_entry(
                "KEH",
                fund_type="EMK",
                title="Türkiye Hayat Emeklilik Katılım Hisse Emeklilik Fonu",
                category="Emeklilik",
                tefas_traded=True,
                return_1y_pct=55.0,
            ),
            _make_entry(
                "ZPK",
                fund_type="BYF",
                title="Ziraat Portföy Katılım 30 Borsa Yatırım Fonu",
                category="Borsa Yatırım Fonları",
                tefas_traded=True,
                return_1y_pct=48.0,
            ),
            _make_entry(
                "KNX",
                fund_type="YAT",
                title="Özel Katılım Serbest Fonu",
                category="Katılım Şemsiye Fonu",
                tefas_traded=False,
                return_1y_pct=60.0,
            ),
            _make_entry(
                "AFT",
                fund_type="YAT",
                title="Ak Portföy Yeni Teknolojiler Yabancı Hisse Fonu",
                category="Hisse Senedi Şemsiye Fonu",
                tefas_traded=True,
                return_1y_pct=65.0,
            ),
        ]
        app.state.tefas_catalog.set_entries_for_test(entries)

        # fund_type=KATILIM (default include_non_tefas=false)
        r = await client.get("/api/market/tefas/screener?fund_type=KATILIM")
        assert r.status_code == 200
        body = r.json()
        assert body["type_counts"]["KATILIM"] == 3
        assert body["counts_by_type"]["KATILIM"] == 3
        syms = [it["symbol"] for it in body["items"]]
        assert set(syms) == {"KZL", "KEH", "ZPK"}
        assert all(it["is_participation"] is True for it in body["items"])

        # include_non_tefas=true includes KNX too
        r2 = await client.get("/api/market/tefas/screener?fund_type=KATILIM&include_non_tefas=true")
        assert r2.status_code == 200
        body2 = r2.json()
        assert body2["type_counts"]["KATILIM"] == 4
        assert {it["symbol"] for it in body2["items"]} == {"KZL", "KEH", "ZPK", "KNX"}

        # fund_type=ALL exposes is_participation=False for conventional funds
        r3 = await client.get("/api/market/tefas/screener?fund_type=ALL")
        assert r3.status_code == 200
        by_sym = {it["symbol"]: it for it in r3.json()["items"]}
        assert by_sym["AFT"]["is_participation"] is False
        assert by_sym["KZL"]["is_participation"] is True

    async def test_watchlist_discover_and_fundamentals_participation_fields(
        self, app_client: tuple[Any, Any]
    ) -> None:
        client, app = app_client

        # Seed deterministic BIST participation constituents
        app.state.bist_participation.set_constituents_for_test(
            {
                "XKTUM": {"ASELS.IS", "BIMAS.IS"},
                "XK030": {"ASELS.IS"},
            },
            as_of_date="2026-04-10",
        )

        # Seed TEFAS catalog entries (one participation, one conventional)
        app.state.tefas_catalog.set_entries_for_test(
            [
                _make_entry(
                    "KZL",
                    fund_type="YAT",
                    title="Kuveyt Türk Portföy Altın Katılım Fonu",
                    category="Katılım Şemsiye Fonu",
                ),
                _make_entry(
                    "AFT",
                    fund_type="YAT",
                    title="Ak Portföy Yeni Teknolojiler Yabancı Hisse Fonu",
                    category="Hisse Senedi Şemsiye Fonu",
                ),
            ]
        )

        # Seed quote for ASELS.IS (already in default watchlist) and add KZL (TEFAS participation)
        app.state.yahoo_feed.set_quote(
            StockQuote(
                symbol="ASELS.IS",
                asset_type="BIST_STOCK",
                display_name="Aselsan",
                currency="TRY",
                price_local=95.0,
                prev_close=92.0,
                change_pct=3.26,
                sparkline=[92.0, 93.5, 95.0],
                market_closed=False,
                is_stale=False,
                fetched_at_mono=time.monotonic(),
            )
        )

        r_add_tefas = await client.post(
            "/api/spot/watchlist",
            json={"symbol": "KZL", "display_name": "Kuveyt Türk Katılım Altın Fonu", "market_hint": "TEFAS"},
        )
        assert r_add_tefas.status_code == 201

        # 1. GET /api/spot/watchlist
        r_wl = await client.get("/api/spot/watchlist")
        assert r_wl.status_code == 200
        assets_by_sym = {a["symbol"]: a for a in r_wl.json()["assets"]}

        assert assets_by_sym["ASELS.IS"]["is_participation"] is True
        assert assets_by_sym["ASELS.IS"]["participation_indices"] == ["XKTUM", "XK030"]
        assert assets_by_sym["THYAO.IS"]["is_participation"] is False
        assert assets_by_sym["THYAO.IS"]["participation_indices"] == []
        assert assets_by_sym["AAPL"]["is_participation"] is False
        assert assets_by_sym["AAPL"]["participation_indices"] == []
        assert assets_by_sym["KZL"]["is_participation"] is True
        assert assets_by_sym["KZL"]["participation_indices"] == []

        # 2. GET /api/market/discover
        r_disc_bist = await client.get("/api/market/discover?category=bist_value")
        assert r_disc_bist.status_code == 200
        bist_map = {it["symbol"]: it for it in r_disc_bist.json()["items"]}
        assert bist_map["ASELS.IS"]["is_participation"] is True
        assert bist_map["ASELS.IS"]["participation_indices"] == ["XKTUM", "XK030"]
        assert bist_map["BIMAS.IS"]["is_participation"] is True
        assert bist_map["BIMAS.IS"]["participation_indices"] == ["XKTUM"]
        assert bist_map["GARAN.IS"]["is_participation"] is False
        assert bist_map["GARAN.IS"]["participation_indices"] == []

        r_disc_tefas = await client.get("/api/market/discover?category=tefas_top")
        assert r_disc_tefas.status_code == 200
        tefas_items = r_disc_tefas.json()["items"]
        assert len(tefas_items) > 0
        for it in tefas_items:
            assert "is_participation" in it
            assert "participation_indices" in it
            assert isinstance(it["is_participation"], bool)
            assert isinstance(it["participation_indices"], list)

        # 3. GET /api/market/fundamentals/{symbol}
        # Seed in-memory fundamentals & KAP cache so test never hits live network
        now_mono = time.monotonic()
        fsvc = app.state.fundamentals_service
        fsvc._fundamentals_mem["ASELS.IS"] = (
            now_mono,
            {"symbol": "ASELS.IS", "asset_class": "BIST_STOCK", "pe_ratio": 18.5, "source": "TEST", "is_stale": False},
        )
        fsvc._kap_mem["ASELS.IS"] = (now_mono, [])
        fsvc._fundamentals_mem["GARAN.IS"] = (
            now_mono,
            {"symbol": "GARAN.IS", "asset_class": "BIST_STOCK", "pe_ratio": 5.2, "source": "TEST", "is_stale": False},
        )
        fsvc._kap_mem["GARAN.IS"] = (now_mono, [])
        fsvc._fundamentals_mem["KZL"] = (
            now_mono,
            {"symbol": "KZL", "asset_class": "TEFAS_FUND", "return_1y_pct": 72.0, "source": "TEST", "is_stale": False},
        )
        fsvc._fundamentals_mem["AFT"] = (
            now_mono,
            {"symbol": "AFT", "asset_class": "TEFAS_FUND", "return_1y_pct": 65.0, "source": "TEST", "is_stale": False},
        )

        r_fund_asels = await client.get("/api/market/fundamentals/ASELS.IS")
        assert r_fund_asels.status_code == 200
        body_asels = r_fund_asels.json()
        assert body_asels["is_participation"] is True
        assert body_asels["participation_indices"] == ["XKTUM", "XK030"]

        r_fund_garan = await client.get("/api/market/fundamentals/GARAN.IS")
        assert r_fund_garan.status_code == 200
        body_garan = r_fund_garan.json()
        assert body_garan["is_participation"] is False
        assert body_garan["participation_indices"] == []

        r_fund_kzl = await client.get("/api/market/fundamentals/KZL")
        assert r_fund_kzl.status_code == 200
        body_kzl = r_fund_kzl.json()
        assert body_kzl["is_participation"] is True
        assert body_kzl["participation_indices"] == []

        r_fund_aft = await client.get("/api/market/fundamentals/AFT")
        assert r_fund_aft.status_code == 200
        body_aft = r_fund_aft.json()
        assert body_aft["is_participation"] is False
        assert body_aft["participation_indices"] == []

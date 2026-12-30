from __future__ import annotations

from typing import Any, Literal

import orjson

from app.db.database import Database, utc_now_iso
from app.errors import (
    AppError,
    ConflictError,
    InsufficientQuantityError,
    MarketUnavailableError,
    NotFoundError,
)
from app.market.store import OPTION_SYMBOLS, MarketStore
from app.market.tefas_catalog import is_participation_fund
from app.market.tefas_feed import TefasFeedClient, is_valid_tefas_code
from app.market.yahoo_feed import YahooFeedClient, infer_stock_meta, is_valid_yahoo_symbol

GOLD_SYMBOL_ALIASES: dict[str, str] = {
    "XAUUSD": "XAUUSD",
    "XAU_ONS": "XAUUSD",
    "XAUTRY_GR": "XAUTRY_GR",
    "XAU_GRAM": "XAUTRY_GR",
}

CRYPTO_SPOT_SYMBOLS: frozenset[str] = frozenset(OPTION_SYMBOLS)


def normalize_spot_symbol(symbol: str) -> str:
    sym = symbol.upper().strip()
    return GOLD_SYMBOL_ALIASES.get(sym, sym)


def is_valid_spot_symbol(symbol: str) -> bool:
    sym = symbol.upper().strip()
    return sym in GOLD_SYMBOL_ALIASES or sym in CRYPTO_SPOT_SYMBOLS or is_valid_yahoo_symbol(sym)


def _market_label_for_asset(asset_type: str) -> str:
    mapping = {
        "BIST_STOCK": "BIST",
        "US_STOCK": "US",
        "WORLD_STOCK": "WORLD",
        "COMMODITY": "COMMODITY",
        "GOLD": "GOLD",
        "CRYPTO_SPOT": "CRYPTO",
        "TEFAS_FUND": "TEFAS",
    }
    return mapping.get(asset_type, "US")


def _parse_cached_tefas_allocation_json(
    raw_alloc: Any,
) -> tuple[list[dict[str, Any]], str | None, float | None, int | None]:
    if not raw_alloc:
        return [], None, None, None
    try:
        parsed = orjson.loads(raw_alloc)
    except Exception:
        return [], None, None, None
    if isinstance(parsed, list):
        items = [x for x in parsed if isinstance(x, dict)]
        return items, None, None, None
    if isinstance(parsed, dict):
        raw_items = parsed.get("items")
        items = [x for x in raw_items if isinstance(x, dict)] if isinstance(raw_items, list) else []
        raw_date = parsed.get("allocation_date")
        alloc_date = raw_date if (isinstance(raw_date, str) and raw_date) else None
        raw_aum = parsed.get("aum_try")
        aum_try = (
            float(raw_aum)
            if (isinstance(raw_aum, (int, float)) and not isinstance(raw_aum, bool) and float(raw_aum) > 0)
            else None
        )
        raw_inv = parsed.get("investor_count")
        inv_count = (
            int(raw_inv)
            if (isinstance(raw_inv, (int, float)) and not isinstance(raw_inv, bool))
            else None
        )
        return items, alloc_date, aum_try, inv_count
    return [], None, None, None


class SpotService:
    """Gold, Crypto Spot, US/BIST/World stocks, Commodities & TEFAS funds spot trading service."""

    def __init__(
        self,
        db: Database,
        store: MarketStore,
        yahoo: YahooFeedClient,
        tefas: TefasFeedClient | None = None,
        tefas_catalog: Any = None,
        bist_participation: Any = None,
    ) -> None:
        self.db = db
        self.store = store
        self.yahoo = yahoo
        self.tefas = tefas
        self.tefas_catalog = tefas_catalog
        self.bist_participation = bist_participation

    async def get_quotes(self) -> dict[str, Any]:
        fx = self.store.usd_try_rate
        gold = self.store.gold_quotes()
        rows = await self.db.fetchall("SELECT * FROM watchlist_symbols ORDER BY is_default DESC, symbol ASC")

        tefas_fc_map: dict[
            str, tuple[list[dict[str, Any]], str | None, float | None, int | None]
        ] = {}
        try:
            fc_rows = await self.db.fetchall(
                """
                SELECT symbol, allocation_json
                FROM fundamentals_cache
                WHERE asset_class = 'TEFAS_FUND' AND allocation_json IS NOT NULL
                """
            )
            for fc_row in fc_rows:
                fc_sym = str(fc_row["symbol"]).upper().strip()
                if fc_sym:
                    tefas_fc_map[fc_sym] = _parse_cached_tefas_allocation_json(
                        fc_row.get("allocation_json")
                    )
        except Exception:
            tefas_fc_map = {}

        missing_tefas_alloc = False

        stocks: list[dict[str, Any]] = []
        crypto: list[dict[str, Any]] = []
        funds: list[dict[str, Any]] = []
        assets: list[dict[str, Any]] = []

        for row in rows:
            sym = str(row["symbol"])
            atype = str(row["asset_type"])
            currency = str(row["currency"])
            data_source = str(row.get("data_source") or "YAHOO").upper()

            if data_source == "TEFAS":
                tquote = await self.tefas.get_quote(sym, allow_network=False) if self.tefas else None
                if tquote is not None:
                    price_local = tquote.price_local
                    prev_close = tquote.prev_close
                    change_pct = tquote.change_pct
                    sparkline = tquote.sparkline
                    is_stale = tquote.is_stale
                    fetched_at = tquote.fetched_at_iso
                else:
                    price_local = float(row["last_price"]) if row["last_price"] is not None else 0.0
                    prev_close = float(row["prev_close"]) if row["prev_close"] is not None else price_local
                    change_pct = (
                        round(((price_local - prev_close) / prev_close) * 100.0, 2)
                        if prev_close > 0
                        else 0.0
                    )
                    sparkline = [price_local] if price_local > 0 else []
                    is_stale = True
                    fetched_at = row["last_fetched_at"]

                price_usd = round(price_local / fx, 6) if (fx > 0 and price_local > 0) else 0.0
                cat_entry = self.tefas_catalog.get_entry(sym) if self.tefas_catalog is not None else None
                tefas_is_part = (
                    bool(cat_entry.is_participation)
                    if cat_entry is not None
                    else is_participation_fund(row["display_name"], None)
                )

                sym_upper = sym.upper().strip()
                alloc, alloc_date = (
                    self.tefas.get_cached_allocation(sym_upper)
                    if self.tefas is not None
                    else ([], None)
                )
                fc_alloc, fc_date, fc_aum, fc_inv = tefas_fc_map.get(
                    sym_upper, ([], None, None, None)
                )
                if not alloc and fc_alloc:
                    alloc = fc_alloc
                    alloc_date = fc_date
                elif alloc and alloc_date is None and fc_date is not None:
                    alloc_date = fc_date

                if not alloc:
                    missing_tefas_alloc = True

                if tquote is not None and tquote.aum_try is not None and tquote.aum_try > 0:
                    aum_try: float | None = tquote.aum_try
                elif cat_entry is not None and cat_entry.aum_try is not None and cat_entry.aum_try > 0:
                    aum_try = cat_entry.aum_try
                else:
                    aum_try = fc_aum

                if tquote is not None and tquote.investor_count is not None:
                    investor_count: int | None = tquote.investor_count
                elif cat_entry is not None and cat_entry.investor_count is not None:
                    investor_count = cat_entry.investor_count
                else:
                    investor_count = fc_inv

                risk_level = cat_entry.risk_level if cat_entry is not None else None
                category = cat_entry.category if cat_entry is not None else None

                item = {
                    "symbol": sym,
                    "asset_type": "TEFAS_FUND",
                    "market": "TEFAS",
                    "display_name": row["display_name"],
                    "currency": "TRY",
                    "price_local": round(price_local, 6),
                    "price_usd": price_usd,
                    "prev_close": round(prev_close, 6),
                    "change_pct": change_pct,
                    "sparkline": sparkline,
                    "market_closed": False,
                    "market_open": True,
                    "is_stale": is_stale,
                    "stale": is_stale,
                    "source": "TEFAS",
                    "last_fetched_at": fetched_at,
                    "is_default": bool(row["is_default"]),
                    "is_participation": tefas_is_part,
                    "participation_indices": [],
                    "allocation": alloc,
                    "allocation_date": alloc_date,
                    "aum_try": aum_try,
                    "investor_count": investor_count,
                    "risk_level": risk_level,
                    "category": category,
                }
                funds.append(item)
                assets.append(item)
                continue

            if data_source == "BINANCE":
                if sym == "XAUUSD":
                    price_local = float(gold["ons"]["price_usd"])
                    price_usd = price_local
                    change_pct = float(gold["ons"]["change_24h_pct"])
                    sparkline = list(gold["ons"]["sparkline"])
                    prev_close = round(price_local / (1.0 + change_pct / 100.0), 4) if (price_local > 0 and abs(1.0 + change_pct / 100.0) > 1e-6) else price_local
                    is_stale = price_local <= 0
                    source = str(gold["ons"]["source"])
                elif sym == "XAUTRY_GR":
                    price_local = float(gold["gram"]["price_try"])
                    price_usd = float(gold["gram"]["price_usd"])
                    change_pct = float(gold["gram"]["change_24h_pct"])
                    sparkline = list(gold["gram"]["sparkline"])
                    prev_close = round(price_local / (1.0 + change_pct / 100.0), 4) if (price_local > 0 and abs(1.0 + change_pct / 100.0) > 1e-6) else price_local
                    is_stale = price_local <= 0 or price_usd <= 0
                    source = str(gold["gram"]["source"])
                else:
                    st = self.store.get(sym)
                    price_local = round(st.price, 4) if (st and st.price > 0) else 0.0
                    price_usd = price_local
                    prev_close = round(st.open_24h, 4) if (st and st.open_24h > 0) else price_local
                    change_pct = round(st.change_24h_pct, 2) if st else 0.0
                    sparkline = list(st.sparkline) if st else []
                    is_stale = price_local <= 0
                    source = "Binance 7/24"

                item = {
                    "symbol": sym,
                    "asset_type": atype,
                    "market": _market_label_for_asset(atype),
                    "display_name": row["display_name"],
                    "currency": currency,
                    "price_local": round(price_local, 4),
                    "price_usd": round(price_usd, 4),
                    "prev_close": round(prev_close, 4),
                    "change_pct": change_pct,
                    "sparkline": sparkline,
                    "market_closed": False,
                    "market_open": True,
                    "is_stale": is_stale,
                    "stale": is_stale,
                    "source": source,
                    "last_fetched_at": None,
                    "is_default": bool(row["is_default"]),
                    "is_participation": False,
                    "participation_indices": [],
                }
                assets.append(item)
                if atype == "CRYPTO_SPOT":
                    crypto.append(item)
                continue

            quote = await self.yahoo.get_quote(sym, allow_network=False)
            if quote is not None:
                price_local = quote.price_local
                prev_close = quote.prev_close
                change_pct = quote.change_pct
                sparkline = quote.sparkline
                market_closed = quote.market_closed
                is_stale = quote.is_stale
                fetched_at = quote.fetched_at_iso
            else:
                price_local = float(row["last_price"]) if row["last_price"] is not None else 0.0
                prev_close = float(row["prev_close"]) if row["prev_close"] is not None else price_local
                change_pct = (
                    round(((price_local - prev_close) / prev_close) * 100.0, 2)
                    if prev_close > 0
                    else 0.0
                )
                sparkline = [price_local] if price_local > 0 else []
                market_closed = True
                is_stale = True
                fetched_at = row["last_fetched_at"]

            if currency == "TRY":
                price_usd = round(price_local / fx, 4) if (fx > 0 and price_local > 0) else 0.0
            else:
                price_usd = round(price_local, 4)

            if (atype == "BIST_STOCK" or sym.endswith(".IS")) and self.bist_participation is not None:
                is_part = bool(self.bist_participation.is_participation_stock(sym))
                part_indices = list(self.bist_participation.get_participation_indices(sym))
            else:
                is_part = False
                part_indices = []

            item = {
                "symbol": sym,
                "asset_type": atype,
                "market": _market_label_for_asset(atype),
                "display_name": row["display_name"],
                "currency": currency,
                "price_local": round(price_local, 4),
                "price_usd": price_usd,
                "prev_close": round(prev_close, 4),
                "change_pct": change_pct,
                "sparkline": sparkline,
                "market_closed": market_closed,
                "market_open": not market_closed,
                "is_stale": is_stale,
                "stale": is_stale,
                "source": "Yahoo Finance",
                "last_fetched_at": fetched_at,
                "is_default": bool(row["is_default"]),
                "is_participation": is_part,
                "participation_indices": part_indices,
            }
            stocks.append(item)
            assets.append(item)

        if (
            missing_tefas_alloc
            and self.tefas is not None
            and self.tefas.settings.enable_live_feeds
        ):
            self.tefas.trigger_bulk_allocations_background()

        return {
            "usd_try_rate": round(fx, 4),
            "gold": gold,
            "crypto": crypto,
            "funds": funds,
            "stocks": stocks,
            "assets": assets,
        }

    async def _resolve_spot_pricing(
        self, raw_symbol: str
    ) -> tuple[str, str, str, float, float, bool]:
        """Return (symbol, asset_type, currency, price_local, fx_rate, market_closed)."""
        if not is_valid_spot_symbol(raw_symbol):
            raise AppError(f"Geçersiz sembol formatı: {raw_symbol}", status_code=400, code="INVALID_SYMBOL")
        sym = normalize_spot_symbol(raw_symbol)
        if sym == "XAUUSD":
            price = self.store.xau_usd
            if price <= 0:
                raise MarketUnavailableError("XAUUSD (PAXGUSDT) canlı fiyatı hazır değil")
            return sym, "GOLD", "USD", price, 1.0, False

        if sym == "XAUTRY_GR":
            price_try = self.store.xau_try_gram
            fx = self.store.usd_try_rate
            if price_try <= 0 or fx <= 0:
                raise MarketUnavailableError("XAUTRY_GR (PAXG×USDTTRY) canlı fiyatı hazır değil")
            return sym, "GOLD", "TRY", price_try, fx, False

        if sym in CRYPTO_SPOT_SYMBOLS:
            st = self.store.get(sym)
            if st is None or st.price <= 0:
                raise MarketUnavailableError(f"{sym} Binance canlı fiyatı hazır değil")
            return sym, "CRYPTO_SPOT", "USD", st.price, 1.0, False

        wl_row = await self.db.fetchone(
            "SELECT asset_type, data_source FROM watchlist_symbols WHERE symbol = ?",
            (sym,),
        )
        cat_row: dict[str, Any] | None = None
        try:
            cat_row = await self.db.fetchone(
                "SELECT fund_type, title, price_try, prev_price_try, tefas_traded FROM tefas_fund_catalog WHERE symbol = ?",
                (sym,),
            )
        except Exception:
            cat_row = None

        if cat_row and str(cat_row.get("fund_type") or "").upper() == "EMK":
            raise AppError(
                "Emeklilik fonları (EMK) yalnızca inceleme amaçlıdır; sanal al/sat yapılamaz.",
                status_code=400,
                code="EMK_TRADE_NOT_ALLOWED",
            )

        is_wl_tefas = bool(
            wl_row and (wl_row.get("data_source") == "TEFAS" or wl_row.get("asset_type") == "TEFAS_FUND")
        )
        is_cat_tradable = bool(
            cat_row and str(cat_row.get("fund_type") or "").upper() in ("YAT", "BYF")
        )
        if is_wl_tefas or is_cat_tradable:
            fund_type = str(cat_row["fund_type"]).upper() if cat_row and cat_row.get("fund_type") else None
            tquote = None
            if self.tefas is not None:
                tquote = await self.tefas.get_quote(sym, allow_network=True, fund_type=fund_type)
            price_local = (
                tquote.price_local
                if (tquote is not None and tquote.price_local > 0)
                else (
                    float(cat_row["price_try"])
                    if (cat_row and cat_row.get("price_try") and float(cat_row["price_try"]) > 0)
                    else 0.0
                )
            )
            if price_local <= 0:
                if self.tefas is None and not is_cat_tradable:
                    raise MarketUnavailableError(f"{sym} TEFAS veri servisi hazır değil")
                raise MarketUnavailableError(f"{sym} için TEFAS fon fiyatı alınamadı")
            fx = self.store.usd_try_rate
            if fx <= 0:
                raise MarketUnavailableError("TEFAS/TRY işlemi için canlı USDTTRY kuru hazır değil")
            return sym, "TEFAS_FUND", "TRY", price_local, fx, False

        quote = await self.yahoo.get_quote(sym, allow_network=True)
        if quote is None or quote.price_local <= 0:
            raise MarketUnavailableError(f"{sym} için fiyat verisi alınamadı")

        asset_type = quote.asset_type
        if wl_row and wl_row.get("asset_type") in ("US_STOCK", "BIST_STOCK", "WORLD_STOCK", "COMMODITY"):
            asset_type = str(wl_row["asset_type"])

        fx = 1.0
        if quote.currency == "TRY":
            fx = self.store.usd_try_rate
            if fx <= 0:
                raise MarketUnavailableError("BIST/TRY işlemi için canlı USDTTRY kuru hazır değil")

        return (
            quote.symbol,
            asset_type,
            quote.currency,
            quote.price_local,
            fx,
            quote.market_closed,
        )

    async def execute_order(
        self,
        symbol: str,
        action: Literal["BUY", "SELL"],
        amount_usd: float | None = None,
        quantity: float | None = None,
        portfolio_id: str = "USER",
    ) -> dict[str, Any]:
        pid = portfolio_id.upper()
        sym, asset_type, currency, price_local, fx_rate, market_closed = await self._resolve_spot_pricing(symbol)
        settings_row = await self.db.get_settings()
        fee_pct = float(settings_row["spot_fee_pct"])
        now_iso = utc_now_iso()

        if action == "BUY":
            if amount_usd is not None:
                total_debit_usd = round(float(amount_usd), 4)
                fee_usd = round(total_debit_usd * (fee_pct / 100.0), 6)
                gross_usd = round(total_debit_usd - fee_usd, 6)
                if gross_usd <= 0:
                    raise AppError("İşlem tutarı çok düşük", status_code=400, code="INVALID_AMOUNT")
                qty = round((gross_usd * fx_rate) / price_local, 8)
            else:
                qty = round(float(quantity or 0.0), 8)
                if qty <= 0:
                    raise AppError("Adet pozitif olmalıdır", status_code=400, code="INVALID_QUANTITY")
                gross_usd = round((qty * price_local) / fx_rate, 6)
                fee_usd = round(gross_usd * (fee_pct / 100.0), 6)
                total_debit_usd = round(gross_usd + fee_usd, 6)

            price_usd = price_local / fx_rate

            async with self.db.transaction() as conn:
                cash_after = await self.db.debit_cash_in_tx(conn, total_debit_usd, portfolio_id=pid)
                existing = await (
                    await conn.execute(
                        "SELECT * FROM spot_positions WHERE portfolio_id = ? AND symbol = ?",
                        (pid, sym),
                    )
                ).fetchone()

                if existing is not None:
                    old_qty = float(existing["quantity"])
                    old_avg_local = float(existing["avg_cost_local"])
                    old_cost_usd = float(existing["cost_basis_usd"])

                    new_qty = round(old_qty + qty, 8)
                    new_avg_local = round(((old_qty * old_avg_local) + (qty * price_local)) / new_qty, 6)
                    new_cost_usd = round(old_cost_usd + total_debit_usd, 6)
                    new_avg_usd = round(new_cost_usd / new_qty, 6)

                    await conn.execute(
                        """
                        UPDATE spot_positions
                        SET quantity = ?, avg_cost_local = ?, avg_cost_usd = ?,
                            cost_basis_usd = ?, entry_fx_rate = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (new_qty, new_avg_local, new_avg_usd, new_cost_usd, fx_rate, now_iso, existing["id"]),
                    )
                    pos_id = int(existing["id"])
                    avg_local_out = new_avg_local
                else:
                    avg_usd = round(total_debit_usd / qty, 6) if qty > 0 else round(price_usd, 6)
                    cur = await conn.execute(
                        """
                        INSERT INTO spot_positions (
                            portfolio_id, symbol, asset_type, currency, quantity, avg_cost_local,
                            avg_cost_usd, cost_basis_usd, entry_fx_rate, opened_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            pid,
                            sym,
                            asset_type,
                            currency,
                            qty,
                            round(price_local, 6),
                            avg_usd,
                            total_debit_usd,
                            fx_rate,
                            now_iso,
                            now_iso,
                        ),
                    )
                    pos_id = int(cur.lastrowid)
                    avg_local_out = round(price_local, 6)

                t_cur = await conn.execute(
                    """
                    INSERT INTO trades (
                        portfolio_id, asset_type, symbol, action, side, currency, quantity,
                        price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd,
                        close_reason, ref_id, created_at
                    ) VALUES (?, ?, ?, 'BUY', 'LONG', ?, ?, ?, ?, ?, ?, 0.0, NULL, ?, ?)
                    """,
                    (
                        pid,
                        asset_type,
                        sym,
                        currency,
                        qty,
                        round(price_local, 6),
                        fx_rate,
                        round(gross_usd, 4),
                        round(fee_usd, 4),
                        pos_id,
                        now_iso,
                    ),
                )
                trade_id = int(t_cur.lastrowid)

            return {
                "portfolio_id": pid,
                "trade_id": trade_id,
                "position_id": pos_id,
                "symbol": sym,
                "asset_type": asset_type,
                "action": "BUY",
                "currency": currency,
                "quantity": qty,
                "exec_price_local": round(price_local, 4),
                "fx_rate": round(fx_rate, 4),
                "gross_usd": round(gross_usd, 2),
                "fee_usd": round(fee_usd, 4),
                "avg_cost_local": round(avg_local_out, 4),
                "realized_pnl_usd": 0.0,
                "cash_after_usd": round(cash_after, 2),
                "market_closed_warning": market_closed,
            }

        # SELL flow
        async with self.db.transaction() as conn:
            existing = await (
                await conn.execute(
                    "SELECT * FROM spot_positions WHERE portfolio_id = ? AND symbol = ?",
                    (pid, sym),
                )
            ).fetchone()
            if existing is None:
                raise InsufficientQuantityError(f"{sym} için açık spot pozisyon bulunamadı ({pid})")

            old_qty = float(existing["quantity"])
            if quantity is not None:
                sell_qty = round(float(quantity), 8)
            else:
                sell_qty = round((float(amount_usd or 0.0) * fx_rate) / price_local, 8)
                # Clamp tiny rounding overshoot if selling ~all
                if sell_qty > old_qty and (sell_qty - old_qty) <= old_qty * 0.001:
                    sell_qty = old_qty

            if sell_qty <= 0:
                raise AppError("Satış adedi pozitif olmalıdır", status_code=400, code="INVALID_QUANTITY")
            if sell_qty > old_qty + 1e-8:
                raise InsufficientQuantityError(
                    f"Yetersiz pozisyon adedi: istenen {sell_qty:.6f}, mevcut {old_qty:.6f}"
                )

            sell_qty = min(sell_qty, old_qty)
            remaining_qty = round(old_qty - sell_qty, 8)
            remaining_val_usd = (remaining_qty * price_local) / fx_rate if fx_rate > 0 else 0.0
            close_full = remaining_qty <= 1e-8 or remaining_val_usd < 0.01
            if close_full:
                sell_qty = old_qty
                remaining_qty = 0.0

            gross_usd = round((sell_qty * price_local) / fx_rate, 6)
            fee_usd = round(gross_usd * (fee_pct / 100.0), 6)
            net_proceeds_usd = round(max(0.0, gross_usd - fee_usd), 6)

            old_cost_usd = float(existing["cost_basis_usd"])
            cost_portion_usd = old_cost_usd if close_full else round(old_cost_usd * (sell_qty / old_qty), 6)
            realized_pnl_usd = round(net_proceeds_usd - cost_portion_usd, 6)

            pos_id = int(existing["id"])
            if close_full:
                cur = await conn.execute("DELETE FROM spot_positions WHERE id = ?", (pos_id,))
                if cur.rowcount != 1:
                    raise ConflictError("Spot pozisyon güncellenemedi")
            else:
                remaining_cost_usd = round(max(0.0, old_cost_usd - cost_portion_usd), 6)
                cur = await conn.execute(
                    """
                    UPDATE spot_positions
                    SET quantity = ?, cost_basis_usd = ?, updated_at = ?
                    WHERE id = ? AND quantity + 1e-8 >= ?
                    """,
                    (remaining_qty, remaining_cost_usd, now_iso, pos_id, sell_qty),
                )
                if cur.rowcount != 1:
                    raise ConflictError("Spot pozisyon güncellenemedi")

            cash_after = await self.db.credit_cash_in_tx(conn, net_proceeds_usd, portfolio_id=pid)
            t_cur = await conn.execute(
                """
                INSERT INTO trades (
                    portfolio_id, asset_type, symbol, action, side, currency, quantity,
                    price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd,
                    close_reason, ref_id, created_at
                ) VALUES (?, ?, ?, 'SELL', 'LONG', ?, ?, ?, ?, ?, ?, ?, 'SPOT_SELL', ?, ?)
                """,
                (
                    pid,
                    asset_type,
                    sym,
                    currency,
                    sell_qty,
                    round(price_local, 6),
                    fx_rate,
                    round(gross_usd, 4),
                    round(fee_usd, 4),
                    round(realized_pnl_usd, 4),
                    pos_id,
                    now_iso,
                ),
            )
            trade_id = int(t_cur.lastrowid)

        return {
            "portfolio_id": pid,
            "trade_id": trade_id,
            "position_id": pos_id,
            "symbol": sym,
            "asset_type": asset_type,
            "action": "SELL",
            "currency": currency,
            "quantity": sell_qty,
            "exec_price_local": round(price_local, 4),
            "fx_rate": round(fx_rate, 4),
            "gross_usd": round(gross_usd, 2),
            "fee_usd": round(fee_usd, 4),
            "avg_cost_local": round(float(existing["avg_cost_local"]), 4),
            "realized_pnl_usd": round(realized_pnl_usd, 2),
            "cash_after_usd": round(cash_after, 2),
            "market_closed_warning": market_closed,
        }

    async def add_watchlist_symbol(
        self,
        symbol: str,
        display_name: str | None = None,
        market_hint: Literal["AUTO", "BIST", "TEFAS", "US"] = "AUTO",
    ) -> dict[str, Any]:
        sym = symbol.upper().strip()
        hint = (market_hint or "AUTO").upper()

        if hint == "BIST" and not sym.endswith(".IS"):
            sym = f"{sym}.IS"

        if hint == "TEFAS":
            if not is_valid_tefas_code(sym):
                raise AppError(f"Geçersiz TEFAS fon kodu formatı: {sym}", status_code=400, code="INVALID_SYMBOL")
        elif not is_valid_yahoo_symbol(sym):
            raise AppError(f"Geçersiz sembol formatı: {sym}", status_code=400, code="INVALID_SYMBOL")

        existing = await self.db.fetchone("SELECT symbol FROM watchlist_symbols WHERE symbol = ?", (sym,))
        if existing is not None:
            raise ConflictError(f"{sym} zaten izleme listesinde")

        cnt_row = await self.db.fetchone("SELECT COUNT(*) AS cnt FROM watchlist_symbols")
        if cnt_row is not None and int(cnt_row["cnt"]) >= 100:
            raise AppError(
                "İzleme listesi üst sınırına ulaşıldı (maksimum 100 sembol)",
                status_code=400,
                code="WATCHLIST_LIMIT_REACHED",
            )

        data_source = "YAHOO"
        asset_type, currency = infer_stock_meta(sym)
        price_local: float | None = None
        prev_close: float | None = None
        name = display_name or sym

        if hint == "TEFAS":
            data_source = "TEFAS"
            asset_type = "TEFAS_FUND"
            currency = "TRY"
            cat_row: dict[str, Any] | None = None
            try:
                cat_row = await self.db.fetchone(
                    "SELECT fund_type, title, price_try, prev_price_try FROM tefas_fund_catalog WHERE symbol = ?",
                    (sym,),
                )
            except Exception:
                cat_row = None
            fund_type = str(cat_row["fund_type"]).upper() if cat_row and cat_row.get("fund_type") else None

            tquote = None
            if self.tefas is not None:
                tquote = self.tefas.get_cached(sym)
                if tquote is None:
                    tquote = await self.tefas.fetch_fund(
                        sym,
                        display_name=display_name,
                        persist_to_db=False,
                        fund_type=fund_type,
                    )
            if tquote is not None:
                price_local = tquote.price_local
                prev_close = tquote.prev_close
                name = display_name or tquote.display_name
            elif cat_row is not None:
                if cat_row.get("price_try") and float(cat_row["price_try"]) > 0:
                    price_local = float(cat_row["price_try"])
                    prev_close = float(cat_row.get("prev_price_try") or price_local)
                name = display_name or str(cat_row.get("title") or sym)
            elif self.yahoo.settings.enable_live_feeds:
                raise AppError(f"TEFAS fonu doğrulanamadı: {sym}", status_code=400, code="SYMBOL_NOT_FOUND")
        else:
            quote = await self.yahoo.get_quote(sym, allow_network=True)
            if quote is not None:
                asset_type = quote.asset_type
                currency = quote.currency
                price_local = quote.price_local
                prev_close = quote.prev_close
                name = display_name or quote.display_name
            elif hint == "AUTO" and "." not in sym and is_valid_tefas_code(sym) and self.yahoo.settings.enable_live_feeds:
                # Auto-fallback: try BIST (.IS) first, then TEFAS fund
                bist_sym = f"{sym}.IS"
                bist_quote = await self.yahoo.get_quote(bist_sym, allow_network=True)
                if bist_quote is not None:
                    existing_bist = await self.db.fetchone(
                        "SELECT symbol FROM watchlist_symbols WHERE symbol = ?", (bist_sym,)
                    )
                    if existing_bist is not None:
                        raise ConflictError(f"{bist_sym} zaten izleme listesinde")
                    sym = bist_sym
                    asset_type = "BIST_STOCK"
                    currency = "TRY"
                    price_local = bist_quote.price_local
                    prev_close = bist_quote.prev_close
                    name = display_name or bist_quote.display_name
                elif self.tefas is not None:
                    tquote = await self.tefas.fetch_fund(sym, display_name=display_name, persist_to_db=False)
                    if tquote is not None:
                        data_source = "TEFAS"
                        asset_type = "TEFAS_FUND"
                        currency = "TRY"
                        price_local = tquote.price_local
                        prev_close = tquote.prev_close
                        name = display_name or tquote.display_name
                    else:
                        raise AppError(
                            f"Sembol Yahoo Finance, BIST veya TEFAS üzerinde doğrulanamadı: {sym}",
                            status_code=400,
                            code="SYMBOL_NOT_FOUND",
                        )
                else:
                    raise AppError(f"Sembol doğrulanamadı: {sym}", status_code=400, code="SYMBOL_NOT_FOUND")
            elif self.yahoo.settings.enable_live_feeds:
                raise AppError(f"Sembol Yahoo Finance üzerinde doğrulanamadı: {sym}", status_code=400, code="SYMBOL_NOT_FOUND")

        now_iso = utc_now_iso()
        async with self.db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO watchlist_symbols (
                    symbol, asset_type, display_name, currency, data_source,
                    last_price, prev_close, last_fetched_at, is_default, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (sym, asset_type, name, currency, data_source, price_local, prev_close, now_iso if price_local else None, now_iso),
            )

        return {
            "symbol": sym,
            "asset_type": asset_type,
            "market": _market_label_for_asset(asset_type),
            "data_source": data_source,
            "currency": currency,
            "display_name": name,
            "price_local": price_local,
        }

    async def remove_watchlist_symbol(self, symbol: str) -> dict[str, Any]:
        sym = symbol.upper().strip()
        open_pos = await self.db.fetchone("SELECT id FROM spot_positions WHERE symbol = ?", (sym,))
        if open_pos is not None:
            raise ConflictError(f"{sym} için açık pozisyon varken izleme listesinden silinemez")

        async with self.db.transaction() as conn:
            cur = await conn.execute("DELETE FROM watchlist_symbols WHERE symbol = ?", (sym,))
            if cur.rowcount != 1:
                raise NotFoundError(f"İzleme listesinde sembol bulunamadı: {sym}")

        return {"status": "deleted", "symbol": sym}

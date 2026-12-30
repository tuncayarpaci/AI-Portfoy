from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any, Literal

import orjson
from fastapi import APIRouter, Depends, Query, Request, WebSocket, WebSocketDisconnect

from app.auth.deps import AuthUser, get_ws_active_user, is_allowed_origin, require_active_user, require_admin
from app.db.database import resolve_portfolio_id
from app.errors import AppError
from app.market.calendar_feed import VALID_CALENDAR_SCOPES, get_economic_calendar_response
from app.market.fundamentals_feed import VALID_DISCOVER_CATEGORIES
from app.market.store import OPTION_SYMBOLS, current_window_bounds
from app.market.technical_feed import VALID_TIMEFRAMES
from app.market.tefas_catalog import SORT_FIELD_MAP, is_participation_fund
from app.quant.pricing import build_symbol_market_view
from app.routers.duel import compute_duel_leader

logger = logging.getLogger(__name__)

router = APIRouter(tags=["market"])
MAX_WS_CONNECTIONS = 20
MAX_WS_PER_USER = 3
WS_REAUTH_INTERVAL_SEC = 30.0
_active_ws_count = 0
_ws_user_counts: dict[int, int] = {}
_VALID_SYMBOL_RE = re.compile(r"^[A-Z0-9]{1,12}([._-][A-Z0-9]{1,4})?$")
_TECH_SYMBOL_RE = re.compile(r"^[A-Z0-9]{1,12}([.=_-][A-Z0-9]{1,4})?$")
_HISTORY_SYMBOL_RE = re.compile(r"^\^?[A-Z0-9]{1,12}([.=_-][A-Z0-9]{1,4})?$")


async def build_market_tick_payload(app_state: Any, user_id: int = 1) -> dict[str, Any]:
    now_ms = int(time.time() * 1000)
    store = app_state.market_store
    db = app_state.db
    summary_svc = app_state.summary_service
    user_pid = resolve_portfolio_id(user_id, "USER")
    ai_pid = resolve_portfolio_id(user_id, "AI")

    store.roll_windows(now_ms)
    settings_row = await db.get_settings(user_id=1)
    start_ms, end_ms, tau_sec = current_window_bounds(now_ms)

    open_opts = await db.fetchall(
        "SELECT window_end_ms, stake_usd FROM option_positions WHERE portfolio_id = ? AND status = 'OPEN'",
        (user_pid,),
    )
    open_count = len(open_opts)
    window_risk_used = sum(
        float(r["stake_usd"]) for r in open_opts if int(r["window_end_ms"]) == end_ms
    )

    options_data: dict[str, Any] = {}
    for sym in OPTION_SYMBOLS:
        sym_state = store.get(sym)
        if sym_state is not None:
            options_data[sym] = build_symbol_market_view(
                sym_state,
                settings_row,
                now_ms=now_ms,
                open_positions_count=open_count,
                window_risk_used_usd=window_risk_used,
            )

    gold = store.gold_quotes()
    portfolio_summary = await summary_svc.get_summary(portfolio_id=user_pid)
    ai_summary = await summary_svc.get_summary(portfolio_id=ai_pid)
    user_eq = float(portfolio_summary["equity_usd"])
    ai_eq = float(ai_summary["equity_usd"])
    duel_brief = {
        "user_equity_usd": round(user_eq, 2),
        "ai_equity_usd": round(ai_eq, 2),
        "leader": compute_duel_leader(user_eq, ai_eq),
        "spread_pct": round(
            float(portfolio_summary["total_return_pct"]) - float(ai_summary["total_return_pct"]),
            2,
        ),
    }

    return {
        "type": "market_tick",
        "ts_ms": now_ms,
        "ws_status": store.ws_status,
        "binance_connected": store.ws_status == "CONNECTED",
        "ws_latency_ms": store.last_msg_age_ms(now_ms),
        "usd_try": round(store.usd_try_rate, 4),
        "gold": {
            "ons_usd": gold["ons"]["price_usd"],
            "gram_try": gold["gram"]["price_try"],
            "gram_usd": gold["gram"]["price_usd"],
            "change_24h_pct": gold["ons"]["change_24h_pct"],
        },
        "window": {
            "start_ms": start_ms,
            "end_ms": end_ms,
            "tau_sec": round(tau_sec, 1),
        },
        "options": options_data,
        "portfolio": portfolio_summary,
        "ai_portfolio": ai_summary,
        "duel": duel_brief,
    }


@router.get("/api/market/snapshot")
async def market_snapshot(
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    return await build_market_tick_payload(request.app.state, user_id=user.id)


@router.get("/api/market/fundamentals/{symbol}")
async def market_fundamentals(
    symbol: str,
    request: Request,
    _user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    sym = (symbol or "").strip().upper()
    if not sym or not _VALID_SYMBOL_RE.match(sym):
        raise AppError(
            "Geçersiz sembol formatı",
            status_code=400,
            code="INVALID_SYMBOL",
        )

    svc = getattr(request.app.state, "fundamentals_service", None)
    db = getattr(request.app.state, "db", None)
    data: dict[str, Any] = {}
    kap_disclosures: list[dict[str, Any]] = []
    asset_class: str | None = None

    allow_fetch = sym in OPTION_SYMBOLS
    if not allow_fetch and db is not None:
        try:
            tracked = await db.fetchone(
                """
                SELECT 1 AS ok FROM watchlist_symbols WHERE symbol = ?
                UNION ALL
                SELECT 1 AS ok FROM spot_positions WHERE symbol = ? AND quantity > 0
                UNION ALL
                SELECT 1 AS ok FROM tefas_fund_catalog WHERE symbol = ?
                LIMIT 1
                """,
                (sym, sym, sym),
            )
            allow_fetch = tracked is not None
        except Exception as exc:
            logger.debug("Tracked symbol lookup failed for %s: %s", sym, exc)
            allow_fetch = False

    if svc is not None:
        try:
            fetched = await svc.get_fundamentals(sym, allow_fetch=allow_fetch)
            if isinstance(fetched, dict):
                data = fetched
        except Exception as exc:
            logger.warning("GET /api/market/fundamentals/%s failed: %s", sym, exc)

        asset_class = data.get("asset_class")
        if not asset_class:
            try:
                asset_class = await svc._resolve_asset_class(sym)
            except Exception:
                asset_class = None

        if asset_class == "BIST_STOCK" or sym.endswith(".IS"):
            try:
                kap_rows = await svc.get_kap_for_symbol(sym, allow_fetch=allow_fetch)
                if isinstance(kap_rows, list):
                    kap_disclosures = kap_rows
            except Exception as exc:
                logger.warning("GET /api/market/fundamentals/%s KAP failed: %s", sym, exc)

    yahoo_feed = getattr(request.app.state, "yahoo_feed", None)
    yq = yahoo_feed.get_cached(sym) if yahoo_feed is not None else None

    tefas_catalog = getattr(request.app.state, "tefas_catalog", None)
    cat_entry = tefas_catalog.get_entry(sym) if tefas_catalog is not None else None
    if cat_entry is None and db is not None:
        try:
            cat_row = await db.fetchone("SELECT * FROM tefas_fund_catalog WHERE symbol = ?", (sym,))
        except Exception:
            cat_row = None
    else:
        cat_row = None

    def _cat_val(attr: str) -> Any:
        if cat_entry is not None:
            return getattr(cat_entry, attr, None)
        if cat_row is not None:
            return cat_row.get(attr)
        return None

    if not asset_class and (cat_entry is not None or cat_row is not None):
        asset_class = "TEFAS_FUND"

    day_low = data.get("day_low") if data.get("day_low") is not None else (yq.day_low if yq else None)
    day_high = data.get("day_high") if data.get("day_high") is not None else (yq.day_high if yq else None)
    week_52_low = (
        data.get("week_52_low") if data.get("week_52_low") is not None else (yq.week_52_low if yq else None)
    )
    week_52_high = (
        data.get("week_52_high") if data.get("week_52_high") is not None else (yq.week_52_high if yq else None)
    )

    ret_1m = data.get("return_1m_pct") if data.get("return_1m_pct") is not None else _cat_val("return_1m_pct")
    ret_3m = data.get("return_3m_pct") if data.get("return_3m_pct") is not None else _cat_val("return_3m_pct")
    ret_1y = data.get("return_1y_pct") if data.get("return_1y_pct") is not None else _cat_val("return_1y_pct")

    bist_participation = getattr(request.app.state, "bist_participation", None)
    is_part = False
    part_indices: list[str] = []
    if asset_class == "BIST_STOCK" or sym.endswith(".IS"):
        if bist_participation is not None:
            is_part = bool(bist_participation.is_participation_stock(sym))
            part_indices = list(bist_participation.get_participation_indices(sym))
    elif asset_class == "TEFAS_FUND" or cat_entry is not None or cat_row is not None:
        if cat_entry is not None:
            is_part = bool(cat_entry.is_participation)
        elif cat_row is not None:
            is_part = is_participation_fund(cat_row.get("title"), cat_row.get("category"))

    cat_aum = _cat_val("aum_try")
    resolved_aum = (
        cat_aum
        if (cat_aum is not None and float(cat_aum) > 0)
        else (data.get("aum_try") if data.get("aum_try") is not None else cat_aum)
    )
    cat_inv = _cat_val("investor_count")
    resolved_inv = cat_inv if cat_inv is not None else data.get("investor_count")

    resp: dict[str, Any] = {
        "symbol": sym,
        "asset_class": asset_class,
        "is_participation": is_part,
        "participation_indices": part_indices,
        "pe_ratio": data.get("pe_ratio"),
        "pb_ratio": data.get("pb_ratio"),
        "roe_pct": data.get("roe_pct"),
        "market_cap_try": data.get("market_cap_try"),
        "market_cap_usd": data.get("market_cap_usd"),
        "return_1m_pct": ret_1m,
        "return_3m_pct": ret_3m,
        "return_1y_pct": ret_1y,
        "day_low": day_low,
        "day_high": day_high,
        "week_52_low": week_52_low,
        "week_52_high": week_52_high,
        "target_mean_price": data.get("target_mean_price"),
        "target_upside_pct": data.get("target_upside_pct"),
        "analyst_consensus": data.get("analyst_consensus"),
        "analyst_count": data.get("analyst_count"),
        "allocation": data.get("allocation") or [],
        "allocation_date": data.get("allocation_date") or _cat_val("price_date"),
        "kap_disclosures": kap_disclosures,
        "source": data.get("source") or ("TEFAS_CATALOG" if (cat_entry or cat_row) else None),
        "updated_at": data.get("updated_at") or _cat_val("updated_at"),
        "stale": bool(data.get("is_stale", False)),
    }
    if cat_entry is not None or cat_row is not None:
        resp.update(
            {
                "fund_type": _cat_val("fund_type"),
                "category": _cat_val("category"),
                "risk_level": _cat_val("risk_level"),
                "aum_try": resolved_aum,
                "investor_count": resolved_inv,
                "return_6m_pct": _cat_val("return_6m_pct"),
                "return_ytd_pct": _cat_val("return_ytd_pct"),
                "return_3y_pct": _cat_val("return_3y_pct"),
                "return_5y_pct": _cat_val("return_5y_pct"),
                "tefas_traded": bool(_cat_val("tefas_traded")),
            }
        )
    elif asset_class == "TEFAS_FUND":
        resp.update(
            {
                "aum_try": resolved_aum,
                "investor_count": resolved_inv,
            }
        )
    return resp


@router.get("/api/market/technical/{symbol}")
async def market_technical(
    symbol: str,
    request: Request,
    timeframe: str = Query(default="1d"),
    _user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    sym = (symbol or "").strip().upper()
    if not sym or not _TECH_SYMBOL_RE.match(sym):
        raise AppError(
            "Geçersiz sembol formatı",
            status_code=400,
            code="INVALID_SYMBOL",
        )

    tf = (timeframe or "1d").strip().lower()
    if tf not in VALID_TIMEFRAMES:
        raise AppError(
            "Geçersiz zaman dilimi. Geçerli değerler: 15m, 1h, 1d, 1w",
            status_code=400,
            code="INVALID_TIMEFRAME",
        )

    db = getattr(request.app.state, "db", None)
    allow_fetch = sym in OPTION_SYMBOLS
    if not allow_fetch and db is not None:
        try:
            tracked = await db.fetchone(
                """
                SELECT 1 AS ok FROM watchlist_symbols WHERE symbol = ?
                UNION ALL
                SELECT 1 AS ok FROM spot_positions WHERE symbol = ? AND quantity > 0
                UNION ALL
                SELECT 1 AS ok FROM tefas_fund_catalog WHERE symbol = ?
                LIMIT 1
                """,
                (sym, sym, sym),
            )
            allow_fetch = tracked is not None
        except Exception as exc:
            logger.debug("Tracked symbol lookup failed for technical %s: %s", sym, exc)
            allow_fetch = False

    tech_svc = getattr(request.app.state, "technical_service", None)
    if tech_svc is None:
        return {
            "symbol": sym,
            "timeframe": tf,
            "overall": {"signal": "NEUTRAL", "label_tr": "Nötr", "buy": 0, "sell": 0, "neutral": 0},
            "moving_averages": {
                "items": [],
                "summary": {"signal": "NEUTRAL", "buy": 0, "sell": 0, "neutral": 0},
            },
            "indicators": {
                "items": [],
                "summary": {"signal": "NEUTRAL", "buy": 0, "sell": 0, "neutral": 0},
            },
            "pivots": None,
            "timeframe_badges": {k: None for k in VALID_TIMEFRAMES},
            "updated_at": None,
            "stale": False,
            "insufficient_data": True,
        }

    return await tech_svc.get_technical(sym, timeframe=tf, allow_fetch=allow_fetch)


@router.get("/api/market/history/{symbol}")
async def market_history(
    symbol: str,
    request: Request,
    range: Literal["1d", "1w", "1m", "3m", "6m", "1y", "5y"] = Query(default="1m"),
    _user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    sym = (symbol or "").strip().upper()
    if not sym or not _HISTORY_SYMBOL_RE.match(sym):
        raise AppError(
            "Geçersiz sembol formatı",
            status_code=400,
            code="INVALID_SYMBOL",
        )

    history_svc = getattr(request.app.state, "history_service", None)
    if history_svc is None:
        return {
            "symbol": sym,
            "range": range,
            "currency": "USD",
            "asset_class": "UNKNOWN",
            "source": "none",
            "points": [],
            "change_abs": None,
            "change_pct": None,
            "period_high": None,
            "period_low": None,
            "last_price": None,
            "note": "Tarihsel fiyat servisi başlatılmadı.",
        }

    return await history_svc.get_history(sym, range_str=range)


@router.get("/api/market/macro")
async def market_macro(
    request: Request,
    _user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    svc = getattr(request.app.state, "fundamentals_service", None)
    data: dict[str, Any] = {}
    if svc is not None:
        try:
            fetched = await svc.get_macro_summary()
            if isinstance(fetched, dict):
                data = fetched
        except Exception as exc:
            logger.warning("GET /api/market/macro failed: %s", exc)

    return {
        "tufe_yoy_pct": data.get("tufe_yoy_pct"),
        "tufe_mom_pct": data.get("tufe_mom_pct"),
        "tr_bond_2y_pct": data.get("tr_bond_2y_pct"),
        "tr_bond_10y_pct": data.get("tr_bond_10y_pct"),
        "period": data.get("period"),
        "source": data.get("source"),
        "updated_at": data.get("updated_at"),
        "stale": bool(data.get("is_stale", False)),
    }


@router.get("/api/market/discover")
async def market_discover(
    request: Request,
    category: str = Query(default="all"),
    _user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    cat = (category or "all").strip().lower()
    if cat not in VALID_DISCOVER_CATEGORIES:
        raise AppError(
            "Geçersiz keşif kategorisi. Geçerli değerler: all, tefas_top, bist_value, momentum, near_52w_low",
            status_code=400,
            code="INVALID_CATEGORY",
        )

    svc = getattr(request.app.state, "fundamentals_service", None)
    if svc is None:
        return {
            "category": cat,
            "count": 0,
            "cached": False,
            "updated_at": None,
            "strategies": [],
            "items": [],
        }

    return await svc.get_discover_list(category=cat)


@router.get("/api/market/calendar")
async def market_calendar(
    request: Request,
    scope: str = Query(default="all"),
    _user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    raw_scope = (scope or "all").strip()
    norm_scope = "all" if raw_scope.lower() == "all" else raw_scope.upper()
    if norm_scope not in VALID_CALENDAR_SCOPES:
        raise AppError(
            "Geçersiz takvim kapsamı. Geçerli değerler: all, TR, US",
            status_code=400,
            code="INVALID_SCOPE",
        )

    svc = getattr(request.app.state, "fundamentals_service", None)
    return await get_economic_calendar_response(
        scope=norm_scope,
        fundamentals_service=svc,
    )


@router.get("/api/market/tefas/screener")
async def market_tefas_screener(
    request: Request,
    q: str | None = Query(default=None, max_length=100),
    fund_type: Literal["YAT", "EMK", "BYF", "KATILIM", "ALL"] = Query(default="YAT"),
    category: str | None = Query(default=None, max_length=120),
    include_non_tefas: bool = Query(default=False),
    min_risk: int | None = Query(default=None, ge=1, le=7),
    max_risk: int | None = Query(default=None, ge=1, le=7),
    sort_by: str = Query(default="return_1y"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    if min_risk is not None and max_risk is not None and min_risk > max_risk:
        raise AppError(
            "min_risk değeri max_risk değerinden büyük olamaz.",
            status_code=400,
            code="INVALID_RISK_RANGE",
        )

    norm_sort = (sort_by or "return_1y").strip().lower()
    if norm_sort not in SORT_FIELD_MAP:
        raise AppError(
            f"Geçersiz sıralama alanı: {sort_by}",
            status_code=400,
            code="INVALID_SORT_BY",
        )

    catalog = getattr(request.app.state, "tefas_catalog", None)
    if catalog is None:
        return {
            "items": [],
            "total": 0,
            "total_count": 0,
            "page": page,
            "page_size": page_size,
            "total_pages": 1,
            "categories": [],
            "type_counts": {"YAT": 0, "EMK": 0, "BYF": 0, "KATILIM": 0},
            "counts_by_type": {"YAT": 0, "EMK": 0, "BYF": 0, "KATILIM": 0},
            "category_leaders": [],
            "updated_at": None,
            "stale": True,
            "refreshing": False,
            "meta": {
                "updated_at": None,
                "is_stale": True,
                "refreshing": False,
                "tefas_traded_count": 0,
                "non_tefas_count": 0,
                "total_catalog_count": 0,
            },
        }

    if catalog.count == 0:
        await catalog.load_from_db()

    if catalog.is_expired():
        catalog.trigger_background_refresh(force=False)

    db = getattr(request.app.state, "db", None)
    wl_syms: set[str] = set()
    held_map: dict[str, float] = {}
    if db is not None:
        try:
            wl_rows = await db.fetchall(
                "SELECT symbol FROM watchlist_symbols WHERE data_source = 'TEFAS' OR asset_type = 'TEFAS_FUND'"
            )
            wl_syms = {str(r["symbol"]).upper() for r in wl_rows}
            user_pid = resolve_portfolio_id(user.id, "USER")
            pos_rows = await db.fetchall(
                "SELECT symbol, quantity FROM spot_positions WHERE portfolio_id = ? AND quantity > 0",
                (user_pid,),
            )
            held_map = {str(r["symbol"]).upper(): float(r["quantity"]) for r in pos_rows}
        except Exception as exc:
            logger.debug("TEFAS screener user context enrichment failed: %s", exc)

    return catalog.query(
        q=q,
        fund_type=fund_type,
        category=category,
        include_non_tefas=include_non_tefas,
        min_risk=min_risk,
        max_risk=max_risk,
        sort_by=norm_sort,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
        watchlist_symbols=wl_syms,
        held_quantities=held_map,
    )


async def _handle_tefas_catalog_refresh(request: Request) -> dict[str, Any]:
    catalog = getattr(request.app.state, "tefas_catalog", None)
    if catalog is None:
        raise AppError(
            "TEFAS katalog servisi başlatılmadı.",
            status_code=503,
            code="TEFAS_CATALOG_UNAVAILABLE",
        )
    if catalog.is_refreshing:
        return {
            "status": "already_refreshing",
            "refreshing": True,
            "count": catalog.count,
            "updated_at": catalog.updated_at,
            "is_stale": catalog.is_stale,
        }
    remaining = catalog.check_manual_refresh_cooldown()
    if remaining > 0:
        raise AppError(
            f"Katalog yenileme bekleme süresinde ({int(remaining) + 1} sn sonra tekrar deneyin).",
            status_code=429,
            code="REFRESH_COOLDOWN",
        )
    catalog.mark_manual_refresh()
    return await catalog.refresh_now(force=True)


@router.post("/api/market/tefas/screener/refresh")
async def market_tefas_screener_refresh(
    request: Request,
    _admin: AuthUser = Depends(require_admin),
) -> dict[str, Any]:
    return await _handle_tefas_catalog_refresh(request)


@router.post("/api/market/tefas/refresh")
async def market_tefas_refresh_alias(
    request: Request,
    _admin: AuthUser = Depends(require_admin),
) -> dict[str, Any]:
    return await _handle_tefas_catalog_refresh(request)


@router.websocket("/ws/market")
async def ws_market(websocket: WebSocket) -> None:
    global _active_ws_count
    settings = websocket.app.state.settings
    if settings.auth_enabled:
        origin = (websocket.headers.get("origin") or "").strip()
        if origin and not is_allowed_origin(origin, settings):
            await websocket.close(code=4403)
            return

    ws_user = await get_ws_active_user(websocket)
    if ws_user is None:
        await websocket.accept()
        await websocket.close(code=4401)
        return
    if _active_ws_count >= MAX_WS_CONNECTIONS:
        await websocket.close(code=1013, reason="Too many active WebSocket connections")
        return
    if _ws_user_counts.get(ws_user.id, 0) >= MAX_WS_PER_USER:
        await websocket.close(code=1013, reason="Too many active WebSocket connections for user")
        return
    await websocket.accept()
    _active_ws_count += 1
    _ws_user_counts[ws_user.id] = _ws_user_counts.get(ws_user.id, 0) + 1
    interval_sec = max(0.2, request_interval(websocket))
    last_reauth_mono = time.monotonic()
    try:
        while True:
            now_mono = time.monotonic()
            if settings.auth_enabled and (now_mono - last_reauth_mono) >= WS_REAUTH_INTERVAL_SEC:
                refreshed_user = await get_ws_active_user(websocket)
                if refreshed_user is None:
                    await websocket.close(code=4401)
                    return
                last_reauth_mono = now_mono
            payload = await build_market_tick_payload(websocket.app.state, user_id=ws_user.id)
            await websocket.send_text(orjson.dumps(payload).decode("utf-8"))
            await asyncio.sleep(interval_sec)
    except (WebSocketDisconnect, asyncio.CancelledError):
        return
    finally:
        _active_ws_count = max(0, _active_ws_count - 1)
        remaining = _ws_user_counts.get(ws_user.id, 0) - 1
        if remaining <= 0:
            _ws_user_counts.pop(ws_user.id, None)
        else:
            _ws_user_counts[ws_user.id] = remaining


def request_interval(websocket: WebSocket) -> float:
    return float(websocket.app.state.settings.ws_broadcast_interval_ms) / 1000.0

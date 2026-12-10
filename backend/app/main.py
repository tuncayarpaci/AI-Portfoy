from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.ai.manager import AiPortfolioManager
from app.auth.deps import is_allowed_origin
from app.config import Settings, load_settings
from app.db.database import Database
from app.errors import AppError
from app.market.binance_ws import BinanceMarketClient
from app.market.bist_participation import BistParticipationService
from app.market.fundamentals_feed import FundamentalsService
from app.market.history_service import MarketHistoryService
from app.market.store import MarketStore
from app.market.technical_feed import TechnicalFeedService
from app.market.tefas_catalog import TefasCatalogService
from app.market.tefas_feed import TefasFeedClient
from app.market.yahoo_feed import YahooFeedClient
from app.portfolio.alerts import AlertService
from app.portfolio.interest import InterestService
from app.portfolio.spot import SpotService
from app.portfolio.summary import PortfolioSummaryService
from app.quant.backtest import BacktestService
from app.quant.engine import OptionsEngine
from app.routers import admin, ai, alerts, auth, backtest, duel, health, interest, market, options, portfolio, spot

logger = logging.getLogger(__name__)


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or load_settings()

    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.started_at_mono = time.monotonic()

        db = Database(settings.database_path)
        await db.connect()
        await db.seed_defaults(
            initial_balance_usd=settings.default_initial_balance_usd,
            admin_email=settings.admin_email,
        )

        market_store = MarketStore()
        binance_client = BinanceMarketClient(settings, market_store)
        yahoo_feed = YahooFeedClient(settings, db)
        tefas_feed = TefasFeedClient(settings, db)
        tefas_catalog = TefasCatalogService(settings, db)
        await tefas_catalog.load_from_db()
        bist_participation = BistParticipationService(settings, db)
        await bist_participation.load_from_db()
        fundamentals_service = FundamentalsService(
            settings,
            db,
            tefas_feed=tefas_feed,
            yahoo_feed=yahoo_feed,
            market_store=market_store,
            tefas_catalog=tefas_catalog,
            bist_participation=bist_participation,
        )
        technical_service = TechnicalFeedService(settings, db)
        history_service = MarketHistoryService(
            settings,
            db,
            market_store,
            tefas_feed=tefas_feed,
        )
        alert_service = AlertService(
            settings,
            db,
            market_store,
            yahoo_feed,
            technical_service,
            tefas_feed=tefas_feed,
        )
        options_engine = OptionsEngine(db, market_store)
        spot_service = SpotService(
            db,
            market_store,
            yahoo_feed,
            tefas=tefas_feed,
            tefas_catalog=tefas_catalog,
            bist_participation=bist_participation,
        )
        interest_service = InterestService(db, market_store)
        summary_service = PortfolioSummaryService(settings, db, market_store, yahoo_feed, tefas=tefas_feed)
        backtest_service = BacktestService(settings, db)
        ai_manager = AiPortfolioManager(
            settings,
            db,
            spot_service,
            interest_service,
            summary_service,
            fundamentals_service=fundamentals_service,
        )

        app.state.db = db
        app.state.market_store = market_store
        app.state.binance_client = binance_client
        app.state.yahoo_feed = yahoo_feed
        app.state.tefas_feed = tefas_feed
        app.state.tefas_catalog = tefas_catalog
        app.state.bist_participation = bist_participation
        app.state.fundamentals_service = fundamentals_service
        app.state.technical_service = technical_service
        app.state.history_service = history_service
        app.state.alert_service = alert_service
        app.state.options_engine = options_engine
        app.state.spot_service = spot_service
        app.state.interest_service = interest_service
        app.state.summary_service = summary_service
        app.state.backtest_service = backtest_service
        app.state.ai_manager = ai_manager

        if settings.enable_live_feeds:
            binance_client.start()
            yahoo_feed.start()
            tefas_feed.start()
            if settings.tefas_catalog_enabled:
                tefas_catalog.start()
            bist_participation.start()
            fundamentals_service.start()
            options_engine.start()
            summary_service.start()
            interest_service.start()
            alert_service.start()
            ai_manager.start()

        try:
            yield
        finally:
            if settings.enable_live_feeds:
                await ai_manager.stop()
                await alert_service.stop()
                await interest_service.stop()
                await summary_service.stop()
                await options_engine.stop()
                await fundamentals_service.stop()
                await bist_participation.stop()
                await tefas_catalog.stop()
                await tefas_feed.stop()
                await yahoo_feed.stop()
                await binance_client.stop()
            await db.close()

    is_prod = settings.app_env.lower() == "production"
    if any(o.strip() == "*" for o in settings.cors_origin_list):
        raise ValueError("CORS_ORIGINS cannot contain '*' when allow_credentials=True")
    if is_prod and settings.auth_enabled and len((settings.session_secret or "").strip()) < 32:
        raise RuntimeError(
            "SESSION_SECRET must be at least 32 characters in production when AUTH_ENABLED=true"
        )

    app = FastAPI(
        title="QuantPaperTerminal API",
        version="1.0.0",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        if settings.auth_enabled and request.method in {"POST", "PUT", "DELETE"}:
            origin_or_referer = (
                request.headers.get("origin") or request.headers.get("referer") or ""
            ).strip()
            if origin_or_referer and not is_allowed_origin(origin_or_referer, settings):
                response = JSONResponse(
                    status_code=403,
                    content={
                        "detail": "İstek kaynağı (Origin/Referer) izin verilen alan adıyla eşleşmiyor.",
                        "code": "CSRF_ORIGIN_MISMATCH",
                    },
                )
                response.headers.setdefault("X-Content-Type-Options", "nosniff")
                response.headers.setdefault("X-Frame-Options", "DENY")
                response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                return response
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "code": exc.code},
        )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(admin.router)
    app.include_router(market.router)
    app.include_router(alerts.router)
    app.include_router(portfolio.router)
    app.include_router(duel.router)
    app.include_router(ai.router)
    app.include_router(options.router)
    app.include_router(spot.router)
    app.include_router(interest.router)
    app.include_router(backtest.router)

    # Optional SPA static serving for single-container deployment
    static_path = Path(settings.static_dir)
    if static_path.exists() and static_path.is_dir():
        assets_dir = static_path / "assets"
        if assets_dir.exists() and assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        index_file = static_path / "index.html"
        if index_file.exists():
            @app.get("/{full_path:path}", include_in_schema=False)
            async def serve_spa(full_path: str) -> FileResponse:
                if (
                    full_path == "api"
                    or full_path.startswith("api/")
                    or full_path == "auth"
                    or full_path.startswith("auth/")
                ):
                    raise HTTPException(status_code=404, detail="Endpoint not found")
                candidate = (static_path / full_path).resolve()
                static_root = static_path.resolve()
                if (
                    full_path
                    and candidate.is_file()
                    and static_root in candidate.parents
                ):
                    return FileResponse(str(candidate))
                return FileResponse(str(index_file))

    return app


app = create_app()

from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Any

import httpx
import orjson
import websockets

from app.config import Settings
from app.market.store import BINANCE_SYMBOLS, OPTION_SYMBOLS, MarketStore, current_window_bounds

logger = logging.getLogger(__name__)


class BinanceMarketClient:
    """Binance Combined WebSocket client + startup REST snapshot."""

    def __init__(self, settings: Settings, store: MarketStore) -> None:
        self.settings = settings
        self.store = store
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def build_stream_url(self, base_url: str) -> str:
        streams: list[str] = []
        for sym in BINANCE_SYMBOLS:
            s = sym.lower()
            streams.append(f"{s}@bookTicker")
            streams.append(f"{s}@depth5@100ms")
            streams.append(f"{s}@aggTrade")
        return f"{base_url}?streams={'/'.join(streams)}"

    async def fetch_initial_snapshot(self) -> None:
        """Fetch current prices and 15m window open Strike K via Binance public REST."""
        rest_base = self.settings.binance_rest_url.rstrip("/")
        now_ms = int(time.time() * 1000)
        window_start_ms, _, _ = current_window_bounds(now_ms)

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # 1. Fetch 24hr ticker (or price fallback) for all 6 symbols
                symbols_param = orjson.dumps(list(BINANCE_SYMBOLS)).decode("utf-8")
                resp = await client.get(
                    f"{rest_base}/api/v3/ticker/24hr",
                    params={"symbols": symbols_param},
                )
                if resp.status_code == 200:
                    for item in resp.json():
                        sym = str(item.get("symbol", "")).upper()
                        price = float(item.get("lastPrice", 0) or 0)
                        open_p = float(item.get("openPrice", 0) or 0)
                        if price > 0:
                            self.store.update_ticker_snapshot(sym, price, open_24h=open_p, now_ms=now_ms)
                else:
                    price_resp = await client.get(
                        f"{rest_base}/api/v3/ticker/price",
                        params={"symbols": symbols_param},
                    )
                    if price_resp.status_code == 200:
                        for item in price_resp.json():
                            sym = str(item.get("symbol", "")).upper()
                            price = float(item.get("price", 0) or 0)
                            if price > 0:
                                self.store.update_ticker_snapshot(sym, price, now_ms=now_ms)

                # 2. Fetch current 15m candle open price as Strike K for option symbols
                for sym in OPTION_SYMBOLS:
                    try:
                        k_resp = await client.get(
                            f"{rest_base}/api/v3/klines",
                            params={"symbol": sym, "interval": "15m", "limit": 1},
                        )
                        if k_resp.status_code == 200:
                            candles = k_resp.json()
                            if candles:
                                candle_open_ms = int(candles[0][0])
                                strike = float(candles[0][1])
                                if strike > 0:
                                    self.store.set_window_strike(
                                        sym,
                                        candle_open_ms if candle_open_ms == window_start_ms else window_start_ms,
                                        strike,
                                    )
                    except Exception as exc:
                        logger.warning("Binance 15m kline snapshot error for %s: %s", sym, exc)
        except Exception as exc:
            self.store.last_error = str(exc)
            logger.warning("Binance initial REST snapshot failed: %s", exc)

    def handle_message(self, raw: bytes | str) -> None:
        payload = orjson.loads(raw)
        stream = str(payload.get("stream", ""))
        data: dict[str, Any] = payload.get("data", {})
        if not stream or not data:
            return
        now_ms = int(time.time() * 1000)

        if "@bookTicker" in stream:
            sym = str(data.get("s", "")).upper()
            bid = float(data.get("b", 0) or 0)
            ask = float(data.get("a", 0) or 0)
            if sym and bid > 0 and ask > 0:
                self.store.update_book_ticker(sym, bid, ask, now_ms=now_ms)
        elif "@depth5" in stream:
            sym = stream.split("@", 1)[0].upper()
            bids = data.get("bids") or data.get("b") or []
            asks = data.get("asks") or data.get("a") or []
            self.store.update_depth5(sym, bids, asks, now_ms=now_ms)
        elif "@aggTrade" in stream:
            sym = str(data.get("s", "")).upper()
            price = float(data.get("p", 0) or 0)
            qty = float(data.get("q", 0) or 0)
            is_maker = bool(data.get("m", False))
            if sym and price > 0 and qty > 0:
                self.store.update_agg_trade(sym, price, qty, is_maker, now_ms=now_ms)

    async def run_forever(self) -> None:
        await self.fetch_initial_snapshot()
        backoff = 1.0
        consecutive_failures = 0
        reconnect_limit_sec = self.settings.binance_reconnect_hours * 3600

        while not self._stop_event.is_set():
            use_fallback = consecutive_failures >= 3
            base_url = (
                self.settings.binance_ws_fallback_url
                if use_fallback
                else self.settings.binance_ws_url
            )
            url = self.build_stream_url(base_url)

            try:
                self.store.ws_status = "RECONNECTING" if self.store.reconnect_count > 0 else "DISCONNECTED"
                async with websockets.connect(
                    url,
                    ping_interval=20,
                    ping_timeout=20,
                    close_timeout=5,
                    max_queue=256,
                ) as ws:
                    self.store.ws_status = "CONNECTED"
                    self.store.last_error = None
                    connected_at = time.monotonic()
                    backoff = 1.0
                    consecutive_failures = 0
                    logger.info("Binance WS connected: %s", base_url)

                    while not self._stop_event.is_set():
                        if (time.monotonic() - connected_at) >= reconnect_limit_sec:
                            logger.info("Binance WS proactive 23h reconnect")
                            self.store.reconnect_count += 1
                            break
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=15.0)
                        except asyncio.TimeoutError:
                            continue
                        self.handle_message(raw)
            except asyncio.CancelledError:
                self.store.ws_status = "DISCONNECTED"
                raise
            except Exception as exc:
                consecutive_failures += 1
                self.store.reconnect_count += 1
                self.store.ws_status = "RECONNECTING"
                self.store.last_error = str(exc)
                jitter = random.uniform(0.0, 0.5)
                delay = min(60.0, backoff) + jitter
                logger.warning("Binance WS error (%s); reconnecting in %.1fs", exc, delay)
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    pass
                backoff = min(60.0, backoff * 2.0)

        self.store.ws_status = "DISCONNECTED"

    def start(self) -> asyncio.Task[None]:
        self._stop_event.clear()
        self._task = asyncio.create_task(self.run_forever(), name="binance_ws_loop")
        return self._task

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

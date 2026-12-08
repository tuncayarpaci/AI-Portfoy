from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator

import aiosqlite

from app.errors import InsufficientFundsError

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

DEFAULT_WATCHLIST: list[tuple[str, str, str, str, str]] = [
    ("THYAO.IS", "BIST_STOCK", "Türk Hava Yolları", "TRY", "YAHOO"),
    ("ASELS.IS", "BIST_STOCK", "Aselsan Elektronik", "TRY", "YAHOO"),
    ("GARAN.IS", "BIST_STOCK", "Garanti BBVA", "TRY", "YAHOO"),
    ("BIMAS.IS", "BIST_STOCK", "BİM Birleşik Mağazalar", "TRY", "YAHOO"),
    ("KCHOL.IS", "BIST_STOCK", "Koç Holding", "TRY", "YAHOO"),
    ("AKBNK.IS", "BIST_STOCK", "Akbank", "TRY", "YAHOO"),
    ("EREGL.IS", "BIST_STOCK", "Ereğli Demir Çelik", "TRY", "YAHOO"),
    ("TUPRS.IS", "BIST_STOCK", "Tüpraş", "TRY", "YAHOO"),
    ("SISE.IS", "BIST_STOCK", "Şişecam", "TRY", "YAHOO"),
    ("SAHOL.IS", "BIST_STOCK", "Sabancı Holding", "TRY", "YAHOO"),
    ("ISCTR.IS", "BIST_STOCK", "İş Bankası C", "TRY", "YAHOO"),
    ("YKBNK.IS", "BIST_STOCK", "Yapı Kredi", "TRY", "YAHOO"),
    ("FROTO.IS", "BIST_STOCK", "Ford Otosan", "TRY", "YAHOO"),
    ("TCELL.IS", "BIST_STOCK", "Turkcell", "TRY", "YAHOO"),
    ("SASA.IS", "BIST_STOCK", "Sasa Polyester", "TRY", "YAHOO"),
    ("PGSUS.IS", "BIST_STOCK", "Pegasus", "TRY", "YAHOO"),
    ("AAPL", "US_STOCK", "Apple Inc.", "USD", "YAHOO"),
    ("NVDA", "US_STOCK", "NVIDIA Corp.", "USD", "YAHOO"),
    ("MSFT", "US_STOCK", "Microsoft Corp.", "USD", "YAHOO"),
    ("TSLA", "US_STOCK", "Tesla Inc.", "USD", "YAHOO"),
    ("SPY", "US_STOCK", "SPDR S&P 500 ETF", "USD", "YAHOO"),
    ("QQQ", "US_STOCK", "Invesco QQQ Trust", "USD", "YAHOO"),
    ("EWG", "WORLD_STOCK", "iShares MSCI Germany ETF", "USD", "YAHOO"),
    ("EWU", "WORLD_STOCK", "iShares MSCI UK ETF", "USD", "YAHOO"),
    ("EWJ", "WORLD_STOCK", "iShares MSCI Japan ETF", "USD", "YAHOO"),
    ("SLV", "COMMODITY", "iShares Silver Trust", "USD", "YAHOO"),
    ("USO", "COMMODITY", "United States Oil Fund", "USD", "YAHOO"),
    ("XAUUSD", "GOLD", "Altın (Ons / USD)", "USD", "BINANCE"),
    ("XAUTRY_GR", "GOLD", "Gram Altın (TRY)", "TRY", "BINANCE"),
    ("BTCUSDT", "CRYPTO_SPOT", "Bitcoin (Spot)", "USD", "BINANCE"),
    ("ETHUSDT", "CRYPTO_SPOT", "Ethereum (Spot)", "USD", "BINANCE"),
    ("SOLUSDT", "CRYPTO_SPOT", "Solana (Spot)", "USD", "BINANCE"),
    ("XRPUSDT", "CRYPTO_SPOT", "XRP (Spot)", "USD", "BINANCE"),
    ("AFT", "TEFAS_FUND", "Ak Portföy Yeni Teknolojiler Yabancı Hisse Fonu", "TRY", "TEFAS"),
    ("YAY", "TEFAS_FUND", "Yapı Kredi Portföy Yabancı Teknoloji Fonu", "TRY", "TEFAS"),
    ("MAC", "TEFAS_FUND", "Marmara Capital Hisse Senedi Fonu", "TRY", "TEFAS"),
    ("TCD", "TEFAS_FUND", "Tacirler Portföy Değişken Fon", "TRY", "TEFAS"),
    ("IIH", "TEFAS_FUND", "İstanbul Portföy Üçüncü Hisse Senedi Fonu", "TRY", "TEFAS"),
    ("NNF", "TEFAS_FUND", "Hedef Portföy Birinci Hisse Senedi Fonu", "TRY", "TEFAS"),
    ("PPN", "TEFAS_FUND", "Nurol Portföy Para Piyasası Fonu", "TRY", "TEFAS"),
    ("TI1", "TEFAS_FUND", "İş Portföy Para Piyasası Fonu", "TRY", "TEFAS"),
    ("TCA", "TEFAS_FUND", "Ziraat Portföy Altın Katılım Fonu", "TRY", "TEFAS"),
    ("AFA", "TEFAS_FUND", "Ak Portföy Amerika Yabancı Hisse Fonu", "TRY", "TEFAS"),
]

DEFAULT_INTEREST_ACCOUNTS: list[tuple[str, float]] = [
    ("USD", 4.5),
    ("TRY", 40.0),
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def resolve_portfolio_id(user_id: int, slot: str = "USER") -> str:
    """Kullanıcı kimliği ve slot ('USER'|'AI') için gerçek portfolios.id değerini döndürür."""
    s = slot.upper()
    if s not in ("USER", "AI"):
        raise ValueError(f"Geçersiz portföy slotu: {slot}")
    if user_id < 1:
        raise ValueError(f"Geçersiz user_id: {user_id}")
    return s if user_id == 1 else f"U{user_id}:{s}"


class Database:
    """Single shared aiosqlite connection with asyncio.Lock and WAL pragmas."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None
        self.lock = asyncio.Lock()

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not initialized")
        return self._conn

    async def connect(self) -> None:
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(
            self.db_path,
            isolation_level=None,  # Explicit BEGIN IMMEDIATE / COMMIT control
        )
        self._conn.row_factory = aiosqlite.Row
        await self._apply_pragmas()
        await self._run_migrations()
        await self.seed_defaults()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def _apply_pragmas(self) -> None:
        pragmas = [
            "PRAGMA foreign_keys = ON;",
            "PRAGMA journal_mode = WAL;",
            "PRAGMA synchronous = NORMAL;",
            "PRAGMA busy_timeout = 10000;",
            "PRAGMA cache_size = -8000;",
            "PRAGMA temp_store = MEMORY;",
        ]
        for pragma in pragmas:
            await self.conn.execute(pragma)

    async def _run_migrations(self) -> None:
        await self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        cursor = await self.conn.execute("SELECT version FROM schema_migrations")
        applied = {row["version"] for row in await cursor.fetchall()}

        migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
        for path in migration_files:
            prefix = path.name.split("_", 1)[0]
            version = int(prefix)
            if version in applied:
                continue
            sql = path.read_text(encoding="utf-8")
            await self.conn.executescript(sql)
            await self.conn.execute("PRAGMA foreign_keys = ON;")
            fk_cursor = await self.conn.execute("PRAGMA foreign_key_check;")
            fk_errors = await fk_cursor.fetchall()
            if fk_errors:
                raise RuntimeError(
                    f"Foreign key check failed after migration {path.name}: {[dict(r) for r in fk_errors]}"
                )
            await self.conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (version, path.name, utc_now_iso()),
            )
        await self.conn.execute("PRAGMA foreign_keys = ON;")

    resolve_portfolio_id = staticmethod(resolve_portfolio_id)

    async def ensure_user_portfolios_in_tx(
        self,
        conn: aiosqlite.Connection,
        user_id: int,
        initial_balance_usd: float = 1000.0,
    ) -> tuple[str, str]:
        """Kullanıcı için USER + AI portföylerini, ayarlarını ve USD/TRY faiz kasalarını idempotent oluşturur."""
        now = utc_now_iso()
        today = utc_today_str()
        user_pid = resolve_portfolio_id(user_id, "USER")
        ai_pid = resolve_portfolio_id(user_id, "AI")
        ai_default_enabled = 1 if user_id == 1 else 0

        await conn.execute(
            """
            INSERT OR IGNORE INTO portfolio_settings (
                user_id, initial_balance_usd, cash_usd, spot_fee_pct, auto_trade_enabled,
                max_open_positions, max_window_risk_usd, kelly_fraction,
                tp_pct, sl_pct, min_edge_bps, max_spread_pct, default_trade_usd, updated_at
            ) VALUES (?, ?, ?, 0.10, 0, 3, 100.0, 0.25, 35.0, 25.0, 250.0, 8.0, 25.0, ?)
            """,
            (user_id, initial_balance_usd, initial_balance_usd, now),
        )

        for pid, slot, title, ai_en in (
            (user_pid, "USER", "Senin Portföyün", 0),
            (ai_pid, "AI", "Yapay Zekâ Portföyü", ai_default_enabled),
        ):
            await conn.execute(
                """
                INSERT OR IGNORE INTO portfolios (
                    id, user_id, slot, display_name, initial_balance_usd, cash_usd,
                    ai_enabled, ai_risk_profile, ai_schedule_minutes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'BALANCED', 60, ?, ?)
                """,
                (pid, user_id, slot, title, initial_balance_usd, initial_balance_usd, ai_en, now, now),
            )

        for pid in (user_pid, ai_pid):
            for currency, rate in DEFAULT_INTEREST_ACCOUNTS:
                await conn.execute(
                    """
                    INSERT OR IGNORE INTO interest_accounts (
                        portfolio_id, currency, principal_local, accrued_interest_local,
                        annual_rate_pct, last_accrual_date, updated_at
                    ) VALUES (?, ?, 0.0, 0.0, ?, ?, ?)
                    """,
                    (pid, currency, rate, today, now),
                )

        return user_pid, ai_pid

    async def ensure_user_portfolios(
        self,
        user_id: int,
        initial_balance_usd: float = 1000.0,
    ) -> tuple[str, str]:
        """Transaction içinde kullanıcı portföylerini ve faiz hesaplarını idempotent oluşturur."""
        async with self.transaction() as conn:
            return await self.ensure_user_portfolios_in_tx(conn, user_id, initial_balance_usd)

    async def seed_defaults(
        self,
        initial_balance_usd: float = 1000.0,
        admin_email: str | None = None,
    ) -> None:
        now = utc_now_iso()
        bootstrap_email = (admin_email or "tuncay.arpaci@gmail.com").strip()
        async with self.transaction() as conn:
            await conn.execute(
                """
                INSERT OR IGNORE INTO users (
                    id, google_sub, email, name, avatar_url, role, status, created_at, approved_at
                ) VALUES (1, NULL, ?, 'Tuncay Arpacı', NULL, 'admin', 'active', ?, ?)
                """,
                (bootstrap_email, now, now),
            )
            await self.ensure_user_portfolios_in_tx(conn, 1, initial_balance_usd=initial_balance_usd)
            for symbol, asset_type, display_name, currency, data_source in DEFAULT_WATCHLIST:
                await conn.execute(
                    """
                    INSERT OR IGNORE INTO watchlist_symbols (
                        symbol, asset_type, display_name, currency, data_source, is_default, created_at
                    ) VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (symbol, asset_type, display_name, currency, data_source, now),
                )

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        async with self.lock:
            await self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
            except BaseException:
                await self.conn.execute("ROLLBACK")
                raise
            else:
                await self.conn.execute("COMMIT")

    async def fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        async with self.lock:
            cursor = await self.conn.execute(sql, params)
            row = await cursor.fetchone()
            return dict(row) if row is not None else None

    async def fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        async with self.lock:
            cursor = await self.conn.execute(sql, params)
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def get_journal_mode(self) -> str:
        row = await self.fetchone("PRAGMA journal_mode;")
        if not row:
            return "unknown"
        return str(next(iter(row.values()))).lower()

    async def debit_cash_in_tx(
        self,
        conn: aiosqlite.Connection,
        amount_usd: float,
        portfolio_id: str = "USER",
    ) -> float:
        """Atomically deduct cash inside an active transaction."""
        pid = portfolio_id.upper()
        amount = round(float(amount_usd), 6)
        if amount <= 0:
            raise ValueError("Debit tutarı pozitif olmalıdır")
        now = utc_now_iso()
        cur = await conn.execute(
            """
            UPDATE portfolios
            SET cash_usd = ROUND(cash_usd - ?, 6), updated_at = ?
            WHERE id = ? AND cash_usd + 1e-9 >= ?
            """,
            (amount, now, pid, amount),
        )
        if cur.rowcount != 1:
            row = await (await conn.execute("SELECT cash_usd FROM portfolios WHERE id = ?", (pid,))).fetchone()
            avail = float(row["cash_usd"]) if row else 0.0
            raise InsufficientFundsError(
                f"Yetersiz nakit bakiyesi ({pid}): gerekli ${amount:.2f}, mevcut ${avail:.2f}"
            )
        row = await (
            await conn.execute("SELECT cash_usd, user_id, slot FROM portfolios WHERE id = ?", (pid,))
        ).fetchone()
        new_cash = max(0.0, float(row["cash_usd"]))
        if row["slot"] == "USER":
            await conn.execute(
                "UPDATE portfolio_settings SET cash_usd = ?, updated_at = ? WHERE user_id = ?",
                (new_cash, now, int(row["user_id"])),
            )
        return new_cash

    async def credit_cash_in_tx(
        self,
        conn: aiosqlite.Connection,
        amount_usd: float,
        portfolio_id: str = "USER",
    ) -> float:
        """Atomically add cash inside an active transaction."""
        pid = portfolio_id.upper()
        amount = round(float(amount_usd), 6)
        if amount < 0:
            raise ValueError("Credit tutarı negatif olamaz")
        now = utc_now_iso()
        cur = await conn.execute(
            """
            UPDATE portfolios
            SET cash_usd = ROUND(cash_usd + ?, 6), updated_at = ?
            WHERE id = ?
            """,
            (amount, now, pid),
        )
        if cur.rowcount != 1:
            raise RuntimeError(f"portfolios satırı güncellenemedi: {pid}")
        row = await (
            await conn.execute("SELECT cash_usd, user_id, slot FROM portfolios WHERE id = ?", (pid,))
        ).fetchone()
        new_cash = float(row["cash_usd"])
        if row["slot"] == "USER":
            await conn.execute(
                "UPDATE portfolio_settings SET cash_usd = ?, updated_at = ? WHERE user_id = ?",
                (new_cash, now, int(row["user_id"])),
            )
        return new_cash

    async def get_portfolio(self, portfolio_id: str = "USER") -> dict[str, Any]:
        pid = portfolio_id.upper()
        row = await self.fetchone("SELECT * FROM portfolios WHERE id = ?", (pid,))
        if row is None:
            raise RuntimeError(f"portfolios kaydı bulunamadı: {pid}")
        return row

    async def get_settings(self, user_id: int = 1) -> dict[str, Any]:
        row = await self.fetchone("SELECT * FROM portfolio_settings WHERE user_id = ?", (user_id,))
        if row is None:
            raise RuntimeError(f"portfolio_settings bulunamadı (user_id={user_id})")
        return row

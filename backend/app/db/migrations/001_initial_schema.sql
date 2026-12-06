-- QuantPaperTerminal Initial Schema (v1)

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS portfolio_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    initial_balance_usd REAL NOT NULL DEFAULT 1000.0 CHECK (initial_balance_usd > 0),
    cash_usd REAL NOT NULL DEFAULT 1000.0 CHECK (cash_usd >= 0),
    spot_fee_pct REAL NOT NULL DEFAULT 0.10 CHECK (spot_fee_pct >= 0 AND spot_fee_pct <= 5.0),
    auto_trade_enabled INTEGER NOT NULL DEFAULT 0 CHECK (auto_trade_enabled IN (0, 1)),
    max_open_positions INTEGER NOT NULL DEFAULT 3 CHECK (max_open_positions >= 1 AND max_open_positions <= 20),
    max_window_risk_usd REAL NOT NULL DEFAULT 100.0 CHECK (max_window_risk_usd > 0),
    kelly_fraction REAL NOT NULL DEFAULT 0.25 CHECK (kelly_fraction > 0 AND kelly_fraction <= 1.0),
    tp_pct REAL NOT NULL DEFAULT 35.0 CHECK (tp_pct > 0 AND tp_pct <= 500.0),
    sl_pct REAL NOT NULL DEFAULT 25.0 CHECK (sl_pct > 0 AND sl_pct <= 95.0),
    min_edge_bps REAL NOT NULL DEFAULT 250.0 CHECK (min_edge_bps >= 0 AND min_edge_bps <= 3000.0),
    max_spread_pct REAL NOT NULL DEFAULT 8.0 CHECK (max_spread_pct > 0 AND max_spread_pct <= 50.0),
    default_trade_usd REAL NOT NULL DEFAULT 25.0 CHECK (default_trade_usd > 0),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS option_positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('UP', 'DOWN')),
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'CLOSED', 'SETTLED')),
    is_auto INTEGER NOT NULL DEFAULT 0 CHECK (is_auto IN (0, 1)),
    stake_usd REAL NOT NULL CHECK (stake_usd > 0),
    entry_price REAL NOT NULL CHECK (entry_price > 0 AND entry_price < 1.0),
    quantity REAL NOT NULL CHECK (quantity > 0),
    strike_price REAL NOT NULL CHECK (strike_price > 0),
    window_start_ms INTEGER NOT NULL,
    window_end_ms INTEGER NOT NULL,
    tp_pct REAL NOT NULL,
    sl_pct REAL NOT NULL,
    close_price REAL,
    payout_usd REAL,
    realized_pnl_usd REAL,
    close_reason TEXT,
    opened_at TEXT NOT NULL,
    closed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_option_positions_status
    ON option_positions (status, window_end_ms);

CREATE UNIQUE INDEX IF NOT EXISTS uq_option_positions_auto_window
    ON option_positions (symbol, window_end_ms)
    WHERE is_auto = 1 AND status = 'OPEN';

CREATE TABLE IF NOT EXISTS spot_positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL UNIQUE,
    asset_type TEXT NOT NULL CHECK (asset_type IN ('GOLD', 'US_STOCK', 'BIST_STOCK')),
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'TRY')),
    quantity REAL NOT NULL CHECK (quantity > 0),
    avg_cost_local REAL NOT NULL CHECK (avg_cost_local > 0),
    avg_cost_usd REAL NOT NULL CHECK (avg_cost_usd > 0),
    cost_basis_usd REAL NOT NULL CHECK (cost_basis_usd >= 0),
    entry_fx_rate REAL NOT NULL DEFAULT 1.0 CHECK (entry_fx_rate > 0),
    opened_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_spot_positions_type
    ON spot_positions (asset_type);

CREATE TABLE IF NOT EXISTS watchlist_symbols (
    symbol TEXT PRIMARY KEY,
    asset_type TEXT NOT NULL CHECK (asset_type IN ('US_STOCK', 'BIST_STOCK')),
    display_name TEXT NOT NULL,
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'TRY')),
    last_price REAL,
    prev_close REAL,
    last_fetched_at TEXT,
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interest_accounts (
    currency TEXT PRIMARY KEY CHECK (currency IN ('USD', 'TRY')),
    principal_local REAL NOT NULL DEFAULT 0.0 CHECK (principal_local >= 0),
    accrued_interest_local REAL NOT NULL DEFAULT 0.0 CHECK (accrued_interest_local >= 0),
    annual_rate_pct REAL NOT NULL CHECK (annual_rate_pct >= 0 AND annual_rate_pct <= 200.0),
    last_accrual_date TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interest_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    currency TEXT NOT NULL REFERENCES interest_accounts (currency),
    entry_type TEXT NOT NULL CHECK (entry_type IN ('DEPOSIT', 'WITHDRAW', 'ACCRUAL')),
    amount_local REAL NOT NULL,
    amount_usd REAL NOT NULL,
    fx_rate REAL NOT NULL DEFAULT 1.0 CHECK (fx_rate > 0),
    rate_pct REAL,
    accrual_date TEXT,
    is_simulated INTEGER NOT NULL DEFAULT 0 CHECK (is_simulated IN (0, 1)),
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_interest_ledger_created
    ON interest_ledger (created_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS uq_interest_ledger_accrual_day
    ON interest_ledger (currency, accrual_date)
    WHERE entry_type = 'ACCRUAL' AND is_simulated = 0 AND accrual_date IS NOT NULL;

CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_type TEXT NOT NULL CHECK (asset_type IN ('OPTION', 'GOLD', 'US_STOCK', 'BIST_STOCK', 'INTEREST')),
    symbol TEXT NOT NULL,
    action TEXT NOT NULL,
    side TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    quantity REAL NOT NULL,
    price_local REAL NOT NULL,
    fx_rate REAL NOT NULL DEFAULT 1.0,
    gross_usd REAL NOT NULL,
    fee_usd REAL NOT NULL DEFAULT 0.0,
    realized_pnl_usd REAL NOT NULL DEFAULT 0.0,
    close_reason TEXT,
    ref_id INTEGER,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_trades_created
    ON trades (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_trades_asset_type
    ON trades (asset_type, created_at DESC);

CREATE TABLE IF NOT EXISTS equity_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_ms INTEGER NOT NULL,
    equity_usd REAL NOT NULL,
    cash_usd REAL NOT NULL,
    options_usd REAL NOT NULL,
    gold_usd REAL NOT NULL,
    stocks_usd REAL NOT NULL,
    interest_usd REAL NOT NULL,
    unrealized_pnl_usd REAL NOT NULL,
    realized_pnl_usd REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_equity_snapshots_ts
    ON equity_snapshots (ts_ms DESC);

CREATE TABLE IF NOT EXISTS backtest_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    interval TEXT NOT NULL DEFAULT '1m',
    days INTEGER NOT NULL,
    initial_balance_usd REAL NOT NULL,
    min_edge_bps REAL NOT NULL,
    kelly_fraction REAL NOT NULL,
    candles_used INTEGER NOT NULL,
    metrics_json TEXT NOT NULL,
    equity_curve_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_backtest_runs_created
    ON backtest_runs (created_at DESC);

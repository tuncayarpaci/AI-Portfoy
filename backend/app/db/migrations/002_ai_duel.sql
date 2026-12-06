-- QuantPaperTerminal -> AI-Portfoy Duel Architecture Migration (v2)

PRAGMA foreign_keys = OFF;

-- 1. Dual portfolios table (USER & AI)
CREATE TABLE IF NOT EXISTS portfolios (
    id TEXT PRIMARY KEY CHECK (id IN ('USER', 'AI')),
    display_name TEXT NOT NULL,
    initial_balance_usd REAL NOT NULL DEFAULT 1000.0 CHECK (initial_balance_usd > 0),
    cash_usd REAL NOT NULL DEFAULT 1000.0 CHECK (cash_usd >= 0),
    ai_enabled INTEGER NOT NULL DEFAULT 1 CHECK (ai_enabled IN (0, 1)),
    ai_risk_profile TEXT NOT NULL DEFAULT 'BALANCED' CHECK (ai_risk_profile IN ('CONSERVATIVE', 'BALANCED', 'AGGRESSIVE')),
    ai_schedule_minutes INTEGER NOT NULL DEFAULT 60 CHECK (ai_schedule_minutes >= 5 AND ai_schedule_minutes <= 1440),
    ai_last_run_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

INSERT OR IGNORE INTO portfolios (
    id, display_name, initial_balance_usd, cash_usd,
    ai_enabled, ai_risk_profile, ai_schedule_minutes, created_at, updated_at
)
SELECT
    'USER',
    'Senin Portföyün',
    initial_balance_usd,
    cash_usd,
    0,
    'BALANCED',
    60,
    updated_at,
    updated_at
FROM portfolio_settings
WHERE id = 1;

INSERT OR IGNORE INTO portfolios (
    id, display_name, initial_balance_usd, cash_usd,
    ai_enabled, ai_risk_profile, ai_schedule_minutes, created_at, updated_at
)
VALUES (
    'USER',
    'Senin Portföyün',
    1000.0,
    1000.0,
    0,
    'BALANCED',
    60,
    strftime('%Y-%m-%dT%H:%M:%SZ', 'now'),
    strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
);

INSERT OR IGNORE INTO portfolios (
    id, display_name, initial_balance_usd, cash_usd,
    ai_enabled, ai_risk_profile, ai_schedule_minutes, created_at, updated_at
)
SELECT
    'AI',
    'Yapay Zekâ Portföyü',
    initial_balance_usd,
    initial_balance_usd,
    1,
    'BALANCED',
    60,
    strftime('%Y-%m-%dT%H:%M:%SZ', 'now'),
    strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
FROM portfolios
WHERE id = 'USER';

-- 2. Rebuild spot_positions with portfolio_id & extended asset_type
CREATE TABLE spot_positions_v2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portfolio_id TEXT NOT NULL DEFAULT 'USER' REFERENCES portfolios(id),
    symbol TEXT NOT NULL,
    asset_type TEXT NOT NULL CHECK (asset_type IN ('GOLD', 'US_STOCK', 'BIST_STOCK', 'CRYPTO_SPOT', 'WORLD_STOCK', 'COMMODITY')),
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'TRY')),
    quantity REAL NOT NULL CHECK (quantity > 0),
    avg_cost_local REAL NOT NULL CHECK (avg_cost_local > 0),
    avg_cost_usd REAL NOT NULL CHECK (avg_cost_usd > 0),
    cost_basis_usd REAL NOT NULL CHECK (cost_basis_usd >= 0),
    entry_fx_rate REAL NOT NULL DEFAULT 1.0 CHECK (entry_fx_rate > 0),
    opened_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (portfolio_id, symbol)
);

INSERT INTO spot_positions_v2 (
    id, portfolio_id, symbol, asset_type, currency, quantity,
    avg_cost_local, avg_cost_usd, cost_basis_usd, entry_fx_rate, opened_at, updated_at
)
SELECT
    id, 'USER', symbol, asset_type, currency, quantity,
    avg_cost_local, avg_cost_usd, cost_basis_usd, entry_fx_rate, opened_at, updated_at
FROM spot_positions;

DROP TABLE spot_positions;
ALTER TABLE spot_positions_v2 RENAME TO spot_positions;

CREATE INDEX IF NOT EXISTS idx_spot_positions_type
    ON spot_positions (portfolio_id, asset_type);

-- 3. Rebuild watchlist_symbols with data_source & 23 multi-asset seed
CREATE TABLE watchlist_symbols_v2 (
    symbol TEXT PRIMARY KEY,
    asset_type TEXT NOT NULL CHECK (asset_type IN ('GOLD', 'US_STOCK', 'BIST_STOCK', 'CRYPTO_SPOT', 'WORLD_STOCK', 'COMMODITY')),
    display_name TEXT NOT NULL,
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'TRY')),
    data_source TEXT NOT NULL DEFAULT 'YAHOO' CHECK (data_source IN ('YAHOO', 'BINANCE')),
    last_price REAL,
    prev_close REAL,
    last_fetched_at TEXT,
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    created_at TEXT NOT NULL
);

INSERT INTO watchlist_symbols_v2 (
    symbol, asset_type, display_name, currency, data_source,
    last_price, prev_close, last_fetched_at, is_default, created_at
)
SELECT
    symbol, asset_type, display_name, currency, 'YAHOO',
    last_price, prev_close, last_fetched_at, is_default, created_at
FROM watchlist_symbols;

DROP TABLE watchlist_symbols;
ALTER TABLE watchlist_symbols_v2 RENAME TO watchlist_symbols;

INSERT OR IGNORE INTO watchlist_symbols (symbol, asset_type, display_name, currency, data_source, is_default, created_at) VALUES
    ('THYAO.IS', 'BIST_STOCK', 'Türk Hava Yolları', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('ASELS.IS', 'BIST_STOCK', 'Aselsan Elektronik', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('GARAN.IS', 'BIST_STOCK', 'Garanti BBVA', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('BIMAS.IS', 'BIST_STOCK', 'BİM Birleşik Mağazalar', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('KCHOL.IS', 'BIST_STOCK', 'Koç Holding', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('AKBNK.IS', 'BIST_STOCK', 'Akbank', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('AAPL', 'US_STOCK', 'Apple Inc.', 'USD', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('NVDA', 'US_STOCK', 'NVIDIA Corp.', 'USD', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('MSFT', 'US_STOCK', 'Microsoft Corp.', 'USD', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('TSLA', 'US_STOCK', 'Tesla Inc.', 'USD', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('SPY', 'US_STOCK', 'SPDR S&P 500 ETF', 'USD', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('QQQ', 'US_STOCK', 'Invesco QQQ Trust', 'USD', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('EWG', 'WORLD_STOCK', 'iShares MSCI Germany ETF', 'USD', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('EWU', 'WORLD_STOCK', 'iShares MSCI UK ETF', 'USD', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('EWJ', 'WORLD_STOCK', 'iShares MSCI Japan ETF', 'USD', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('SLV', 'COMMODITY', 'iShares Silver Trust', 'USD', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('USO', 'COMMODITY', 'United States Oil Fund', 'USD', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('XAUUSD', 'GOLD', 'Altın (Ons / USD)', 'USD', 'BINANCE', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('XAUTRY_GR', 'GOLD', 'Gram Altın (TRY)', 'TRY', 'BINANCE', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('BTCUSDT', 'CRYPTO_SPOT', 'Bitcoin (Spot)', 'USD', 'BINANCE', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('ETHUSDT', 'CRYPTO_SPOT', 'Ethereum (Spot)', 'USD', 'BINANCE', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('SOLUSDT', 'CRYPTO_SPOT', 'Solana (Spot)', 'USD', 'BINANCE', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('XRPUSDT', 'CRYPTO_SPOT', 'XRP (Spot)', 'USD', 'BINANCE', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'));

-- 4. Rebuild interest_accounts & interest_ledger with portfolio_id
CREATE TABLE interest_accounts_v2 (
    portfolio_id TEXT NOT NULL DEFAULT 'USER' REFERENCES portfolios(id),
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'TRY')),
    principal_local REAL NOT NULL DEFAULT 0.0 CHECK (principal_local >= 0),
    accrued_interest_local REAL NOT NULL DEFAULT 0.0 CHECK (accrued_interest_local >= 0),
    annual_rate_pct REAL NOT NULL CHECK (annual_rate_pct >= 0 AND annual_rate_pct <= 200.0),
    last_accrual_date TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (portfolio_id, currency)
);

INSERT INTO interest_accounts_v2 (
    portfolio_id, currency, principal_local, accrued_interest_local,
    annual_rate_pct, last_accrual_date, updated_at
)
SELECT
    'USER', currency, principal_local, accrued_interest_local,
    annual_rate_pct, last_accrual_date, updated_at
FROM interest_accounts;

INSERT OR IGNORE INTO interest_accounts_v2 (
    portfolio_id, currency, principal_local, accrued_interest_local,
    annual_rate_pct, last_accrual_date, updated_at
) VALUES
    ('USER', 'USD', 0.0, 0.0, 4.5, strftime('%Y-%m-%d', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('USER', 'TRY', 0.0, 0.0, 40.0, strftime('%Y-%m-%d', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('AI', 'USD', 0.0, 0.0, 4.5, strftime('%Y-%m-%d', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('AI', 'TRY', 0.0, 0.0, 40.0, strftime('%Y-%m-%d', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now'));

CREATE TABLE interest_ledger_v2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portfolio_id TEXT NOT NULL DEFAULT 'USER',
    currency TEXT NOT NULL,
    entry_type TEXT NOT NULL CHECK (entry_type IN ('DEPOSIT', 'WITHDRAW', 'ACCRUAL')),
    amount_local REAL NOT NULL,
    amount_usd REAL NOT NULL,
    fx_rate REAL NOT NULL DEFAULT 1.0 CHECK (fx_rate > 0),
    rate_pct REAL,
    accrual_date TEXT,
    is_simulated INTEGER NOT NULL DEFAULT 0 CHECK (is_simulated IN (0, 1)),
    note TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (portfolio_id, currency) REFERENCES interest_accounts (portfolio_id, currency)
);

INSERT INTO interest_ledger_v2 (
    id, portfolio_id, currency, entry_type, amount_local, amount_usd,
    fx_rate, rate_pct, accrual_date, is_simulated, note, created_at
)
SELECT
    id, 'USER', currency, entry_type, amount_local, amount_usd,
    fx_rate, rate_pct, accrual_date, is_simulated, note, created_at
FROM interest_ledger;

DROP TABLE interest_ledger;
DROP TABLE interest_accounts;
ALTER TABLE interest_accounts_v2 RENAME TO interest_accounts;
ALTER TABLE interest_ledger_v2 RENAME TO interest_ledger;

CREATE INDEX IF NOT EXISTS idx_interest_ledger_created
    ON interest_ledger (portfolio_id, created_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS uq_interest_ledger_accrual_day
    ON interest_ledger (portfolio_id, currency, accrual_date)
    WHERE entry_type = 'ACCRUAL' AND is_simulated = 0 AND accrual_date IS NOT NULL;

-- 5. Rebuild trades with portfolio_id & extended asset_type
CREATE TABLE trades_v2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portfolio_id TEXT NOT NULL DEFAULT 'USER' REFERENCES portfolios(id),
    asset_type TEXT NOT NULL CHECK (asset_type IN ('OPTION', 'GOLD', 'US_STOCK', 'BIST_STOCK', 'CRYPTO_SPOT', 'WORLD_STOCK', 'COMMODITY', 'INTEREST')),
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

INSERT INTO trades_v2 (
    id, portfolio_id, asset_type, symbol, action, side, currency, quantity,
    price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd, close_reason, ref_id, created_at
)
SELECT
    id, 'USER', asset_type, symbol, action, side, currency, quantity,
    price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd, close_reason, ref_id, created_at
FROM trades;

DROP TABLE trades;
ALTER TABLE trades_v2 RENAME TO trades;

CREATE INDEX IF NOT EXISTS idx_trades_created
    ON trades (portfolio_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_trades_asset_type
    ON trades (portfolio_id, asset_type, created_at DESC);

-- 6. Rebuild equity_snapshots with portfolio_id, crypto_usd, commodities_usd & UNIQUE(portfolio_id, ts_ms)
CREATE TABLE equity_snapshots_v2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portfolio_id TEXT NOT NULL DEFAULT 'USER' REFERENCES portfolios(id),
    ts_ms INTEGER NOT NULL,
    equity_usd REAL NOT NULL,
    cash_usd REAL NOT NULL,
    options_usd REAL NOT NULL,
    gold_usd REAL NOT NULL,
    stocks_usd REAL NOT NULL,
    interest_usd REAL NOT NULL,
    crypto_usd REAL NOT NULL DEFAULT 0.0,
    commodities_usd REAL NOT NULL DEFAULT 0.0,
    unrealized_pnl_usd REAL NOT NULL,
    realized_pnl_usd REAL NOT NULL,
    UNIQUE (portfolio_id, ts_ms)
);

INSERT OR IGNORE INTO equity_snapshots_v2 (
    id, portfolio_id, ts_ms, equity_usd, cash_usd, options_usd, gold_usd,
    stocks_usd, interest_usd, crypto_usd, commodities_usd, unrealized_pnl_usd, realized_pnl_usd
)
SELECT
    id, 'USER', ts_ms, equity_usd, cash_usd, options_usd, gold_usd,
    stocks_usd, interest_usd, 0.0, 0.0, unrealized_pnl_usd, realized_pnl_usd
FROM equity_snapshots;

DROP TABLE equity_snapshots;
ALTER TABLE equity_snapshots_v2 RENAME TO equity_snapshots;

CREATE INDEX IF NOT EXISTS idx_equity_snapshots_ts
    ON equity_snapshots (portfolio_id, ts_ms DESC);

-- 7. Add portfolio_id to option_positions
ALTER TABLE option_positions
    ADD COLUMN portfolio_id TEXT NOT NULL DEFAULT 'USER' REFERENCES portfolios(id);

CREATE INDEX IF NOT EXISTS idx_option_positions_portfolio_status
    ON option_positions (portfolio_id, status, window_end_ms);

-- 8. AI decision logs table
CREATE TABLE IF NOT EXISTS ai_decision_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portfolio_id TEXT NOT NULL DEFAULT 'AI' REFERENCES portfolios(id),
    engine_mode TEXT NOT NULL CHECK (engine_mode IN ('LLM', 'QUANT_FALLBACK', 'QUANT_BUILTIN')),
    provider TEXT NOT NULL,
    model_name TEXT NOT NULL,
    risk_profile TEXT NOT NULL CHECK (risk_profile IN ('CONSERVATIVE', 'BALANCED', 'AGGRESSIVE')),
    market_regime TEXT NOT NULL CHECK (market_regime IN ('RISK_ON', 'NEUTRAL', 'RISK_OFF')),
    summary_tr TEXT NOT NULL,
    actions_json TEXT NOT NULL,
    executed_json TEXT NOT NULL,
    rejected_json TEXT NOT NULL DEFAULT '[]',
    equity_before_usd REAL NOT NULL,
    equity_after_usd REAL NOT NULL,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    fallback_reason TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ai_decision_logs_created
    ON ai_decision_logs (created_at DESC);

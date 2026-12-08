-- QuantPaperTerminal / AI-Portfoy Migration v7: Google Auth & Multi-User Portfolios

PRAGMA foreign_keys = OFF;

BEGIN IMMEDIATE;

-- 1. Users table (AppCook Google OAuth + Admin Approval standard)
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    google_sub      TEXT UNIQUE,
    email           TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name            TEXT NOT NULL DEFAULT '',
    avatar_url      TEXT,
    role            TEXT NOT NULL DEFAULT 'user'
                        CHECK (role IN ('admin', 'user')),
    status          TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'active', 'rejected')),
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    approved_at     TEXT,
    approved_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    last_login_at   TEXT
);

CREATE INDEX IF NOT EXISTS idx_users_status
    ON users (status, created_at DESC);

-- Seed bootstrap admin (id = 1) so all existing data maps cleanly to user_id = 1
INSERT OR IGNORE INTO users (
    id, google_sub, email, name, avatar_url, role, status, created_at, approved_at
) VALUES (
    1,
    NULL,
    'tuncay.arpaci@gmail.com',
    'Tuncay Arpacı',
    NULL,
    'admin',
    'active',
    strftime('%Y-%m-%dT%H:%M:%SZ', 'now'),
    strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
);

-- 2. Single-use approval/reject token replay protection (14-day HMAC tokens)
CREATE TABLE IF NOT EXISTS used_tokens (
    token_hash      TEXT PRIMARY KEY,
    purpose         TEXT NOT NULL DEFAULT 'approval',
    user_id         INTEGER REFERENCES users(id) ON DELETE CASCADE,
    used_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    expires_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_used_tokens_expires
    ON used_tokens (expires_at);

-- 3. Rebuild portfolios: remove CHECK(id IN ('USER', 'AI')), add user_id & slot
CREATE TABLE portfolios_v7 (
    id                  TEXT PRIMARY KEY CHECK (
                            id IN ('USER', 'AI')
                            OR id GLOB 'U[0-9]*:USER'
                            OR id GLOB 'U[0-9]*:AI'
                        ),
    user_id             INTEGER NOT NULL DEFAULT 1 REFERENCES users(id) ON DELETE RESTRICT,
    slot                TEXT NOT NULL CHECK (slot IN ('USER', 'AI')),
    display_name        TEXT NOT NULL,
    initial_balance_usd REAL NOT NULL DEFAULT 1000.0 CHECK (initial_balance_usd > 0),
    cash_usd            REAL NOT NULL DEFAULT 1000.0 CHECK (cash_usd >= 0),
    ai_enabled          INTEGER NOT NULL DEFAULT 1 CHECK (ai_enabled IN (0, 1)),
    ai_risk_profile     TEXT NOT NULL DEFAULT 'BALANCED'
                            CHECK (ai_risk_profile IN ('CONSERVATIVE', 'BALANCED', 'AGGRESSIVE')),
    ai_schedule_minutes INTEGER NOT NULL DEFAULT 60
                            CHECK (ai_schedule_minutes >= 5 AND ai_schedule_minutes <= 1440),
    ai_last_run_at      TEXT,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    UNIQUE (user_id, slot)
);

INSERT INTO portfolios_v7 (
    id, user_id, slot, display_name, initial_balance_usd, cash_usd,
    ai_enabled, ai_risk_profile, ai_schedule_minutes, ai_last_run_at,
    created_at, updated_at
)
SELECT
    id,
    1,
    CASE WHEN id = 'AI' THEN 'AI' ELSE 'USER' END,
    display_name,
    initial_balance_usd,
    cash_usd,
    ai_enabled,
    ai_risk_profile,
    ai_schedule_minutes,
    ai_last_run_at,
    created_at,
    updated_at
FROM portfolios;

DROP TABLE portfolios;
ALTER TABLE portfolios_v7 RENAME TO portfolios;

CREATE INDEX IF NOT EXISTS idx_portfolios_ai_enabled
    ON portfolios (slot, ai_enabled)
    WHERE slot = 'AI' AND ai_enabled = 1;

-- 4. Rebuild portfolio_settings: singleton (id=1) -> per-user (user_id PK)
CREATE TABLE portfolio_settings_v7 (
    user_id             INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    initial_balance_usd REAL NOT NULL DEFAULT 1000.0 CHECK (initial_balance_usd > 0),
    cash_usd            REAL NOT NULL DEFAULT 1000.0 CHECK (cash_usd >= 0),
    spot_fee_pct        REAL NOT NULL DEFAULT 0.10 CHECK (spot_fee_pct >= 0 AND spot_fee_pct <= 5.0),
    auto_trade_enabled  INTEGER NOT NULL DEFAULT 0 CHECK (auto_trade_enabled IN (0, 1)),
    max_open_positions  INTEGER NOT NULL DEFAULT 3 CHECK (max_open_positions >= 1 AND max_open_positions <= 20),
    max_window_risk_usd REAL NOT NULL DEFAULT 100.0 CHECK (max_window_risk_usd > 0),
    kelly_fraction      REAL NOT NULL DEFAULT 0.25 CHECK (kelly_fraction > 0 AND kelly_fraction <= 1.0),
    tp_pct              REAL NOT NULL DEFAULT 35.0 CHECK (tp_pct > 0 AND tp_pct <= 500.0),
    sl_pct              REAL NOT NULL DEFAULT 25.0 CHECK (sl_pct > 0 AND sl_pct <= 95.0),
    min_edge_bps        REAL NOT NULL DEFAULT 250.0 CHECK (min_edge_bps >= 0 AND min_edge_bps <= 3000.0),
    max_spread_pct      REAL NOT NULL DEFAULT 8.0 CHECK (max_spread_pct > 0 AND max_spread_pct <= 50.0),
    default_trade_usd   REAL NOT NULL DEFAULT 25.0 CHECK (default_trade_usd > 0),
    updated_at          TEXT NOT NULL
);

INSERT INTO portfolio_settings_v7 (
    user_id, initial_balance_usd, cash_usd, spot_fee_pct, auto_trade_enabled,
    max_open_positions, max_window_risk_usd, kelly_fraction,
    tp_pct, sl_pct, min_edge_bps, max_spread_pct, default_trade_usd, updated_at
)
SELECT
    id, initial_balance_usd, cash_usd, spot_fee_pct, auto_trade_enabled,
    max_open_positions, max_window_risk_usd, kelly_fraction,
    tp_pct, sl_pct, min_edge_bps, max_spread_pct, default_trade_usd, updated_at
FROM portfolio_settings;

DROP TABLE portfolio_settings;
ALTER TABLE portfolio_settings_v7 RENAME TO portfolio_settings;

-- 5. Fix option_positions partial unique index for multi-portfolio auto-trading
DROP INDEX IF EXISTS uq_option_positions_auto_window;
CREATE UNIQUE INDEX IF NOT EXISTS uq_option_positions_auto_window
    ON option_positions (portfolio_id, symbol, window_end_ms)
    WHERE is_auto = 1 AND status = 'OPEN';

-- 6. Add composite index on ai_decision_logs for per-user AI log queries
CREATE INDEX IF NOT EXISTS idx_ai_decision_logs_portfolio_created
    ON ai_decision_logs (portfolio_id, created_at DESC);

-- 7. Add user_id to price_alerts (default 1 = existing admin alerts)
ALTER TABLE price_alerts
    ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1 REFERENCES users(id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS idx_alerts_user_status
    ON price_alerts (user_id, status);

-- 8. Add user_id to backtest_runs (default 1 = existing admin runs)
ALTER TABLE backtest_runs
    ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1 REFERENCES users(id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS idx_backtest_runs_user_created
    ON backtest_runs (user_id, created_at DESC);

-- 9. Persistent daily manual AI usage counter (not cleared on portfolio reset)
CREATE TABLE IF NOT EXISTS ai_manual_usage (
    user_id         INTEGER NOT NULL,
    usage_date      TEXT NOT NULL,
    count           INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, usage_date)
);

COMMIT;

PRAGMA foreign_keys = ON;

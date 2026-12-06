-- QuantPaperTerminal / AI-Portfoy Migration v3: TEFAS Funds + Expanded BIST 30

PRAGMA foreign_keys = OFF;

BEGIN IMMEDIATE;

-- 1. Rebuild spot_positions to allow 'TEFAS_FUND'
CREATE TABLE spot_positions_v3 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portfolio_id TEXT NOT NULL DEFAULT 'USER' REFERENCES portfolios(id),
    symbol TEXT NOT NULL,
    asset_type TEXT NOT NULL CHECK (asset_type IN ('GOLD', 'US_STOCK', 'BIST_STOCK', 'CRYPTO_SPOT', 'WORLD_STOCK', 'COMMODITY', 'TEFAS_FUND')),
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

INSERT INTO spot_positions_v3 (
    id, portfolio_id, symbol, asset_type, currency, quantity,
    avg_cost_local, avg_cost_usd, cost_basis_usd, entry_fx_rate, opened_at, updated_at
)
SELECT
    id, portfolio_id, symbol, asset_type, currency, quantity,
    avg_cost_local, avg_cost_usd, cost_basis_usd, entry_fx_rate, opened_at, updated_at
FROM spot_positions;

DROP TABLE spot_positions;
ALTER TABLE spot_positions_v3 RENAME TO spot_positions;

CREATE INDEX IF NOT EXISTS idx_spot_positions_type
    ON spot_positions (portfolio_id, asset_type);

-- 2. Rebuild watchlist_symbols to allow 'TEFAS_FUND' and data_source 'TEFAS'
CREATE TABLE watchlist_symbols_v3 (
    symbol TEXT PRIMARY KEY,
    asset_type TEXT NOT NULL CHECK (asset_type IN ('GOLD', 'US_STOCK', 'BIST_STOCK', 'CRYPTO_SPOT', 'WORLD_STOCK', 'COMMODITY', 'TEFAS_FUND')),
    display_name TEXT NOT NULL,
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'TRY')),
    data_source TEXT NOT NULL DEFAULT 'YAHOO' CHECK (data_source IN ('YAHOO', 'BINANCE', 'TEFAS')),
    last_price REAL,
    prev_close REAL,
    last_fetched_at TEXT,
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    created_at TEXT NOT NULL
);

INSERT INTO watchlist_symbols_v3 (
    symbol, asset_type, display_name, currency, data_source,
    last_price, prev_close, last_fetched_at, is_default, created_at
)
SELECT
    symbol, asset_type, display_name, currency, data_source,
    last_price, prev_close, last_fetched_at, is_default, created_at
FROM watchlist_symbols;

DROP TABLE watchlist_symbols;
ALTER TABLE watchlist_symbols_v3 RENAME TO watchlist_symbols;

-- 3. Rebuild trades to allow 'TEFAS_FUND'
CREATE TABLE trades_v3 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portfolio_id TEXT NOT NULL DEFAULT 'USER' REFERENCES portfolios(id),
    asset_type TEXT NOT NULL CHECK (asset_type IN ('OPTION', 'GOLD', 'US_STOCK', 'BIST_STOCK', 'CRYPTO_SPOT', 'WORLD_STOCK', 'COMMODITY', 'TEFAS_FUND', 'INTEREST')),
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

INSERT INTO trades_v3 (
    id, portfolio_id, asset_type, symbol, action, side, currency, quantity,
    price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd, close_reason, ref_id, created_at
)
SELECT
    id, portfolio_id, asset_type, symbol, action, side, currency, quantity,
    price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd, close_reason, ref_id, created_at
FROM trades;

DROP TABLE trades;
ALTER TABLE trades_v3 RENAME TO trades;

CREATE INDEX IF NOT EXISTS idx_trades_created
    ON trades (portfolio_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_trades_asset_type
    ON trades (portfolio_id, asset_type, created_at DESC);

-- 4. Add funds_usd column to equity_snapshots
ALTER TABLE equity_snapshots
    ADD COLUMN funds_usd REAL NOT NULL DEFAULT 0.0;

-- 5. Seed 10 additional BIST 30 stocks
INSERT OR IGNORE INTO watchlist_symbols (symbol, asset_type, display_name, currency, data_source, is_default, created_at) VALUES
    ('EREGL.IS', 'BIST_STOCK', 'Ereğli Demir Çelik', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('TUPRS.IS', 'BIST_STOCK', 'Tüpraş', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('SISE.IS', 'BIST_STOCK', 'Şişecam', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('SAHOL.IS', 'BIST_STOCK', 'Sabancı Holding', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('ISCTR.IS', 'BIST_STOCK', 'İş Bankası C', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('YKBNK.IS', 'BIST_STOCK', 'Yapı Kredi', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('FROTO.IS', 'BIST_STOCK', 'Ford Otosan', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('TCELL.IS', 'BIST_STOCK', 'Turkcell', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('SASA.IS', 'BIST_STOCK', 'Sasa Polyester', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('PGSUS.IS', 'BIST_STOCK', 'Pegasus', 'TRY', 'YAHOO', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'));

-- 6. Seed 10 popular TEFAS Investment Funds
INSERT OR IGNORE INTO watchlist_symbols (symbol, asset_type, display_name, currency, data_source, is_default, created_at) VALUES
    ('AFT', 'TEFAS_FUND', 'Ak Portföy Yeni Teknolojiler Yabancı Hisse Fonu', 'TRY', 'TEFAS', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('YAY', 'TEFAS_FUND', 'Yapı Kredi Portföy Yabancı Teknoloji Fonu', 'TRY', 'TEFAS', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('MAC', 'TEFAS_FUND', 'Marmara Capital Hisse Senedi Fonu', 'TRY', 'TEFAS', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('TCD', 'TEFAS_FUND', 'Tacirler Portföy Değişken Fon', 'TRY', 'TEFAS', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('IIH', 'TEFAS_FUND', 'İstanbul Portföy Üçüncü Hisse Senedi Fonu', 'TRY', 'TEFAS', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('NNF', 'TEFAS_FUND', 'Hedef Portföy Birinci Hisse Senedi Fonu', 'TRY', 'TEFAS', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('PPN', 'TEFAS_FUND', 'Nurol Portföy Para Piyasası Fonu', 'TRY', 'TEFAS', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('TI1', 'TEFAS_FUND', 'İş Portföy Para Piyasası Fonu', 'TRY', 'TEFAS', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('TCA', 'TEFAS_FUND', 'Ziraat Portföy Altın Katılım Fonu', 'TRY', 'TEFAS', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ('AFA', 'TEFAS_FUND', 'Ak Portföy Amerika Yabancı Hisse Fonu', 'TRY', 'TEFAS', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'));

COMMIT;

PRAGMA foreign_keys = ON;

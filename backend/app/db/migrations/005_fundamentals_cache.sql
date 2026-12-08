-- QuantPaperTerminal / AI-Portfoy Migration v5: Fundamentals, KAP Disclosures & Macro Cache

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS fundamentals_cache (
    symbol TEXT PRIMARY KEY,
    asset_class TEXT,
    pe_ratio REAL,
    pb_ratio REAL,
    roe_pct REAL,
    market_cap_try REAL,
    market_cap_usd REAL,
    return_1m_pct REAL,
    return_3m_pct REAL,
    return_1y_pct REAL,
    allocation_json TEXT,
    source TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS kap_disclosures_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    title TEXT NOT NULL,
    published_at TEXT,
    url TEXT,
    fetched_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_kap_symbol
    ON kap_disclosures_cache (symbol);

CREATE TABLE IF NOT EXISTS macro_cache (
    key TEXT PRIMARY KEY,
    value REAL,
    unit TEXT,
    period TEXT,
    source TEXT,
    updated_at TEXT
);

COMMIT;

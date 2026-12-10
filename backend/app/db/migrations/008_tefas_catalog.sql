-- 008_tefas_catalog.sql: Tum TEFAS fon katalogu ve tarama (screener) tablosu

CREATE TABLE IF NOT EXISTS tefas_fund_catalog (
    symbol TEXT PRIMARY KEY,
    fund_type TEXT NOT NULL DEFAULT 'YAT',
    title TEXT NOT NULL,
    search_key TEXT NOT NULL,
    category TEXT,
    tefas_traded INTEGER NOT NULL DEFAULT 1,
    risk_level INTEGER,
    price_try REAL,
    prev_price_try REAL,
    daily_change_pct REAL,
    price_date TEXT,
    aum_try REAL,
    investor_count INTEGER,
    return_1m_pct REAL,
    return_3m_pct REAL,
    return_6m_pct REAL,
    return_ytd_pct REAL,
    return_1y_pct REAL,
    return_3y_pct REAL,
    return_5y_pct REAL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tefas_cat_type_traded
    ON tefas_fund_catalog (fund_type, tefas_traded);

CREATE INDEX IF NOT EXISTS idx_tefas_cat_category
    ON tefas_fund_catalog (category);

CREATE INDEX IF NOT EXISTS idx_tefas_cat_ret1y
    ON tefas_fund_catalog (return_1y_pct DESC);

CREATE INDEX IF NOT EXISTS idx_tefas_cat_risk
    ON tefas_fund_catalog (risk_level);

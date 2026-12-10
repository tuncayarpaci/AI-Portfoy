-- 009_participation.sql: BIST Katilim Endeksleri (XKTUM, XK100, XK050, XK030) bilesen tablosu

CREATE TABLE IF NOT EXISTS bist_index_constituents (
    index_code TEXT NOT NULL,
    symbol TEXT NOT NULL,
    as_of_date TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (index_code, symbol)
);

CREATE INDEX IF NOT EXISTS idx_bist_index_constituents_symbol
    ON bist_index_constituents (symbol);

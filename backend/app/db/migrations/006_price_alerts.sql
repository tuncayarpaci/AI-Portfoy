-- QuantPaperTerminal / AI-Portfoy Migration v6: Price & Technical Signal Alerts

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS price_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    condition TEXT NOT NULL,
    target_value REAL,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    triggered_at TEXT,
    triggered_price REAL,
    note TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_alerts_status
    ON price_alerts (status);

COMMIT;

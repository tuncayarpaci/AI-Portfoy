-- Yalnızca son günün ilk ölçümü saklanır, geçmiş günler birikmez.
CREATE TABLE IF NOT EXISTS daily_openings (
    portfolio_id TEXT PRIMARY KEY REFERENCES portfolios(id) ON DELETE CASCADE,
    since TEXT NOT NULL,
    total_return_usd REAL NOT NULL,
    unrealized_json TEXT NOT NULL,
    last_trade_id INTEGER NOT NULL
);

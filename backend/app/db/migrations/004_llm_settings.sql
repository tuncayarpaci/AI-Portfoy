-- QuantPaperTerminal / AI-Portfoy Migration v4: Encrypted LLM Settings & Multi-Provider Logs

PRAGMA foreign_keys = OFF;

BEGIN IMMEDIATE;

-- 1. Singleton ai_llm_settings table (id = 1)
CREATE TABLE IF NOT EXISTS ai_llm_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    provider TEXT NOT NULL DEFAULT 'gemini' CHECK (provider IN ('gemini', 'openai', 'anthropic', 'deepseek', 'grok', 'openrouter')),
    model TEXT NOT NULL DEFAULT 'gemini-2.5-flash',
    api_key_enc TEXT,
    api_key_hint TEXT,
    updated_at TEXT NOT NULL
);

INSERT OR IGNORE INTO ai_llm_settings (id, provider, model, updated_at)
VALUES (1, 'gemini', 'gemini-2.5-flash', strftime('%Y-%m-%dT%H:%M:%SZ', 'now'));

-- 2. Rebuild ai_decision_logs to expand engine_mode CHECK constraint safely
CREATE TABLE ai_decision_logs_v4 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portfolio_id TEXT NOT NULL DEFAULT 'AI' REFERENCES portfolios(id),
    engine_mode TEXT NOT NULL CHECK (
        engine_mode IN (
            'LLM',
            'LLM_GEMINI',
            'LLM_OPENAI',
            'LLM_ANTHROPIC',
            'LLM_DEEPSEEK',
            'LLM_GROK',
            'LLM_OPENROUTER',
            'QUANT_BUILTIN',
            'QUANT_FALLBACK'
        )
    ),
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

INSERT INTO ai_decision_logs_v4 (
    id, portfolio_id, engine_mode, provider, model_name, risk_profile,
    market_regime, summary_tr, actions_json, executed_json, rejected_json,
    equity_before_usd, equity_after_usd, latency_ms,
    prompt_tokens, completion_tokens, fallback_reason, created_at
)
SELECT
    id, portfolio_id, engine_mode, provider, model_name, risk_profile,
    market_regime, summary_tr, actions_json, executed_json, rejected_json,
    equity_before_usd, equity_after_usd, latency_ms,
    prompt_tokens, completion_tokens, fallback_reason, created_at
FROM ai_decision_logs;

DROP TABLE ai_decision_logs;
ALTER TABLE ai_decision_logs_v4 RENAME TO ai_decision_logs;

CREATE INDEX IF NOT EXISTS idx_ai_decision_logs_created
    ON ai_decision_logs (created_at DESC);

COMMIT;

PRAGMA foreign_keys = ON;

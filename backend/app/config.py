from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "production"
    database_path: str = "data/quant_terminal.db"
    static_dir: str = "static"
    enable_live_feeds: bool = True

    binance_ws_url: str = "wss://data-stream.binance.vision/stream"
    binance_ws_fallback_url: str = "wss://stream.binance.com:9443/stream"
    binance_rest_url: str = "https://data-api.binance.vision"
    binance_reconnect_hours: int = 23

    yahoo_ttl_open_sec: int = 90
    yahoo_ttl_closed_sec: int = 900
    yahoo_jitter_min_sec: float = 0.5
    yahoo_jitter_max_sec: float = 1.8

    default_initial_balance_usd: float = 1000.0
    default_spot_fee_pct: float = 0.10
    ws_broadcast_interval_ms: int = 500
    equity_snapshot_interval_sec: int = 60

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    # --- Hibrit Yapay Zeka Portfoy Motoru ---
    llm_provider: str = "gemini"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_encryption_key: str = ""
    llm_timeout_sec: float = 20.0
    ai_max_actions_per_turn: int = 4
    ai_min_trade_usd: float = 10.0
    ai_daily_manual_limit: int = 5

    # --- Kimlik Dogrulama & Coklu Kullanici (AppCook Google OAuth) ---
    auth_enabled: bool = False
    google_client_id: str = ""
    google_client_secret: str = ""
    app_base_url: str = "http://localhost:8000"
    session_secret: str = ""
    admin_email: str = "tuncay.arpaci@gmail.com"

    # --- Temel Analiz, KAP ve Makro Onbellek ---
    fundamentals_enabled: bool = True
    fundamentals_ttl_sec: int = 21600        # 6 saat (BIST temel rasyolar & TEFAS detay)
    fundamentals_kap_ttl_sec: int = 1800     # 30 dakika (KAP bildirimleri)
    fundamentals_macro_ttl_sec: int = 43200  # 12 saat (TCMB TUFE & tahvil)
    fundamentals_timeout_sec: float = 8.0

    # --- TEFAS Fon Katalogu & Tarama ---
    tefas_catalog_enabled: bool = True
    tefas_catalog_ttl_sec: int = 7200        # 2 saat
    tefas_catalog_request_delay_sec: float = 2.0
    tefas_catalog_refresh_cooldown_sec: int = 60

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


def load_settings() -> Settings:
    return Settings()

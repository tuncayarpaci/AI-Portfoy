# QuantPaperTerminal — Yazılım Tasarım Dokümanı (SDD-Yazılım)

**Sürüm:** 1.0  
**Tarih:** 2026-12-06  
**Durum:** Onaylı Tasarım (Kodlama Öncesi)  
**Referanslar:**
- Araştırma Raporu: `docs/arastirma/quant-paper-terminal.md`
- İş Listesi: `docs/isler/quant-paper-terminal.md`
- Onaylanan Arayüz Şablonu: `docs/tasarim/sablonlar/secenek-a-quant-terminal.html` (Seçenek A: Quant Terminal)

> **Not:** Proje henüz kodlanmadığından (`C:\Projects\QuantPaperTerminal` altında yalnızca tasarım/araştırma belgeleri vardır), bu belgedeki tüm dosya yolları, şemalar ve API sözleşmeleri **hedef mimari ve kesin uygulama sözleşmesi** olarak tanımlanmıştır.

---

## 1. Amaç ve Kapsam

**QuantPaperTerminal**, gerçek para veya borsa API anahtarı gerektirmeden, tek bir sanal portföy (varsayılan `$1,000.00 USD`) altında çalışan **Hibrit Çoklu Varlık Sanal Portföy & Quant Terminali**dir.

### 1.1. Temel Gereksinimler
1. **Kripto 15dk Dijital Opsiyon Motoru:** Binance Public WebSocket üzerinden `BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XRPUSDT` canlı akışı; 15 dakikalık UTC pencerelerinde Strike `K` ve kalan süre `τ` takibi; saf Python `math.erf` ile Black-Scholes dijital Call (`N(d2)`), sentetik CLOB (UP/DN Bid/Ask), OBI, 1dk CVD, 15sn Momentum, 1sn Volatilite, Quarter-Kelly boyutlandırma, risk kalkanları, manuel alım, açılıp kapatılabilen Auto-Trade (varsayılan kapalı), aktif TP/SL erken kapatma ve pencere sonu otomatik uzlaşma.
2. **Altın Spot İşlemleri:** Binance WS `PAXGUSDT` (Ons Altın) ve `PAXGUSDT × USDTTRY / 31.1034768` (7/24 canlı Gram Altın) üzerinden long-only spot Al/Sat, ağırlıklı ortalama maliyet ve kaynak etiketi gösterimi.
3. **ABD & BIST Hisse Spot İşlemleri:** `curl_cffi` (`impersonate="chrome"`) ile Yahoo `v8/finance/chart` üzerinden 60–120 sn önbellekli ve jitter'lı veri çekimi; varsayılan ABD (`AAPL`, `NVDA`, `MSFT`, `TSLA`, `SPY`) ve BIST (`THYAO.IS`, `ASELS.IS`, `GARAN.IS`, `BIMAS.IS`) izleme listesi + özel sembol ekleme/silme; BIST için canlı `USDTTRY` ile TRY↔USD dönüşümlü spot Al/Sat.
4. **USD & TRY Faiz Kasası:** Sanal para piyasası kasasına yatırma/çekme, düzenlenebilir yıllık `%` faiz oranı, gece 00:00 UTC bileşik günlük getiri tahakkuku ve simülasyon/test için `+1 Gün İlerlet` mekanizması.
5. **Birleşik Portföy & REA Backtest:** Tüm varlık sınıflarını tek USD Equity altında toplayan özet, canlı `lightweight-charts` Portföy Eğrisi, saf SVG varlık dağılımı, filtrelenebilir pozisyon/geçmiş tablosu, Excel uyumlu CSV dışa aktarım ve Binance REST `/api/v3/klines` ile look-ahead bias'sız Walk-Forward / Out-of-Sample REA Backtest.

### 1.2. Kabul Ölçütleri (Üst Düzey)
- Uygulama tek Docker konteynerinde (`uvicorn --workers 1`, `mem_limit: 384m`) ayağa kalkar; canlı WS + backtest yükü altında beklenen bellek kullanımı `< 250 MB` RSS seviyesinde kalır.
- SQLite veritabanı WAL modunda `/app/data/quant.db` volume'unda kalıcı çalışır.
- Tüm birleşik portföy hesaplarında `Equity = Nakit + Σ(Açık Opsiyon Mark-to-Bid) + Σ(Spot USD Değeri) + Σ(Faiz Kasası USD Değeri)` tutarlılığı korunur.
- Backtest deterministiktir ve çalışırken canlı `/ws/market` akışını bloklamaz.
- Arayüzde açıkça *"Yalnızca sanal/simülasyon amaçlıdır, yatırım tavsiyesi değildir"* uyarısı ve TradingView `lightweight-charts` Apache-2.0 atıfı korunur.

### 1.3. Kapsam Dışı (v1.0)
- Gerçek borsa API anahtarı entegrasyonu ve gerçek para emir iletimi.
- Çoklu kullanıcı, Google OAuth girişi, yönetici onayı ve 2FA (v1.0 tek kullanıcılı yerel/bağımsız terminaldir; bkz. Bölüm 6).
- Spot varlıklarda açığa satış (short) veya kaldıraç.
- Çoklu Uvicorn worker, PostgreSQL veya Redis.

---

## 2. Klasör ve Modül Yapısı

### 2.1. Dizin Ağacı (Tek Konteyner Düzeni)

```text
QuantPaperTerminal/
├── Dockerfile                        # Multi-stage: node:20-alpine (Vite build) -> python:3.12-slim
├── docker-compose.yml                # Tek servis, mem_limit: 384m, /app/data named volume
├── .env.example                      # Ortam değişkeni şablonu (sır içermez)
├── README.md
├── backend/
│   ├── requirements.txt              # fastapi, uvicorn[standard], websockets, httpx, curl-cffi, aiosqlite, orjson, pydantic-settings
│   ├── requirements-dev.txt          # pytest, pytest-asyncio, httpx (TestClient), ruff
│   ├── app/
│   │   ├── main.py                   # FastAPI giriş noktası, lifespan (DB, WS, döngüler), SPA static sunumu
│   │   ├── config.py                 # pydantic-settings tabanlı yapılandırma
│   │   ├── db.py                     # aiosqlite WAL havuzu/bağlantı yöneticisi, şema & tohumlama
│   │   ├── schemas.py                # Ortak Pydantic istek/yanıt modelleri
│   │   ├── market/
│   │   │   ├── __init__.py
│   │   │   ├── store.py              # In-memory asyncio-safe piyasa deposu, 1dk CVD, OBI, 15sn mom, 1sn vol, 15dk pencere K & τ
│   │   │   ├── binance_ws.py         # Combined WS istemcisi (6 sembol), 23s proaktif reconnect + backoff
│   │   │   └── yahoo_feed.py         # curl_cffi Yahoo v8 chart istemcisi, 60-120sn TTL cache, jitter, 429 koruması
│   │   ├── quant/
│   │   │   ├── __init__.py
│   │   │   ├── pricing.py            # Saf Python math.erf BS N(d2), sentetik CLOB UP/DN bid/ask, sinyal skoru, Quarter-Kelly
│   │   │   ├── engine.py             # Manuel paper al/sat, Auto-Trade döngüsü, aktif TP/SL early close, 15dk uzlaşma, risk kalkanları
│   │   │   └── backtest.py           # Binance /api/v3/klines walk-forward / out-of-sample REA doğrulama
│   │   ├── portfolio/
│   │   │   ├── __init__.py
│   │   │   ├── cash.py               # Ortak atomik nakit hareketi (debit_cash / credit_cash), ayarlar & reset
│   │   │   ├── spot.py               # Altın (Ons/Gram) + ABD/BIST Hisse spot Al/Sat, %0.10 komisyon, ort. maliyet, TRY->USD
│   │   │   ├── interest.py           # USD/TRY Faiz Kasası yatırma/çekme, yıllık % oran, günlük tahakkuk + simüle gün
│   │   │   └── summary.py            # Birleşik Equity, realize/unrealize PnL, varlık dağılımı, Equity Curve snapshot, CSV
│   │   └── routers/
│   │       ├── __init__.py
│   │       ├── health.py             # GET /api/health
│   │       ├── market.py             # WS /ws/market + GET /api/market/snapshot
│   │       ├── portfolio.py          # /api/portfolio/*, /api/positions, /api/trades, /api/trades/export.csv
│   │       ├── options.py            # /api/options/*
│   │       ├── spot.py               # /api/spot/*
│   │       ├── interest.py           # /api/interest/*
│   │       └── backtest.py           # /api/backtest/*
│   └── tests/
│       ├── conftest.py               # Geçici SQLite DB + FastAPI AsyncClient fixture
│       ├── test_db_and_settings.py
│       ├── test_market_store.py
│       ├── test_pricing.py
│       ├── test_options_engine.py
│       ├── test_spot.py
│       ├── test_yahoo_feed.py
│       ├── test_interest.py
│       ├── test_portfolio_summary.py
│       ├── test_backtest.py
│       └── test_e2e_flow.py
└── frontend/
    ├── package.json                  # react, vite, tailwindcss, lightweight-charts, vitest, @testing-library/react
    ├── vite.config.ts                # Dev proxy (/api, /ws -> :8000), build -> dist/
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx                   # Seçenek A kabuğu: Topbar, KPI şeridi, Varlık Dağılımı, 4 Sekme, Alt Panel
        ├── types/api.ts              # REST & WS TypeScript sözleşme tipleri
        ├── api/client.ts             # Tipli fetch istemcisi & hata yönetimi
        ├── hooks/
        │   ├── useMarketStream.ts    # /ws/market canlı bağlantı + otomatik reconnect + REST fallback
        │   └── usePortfolio.ts       # Portföy özeti, pozisyonlar ve işlemler state senkronizasyonu
        ├── components/
        │   ├── Topbar.tsx            # Başlık, UTC saati, Auto-Trade butonu, Backtest & Ayarlar kısayolları
        │   ├── KpiStrip.tsx          # 4 KPI kartı (Equity, Net PnL, Win Rate, Risk Kalkanı & USD/TRY)
        │   ├── AllocationStrip.tsx   # Yatay segmentli varlık dağılımı şeridi + sekmeye atlama
        │   ├── CryptoQuantTab.tsx    # 4 coin kartı (BTC, ETH, SOL, XRP) + sentetik CLOB + UP/DN alım
        │   ├── SpotTab.tsx           # Gram/Ons Altın kartları + ABD/BIST izleme tablosu + özel sembol ekleme + Al/Sat modalı
        │   ├── InterestTab.tsx       # USD/TRY kasa kartları, yatırma/çekme, oran düzenleme, +1 Gün İlerlet
        │   ├── BacktestTab.tsx       # Walk-forward parametre formu, OOS/IS KPI'ları, geçmiş listesi
        │   ├── PositionsTable.tsx    # Açık / Kapanan sekmeli tablo, tek tık erken kapat / sat, CSV İndir
        │   ├── EquityCurveChart.tsx  # TradingView lightweight-charts v5 React sarmalayıcısı (attributionLogo: true)
        │   ├── SvgSparkline.tsx      # 0 bağımlılık saf SVG mini sparkline
        │   ├── SettingsModal.tsx     # Risk/komisyon ayarları + onaylı Portföy Sıfırlama
        │   └── Toast.tsx             # Bildirim bileşeni
        └── __tests__/                # Vitest bileşen & hook testleri
```

### 2.2. Backend Modülleri ve Sorumlulukları

| Modül | Sorumluluk | Bellek / Çalışma Notu |
|---|---|---|
| `app/config.py` | `pydantic-settings` ile tüm ortam değişkenlerini okur ve doğrular (DB yolu, Binance WS/REST URL'leri, Yahoo TTL, varsayılan portföy/risk sabitleri). | Uygulama açılışında tekil (singleton) yüklenir. |
| `app/db.py` | `aiosqlite` bağlantı yönetimi; açılışta `PRAGMA journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=10000`, `cache_size=-8000`, `foreign_keys=ON` uygular. Şema sürüm tablosu (`schema_migrations`) ve ilk tohumlamayı (`portfolio_settings`, `interest_accounts`, `watchlist`) çalıştırır. | Tek writer disiplini için `asyncio.Lock` destekli kısa transaction yardımcıları sağlar. |
| `market/binance_ws.py` | Tek Combined Stream bağlantısı açar: `btcusdt`, `ethusdt`, `solusdt`, `xrpusdt`, `paxgusdt`, `usdttry` için `@bookTicker`, `@depth5@100ms`, `@aggTrade`, `@kline_1m` (toplam 24 stream). `orjson` ile parse edip `MarketStore`'a yazar. 23. saatte proaktif graceful reconnect, kopmalarda jitter'lı exponential backoff (`1s → 2s → 4s … max 60s`) ve yedek URL (`stream.binance.com:9443`) geçişi yapar. | Ayrı `asyncio.Task`; uygulama kapanırken temiz iptal edilir. |
| `market/yahoo_feed.py` | `curl_cffi.requests.AsyncSession(impersonate="chrome")` ile `https://query1.finance.yahoo.com/v8/finance/chart/{SYMBOL}?range=1d&interval=5m` çağırır. Piyasa açıkken `60–120 sn` TTL, piyasa kapalıyken `15 dk` TTL uygular. İstekler arasında `1–2 sn` rastgele jitter bırakır; `429` alındığında exponential backoff'a girer ve son önbellek fiyatını `stale=True` ile sunar. Yeni sembol eklerken canlı doğrulama yapar. | Bellek içi TTL cache + SQLite `watchlist` son fiyat yedeği. |
| `market/store.py` | Tek process asyncio-safe bellek içi piyasa deposu. Her sembol için sabit boyutlu `collections.deque` ring-buffer'ları tutar: mid-price, best bid/ask, spot spread, `@depth5` OBI `[-1, 1]`, `@aggTrade` üzerinden 1dk CVD (USD) ve 15sn fiyat momentumu (bps), 1sn & 1dk gerçekleşen volatilite (`σ_RV`), son 60 noktalık sparkline. Ayrıca 15dk UTC pencere yöneticisini (`window_start`, `window_end`, `Strike K`, kalan `τ`) ve Gram Altın türetilmiş fiyatını (`PAXGUSDT × USDTTRY / 31.1034768`) hesaplar. | Sabit `maxlen` sayesinde bellek sızıntısı imkânsızdır (~5–10 MB). |
| `quant/pricing.py` | Saf Python (`math.erf`, `math.log`, `math.sqrt`) ile Black-Scholes dijital Call `N(d2)` (`r = 0`, `T = max(τ, T_floor) / 31_536_000`, `σ = max(σ_RV, σ_floor)`). Sentetik CLOB motoru: `p_mid = clip(N(d2) + α·OBI + β·mom_norm, 0.02, 0.98)`, dinamik half-spread (`base + vol_adj + spot_spread`), UP/DN Bid/Ask kotasyonları, sinyal skoru (bps cinsinden net edge) ve Quarter-Kelly (`0.25 · (p - ask) / (1 - ask)`), üst sınır kilitli USD önerisi. | Durumsuz (stateless) saf fonksiyonlar; yüksek test edilebilirlik ve `backtest.py` ile birebir paylaşım. |
| `quant/engine.py` | Dijital opsiyon işlem yaşam döngüsü: (1) Manuel `UP`/`DOWN` paper alış (`stake / ask`), (2) Manuel erken kapatma (anlık sentetik `bid`), (3) 1 sn aralıklı arka plan döngüsü: aktif TP/SL kontrolü, 15dk pencere sonu uzlaşma (`S_end >= K` ise UP `$1.00`, aksi `$0.00`), Auto-Trade yürütme (varsayılan KAPALI; tüm risk kalkanları geçerse ve o pencerede aynı coinde açık emir yoksa Quarter-Kelly ile açar). | Tüm nakit ve pozisyon güncellemeleri tek SQLite transaction içinde atomiktir. |
| `quant/backtest.py` | `httpx.AsyncClient` ile `https://data-api.binance.vision/api/v3/klines` üzerinden `1m` mumları sayfalı çeker (1000 mum/istek). `asyncio.to_thread` ile CPU işini event loop'tan ayırarak `quant/pricing.py` kurallarıyla look-ahead bias'sız walk-forward / %70 In-Sample – %30 Out-of-Sample simülasyonu çalıştırır. Win Rate, Net PnL, Max Drawdown, Sharpe ve equity serisini `backtest_runs` tablosuna kaydeder. | Event loop bloklanmaz; geçici listeler iş bitince serbest bırakılır. |
| `portfolio/cash.py` | Atomik `debit_cash` / `credit_cash` (yetersiz bakiyede `InsufficientFundsError` → HTTP 400), `portfolio_settings` okuma/güncelleme ve `reset_portfolio` (tüm geçmişi temizleyip başlangıç bakiyesiyle yeniden tohumlama). | Tüm varlık motorları (`options`, `spot`, `interest`) nakit hareketini buradan yapar. |
| `portfolio/spot.py` | Altın (`XAU_ONS`, `XAU_GRAM`) ve ABD/BIST hisseleri için ortak long-only spot Al/Sat motoru. Varsayılan `%0.10` komisyon (`portfolio_settings.spot_fee_pct`), ağırlıklı ortalama maliyet hesabı, kısmi/tam satışta realize PnL hesabı, BIST hisselerinde ve Gram Altın'da canlı `USDTTRY` ile TRY↔USD dönüşümü. | Kısa pozisyon ve eldeki adetten fazla satış engellenir. |
| `portfolio/interest.py` | USD ve TRY Faiz Kasaları. Yatırma/çekme (TRY kasasında anlık `USDTTRY` ile USD↔TRY dönüşümü), yıllık `%` oran güncelleme, günlük bileşik tahakkuk (`bakiye × (oran / 100 / 365)`) zamanlayıcısı ve simülasyon için `+1 Gün İlerlet` (`accrue`). | Gece 00:00 UTC geçişini kaçırmamak için saatlik kontrol + son tahakkuk tarihinden eksik günleri tamamlama. |
| `portfolio/summary.py` | Tüm varlıkları tek USD Equity altında toplar: nakit, açık opsiyon mark-to-bid, spot pozisyonlar (canlı piyasa fiyatıyla), faiz kasaları (TRY kasası canlı `USDTTRY` ile USD'ye çevrilir). Realize/Unrealize PnL, Win Rate, varlık dağılımı (USD & %), Risk Kalkanı özeti, 60 sn'lik `equity_snapshots` kaydı ve UTF-8 BOM'lu CSV dışa aktarım. | Salt okunur birleştirme + periyodik hafif snapshot yazımı. |

### 2.3. Modül Bağımlılık Yönü

```mermaid
flowchart TD
    UI["Frontend SPA (React + Vite + Tailwind)"] -->|REST / WS| R["routers/* (FastAPI)"]

    R --> M_STORE["market/store.py"]
    R --> Q_ENG["quant/engine.py"]
    R --> Q_BT["quant/backtest.py"]
    R --> P_SPOT["portfolio/spot.py"]
    R --> P_INT["portfolio/interest.py"]
    R --> P_SUM["portfolio/summary.py"]
    R --> P_CASH["portfolio/cash.py"]

    B_WS["market/binance_ws.py"] -->|günceller| M_STORE
    Y_FEED["market/yahoo_feed.py"] -->|günceller| M_STORE

    Q_ENG --> Q_PRICE["quant/pricing.py"]
    Q_ENG --> M_STORE
    Q_ENG --> P_CASH
    Q_ENG --> DB["db.py (aiosqlite WAL)"]

    Q_BT --> Q_PRICE
    Q_BT --> DB

    P_SPOT --> M_STORE
    P_SPOT --> Y_FEED
    P_SPOT --> P_CASH
    P_SPOT --> DB

    P_INT --> M_STORE
    P_INT --> P_CASH
    P_INT --> DB

    P_SUM --> M_STORE
    P_SUM --> Y_FEED
    P_SUM --> DB

    P_CASH --> DB
    DB --> CFG["config.py"]
```

Bağımlılık kuralı:
- `quant/pricing.py` hiçbir dış servise veya DB'ye bağımlı değildir (saf matematik modülü).
- `market/store.py` veritabanına bağımlı değildir (yalnızca bellek içi piyasa durumu).
- Nakit bakiyesi yalnızca `portfolio/cash.py` üzerinden değiştirilir; döngüsel bağımlılık yoktur.

---

## 3. Veri Modeli (SQLite WAL)

Veritabanı dosyası: `/app/data/quant.db`. Tüm zaman damgaları ISO-8601 UTC (`TEXT`, ör. `2026-12-06T10:30:00Z`) veya Unix milisaniye (`INTEGER`) olarak saklanır; parasal değerler Python tarafında yuvarlama disiplini ile `REAL` (SQLite IEEE-754 64-bit, USD için 4–6 ondalık hassasiyet, kripto/gram adet için 8 ondalık) olarak tutulur.

### 3.1. Varlık-İlişki Diyagramı

```mermaid
erDiagram
    portfolio_settings {
        INTEGER id PK
        REAL initial_balance_usd
        REAL cash_balance_usd
        INTEGER auto_trade_enabled
        INTEGER max_open_options
        REAL max_window_risk_pct
        REAL min_net_edge_pct
        REAL max_spread_pct
        REAL option_tp_pct
        REAL option_sl_pct
        REAL spot_fee_pct
        REAL kelly_multiplier
        TEXT updated_at
    }

    cash_ledger {
        INTEGER id PK
        TEXT entry_type
        REAL amount_usd
        REAL balance_after_usd
        TEXT ref_table
        INTEGER ref_id
        TEXT note
        TEXT created_at
    }

    positions {
        INTEGER id PK
        TEXT asset_class
        TEXT symbol
        TEXT side
        TEXT currency
        REAL quantity
        REAL avg_entry_price
        REAL entry_fx_rate
        REAL cost_basis_usd
        REAL strike_price
        INTEGER window_start_ms
        INTEGER window_end_ms
        REAL tp_pct
        REAL sl_pct
        TEXT status
        TEXT opened_at
        TEXT closed_at
        TEXT close_reason
    }

    trades {
        INTEGER id PK
        INTEGER position_id FK
        TEXT asset_class
        TEXT symbol
        TEXT action
        TEXT side
        TEXT currency
        REAL quantity
        REAL exec_price
        REAL fx_rate
        REAL gross_usd
        REAL fee_usd
        REAL realized_pnl_usd
        TEXT close_reason
        TEXT created_at
    }

    interest_accounts {
        TEXT currency PK
        REAL principal_local
        REAL accrued_interest_local
        REAL annual_rate_pct
        TEXT last_accrued_date
        TEXT updated_at
    }

    interest_accruals {
        INTEGER id PK
        TEXT currency FK
        TEXT accrual_date
        REAL rate_pct
        REAL interest_local
        REAL fx_rate_usd
        REAL interest_usd
        INTEGER is_simulated
        TEXT created_at
    }

    watchlist {
        TEXT symbol PK
        TEXT market
        TEXT display_name
        TEXT currency
        REAL last_price
        REAL prev_close
        TEXT last_fetched_at
        INTEGER is_default
    }

    equity_snapshots {
        INTEGER id PK
        INTEGER ts_ms
        REAL equity_usd
        REAL cash_usd
        REAL options_usd
        REAL gold_usd
        REAL stocks_usd
        REAL interest_usd
        REAL unrealized_pnl_usd
        REAL realized_pnl_usd
    }

    backtest_runs {
        INTEGER id PK
        TEXT symbol
        INTEGER days
        REAL initial_balance_usd
        REAL min_edge_pct
        REAL kelly_multiplier
        TEXT metrics_json
        TEXT equity_curve_json
        TEXT created_at
    }

    positions ||--o{ trades : "has"
    interest_accounts ||--o{ interest_accruals : "accrues"
```

### 3.2. Tablo ve İndeks Detayları

- **`portfolio_settings`:** Tek satır (`id = 1`, `CHECK (id = 1)`). Nakit bakiyesi (`cash_balance_usd`) ve tüm risk/işlem parametreleri burada saklanır. Varsayılan tohum: `initial_balance_usd = 1000.0`, `cash_balance_usd = 1000.0`, `auto_trade_enabled = 0`, `max_open_options = 4`, `max_window_risk_pct = 5.0`, `min_net_edge_pct = 2.5`, `max_spread_pct = 6.0`, `option_tp_pct = 35.0`, `option_sl_pct = 40.0`, `spot_fee_pct = 0.10`, `kelly_multiplier = 0.25`.
- **`cash_ledger`:** Tüm nakit giriş/çıkışlarının denetim izi (`DEPOSIT_INIT`, `RESET`, `OPTION_BUY`, `OPTION_CLOSE`, `OPTION_SETTLE`, `SPOT_BUY`, `SPOT_SELL`, `INTEREST_DEPOSIT`, `INTEREST_WITHDRAW`). İndeks: `idx_cash_ledger_created (created_at DESC)`.
- **`positions`:** Açık ve kapanan tüm pozisyonlar (`asset_class IN ('option', 'gold', 'stock_us', 'stock_bist')`, `side IN ('UP', 'DOWN', 'LONG')`, `status IN ('OPEN', 'CLOSED')`). Spot varlıklar için aynı sembolde yalnızca 1 `OPEN` satır bulunur (ek alımda ağırlıklı ortalama maliyet güncellenir). İndeksler:
  - `idx_positions_status_class (status, asset_class)`
  - `idx_positions_open_window (status, asset_class, window_end_ms)` (15dk uzlaşma ve TP/SL döngüsü için)
  - `idx_positions_open_spot_unique`: `UNIQUE (symbol) WHERE status = 'OPEN' AND asset_class != 'option'`
- **`trades`:** Gerçekleşen her işlem satırı (alış, kısmi/tam satış, erken kapatma, uzlaşma). CSV dışa aktarımı doğrudan bu tablodan üretilir. İndeksler: `idx_trades_created (created_at DESC)`, `idx_trades_asset_class (asset_class, created_at DESC)`.
- **`interest_accounts` & `interest_accruals`:** `currency IN ('USD', 'TRY')`. Varsayılan tohum: `USD` (`annual_rate_pct = 4.75`), `TRY` (`annual_rate_pct = 46.50`). Aynı gün için mükerrer otomatik tahakkuku engellemek adına `idx_accruals_currency_date (currency, accrual_date)`.
- **`watchlist`:** Varsayılan tohum: ABD (`AAPL`, `NVDA`, `MSFT`, `TSLA`, `SPY`) ve BIST (`THYAO.IS`, `ASELS.IS`, `GARAN.IS`, `BIMAS.IS`). `last_price` alanı Yahoo 429/kesinti durumunda kalıcı yedek olarak kullanılır.
- **`equity_snapshots`:** Her 60 sn'de bir ve her kapanan işlem/uzlaşma sonrası bir satır yazılır. İndeks: `idx_equity_ts (ts_ms DESC)`. Bellek ve disk kontrolü için 90 günden eski 1dk snapshot'lar saatlik seyrekleştirilebilir (ileriki bakım).
- **`backtest_runs`:** `metrics_json` (In-Sample, Out-of-Sample, birleşik metrikler) ve `equity_curve_json` (örneklenmiş zaman-equity çiftleri). İndeks: `idx_backtest_created (created_at DESC)`.

### 3.3. Migration ve Yedekleme Notları
- `schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT)` tablosu ile ileri yönlü SQL migration'lar (`v1` başlangıç şeması) `app/db.py` açılışında otomatik uygulanır.
- SQLite `PRAGMA` ayarları her bağlantıda uygulanır: `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=10000`, `cache_size=-8000` (~8 MB tavan), `foreign_keys=ON`.
- Canlı yedekleme dosya kopyalamasıyla değil `VACUUM INTO '/app/data/backup-YYYYMMDD.db'` komutuyla atomik yapılmalıdır.

---

## 4. REST & WebSocket API Sözleşmesi

Tüm REST yanıtları `application/json` (CSV ucu hariç `text/csv; charset=utf-8`) döner. Hata yanıtları ortak FastAPI şemasını kullanır:
```json
{
  "detail": "Yetersiz bakiye: gerekli $250.00, mevcut $120.40",
  "code": "INSUFFICIENT_FUNDS"
}
```
Standart HTTP hata kodları: `400` (iş kuralı / yetersiz bakiye / kalkan ihlali), `404` (kayıt yok), `409` (aynı pencerede mükerrer emir / durum çakışması), `422` (Pydantic şema doğrulama hatası), `502` / `503` (harici piyasa verisi geçici olarak yok).

### 4.1. Sistem ve Sağlık

| Metot | Yol | Açıklama |
|---|---|---|
| `GET` | `/api/health` | Uygulama sağlığı, SQLite WAL durumu, Binance WS bağlantı durumu, çalışma süresi. |

**`GET /api/health` Yanıt (200):**
```json
{
  "status": "ok",
  "uptime_sec": 3612,
  "db": { "ok": true, "journal_mode": "wal" },
  "binance_ws": { "connected": true, "last_msg_age_ms": 140, "reconnect_count": 0 },
  "yahoo_feed": { "cached_symbols": 9, "rate_limited": false }
}
```

### 4.2. Portföy, Ayarlar, Pozisyonlar ve İşlem Geçmişi

| Metot | Yol | Açıklama |
|---|---|---|
| `GET` | `/api/portfolio/summary` | Birleşik portföy KPI'ları, varlık dağılımı, Win Rate, Risk Kalkanı özeti, canlı `USD/TRY`. |
| `GET` | `/api/portfolio/settings` | Mevcut portföy ve risk/komisyon ayarlarını döner. |
| `PUT` | `/api/portfolio/settings` | Risk kalkanları, TP/SL %, komisyon %, Kelly çarpanı, başlangıç bakiyesi ayarlarını günceller. |
| `POST` | `/api/portfolio/reset` | Tüm pozisyon, işlem, kasa ve equity geçmişini temizleyip seçilen bakiyeyle sıfırlar. |
| `GET` | `/api/portfolio/equity-curve` | Portföy eğrisi noktaları (`?range=1d|7d|30d|all`). |
| `GET` | `/api/positions` | Pozisyon listesi (`?status=open|closed|all&asset_type=all|option|gold|stock_us|stock_bist`). |
| `GET` | `/api/trades` | İşlem geçmişi (`?asset_type=all|option|gold|stock_us|stock_bist|interest&limit=200&offset=0`). |
| `GET` | `/api/trades/export.csv` | Filtrelenebilir işlem geçmişini UTF-8 BOM'lu CSV olarak indirir. |

**`GET /api/portfolio/summary` Yanıt (200):**
```json
{
  "equity_usd": 1084.25,
  "equity_try": 38600.14,
  "cash_usd": 412.50,
  "initial_balance_usd": 1000.00,
  "total_return_usd": 84.25,
  "total_return_pct": 8.43,
  "realized_pnl_usd": 62.10,
  "unrealized_pnl_usd": 22.15,
  "usd_try_rate": 35.60,
  "win_rate": { "pct": 62.5, "wins": 15, "losses": 9, "total_closed": 24, "open_count": 4 },
  "allocation": [
    { "key": "cash", "label": "Nakit (USD)", "value_usd": 412.50, "pct": 38.04 },
    { "key": "options", "label": "Kripto 15dk", "value_usd": 95.00, "pct": 8.76 },
    { "key": "gold", "label": "Altın", "value_usd": 210.40, "pct": 19.41 },
    { "key": "stocks_us", "label": "ABD Hisse", "value_usd": 140.20, "pct": 12.93 },
    { "key": "stocks_bist", "label": "BIST Hisse", "value_usd": 101.15, "pct": 9.33 },
    { "key": "interest", "label": "Faiz Kasası", "value_usd": 125.00, "pct": 11.53 }
  ],
  "risk_shield": {
    "auto_trade_enabled": false,
    "open_options": 2,
    "max_open_options": 4,
    "window_risk_used_pct": 4.2,
    "max_window_risk_pct": 5.0,
    "kelly_multiplier": 0.25
  }
}
```

**`PUT /api/portfolio/settings` İstek:**
```json
{
  "max_open_options": 4,
  "max_window_risk_pct": 5.0,
  "min_net_edge_pct": 2.5,
  "max_spread_pct": 6.0,
  "option_tp_pct": 35.0,
  "option_sl_pct": 40.0,
  "spot_fee_pct": 0.10,
  "kelly_multiplier": 0.25
}
```
*Doğrulama sınırları:* `max_open_options` `1..16`, `max_window_risk_pct` `0.5..50.0`, `min_net_edge_pct` `0.0..30.0`, `max_spread_pct` `0.5..30.0`, `option_tp_pct` `5.0..500.0`, `option_sl_pct` `5.0..95.0`, `spot_fee_pct` `0.0..5.0`, `kelly_multiplier` `0.05..1.0`.

**`POST /api/portfolio/reset` İstek & Yanıt:**
```json
// İstek
{ "initial_balance_usd": 1000.0, "confirm": true }
// Yanıt (200)
{ "status": "reset_ok", "cash_usd": 1000.0, "auto_trade_enabled": false }
```

**`GET /api/portfolio/equity-curve?range=7d` Yanıt (200):**
```json
{
  "range": "7d",
  "points": [
    { "time": 1733481600, "value": 1000.00 },
    { "time": 1733485200, "value": 1018.40 }
  ]
}
```
*Not:* `time` Unix saniye (`int`) formatındadır; TradingView `lightweight-charts` `UTCTimestamp` ile doğrudan uyumludur.

### 4.3. Kripto 15dk Dijital Opsiyon

| Metot | Yol | Açıklama |
|---|---|---|
| `POST` | `/api/options/order` | Manuel `UP` veya `DOWN` paper dijital opsiyon emri açar. |
| `POST` | `/api/options/close/{id}` | Açık opsiyon pozisyonunu anlık sentetik CLOB `bid` fiyatından erken kapatır. |
| `PUT` | `/api/options/auto-trade` | Auto-Trade motorunu açar veya kapatır (başlangıçta `false`). |

**`POST /api/options/order` İstek & Yanıt (201):**
```json
// İstek (stake_usd veya use_kelly=true)
{
  "symbol": "ETHUSDT",
  "side": "UP",
  "stake_usd": 25.0,
  "use_kelly": false
}
// Yanıt (201)
{
  "position_id": 14,
  "symbol": "ETHUSDT",
  "side": "UP",
  "strike_price": 2424.64,
  "entry_price": 0.780,
  "quantity": 32.051282,
  "stake_usd": 25.00,
  "window_end_ms": 1733482500000,
  "cash_after_usd": 387.50
}
```

**`POST /api/options/close/{id}` Yanıt (200):**
```json
{
  "position_id": 14,
  "close_price": 0.812,
  "proceeds_usd": 26.03,
  "realized_pnl_usd": 1.03,
  "close_reason": "MANUAL_EARLY",
  "cash_after_usd": 413.53
}
```

**`PUT /api/options/auto-trade` İstek & Yanıt (200):**
```json
// İstek
{ "enabled": true }
// Yanıt
{ "auto_trade_enabled": true, "updated_at": "2026-12-06T10:32:00Z" }
```

### 4.4. Altın & Hisse Spot İşlemleri ve İzleme Listesi

| Metot | Yol | Açıklama |
|---|---|---|
| `GET` | `/api/spot/watchlist` | Altın (Ons/Gram) canlı fiyatları + ABD & BIST izleme listesindeki tüm hisseler (yerel fiyat, USD karşılığı, günlük %, sparkline, veri tazeliği/piyasa durumu). |
| `POST` | `/api/spot/watchlist` | İzleme listesine yeni ABD veya BIST sembolü doğrular ve ekler (ör. `GOOGL`, `KCHOL.IS`). |
| `DELETE` | `/api/spot/watchlist/{symbol}` | Sembolü izleme listesinden kaldırır (açık pozisyonu varsa `409` döner). |
| `POST` | `/api/spot/order` | Altın (`XAU_ONS`, `XAU_GRAM`) veya hisse (`AAPL`, `THYAO.IS` vb.) için spot `BUY` / `SELL` emri yürütür. |

**`GET /api/spot/watchlist` Yanıt (200):**
```json
{
  "usd_try_rate": 35.60,
  "gold": {
    "ons": { "symbol": "XAU_ONS", "price_usd": 2942.50, "change_24h_pct": 0.82, "source": "Binance 7/24: PAXGUSDT", "ref_yahoo_usd": 2934.20 },
    "gram": { "symbol": "XAU_GRAM", "price_try": 3368.40, "price_usd": 94.60, "change_24h_pct": 1.14, "source": "Binance 7/24: PAXG×USDTTRY" }
  },
  "stocks": [
    {
      "symbol": "NVDA",
      "market": "US",
      "display_name": "NVIDIA Corp.",
      "currency": "USD",
      "price_local": 138.45,
      "price_usd": 138.45,
      "change_pct": 3.42,
      "sparkline": [134.1, 135.0, 136.2, 138.45],
      "market_open": true,
      "stale": false,
      "fetched_age_sec": 42
    },
    {
      "symbol": "THYAO.IS",
      "market": "BIST",
      "display_name": "Türk Hava Yolları",
      "currency": "TRY",
      "price_local": 318.50,
      "price_usd": 8.95,
      "change_pct": 2.18,
      "sparkline": [311.5, 314.0, 316.2, 318.5],
      "market_open": false,
      "stale": false,
      "fetched_age_sec": 55
    }
  ]
}
```

**`POST /api/spot/watchlist` İstek & Yanıt (201):**
```json
// İstek
{ "symbol": "KCHOL.IS" }
// Yanıt (201)
{ "symbol": "KCHOL.IS", "market": "BIST", "currency": "TRY", "display_name": "Koç Holding", "price_local": 195.40 }
```

**`POST /api/spot/order` İstek & Yanıt (201):**
```json
// İstek (amount_usd veya quantity alanlarından biri verilir)
{
  "symbol": "XAU_GRAM",
  "action": "BUY",
  "amount_usd": 150.0,
  "quantity": null
}
// Yanıt (201)
{
  "trade_id": 41,
  "position_id": 9,
  "symbol": "XAU_GRAM",
  "action": "BUY",
  "currency": "TRY",
  "quantity": 1.584031,
  "exec_price_local": 3368.40,
  "fx_rate": 35.60,
  "gross_usd": 149.85,
  "fee_usd": 0.15,
  "avg_entry_price_local": 3310.20,
  "realized_pnl_usd": 0.0,
  "cash_after_usd": 262.50,
  "market_closed_warning": false
}
```

### 4.5. USD & TRY Faiz Kasası

| Metot | Yol | Açıklama |
|---|---|---|
| `GET` | `/api/interest/accounts` | USD ve TRY kasa bakiyeleri, yıllık oranlar, günlük tahmini getiri, birikmiş faiz, USD karşılığı ve son tahakkuklar. |
| `PUT` | `/api/interest/accounts/{currency}` | Seçilen kasanın (`USD` veya `TRY`) yıllık `%` faiz oranını günceller. |
| `POST` | `/api/interest/deposit` | Ana USD nakitten seçilen kasaya para aktarır (TRY kasasında anlık `USDTTRY` ile TRY'ye çevrilir). |
| `POST` | `/api/interest/withdraw` | Seçilen kasadan ana USD nakde para çeker (TRY kasasında anlık `USDTTRY` ile USD'ye çevrilir). |
| `POST` | `/api/interest/accrue` | Simülasyon/test için tüm aktif kasalara `+N` gün (varsayılan `1`, max `365`) bileşik günlük faiz tahakkuk ettirir. |

**`GET /api/interest/accounts` Yanıt (200):**
```json
{
  "usd_try_rate": 35.60,
  "accounts": [
    {
      "currency": "USD",
      "principal_local": 200.00,
      "accrued_interest_local": 4.20,
      "total_local": 204.20,
      "total_usd": 204.20,
      "annual_rate_pct": 4.75,
      "daily_yield_local": 0.0266,
      "last_accrued_date": "2026-12-06"
    },
    {
      "currency": "TRY",
      "principal_local": 7120.00,
      "accrued_interest_local": 182.40,
      "total_local": 7302.40,
      "total_usd": 205.12,
      "annual_rate_pct": 46.50,
      "daily_yield_local": 9.30,
      "last_accrued_date": "2026-12-06"
    }
  ],
  "recent_accruals": [
    { "id": 12, "currency": "TRY", "accrual_date": "2026-12-06", "interest_local": 9.30, "interest_usd": 0.26, "is_simulated": true }
  ]
}
```

**`POST /api/interest/deposit` & `/api/interest/withdraw` İstek:**
```json
// Yatırma (tutar USD nakit bazında veya local tutar olarak verilebilir; varsayılan amount_usd)
{ "currency": "TRY", "amount_usd": 100.0 }
// Çekme (amount_local veya withdraw_all=true)
{ "currency": "TRY", "amount_local": 1500.0, "withdraw_all": false }
```

**`POST /api/interest/accrue` İstek & Yanıt (200):**
```json
// İstek
{ "days": 1 }
// Yanıt
{ "days_accrued": 1, "accrued_total_usd": 0.29, "accounts": [ /* güncel accounts */ ] }
```

### 4.6. REA Walk-Forward Backtest

| Metot | Yol | Açıklama |
|---|---|---|
| `POST` | `/api/backtest/run` | Binance `/api/v3/klines` verisiyle walk-forward / out-of-sample REA backtest çalıştırır ve kaydeder. |
| `GET` | `/api/backtest/runs` | Geçmiş backtest çalışmalarının özet listesini döner (son 20). |
| `GET` | `/api/backtest/runs/{id}` | Seçilen backtest kaydının tam metriklerini ve equity eğrisini döner. |

**`POST /api/backtest/run` İstek & Yanıt (200):**
```json
// İstek
{
  "symbol": "BTCUSDT",
  "days": 14,
  "initial_balance_usd": 1000.0,
  "min_edge_pct": 2.5,
  "kelly_multiplier": 0.25
}
// Yanıt (200)
{
  "run_id": 5,
  "symbol": "BTCUSDT",
  "days": 14,
  "candles_used": 20160,
  "in_sample": { "trades": 142, "win_rate_pct": 63.4, "net_pnl_usd": 148.20, "net_return_pct": 14.82, "max_drawdown_pct": 4.10, "sharpe": 2.05 },
  "out_of_sample": { "trades": 61, "win_rate_pct": 62.3, "net_pnl_usd": 74.50, "net_return_pct": 7.45, "max_drawdown_pct": 3.85, "sharpe": 1.92 },
  "equity_curve": [
    { "time": 1732272000, "value": 1000.00, "phase": "IS" },
    { "time": 1733118000, "value": 1148.20, "phase": "OOS" }
  ]
}
```

### 4.7. Canlı Yayın WebSocket (`/ws/market`) ve REST Yedeği (`GET /api/market/snapshot`)

Sunucu her **500 ms** (saniyede 2 kez) bağlı tüm istemcilere sıkıştırılmış tek JSON snapshot yayınlar. İstemci koptuğunda otomatik reconnect yaparken `GET /api/market/snapshot` ile aynı şemayı çekebilir.

**`/ws/market` Yayın JSON Formatı:**
```json
{
  "type": "market_tick",
  "ts_ms": 1733482446000,
  "ws_latency_ms": 14,
  "binance_connected": true,
  "usd_try": 35.60,
  "gold": {
    "ons_usd": 2942.50,
    "gram_try": 3368.40,
    "gram_usd": 94.60,
    "change_24h_pct": 0.82
  },
  "window": {
    "start_ms": 1733481600000,
    "end_ms": 1733482500000,
    "tau_sec": 54
  },
  "options": {
    "BTCUSDT": {
      "price": 82248.00,
      "strike": 82208.45,
      "diff_bps": 4.8,
      "bs_p_up": 0.950,
      "model_p_up": 0.957,
      "model_p_dn": 0.043,
      "clob": { "up_bid": 0.940, "up_ask": 0.960, "dn_bid": 0.040, "dn_ask": 0.060, "spread": 0.020 },
      "micro": { "cvd_1m_usd": 250200.0, "obi": 0.60, "mom_15s_bps": 0.6, "vol_1s_bps": 0.66, "sigma_annual": 0.54 },
      "signal": { "direction": "NONE", "net_edge_bps": 0, "kelly_stake_usd": 0.0, "shield_ok": true, "shield_reason": null },
      "sparkline": [82195.0, 82204.2, 82218.5, 82248.0]
    }
  }
}
```

### 4.8. Arka Plan Görevleri (FastAPI `lifespan`)

| Görev | Aralık | Sorumluluk |
|---|---|---|
| `binance_ws_loop` | Sürekli (event-driven) | 6 sembol Combined WS tüketimi, 23s proaktif reconnect, backoff. |
| `yahoo_refresh_loop` | 60–120 sn (piyasa kapalıyken 15 dk) | İzleme listesindeki hisseleri 1–2 sn jitter ile sırayla günceller. |
| `quant_engine_loop` | 1 sn | 15dk pencere geçişi (`Strike K` kilitleme), aktif TP/SL kontrolü, pencere sonu uzlaşma, Auto-Trade değerlendirme. |
| `ws_broadcast_loop` | 500 ms | `MarketStore` + `quant/pricing.py` çıktısını bağlı `/ws/market` istemcilerine `orjson` ile yayınlar. |
| `equity_snapshot_loop` | 60 sn | Birleşik Equity hesaplayıp `equity_snapshots` tablosuna kaydeder. |
| `interest_accrual_loop` | 1 saat (UTC gün değişiminde tetiklenir) | Son tahakkuk tarihinden bugüne eksik günler için bileşik faiz tahakkuk ettirir. |

---

## 5. Ana Akışlar ve Durum Makineleri

### 5.1. Canlı Piyasa Verisi → Dijital Opsiyon Fiyatlama → Yayın & Auto-Trade

```mermaid
sequenceDiagram
    participant BN as Binance Combined WS
    participant MS as market/store.py
    participant PR as quant/pricing.py
    participant EN as quant/engine.py
    participant DB as SQLite WAL
    participant UI as Frontend (/ws/market)

    BN->>MS: bookTicker / depth5 / aggTrade / kline_1m
    MS->>MS: OBI, 1dk CVD, 15sn Mom, 1sn Vol, 15dk Strike K & τ güncelle
    loop Her 500ms (ws_broadcast_loop)
        MS->>PR: Spot, K, τ, σ_RV, OBI, Mom
        PR-->>UI: model_p_up, sentetik CLOB, net_edge, Kelly önerisi
    end
    loop Her 1sn (quant_engine_loop)
        EN->>MS: Açık pozisyon bid fiyatları & pencere τ oku
        alt TP veya SL eşiği aşıldı
            EN->>DB: Pozisyonu bid fiyatından kapat + credit_cash + trade yaz
        else now >= window_end_ms
            EN->>DB: S_end >= K kontrolü -> $1 veya $0 uzlaşma + credit_cash
        end
        alt auto_trade_enabled == true ve tüm kalkanlar OK
            EN->>DB: debit_cash + yeni OPEN opsiyon pozisyonu + trade yaz
        end
    end
```

### 5.2. Dijital Opsiyon Pozisyon Durum Makinesi

```mermaid
stateDiagram-v2
    [*] --> OPEN : Manuel Paper Al / Auto-Trade (debit_cash @ ask)
    OPEN --> CLOSED_MANUAL : Kullanıcı Erken Kapat (credit_cash @ bid)
    OPEN --> CLOSED_TP : Unrealize PnL % >= option_tp_pct (credit_cash @ bid)
    OPEN --> CLOSED_SL : Unrealize PnL % <= -option_sl_pct (credit_cash @ bid)
    OPEN --> SETTLED_WIN : τ = 0 ve Yön Doğru (credit_cash @ $1.00 × qty)
    OPEN --> SETTLED_LOSS : τ = 0 ve Yön Yanlış (credit_cash = $0.00)
    CLOSED_MANUAL --> [*]
    CLOSED_TP --> [*]
    CLOSED_SL --> [*]
    SETTLED_WIN --> [*]
    SETTLED_LOSS --> [*]
```

### 5.3. BIST Hisse / Gram Altın Spot Alım-Satım Akışı

```mermaid
sequenceDiagram
    participant UI as Frontend
    participant API as routers/spot.py
    participant SP as portfolio/spot.py
    participant YF as yahoo_feed / store
    participant CS as portfolio/cash.py
    participant DB as SQLite WAL

    UI->>API: POST /api/spot/order (THYAO.IS, BUY, $150)
    API->>SP: execute_spot_order(...)
    SP->>YF: Son TRY fiyatı (₺318.50) + canlı USDTTRY (35.60)
    SP->>SP: fee = $150 * 0.10% = $0.15; net_usd = $149.85; qty = (149.85 * 35.60) / 318.50
    SP->>DB: BEGIN IMMEDIATE (tek transaction)
    SP->>CS: debit_cash($150.00)
    SP->>DB: positions UPSERT (ağırlıklı ort. maliyet TRY + cost_basis_usd)
    SP->>DB: trades INSERT (exec_price_local, fx_rate, fee_usd)
    SP->>DB: COMMIT
    SP-->>UI: 201 Created (güncel pozisyon & nakit)
```

---

## 6. Yetkilendirme

- **v1.0 Kapsamı:** Tek kullanıcılı yerel/bağımsız sanal terminaldir; kimlik doğrulama, kullanıcı tablosu ve oturum yönetimi **bulunmaz**. Tüm `/api/*` ve `/ws/market` uçları doğrudan erişilebilir.
- **Canlıya / AppCook Standardına Geçiş Notu (Gelecek Sürüm):** Uygulama ileride `appcook.store` altına çoklu/onaylı kullanıcılarla açılmak istenirse, FastAPI katmanına `app/auth/` (Google OAuth + yönetici onayı + oturum çerezi, yöneticiye 2FA yok) middleware/dependency olarak eklenir ve tablolara `user_id` eklenir; mevcut v1.0 tekil portföy mantığı bozulmadan genişletilebilir.
- **Güvenlik Sınırları (v1.0):**
  - Harici borsa API anahtarı veya kullanıcı sırrı tutulmaz.
  - Tüm kullanıcı girdileri Pydantic ile sıkı sınır/tip doğrulamasından geçer; tüm SQL sorguları parametrelidir (`?`).
  - CORS yalnızca yerel geliştirme (`http://localhost:5173`) için yapılandırılır; tek konteyner prodüksiyonda SPA aynı origin'den sunulduğu için çapraz kaynak gerekmez.

---

## 7. Hata Yönetimi ve Sınır Durumları

| Senaryo | Beklenen Sistem Davranışı |
|---|---|
| **Binance Geo-Block (`451`) veya WS Kopması** | Varsayılan olarak `data-stream.binance.vision` ve `data-api.binance.vision` kullanılır. Kopmada jitter'lı exponential backoff (`1s → 60s`), 3 başarısız denemede yedek `stream.binance.com:9443` denenir. 23. saatte proaktif reconnect yapılır. Bağlantı yokken yeni opsiyon/altın emri `503 Service Unavailable` ile engellenir. |
| **Yahoo Finance `429 Too Many Requests` / Ağ Hatası** | `curl_cffi` exponential backoff'a girer; son önbellek fiyatı (RAM veya SQLite `watchlist.last_price`) `stale: true` bayrağıyla sunulur. Uygulama çökmez. |
| **Piyasa Kapalıyken Hisse Spot Emri** | Son önbellek fiyatından paper alım/satıma izin verilir, yanıtta `market_closed_warning: true` döner ve arayüzde bilgi rozeti gösterilir. |
| **Black-Scholes `τ → 0` veya `σ → 0`** | `T = max(τ, 10) / 31_536_000` (`T_floor = 10s`) ve `σ = max(σ_RV, 0.15)` (`σ_floor = %15`) uygulanır; sıfıra bölme ve `NaN`/`Inf` oluşmaz. Pencerenin son 30 saniyesinde yeni opsiyon girişi risk kalkanı ile engellenir. |
| **Sentetik CLOB Sınırları** | Tüm fiyatlar `[0.01, 0.99]` aralığına kırpılır ve daima `bid < ask` garanti edilir. Spread `max_spread_pct` üstündeyse Auto-Trade giriş yapmaz. |
| **Yetersiz Bakiye / Eldekinden Fazla Satış / Çekim** | `portfolio/cash.py`, `portfolio/spot.py` ve `portfolio/interest.py` atomik kontrol yapar; `400 Bad Request` (`INSUFFICIENT_FUNDS` / `INSUFFICIENT_QUANTITY`) döner, kısmi yazım olmaz. |
| **SQLite Eşzamanlı Yazma (`database is locked`)** | `journal_mode=WAL`, `busy_timeout=10000` ve yazma işlemleri için tek process `asyncio.Lock` + kısa transaction kullanılır. |
| **Bellek Taşması (OOM — `384m` limiti)** | `pandas`/`scipy`/`numpy` yasaktır. `MarketStore` sabit boyutlu `deque` kullanır; SQLite `cache_size=-8000`; `uvicorn --workers 1`; backtest `days <= 30` ile sınırlandırılır. |

---

## 8. Yapılandırma (Ortam Değişkenleri)

Tüm değişkenler `backend/app/config.py` (`pydantic-settings`) üzerinden okunur ve `.env.example` içinde belgelenir. Hiçbir gizli anahtar (secret) gerekmez.

| Değişken Adı | Varsayılan | Açıklama |
|---|---|---|
| `APP_ENV` | `production` | Çalışma ortamı (`development` / `production`). |
| `DB_PATH` | `/app/data/quant.db` | SQLite WAL veritabanı dosya yolu. |
| `BINANCE_WS_URL` | `wss://data-stream.binance.vision/stream` | Birincil Binance Combined WebSocket adresi. |
| `BINANCE_WS_FALLBACK_URL` | `wss://stream.binance.com:9443/stream` | Yedek Binance WebSocket adresi. |
| `BINANCE_REST_URL` | `https://data-api.binance.vision` | Backtest `klines` için Binance REST taban adresi. |
| `BINANCE_RECONNECT_HOURS` | `23` | Proaktif WS yenileme süresi (saat). |
| `YAHOO_TTL_OPEN_SEC` | `90` | Piyasa açıkken Yahoo hisse önbellek süresi (sn). |
| `YAHOO_TTL_CLOSED_SEC` | `900` | Piyasa kapalıyken Yahoo hisse önbellek süresi (sn). |
| `YAHOO_JITTER_MAX_SEC` | `2.0` | Yahoo istekleri arası maksimum rastgele bekleme (sn). |
| `DEFAULT_INITIAL_BALANCE_USD` | `1000.0` | İlk kurulum varsayılan sanal portföy bakiyesi (USD). |
| `DEFAULT_SPOT_FEE_PCT` | `0.10` | Varsayılan spot işlem komisyon oranı (%). |
| `WS_BROADCAST_INTERVAL_MS` | `500` | `/ws/market` yayın aralığı (ms). |
| `EQUITY_SNAPSHOT_INTERVAL_SEC` | `60` | `equity_snapshots` kayıt aralığı (sn). |
| `CORS_ORIGINS` | `http://localhost:5173` | Geliştirme modu için izinli CORS kökenleri (virgülle ayrılmış). |
| `LOG_LEVEL` | `INFO` | Uygulama günlük seviyesi. |

---

## 9. Test Stratejisi (`pytest` + `vitest`)

### 9.1. Backend Testleri (`pytest` + `pytest-asyncio`)
Tüm testler geçici SQLite dosyası (`tmp_path / "test.db"`) ve mock harici kaynaklarla (internet bağlantısı gerektirmeden, hızlı ve deterministik) koşar:
- **`test_db_and_settings.py`:** WAL modu doğrulaması, ilk tohumlama (`$1,000`, `auto_trade_enabled=False`), ayar sınır doğrulamaları (`422`), `POST /api/portfolio/reset` sonrası tam temizlik.
- **`test_market_store.py`:** Sahte Binance `@bookTicker`, `@depth5`, `@aggTrade`, `@kline_1m` mesajlarıyla OBI, 1dk CVD, 15sn Momentum, 1sn Volatilite, 15dk pencere Strike `K` devri, Gram Altın formülü (`PAXGUSDT * USDTTRY / 31.1034768`) ve 23s/backoff reconnect mantığı.
- **`test_pricing.py`:** Bilinen Black-Scholes `N(d2)` referans değerleri, `τ → 0` ve `σ → 0` sınır korumaları, sentetik CLOB `0.01 <= bid < ask <= 0.99` değişmezi, Quarter-Kelly formülü ve üst sınır kilidi.
- **`test_options_engine.py`:** Manuel UP/DOWN emri, yetersiz bakiye (`400`), manuel erken kapatma, TP/SL otomatik tetikleme, kazanan (`$1`) ve kaybeden (`$0`) 15dk uzlaşma, Auto-Trade kapalıyken emir açılmaması, açıkken tüm risk kalkanlarının doğrulanması.
- **`test_spot.py` & `test_yahoo_feed.py`:** Ons/Gram Altın ağırlıklı ortalama maliyet, kısmi/tam satış, eldekiden fazla satış engeli (`400`), BIST TRY↔USD dönüşümü, mock Yahoo JSON parse, TTL cache, 429 fallback (`stale=True`), geçerli/geçersiz sembol ekleme.
- **`test_interest.py`:** USD/TRY yatırma-çekme, kur dönüşümü, günlük bileşik tahakkuk formülü (`anapara × oran / 100 / 365`), `+N` gün simülasyonu ve bakiye üstü çekim engeli.
- **`test_portfolio_summary.py`:** Karma portföyde `Equity` tutarlılığı, varlık dağılımı toplamı (`%100 ± 0.1`), Win Rate, filtreli pozisyon/işlem sorguları ve UTF-8 BOM CSV formatı.
- **`test_backtest.py`:** Sentetik 1m mum dizisiyle look-ahead bias sıfırlığı, %70 IS / %30 OOS ayrımı, Max Drawdown / Sharpe hesabı, determinizm.
- **`test_e2e_flow.py`:** Tek akışta uçtan uca doğrulama: Opsiyon al → erken kapat/uzlaş → Altın al/sat → BIST hisse al/sat → Faiz Kasası yatır + gün ilerlet → Backtest → CSV indir → Sıfırla.

### 9.2. Frontend Testleri (`vitest` + `@testing-library/react`)
- `KpiStrip.test.tsx`: Pozitif/negatif PnL biçimlendirme, TRY karşılığı ve risk kalkanı gösterimi.
- `CryptoQuantTab.test.tsx`: 4 coin kartı render, sinyal vurgusu (`signal-up` / `signal-dn`), `Paper Al: UP / DOWN` butonlarının doğru payload ile API çağrısı yapması.
- `SpotTab.test.tsx` & `InterestTab.test.tsx`: Piyasa filtresi (`Tümü / ABD / BIST`), Gram Altın kaynak etiketi, özel sembol ekleme, Faiz Kasası yatırma/çekme ve `+1 Gün İlerlet`.
- `useMarketStream.test.ts`: Mock WebSocket mesajlarının state'e yansıması ve kopmada reconnect/fallback davranışı.

### 9.3. Altyapı & Bellek Doğrulaması
- `docker compose up --build` sonrası `GET /api/health` duman testi.
- Canlı WS akışı + 14 günlük backtest çalışırken `docker stats` ile konteyner belleğinin `384m` limitinin güvenli altında (`< 250 MB`) kaldığının doğrulanması.

---

## 10. Uygulama Planı

Geliştirme, `docs/isler/quant-paper-terminal.md` içindeki `#1`–`#16` iş kalemleriyle hizalı 6 fazda yürütülür:

1. **Faz 1 — Çekirdek Altyapı (`#1`, `#2`):** `Dockerfile`, `docker-compose.yml` (`mem_limit: 384m`), `backend/app/config.py`, `db.py` (SQLite WAL + şema + tohumlama), `portfolio/cash.py`, `routers/health.py`, `routers/portfolio.py` (settings/reset), `frontend/` Vite+React+Tailwind iskeleti.
2. **Faz 2 — Kripto Canlı Veri & Quant Motoru (`#3`, `#4`, `#5`):** `market/store.py`, `market/binance_ws.py`, `routers/market.py` (`/ws/market`), `quant/pricing.py`, `quant/engine.py`, `routers/options.py`.
3. **Faz 3 — Çoklu Varlıklar (`#6`, `#7`, `#8`):** `market/yahoo_feed.py`, `portfolio/spot.py`, `routers/spot.py`, `portfolio/interest.py`, `routers/interest.py`.
4. **Faz 4 — Birleşik Portföy & Backtest (`#9`, `#10`):** `portfolio/summary.py`, `routers/portfolio.py` (summary, equity-curve, positions, trades, CSV), `quant/backtest.py`, `routers/backtest.py`.
5. **Faz 5 — Ön Yüz Terminali (`#11`–`#15`):** Onaylanan Seçenek A (`secenek-a-quant-terminal.html`) temelinde `Topbar`, `KpiStrip`, `AllocationStrip`, `CryptoQuantTab`, `SpotTab`, `InterestTab`, `BacktestTab`, `PositionsTable`, `EquityCurveChart` (`lightweight-charts`), `SettingsModal` ve `vitest` testleri.
6. **Faz 6 — E2E Doğrulama, Bellek Kontrolü & Belgeler (`#16`):** Tüm `pytest` + `vitest` + `npm run build`, `docker stats` bellek testi, `.env.example` ve `README.md`.

---

## 11. Varsayımlar, Açık Konular ve Değişiklik Geçmişi

### 11.1. Varsayımlar
- **Ana para birimi USD'dir:** BIST hisseleri ve TRY Faiz Kasası yerel TRY değerini korur; toplam portföy (Equity) hesabına canlı `USDTTRY` kuru ile USD olarak katılır (kur hareketi portföy değerine yansır).
- **Piyasa kapalıyken hisse spot emri:** Son önbellek fiyatından sanal alım/satıma izin verilir ve yanıtta `market_closed_warning: true` döner.
- **Varsayılan komisyon:** Spot işlemlerde `%0.10` (`spot_fee_pct`, ayarlardan değiştirilebilir); dijital opsiyonlarda maliyet sentetik CLOB spread'i içinde yansıtılır (ek ücret `%0`).
- **Auto-Trade başlangıç durumu:** Her yeni kurulumda ve portföy sıfırlama sonrasında `auto_trade_enabled = false` olarak başlar.
- **Modül & API adlandırma hizalaması:** İş listesi (`docs/isler/quant-paper-terminal.md`) içindeki ilk taslak adları (`services/*`, `/api/vault/*`, `/api/settings`) bu yazılım tasarımında kesinleştirilen modül yapısına (`market/`, `quant/`, `portfolio/`) ve API yollarına (`/api/interest/*`, `/api/portfolio/settings`, `/api/options/close/{id}`, `/api/options/auto-trade`, `/api/spot/watchlist`) oturtulmuştur; kodlama bu belgedeki sözleşmeyi esas alır.

### 11.2. Açık Konular
1. **Yahoo `GC=F` referans kıyaslaması:** Seçenek A arayüzünde Ons Altın kartında `Yahoo GC=F` referans fiyatı ve prim farkı rozeti yer alıyor. İlk sürümde `yahoo_feed.py` içine `GC=F` sembolünün 5 dk TTL ile opsiyonel eklenmesi önerilir; 429 durumunda rozet gizlenir.
2. **Backtest 1m mum önbellekleme:** Aynı sembol için üst üste backtest çalıştırıldığında Binance REST çağrısını azaltmak için son çekilen `klines` verisi bellek/diskte kısa süre (ör. 10 dk) önbelleklenebilir.

### 11.3. Değişiklik Geçmişi
| Tarih | Sürüm | Değişiklik |
|---|---|---|
| 2026-12-06 | 1.0 | İlk Yazılım Tasarım Dokümanı oluşturuldu (araştırma raporu, iş listesi ve Seçenek A şablonu temelinde). |

# Araştırma Raporu: QuantPaperTerminal — Hibrit Çoklu Varlık Sanal Portföy & Quant Terminali

**Tarih:** 2026-12-06  
**Kapsam:** Kripto 15dk dijital opsiyon motoru + canlı Binance WebSocket, Altın/ABD/BIST/USDTRY ücretsiz veri beslemeleri, React+Vite+Tailwind grafik kütüphaneleri, düşük bellekli (<256–512 MB RAM) FastAPI + SQLite mimarisi.

---

## 1. Soru ve Kısıtlar

Yeni geliştirilecek **QuantPaperTerminal** uygulaması için aşağıdaki dört alanda dünyadaki en iyi açık kaynak kütüphaneler, ücretsiz API'ler ve mimari kalıplar araştırılmıştır:

1. **Kripto 15dk Dijital Opsiyon + Canlı Binance WebSocket:** API key gerektirmeyen public stream'ler (`@bookTicker`, `@depth5@100ms`, `@aggTrade`, `@kline_1m`), Black-Scholes `N(d2)` dijital opsiyon fiyatlama, kısa vadeli gerçekleşen volatilite, sentetik CLOB (spread/slippage/OBI), Quarter-Kelly boyutlandırma ve Binance REST `/api/v3/klines` ile walk-forward backtest.
2. **Altın, ABD + BIST Hisseleri ve USD/TRY Kuru:** Ücretsiz, API key gerektirmeyen veya minimum bağımlılıklı veri çekimi (`AAPL`, `NVDA`, `MSFT`, `TSLA`, `SPY`, `THYAO.IS`, `ASELS.IS`, `GARAN.IS`, `BIMAS.IS`, Ons/Gram Altın, USD/TRY).
3. **Frontend Grafik & Terminal Kütüphaneleri:** React + Vite + Tailwind üzerinde canlı sparkline, Equity Curve ve varlık dağılımı grafikleri.
4. **Backend & Kalıcılık:** Python FastAPI + asyncio + SQLite ile Hostinger VPS üzerinde düşük bellek (<256–512 MB RAM) ile kararlı çalışma.

**Kısıtlar:**
- Sunucu belleği kısıtlıdır (`mem_limit: 256m` – `512m` hedefi). `pandas`, `scipy`, `numba` gibi ağır paketler yalnızca gerçekten şartsa alınmalı; mümkünse saf Python/hafif kütüphaneler tercih edilmelidir.
- Lisans kuralı: Yalnızca MIT, Apache-2.0, BSD, ISC lisanslı paketler önerilir; GPL/AGPL/ticari kısıtlı paketler elenir.

---

## 2. Adaylar Karşılaştırması

### 2.1. Binance WebSocket & HTTP İstemcisi (Python)

| Ad | Bağlantı | Lisans | Yıldız / Son Push | Güçlü Yanı | Zayıf Yanı |
|---|---|---|---|---|---|
| **websockets** | [python-websockets/websockets](https://github.com/python-websockets/websockets) | BSD-3-Clause | 5.7k / 2026-12-05 | Çok hafif, saf asyncio, otomatik ping/pong, 1 açık issue, sıfır gereksiz soyutlama | REST çağrısı için ayrı istemci gerekir (`httpx` veya `aiohttp`) |
| **aiohttp** | [aio-libs/aiohttp](https://github.com/aio-libs/aiohttp) | Apache-2.0 | 16.6k / 2026-12-05 | Hem async HTTP (Binance REST) hem WebSocket tek pakette; çok olgun | `websockets`'a göre WS API'si biraz daha düşük seviyeli |
| **httpx** | [encode/httpx](https://github.com/encode/httpx) | BSD-3-Clause | 16.0k / 2026-11-26 | Modern async HTTP istemcisi, HTTP/2 desteği, FastAPI ekosistemi standardı | WebSocket istemcisi yok |
| **binance-connector-python** | [binance/binance-connector-python](https://github.com/binance/binance-connector-python) | MIT | 3.0k / 2026-12-04 | Resmi Binance SDK'sı, güncel | Sadece 4 public stream + 1 REST endpoint için gereksiz katman; özel yeniden bağlanma akışını gizler |
| **python-binance** | [sammchardy/python-binance](https://github.com/sammchardy/python-binance) | MIT | 7.2k / 2026-06-08 | Yaygın biliniyor | 533 açık issue, bakım hızı düşük, fazla bağımlılık |

### 2.2. Backtest & Nicel Hesaplama (Python)

| Ad | Bağlantı | Lisans | Yıldız / Son Push | Güçlü Yanı | Zayıf Yanı |
|---|---|---|---|---|---|
| **Saf Python (`math.erf`, `statistics`, `collections.deque`)** | Python stdlib | PSF | — | **0 ek RAM/disk**, mikro-saniye hızında `N(d2)`, 15dk dijital opsiyon için tam kontrol | Genel amaçlı hisse strateji şablonu sunmaz (zaten gerekmiyor) |
| **backtesting.py** | [kernc/backtesting.py](https://github.com/kernc/backtesting.py) | **AGPL-3.0** | 9.4k / 2026-08-05 | Hızlı görsel backtest | **AGPL-3.0 lisans engeli**; spot/mum odaklı, 15dk dijital opsiyon + sentetik CLOB yapısına uymuyor |
| **vectorbt** | [polakowo/vectorbt](https://github.com/polakowo/vectorbt) | Özel / Karma | 10.1k / 2026-11-28 | Vektörel hız | `numba` + `pandas` + `scipy` ile 300+ MB RAM; lisans/Pro ayrımı riskli |

### 2.3. ABD + BIST Hisseleri, Altın ve USD/TRY Veri Kaynağı

| Ad | Bağlantı | Lisans | Yıldız / Son Push | Güçlü Yanı | Zayıf Yanı |
|---|---|---|---|---|---|
| **Doğrudan Yahoo v8 Chart + `curl_cffi`** | [lexiforest/curl_cffi](https://github.com/lexiforest/curl_cffi) | MIT | 7.0k / 2026-12-03 | Chrome TLS/JA3 taklidi ile Docker'da 429'a dayanıklı; **`pandas`/`numpy` gerektirmez** (~15 MB RAM); ABD + BIST (`.IS`) + `GC=F` + `TRY=X` destekler | Resmi olmayan endpoint; JSON şemasını kendimiz parse ederiz (~40 satır kod) |
| **yfinance** | [ranaroussi/yfinance](https://github.com/ranaroussi/yfinance) | Apache-2.0 | 26.1k / 2026-12-03 | Zengin özellik, güncel `curl_cffi` desteği | `pandas` + `numpy` + `beautifulsoup4` çeker (~120–180 MB RAM yükü); Docker veri merkezi IP'lerinde sık istekte yine 429 yer |
| **Binance Public WS (`PAXGUSDT` + `USDTTRY`)** | [Binance Public Data](https://data-stream.binance.vision) | Public API | — | 7/24 kesintisiz, milisaniye canlı fiyat, sıfır rate-limit baskısı, mevcut WS bağlantısına eklenir | Kripto prim/iskontosu (`PAXG` ve `USDTTRY` farkı) nedeniyle bankalararası/Kapalıçarşı fiyatından %0.1–%1 sapabilir |

### 2.4. Frontend Grafik Kütüphaneleri (React + Vite + Tailwind)

| Ad | Bağlantı | Lisans | Yıldız / Son Push | Paket Boyutu (min) | Güçlü Yanı | Zayıf Yanı |
|---|---|---|---|---|---|---|
| **TradingView Lightweight Charts v5** | [tradingview/lightweight-charts](https://github.com/tradingview/lightweight-charts) | Apache-2.0 | 18.1k / 2026-12-04 | **~35 KB** | HTML5 Canvas, saniyede çoklu tick (`.update()`) için tasarlanmış, v5 multi-pane, crosshair/zoom hazır | Pie/Donut grafik yok; React'ta `useRef`+`useEffect` ile sarılır (~30 satır) |
| **Saf SVG Sparkline & Donut** | Özel bileşen | — | — | **0 KB** | 0 bağımlılık, Tailwind ile tam uyumlu tema, tablo içi 10–20 satırlık mini sparkline ve varlık dağılımı (donut/bar) için en hafif çözüm | Etkileşimli zoom/pan gerekirse manuel yazılmalı |
| **Recharts** | [recharts/recharts](https://github.com/recharts/recharts) | MIT | 27.9k / 2026-12-05 | ~120–400 KB | Bildirimsel React JSX, hızlı kurulum | SVG/DOM tabanlı; canlı tick güncellemelerinde React re-render darboğazı yaratır |
| **Apache ECharts** | [apache/echarts](https://github.com/apache/echarts) | Apache-2.0 | 67.9k / 2026-12-05 | 400–900 KB (modüler ~200 KB) | Çok zengin grafik türleri | Terminal için aşırı ağır bundle, konfigürasyon nesnesi karmaşık |

### 2.5. Backend & Kalıcılık

| Ad | Bağlantı | Lisans | Yıldız / Son Push | Güçlü Yanı | Zayıf Yanı |
|---|---|---|---|---|---|
| **FastAPI + Uvicorn (1 worker) + `aiosqlite` (WAL)** | [fastapi/fastapi](https://github.com/fastapi/fastapi), [omnilib/aiosqlite](https://github.com/omnilib/aiosqlite) | MIT / MIT | 105k / 1.6k | Boşta 40–60 MB RAM, sıfır ek DB konteyneri, WAL modu ile eşzamanlı okuma, tek dosya yedekleme | Yazma yoğunluğunda `busy_timeout` ve tek writer disiplini şart |
| **SQLAlchemy 2.0 Async + `aiosqlite`** | [sqlalchemy/sqlalchemy](https://github.com/sqlalchemy/sqlalchemy) | MIT | 12.3k / 2026-12-04 | Tip güvenli ORM, Alembic migration desteği | Raw `aiosqlite`'a göre +15–25 MB RAM ekler (yine de 256 MB sınırında rahat sığar) |
| **orjson** | [ijl/orjson](https://github.com/ijl/orjson) | Apache-2.0 / MIT | 8.3k / 2026-10-07 | Binance 100ms WebSocket JSON mesajlarını `json.loads`'a göre 5–10x hızlı parse eder, düşük bellek | Rust wheel; `python:3.12-slim` (glibc) üzerinde hazır wheel ile sorunsuz kurulur |

---

## 3. İyi Uygulamalar (Alandaki Kabul Görmüş Kalıplar)

### 3.1. Binance Public WebSocket & REST Disiplini
- **Geo-block Koruması:** Sunucu IP'sine göre `api.binance.com` bazen `451 Unavailable For Legal Reasons` dönebilir. Public market verisi için Binance'in resmi market-data uç noktalarını kullanın:
  - REST: `https://data-api.binance.vision/api/v3/klines` (Weight: `1`, limit max `1000` mum, IP başına `6000 weight/dk`, API key gerekmez).
  - WebSocket (Combined Stream): `wss://data-stream.binance.vision/stream?streams=btcusdt@bookTicker/btcusdt@depth5@100ms/btcusdt@aggTrade/btcusdt@kline_1m/...` (yedek: `wss://stream.binance.com:9443/stream`).
- **24 Saatlik Zorunlu Kopma:** Binance her WS bağlantısını **24 saatte bir** keser. 23. saatte proaktif yeniden bağlanma (graceful reconnect) ve kopmalarda jitter'lı exponential backoff (`1s -> 2s -> 4s ... max 60s`) uygulanmalıdır.
- **Limitler:** Bağlantı başına max `1024` stream, IP başına 5 dakikada max `300` bağlantı denemesi, saniyede max `5` giden mesaj (subscribe/pong). Tüm stream'leri tek bir Combined Stream URL'sinde açmak hem `5 msg/s` limitini hem kaynak tüketimini minimize eder.

### 3.2. 15dk Kripto Dijital Opsiyon Fiyatlama & Sentetik CLOB
- **Black-Scholes Dijital Call (`P(Up)`):** 15 dakikalık pencerede risksiz faiz `r ≈ 0` alınır. Kalan süre `T = saniye / 31_536_000`:
  $$d_2 = \frac{\ln(S / K) - 0.5 \cdot \sigma^2 \cdot T}{\sigma \sqrt{T}}, \quad P(\text{Up}) = N(d_2) = \frac{1}{2}\left(1 + \operatorname{erf}\left(\frac{d_2}{\sqrt{2}}\right)\right)$$
  Burada `K` 15 dakikalık slotun açılış spot fiyatı, `S` anlık mid-price (`(best_bid + best_ask) / 2`), `σ` ise yıllıklandırılmış kısa vadeli gerçekleşen volatilitedir.
- **Kısa Vadeli Gerçekleşen Volatilite (`σ_RV`):** Günlük IV yerine son 30–60 adet 1 dakikalık log-getirinin EWMA (örn. `λ = 0.94`) veya Garman-Klass (OHLC bazlı) volatilitesi yıllıklandırılır (`× sqrt(525_600)`). Aşırı sessiz anlarda `σ_floor` (örn. `%15`) ve son 10 saniyede `T_floor` koymak `d2` patlamasını engeller.
- **Sentetik CLOB (Bid/Ask + Slippage + OBI):**
  - Binance `@depth5@100ms` üzerinden Order Book Imbalance hesaplanır: $\text{OBI} = \frac{\sum V_{\text{bid}} - \sum V_{\text{ask}}}{\sum V_{\text{bid}} + \sum V_{\text{ask}}} \in [-1, 1]$.
  - Sentetik opsiyon orta fiyatı $p_{\text{mid}} = \operatorname{clip}(N(d_2) + \alpha \cdot \text{OBI}, 0.02, 0.98)$ (küçük bir $\alpha$, örn. `0.01–0.02`).
  - Gerçekçi yarı-spread (half-spread) = baz spread (örn. `0.015`) + volatilite/spot-spread bileşeni + pozisyon büyüklüğüne bağlı slippage.
  - İşlem ancak **net edge** (`p_model - ask_price - fee_rate`) belirlenen eşiği (örn. `≥ %2.5`) geçtiğinde açılır; bu sayede gerçek piyasadaki ücret/slippage tuzağı simüle edilir.
- **Quarter-Kelly Boyutlandırma:** Maliyeti $b \in (0, 1)$ ve ödülü `$1` olan dijital opsiyon için tam Kelly:
  $$f^* = \frac{p - b}{1 - b} \quad (\text{bahis oranı olarak kasanın payı; olasılık/maliyet oranıyla } f_{\text{edge}} = \frac{p - b}{b(1 - b)} \text{ yerine } f_{\text{stake}} = \frac{p - b}{1 - b})$$
  *Not:* İkili bahis matematiğinde `$1` ödeyen ve maliyeti `b` olan kontratta net oran $O = \frac{1-b}{b}$ olduğundan, kasadan ayrılacak maksimum oran (stake fraction) $f^* = \frac{p \cdot O - (1-p)}{O} = \frac{p - b}{1 - b}$ olur. Kripto fat-tail riski için **Quarter-Kelly** ($0.25 \cdot f^*$) uygulanır ve tek işlem üst sınırı (örn. kasanın max `%5`'i) ile kilitlenir.
- **Walk-Forward / Out-of-Sample Backtest:** `/api/v3/klines` ile `1m` mumlar çekilir (ör. 14 gün = ~20.160 mum = 21 REST isteği, ~3 saniye). Veri kronolojik olarak ör. %70 in-sample (kalibrasyon/eşik seçimi) + %30 out-of-sample (veya kayan pencereli walk-forward) bölünür. Her 15dk slot içinde yalnızca o ana kadar gerçekleşmiş mumlarla `σ_RV` hesaplanarak look-ahead bias sıfırlanır.

### 3.3. Altın, ABD & BIST Hisseleri ve Gram Altın Hesabı
- **Yahoo Finance `v8/finance/chart` Doğrudan Kullanımı:** `curl_cffi` (`impersonate="chrome"`) ile `https://query1.finance.yahoo.com/v8/finance/chart/{SYMBOL}?range=1d&interval=5m` çağrılır.
  - Docker veri merkezi IP'sinde 429 yememek için **istekler arası 1–2 saniye aralık + agresif bellek/SQLite önbelleği** şarttır: Piyasa açıkken hisse başına `60–120 sn`, piyasa kapalıyken `15–30 dk` TTL yeterlidir (toplam 9 hisse için dakikada yalnızca birkaç istek).
- **Gram Altın Çift Kaynak Stratejisi:**
  - Sabit: `1 Troy Ons = 31.1034768 gram`.
  - **7/24 Canlı Mod (Önerilen birincil):** Binance `PAXGUSDT` + `USDTTRY` WebSocket'ten anlık hesaplanır: `(PAXGUSDT / 31.1034768) * USDTTRY`. Arayüzde *"Binance 7/24 (PAXG×USDTTRY)"* etiketiyle gösterilir.
  - **Referans/Kıyaslama Modu (İkincil, opsiyonel):** Yahoo `GC=F` ve `TRY=X` (hafta içi piyasa saatlerinde, 5dk TTL) ile hesaplanıp prim farkı bilgi olarak gösterilebilir.

### 3.4. Düşük Bellekli FastAPI + SQLite + Tek/Çift Konteyner
- **Tek Konteyner vs Çift Konteyner:** Hostinger VPS'te zaten host düzeyinde **Caddy** ters vekil olarak çalışıyor.
  - React + Vite `dist/` çıktısı multi-stage `Dockerfile` içinde derlenip FastAPI'nin `StaticFiles` (veya SPA fallback route) üzerinden sunulursa **tek bir konteyner** (`mem_limit: 256m` veya güvenli `384m`) yeterli olur; ek Nginx konteyneri RAM/bakım maliyeti oluşturmaz.
- **SQLite WAL Ayarları:**
  - `PRAGMA journal_mode = WAL;`
  - `PRAGMA synchronous = NORMAL;`
  - `PRAGMA busy_timeout = 10000;`
  - `PRAGMA cache_size = -8000;` (~8 MB tavan)
  - Veritabanı dosyası mutlaka Docker named volume / bind mount içine (`/app/data/quant.db`) konmalı, overlayFS üzerinde tutulmamalıdır.
- **Uvicorn:** Mutlaka **`--workers 1`** (tek process, async event loop). Çoklu worker hem RAM'i çarpar hem de in-memory Binance WebSocket durumunu parçalar!

---

## 4. Öneri (Tek ve Net Mimari Yol)

| Alan | Karar | Seçilen Araç / Yaklaşım | Vazgeçilen Seçenek & Nedeni |
|---|---|---|---|
| **Binance WS & REST** | **Hazır hafif kütüphane + kendi sarmalayıcımız** | `websockets` (WS) + `httpx` (REST) + `orjson` | `python-binance` (533 açık issue, ağır) ve `binance-connector-python` (4 public stream için gereksiz soyutlama) |
| **Dijital Opsiyon, CLOB, Kelly & Backtest** | **Kendimiz yazalım (stdlib)** | Saf Python (`math.erf`, `collections.deque`) + Binance `/api/v3/klines` | `backtesting.py` (**AGPL-3.0 lisans engeli**), `vectorbt` (300+ MB RAM, özel lisans), `scipy`/`pandas` (gereksiz RAM yükü) |
| **ABD + BIST Hisseleri** | **Kalıbı uyarla (doğrudan endpoint)** | `curl_cffi` (`impersonate="chrome"`) → Yahoo `v8/finance/chart` + SQLite/RAM cache | `yfinance` (`pandas`+`numpy` ile ~150 MB ek RAM tüketimi) |
| **Altın & USD/TRY** | **Hibrit canlı (Binance WS birincil)** | Binance WS `PAXGUSDT` + `USDTTRY` (7/24 canlı) + `31.1034768` böleni; isteğe bağlı Yahoo `GC=F` & `TRY=X` referans | Yalnızca Yahoo `GC=F`/`TRY=X` (hafta sonu donar, 429 riski) |
| **Frontend Grafikler** | **Hazır hafif kütüphane + saf SVG** | Equity Curve & fiyat grafiği için **TradingView `lightweight-charts` v5** (~35 KB); tablo sparkline'ları ve varlık dağılımı (donut/bar) için **saf SVG** | `recharts` (yüksek frekansta yavaş, büyük bundle) ve `echarts` (aşırı ağır) |
| **Backend, DB & Dağıtım** | **Tek konteyner (FastAPI + SPA)** | `FastAPI` + `uvicorn --workers 1` + `aiosqlite` (WAL, raw SQL veya hafif repository) + multi-stage Vite build; `mem_limit: 384m` | 2 konteyner (gereksiz ek Nginx RAM'i) ve Postgres/Redis (Hostinger RAM bütçesini aşar) |

**Tahmini Bellek Bütçesi (Tek Konteyner, `python:3.12-slim`):**
- Python + FastAPI + Uvicorn (1 worker): ~45–55 MB
- `websockets` + `httpx` + `curl_cffi` + `orjson` + `aiosqlite`: ~25–35 MB
- Canlı ring-buffer'lar (`deque`) + SQLite page cache (8 MB tavan) + backtest geçici listeleri: ~20–40 MB
- **Toplam Beklenen RSS:** **~100–140 MB** (`mem_limit: 384m` ile çok rahat, `256m` ile dahi güvenli).

---

## 5. Alınacaklar (Paketler, Uç Noktalar ve Lisans Özeti)

Tüm önerilen bağımlılıklar **MIT / Apache-2.0 / BSD-3-Clause** lisanslıdır; ticari veya kapalı kullanımda lisans engeli yoktur.

**Backend (`requirements.txt`):**
- `fastapi` (MIT) — API + WebSocket broadcast + statik SPA sunumu
- `uvicorn[standard]` (BSD-3-Clause) — `uvloop` + `httptools` ile tek worker ASGI sunucusu
- `websockets` (BSD-3-Clause) — Binance Combined Stream istemcisi
- `httpx` (BSD-3-Clause) — Binance REST `/api/v3/klines` istemcisi
- `curl-cffi` (MIT) — Yahoo Finance `v8/finance/chart` Chrome TLS impersonation
- `aiosqlite` (MIT) — Async SQLite (WAL modu)
- `orjson` (Apache-2.0 / MIT) — Hızlı JSON serileştirme
- `pydantic-settings` (MIT) — Ortam değişkenleri yönetimi

**Frontend (`package.json`):**
- `lightweight-charts` `^5.x` (Apache-2.0) — Equity Curve ve canlı fiyat/mum grafiği (TradingView atıf logosu Apache-2.0 gereği korunur veya resmi belgeye uygun gösterilir)
- Sparkline ve Varlık Dağılımı Donut/Bar: Harici kütüphanesiz saf React + SVG bileşeni

**Uç Noktalar (API Key Gerektirmez):**
- Binance WS: `wss://data-stream.binance.vision/stream?streams=...` (yedek: `wss://stream.binance.com:9443/stream`)
- Binance REST: `https://data-api.binance.vision/api/v3/klines`
- Yahoo Chart: `https://query1.finance.yahoo.com/v8/finance/chart/{SYMBOL}?range=1d&interval=5m`

---

## 6. Riskler ve Açık Sorular

1. **Hostinger IP'sinde Yahoo Finance 429 Riski:** `curl_cffi` TLS engelini büyük ölçüde aşar ancak veri merkezi IP'leri agresif sorgulamada yine `429` alabilir. **Önlem:** Hisse başına minimum 60–120 saniye cache TTL, istekler arası 1–2 saniye jitter, 429 alındığında exponential backoff + son bilinen fiyatı "gecikmeli/önbellek" etiketiyle gösterme.
2. **Hostinger IP'sinde Binance Geo-Block:** Bazı VPS lokasyonlarında `api.binance.com` `451` dönebilir. **Önlem:** Varsayılan olarak `data-api.binance.vision` ve `data-stream.binance.vision` kullanılmalı; yapılandırma env değişkeniyle değiştirilebilir olmalıdır.
3. **PAXG / USDTTRY Primi:** Gram Altın hesabında Binance `PAXGUSDT × USDTTRY / 31.1034768` 7/24 canlıdır ancak Kapalıçarşı/bankalararası fiyattan küçük fark (%0.1–%1) gösterebilir. Kullanıcıya kaynağın açıkça etiketlenmesi gerekir.
4. **TradingView `lightweight-charts` Apache-2.0 Atıf Gereksinimi:** Lisans, grafiğin üzerinde veya hakkında/altbilgide TradingView atıfının korunmasını ister; `attributionLogo: true` varsayılanını kapatmadan bırakmak en temiz yoldur.
5. **SQLite Yedekleme:** WAL dosyaları nedeniyle canlı dosya kopyalaması yerine periyodik `VACUUM INTO` ile atomik yedek alınmalıdır.
6. **Açık Soru (Analiz Aşamasına Devir):** AppCook yönetim standardı (Google ile giriş + yönetici onayı + sol menü) bu projede uygulanacak mı, yoksa başlangıçta tek kullanıcılı yerel/demo sanal terminal mi olacak? Ayrıca backtest sonucu arayüzden isteğe bağlı mı tetiklenecek, yoksa önceden hesaplanmış senaryolar mı sunulacak?

# QuantPaperTerminal — İş Listesi

Durum özeti: 0/16 tamamlandı · Güncelleme: 2026-12-06

> **Referans:** [docs/arastirma/quant-paper-terminal.md](../arastirma/quant-paper-terminal.md)  
> **Not:** Proje henüz yeni açıldığı için (`C:\Projects\QuantPaperTerminal` altında yalnızca araştırma raporu mevcut) aşağıda belirtilen dosya yolları planlanan hedef yapılardır; git deposu henüz tanımlı olmadığından GitHub Issues kaydı oluşturulmamıştır.

---

## Problem ve kapsam

Tek kullanıcılı, ücretsiz canlı piyasa verileriyle çalışan bir **Hibrit Çoklu Varlık Sanal Portföy & Quant Terminali** geliştirmek istiyoruz. Kullanıcı gerçek para riske etmeden tek bir sanal portföy ($1,000 varsayılan başlangıç bakiyesi) altında:
1. Canlı Binance WebSocket akışı ile **15 dakikalık kripto dijital opsiyonlarını** (Black-Scholes `N(d2)`, sentetik CLOB, OBI, 1dk CVD, 15sn Momentum, 1sn Volatilite, Quarter-Kelly, aktif TP/SL, risk kalkanları, manuel alım ve açılıp kapatılabilen Auto-Trade, pencere sonu uzlaşma) işletebilecek,
2. **Altın** (7/24 Ons `PAXGUSDT` ve Gram Altın `PAXGUSDT × USDTTRY / 31.1034768`) spot alım/satımı yapabilecek,
3. **ABD ve BIST hisse senetlerini** (`curl_cffi` → Yahoo `v8/finance/chart` önbellekli veri) takip edip spot alım/satım yapabilecek,
4. **USD / TRY Faiz Kasası** ile sanal mevduat / günlük getiri tahakkuku simüle edebilecek,
5. Tüm varlıkları **birleşik portföy KPI'ları, canlı Portföy Eğrisi (`lightweight-charts`), varlık dağılımı, birleşik pozisyon/geçmiş (CSV)** ve **REA Walk-Forward Backtest** ekranında izleyebilecektir.

**Kapsam dışı (ilk sürüm):**
- Gerçek borsa API key bağlantısı ve gerçek para emir iletimi.
- Çoklu kullanıcı, Google ile giriş, yönetici onayı ve 2FA (ilk sürüm bağımsız yerel/tek kullanıcılı terminal).
- Spot varlıklarda açığa satış (short) veya kaldıraçlı işlem (spot varlıklar long-only).
- Çoklu worker / PostgreSQL / Redis mimarisi (tek konteyner, `uvicorn --workers 1`, SQLite WAL, `mem_limit: 384m`).

---

## Açık sorular

1. **TRY Faiz Kasası kur farkı:** TRY faiz kasasına yatırılan tutar, yatırıldığı andaki `USDTTRY` kuru üzerinden TRY anapara olarak mı tutulmalı (böylece Toplam Portföy USD değerine kur hareketi de yansır), yoksa sabit kurdan mı izlenmeli? *(Şimdilik kur hareketinin yansıdığı gerçekçi model varsayıldı.)*
2. **Piyasa kapalıyken hisse paper emri:** ABD veya BIST piyasaları kapalıyken son önbellekteki fiyattan sanal spot Al/Sat işlemine izin verilsin mi, yoksa yalnızca piyasa açıkken mi emir açılsın? *(Şimdilik "Piyasa Kapalı / Gecikmeli" uyarısı ile izin verileceği varsayıldı.)*
3. **Varsayılan işlem komisyon oranı:** Spot (Altın/Hisse) ve dijital opsiyon işlemlerinde varsayılan sanal komisyon oranı ne olsun (örn. spot `%0.10`, opsiyon sentetik spread içinde + `%0.00` veya `%0.10`)? *(Ayarlardan değiştirilebilir olacak şekilde varsayılan `%0.10` varsayıldı.)*

---

## Varsayımlar

- **Ana portföy para birimi USD'dir.** BIST hisseleri ve TRY Faiz Kasası yerel TRY değerini korurken, Toplam Portföy (Equity) hesabına canlı `USDTTRY` kuru üzerinden USD olarak katılır.
- **Aktif TP/SL erken uzlaşma anlamına gelir:** Açık 15dk dijital opsiyon pozisyonunun anlık değeri sentetik CLOB'daki ilgili yönün `bid` fiyatıdır; TP/SL tetiklendiğinde veya kullanıcı manuel kapattığında o anki `bid` fiyatından erken kapanır.
- **Auto-Trade varsayılan olarak KAPALI başlar:** Uygulama ilk açıldığında kullanıcı açıkça etkinleştirmeden otomatik emir açılmaz.
- **Ön yüz geliştirmesi (`#11`–`#15`) tasarım şablonuna bağlıdır:** Ön yüz kodlaması, `arayuz-tasarimci` tarafından üretilip kullanıcının onaylayacağı `docs/tasarim/TASARIM.md` belirtimine göre yürütülür.
- **Veri saklama:** Tüm portföy, işlem, kasa, takip listesi, equity snapshot ve backtest kayıtları SQLite WAL veritabanında (`/app/data/quant.db`) kalıcı olarak tutulur.

---

## İş kalemleri

### Faz 1 — Çekirdek Altyapı, Veri Modeli & Uygulama İskeleti

#### #1 Proje iskeleti, SQLite WAL şeması ve Docker altyapısı  [altyapı] [veritabanı] · Boyut: O · Durum: bekliyor
- **Amaç:** Tek konteynerde çalışacak FastAPI + `uvicorn --workers 1` + `aiosqlite` (WAL) + multi-stage Vite/React proje iskeletini ve kalıcı veritabanı şemasını kurmak.
- **Yapılacaklar:**
  - `backend/` altında FastAPI uygulama girişi (`app/main.py`), `pydantic-settings` yapılandırması (`app/config.py`), `aiosqlite` bağlantı ve migration/şema başlatıcısı (`app/db.py`: `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=10000`, `cache_size=-8000`).
  - Başlangıç tablolarını oluşturma: `portfolio_settings`, `cash_ledger`, `positions`, `trades`, `vault_accounts`, `vault_accruals`, `watchlist`, `equity_snapshots`, `backtest_runs`.
  - `/api/health` ucu (uygulama durumu, DB erişimi, çalışma süresi) ve derlenmiş SPA (`dist/`) sunumu için static/fallback yönlendirmesi.
  - `frontend/` altında Vite + React + TypeScript + Tailwind temel iskeleti (`package.json`, `vite.config.ts`).
  - Multi-stage `Dockerfile` (`node:20-alpine` build + `python:3.12-slim` runtime) ve `docker-compose.yml` (`mem_limit: 384m`, SQLite named volume `/app/data`).
- **Kabul ölçütleri:**
  - [ ] `docker compose up --build` ile uygulama tek konteynerde ayağa kalkar ve bellek limiti `384m` olarak uygulanır.
  - [ ] `GET /api/health` isteği `200 OK` döner ve SQLite WAL modunun aktif olduğunu doğrular.
  - [ ] Konteyner yeniden başlatıldığında `/app/data/quant.db` içindeki kayıtlar kaybolmaz.
  - [ ] Kök URL (`/`) derlenmiş React uygulamasını hatasız açar.
- **Etkilenen dosyalar:** `backend/app/main.py`, `backend/app/config.py`, `backend/app/db.py`, `backend/requirements.txt`, `frontend/package.json`, `frontend/vite.config.ts`, `Dockerfile`, `docker-compose.yml`
- **Bağımlılık:** yok
- **Test:** `pytest` ile DB şema/WAL testi + yerel `uvicorn` ve `docker compose` duman testi.
- **Kapsam dışı:** İş mantığı uç noktaları, canlı veri akışları, arayüz bileşenleri.

#### #2 Portföy nakit yönetimi, ayarlar ve sıfırlama API'si  [arka uç] · Boyut: K · Durum: bekliyor
- **Amaç:** Sanal portföy başlangıç bakiyesi ($1,000 varsayılan), nakit işlemleri, risk/işlem ayarları ve portföy sıfırlama akışını sağlamak.
- **Yapılacaklar:**
  - İlk açılışta `portfolio_settings` kaydını varsayılan değerlerle tohumlama (başlangıç bakiyesi `$1,000`, max açık pozisyon, max pencere riski %, min net edge %, max spread %, varsayılan TP/SL %, spot komisyon %, `auto_trade_enabled=false`).
  - `GET /api/settings` ve `PUT /api/settings` (Pydantic sınır doğrulamalarıyla).
  - `POST /api/portfolio/reset`: tüm açık pozisyonları, işlemleri, faiz kasalarını ve equity geçmişini temizleyip seçilen başlangıç bakiyesiyle temiz nakit defteri başlatma.
  - Yardımcı nakit servisi (`debit_cash` / `credit_cash`): yetersiz bakiyede atomik hata (`400 Bad Request`).
- **Kabul ölçütleri:**
  - [ ] Yeni kurulumda portföy nakit bakiyesi `$1,000.00`, Auto-Trade durumu `false` olarak başlar.
  - [ ] Kullanıcı ayarları güncellediğinde (ör. başlangıç bakiyesi `$2,500`, max açık pozisyon `3`) değişiklikler kaydedilir ve sonraki okumada döner.
  - [ ] Geçersiz ayar değerleri (negatif bakiye, %100 üstü risk vb.) `422` ile reddedilir.
  - [ ] Portföy sıfırlama çağrısı tüm geçmişi temizler ve nakdi belirtilen başlangıç bakiyesine getirir.
- **Etkilenen dosyalar:** `backend/app/services/portfolio.py`, `backend/app/routers/settings.py`, `backend/tests/test_settings_reset.py`
- **Bağımlılık:** #1
- **Test:** `pytest backend/tests/test_settings_reset.py` (tohumlama, güncelleme, yetersiz bakiye engeli, reset sonrası temiz durum).
- **Kapsam dışı:** Varlık alım/satım işlemleri ve portföy equity hesaplaması.

---

### Faz 2 — Kripto Canlı Veri, Quant Motoru & 15dk Dijital Opsiyon

#### #3 Binance Combined WebSocket istemcisi, piyasa deposu ve canlı yayın (`/ws/market`)  [arka uç] · Boyut: O · Durum: bekliyor
- **Amaç:** Tek bir Binance Combined WebSocket bağlantısı üzerinden 6 sembolün canlı verisini çekip bellek içi göstergeleri (OBI, 1dk CVD, 15sn Momentum, 1sn/1dk Volatilite, sparkline) hesaplamak ve istemcilere yayınlamak.
- **Yapılacaklar:**
  - `websockets` + `orjson` ile `wss://data-stream.binance.vision/stream` (env üzerinden değiştirilebilir + `stream.binance.com:9443` yedek) istemcisi: `BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XRPUSDT`, `PAXGUSDT`, `USDTTRY` için `@bookTicker`, `@depth5@100ms`, `@aggTrade`, `@kline_1m`.
  - 23. saatte proaktif graceful reconnect + kopmalarda jitter'lı exponential backoff (`1s -> 60s`).
  - Bellek içi sınırlı boyutlu `collections.deque` piyasa deposu (`MarketStore`):
    - Mid-price, best bid/ask, spot spread.
    - `@depth5` üzerinden OBI `[-1, 1]`.
    - `@aggTrade` üzerinden 1dk CVD (buy volume - sell volume) ve 15sn fiyat momentumu (%).
    - 1sn ve 1dk gerçekleşen volatilite (`σ_RV`, EWMA veya log-getiri standart sapması, yıllıklandırılmış).
    - Coin kartları için son 60 noktalık sparkline dizisi.
  - FastAPI `/ws/market` broadcast yöneticisi (saniyede 1–2 kez throttled JSON snapshot yayını) + `GET /api/market/snapshot` REST yedeği.
- **Kabul ölçütleri:**
  - [ ] Uygulama açıldığında 6 sembolün canlı mid-price verisi birkaç saniye içinde `/api/market/snapshot` üzerinden dolar.
  - [ ] Kripto 4'lüsü (`BTC`, `ETH`, `SOL`, `XRP`) için OBI, 1dk CVD, 15sn Momentum, 1sn Volatilite ve sparkline dizisi canlı güncellenir.
  - [ ] `/ws/market` bağlantısı açan istemci düzenli aralıklarla (<= 1 sn) güncel piyasa fotoğrafını alır.
  - [ ] WS bağlantısı koptuğunda veya 23. saat dolduğunda uygulama çökmeden backoff ile yeniden bağlanır ve akış devam eder.
- **Etkilenen dosyalar:** `backend/app/services/binance_ws.py`, `backend/app/services/market_store.py`, `backend/app/routers/market.py`, `backend/tests/test_market_store.py`
- **Bağımlılık:** #1
- **Test:** Sahte Binance WS mesajlarıyla OBI, CVD, Momentum, Volatilite ve reconnect mantığının birim testleri + canlı stream duman testi.
- **Kapsam dışı:** Dijital opsiyon fiyatlama ve emir yürütme.

#### #4 15dk dijital opsiyon fiyatlama, sentetik CLOB ve Quarter-Kelly motoru  [arka uç] · Boyut: O · Durum: bekliyor
- **Amaç:** Saf Python ile 15 dakikalık pencere yönetimi, Black-Scholes dijital opsiyon olasılığı (`N(d2)`), sentetik CLOB Bid/Ask, Quarter-Kelly pozisyon boyutlandırma ve risk kalkanı karar motorunu oluşturmak.
- **Yapılacaklar:**
  - 15dk UTC pencere yöneticisi: aktif pencere başlangıç/bitiş zamanı, her coin için Strike fiyatı `K` (pencere başı spot fiyat), kalan süre `τ` (sn) ve `T_floor` (örn. 10 sn) / `σ_floor` (örn. `%15`) korumaları.
  - Saf Python (`math.erf`) Black-Scholes dijital Call: `P(Up) = N(d2)`, `P(Down) = 1 - N(d2)`.
  - Sentetik CLOB motoru: `p_mid = clip(N(d2) + α * OBI, 0.02, 0.98)`, baz spread + volatilite/spot-spread + slippage bileşeni ile `UP Bid/Ask` ve `DOWN Bid/Ask` fiyatları, net edge hesabı (`p_model - ask - fee`).
  - Quarter-Kelly hesaplayıcı: `f_quarter = 0.25 * (p - b) / (1 - b)`, tek işlem üst sınırı (max pencere riski %) ile sınırlı USD önerisi.
  - Risk kalkanı değerlendiricisi: max açık pozisyon sayısı, max pencere riski (%), max spread / likidite filtresi, min net edge ve pencere sonuna çok az süre kalması engeli (örn. son 30 sn yeni giriş yok).
  - `/ws/market` ve `/api/market/snapshot` çıktısına her coin için `option_quote` (Strike, `τ`, `P(Up)`, UP/DN Bid/Ask, net edge, Kelly önerisi, kalkan durumu) alanını ekleme.
- **Kabul ölçütleri:**
  - [ ] Spot fiyat Strike `K`'nın üzerindeyken `P(Up) > 0.50`, altındayken `P(Up) < 0.50` hesaplanır; `τ -> 0` sınırında sıfıra bölme hatası oluşmaz.
  - [ ] Sentetik CLOB'da her zaman `0.01 <= bid < ask <= 0.99` koşulu sağlanır ve yüksek volatilite/düşük likiditede spread genişler.
  - [ ] Net edge negatif veya eşik altındayken Quarter-Kelly önerisi `$0` döner; pozitifken kasanın belirlenen üst sınırını aşmaz.
  - [ ] Risk kalkanlarından herhangi biri ihlal edildiğinde işlem önerisi açık ret nedeni ile engellenir.
- **Etkilenen dosyalar:** `backend/app/services/quant_engine.py`, `backend/app/services/market_store.py`, `backend/tests/test_quant_engine.py`
- **Bağımlılık:** #3
- **Test:** `pytest backend/tests/test_quant_engine.py` (bilinen Black-Scholes referans değerleri, uç durumlar, Kelly formülü, tüm kalkan senaryoları).
- **Kapsam dışı:** Veritabanına emir yazma, Auto-Trade ve pencere sonu uzlaşma.

#### #5 Dijital opsiyon manuel işlem, Auto-Trade, aktif TP/SL ve 15dk uzlaşma  [arka uç] · Boyut: O · Durum: bekliyor
- **Amaç:** Kullanıcıların manuel `Paper Al: UP / DOWN` işlemi açabilmesi, Auto-Trade motorunun açılıp kapatılabilmesi, aktif TP/SL ile erken kapanma ve 15dk pencere sonunda otomatik uzlaşma (settlement) yapılmasını sağlamak.
- **Yapılacaklar:**
  - `POST /api/options/order`: sembol, yön (`UP`/`DOWN`), tutar (USD) veya Kelly önerisiyle sentetik `ask` fiyatından kontrat adedi (`stake / ask`) hesaplayıp nakitten düşerek açık opsiyon pozisyonu açma.
  - `POST /api/options/positions/{id}/close`: açık opsiyonu anlık sentetik `bid` fiyatından erken kapatıp nakde iade ve realize K/Z kaydı.
  - Arka plan izleme döngüsü (1 sn):
    - **Aktif TP/SL:** Açık pozisyonun anlık `bid` değerine göre K/Z %'si ayarlanan TP veya SL eşiğine ulaştığında otomatik erken kapatma (`close_reason='TP'|'SL'`).
    - **15dk Uzlaşma (Settlement):** Pencere süresi dolduğunda (`now >= window_end`) kapanış spot fiyatı `S_end >= K` ise UP kontratı `$1.00`, DOWN `$0.00` (aksi tersi) ödeyerek pozisyonu kapatma, nakdi güncelleme ve `trades` kaydı yazma (`close_reason='SETTLEMENT'`).
    - **Auto-Trade:** `auto_trade_enabled=true` ise her coin için net edge + tüm risk kalkanları geçerse Quarter-Kelly tutarıyla otomatik emir açma (aynı pencerede aynı coin için çift giriş engeli).
- **Kabul ölçütleri:**
  - [ ] Kullanıcı `BTCUSDT` için `$25` tutarında `UP` paper emri verdiğinde nakit `$25` azalır ve açık opsiyon pozisyonu listelenir.
  - [ ] Açık pozisyonun kârı TP eşiğini veya zararı SL eşiğini geçtiğinde pozisyon otomatik kapanır, nakit güncellenir ve `TP`/`SL` etiketiyle geçmişe işlenir.
  - [ ] 15dk pencere bittiğinde açık kalan tüm opsiyonlar otomatik uzlaşır; kazanan kontratlar adet × `$1` nakit iadesi alır, kaybedenler `$0` ile kapanır.
  - [ ] Auto-Trade kapalıyken hiç otomatik işlem açılmaz; açıldığında yalnızca edge ve risk kalkanlarını geçen sinyallerde işlem açılır.
- **Etkilenen dosyalar:** `backend/app/services/options_trader.py`, `backend/app/routers/options.py`, `backend/tests/test_options_trader.py`
- **Bağımlılık:** #2, #3, #4
- **Test:** `pytest backend/tests/test_options_trader.py` (manuel alım, yetersiz bakiye, erken kapatma, TP/SL tetikleme, kazanan/kaybeden settlement, Auto-Trade kalkan kontrolü).
- **Kapsam dışı:** Ön yüz arayüzü.

---

### Faz 3 — Çoklu Varlıklar: Altın, ABD & BIST Hisseleri ve Faiz Kasası

#### #6 Altın (Ons & Gram) canlı fiyatlama ve ortak spot Al/Sat motoru  [arka uç] · Boyut: K · Durum: bekliyor
- **Amaç:** Binance WS'den 7/24 canlı Ons Altın (`PAXGUSDT`) ve Gram Altın (`PAXGUSDT × USDTTRY / 31.1034768`) fiyatlarını sunmak ve tüm spot varlıklar (Altın + Hisseler) için yeniden kullanılabilir spot Al/Sat motorunu kurmak.
- **Yapılacaklar:**
  - `GET /api/assets/gold`: canlı Ons Altın (`XAU_ONS`, USD), Gram Altın (`XAU_GRAM`, TRY ve USD karşılığı), `USDTTRY` kuru ve açık kaynak etiketi (`Binance 7/24: PAXG×USDTTRY`).
  - Ortak spot işlem servisi (`SpotTrader`):
    - Alış (`BUY`): tutar veya adet ile komisyonlu alış, mevcut pozisyon varsa ağırlıklı ortalama maliyet güncelleme, nakit düşümü.
    - Satış (`SELL`): kısmi veya tam satış, elde olandan fazla satış engeli, realize K/Z hesaplama, nakit iadesi, `trades` kaydı.
  - `POST /api/spot/order` ucu (ilk aşamada `XAU_ONS` ve `XAU_GRAM` destekli; #7 ile hisseler aynı ucu kullanır).
- **Kabul ölçütleri:**
  - [ ] `GET /api/assets/gold` canlı Ons ve Gram Altın fiyatlarını, Gram Altın için `PAXGUSDT * USDTTRY / 31.1034768` formülüyle uyumlu ve kaynak etiketiyle döner.
  - [ ] Kullanıcı iki farklı fiyattan Gram veya Ons Altın aldığında açık pozisyonun ortalama maliyeti ağırlıklı ortalama olarak güncellenir.
  - [ ] Kullanıcı kısmi satış yaptığında kalan adet korunur, satılan kısmın realize K/Z'si işlem geçmişine kaydedilir ve nakit bakiyesi artar.
  - [ ] Eldeki miktardan fazla satış veya bakiyeden fazla alış isteği `400` ile reddedilir.
- **Etkilenen dosyalar:** `backend/app/services/spot_trader.py`, `backend/app/routers/spot.py`, `backend/tests/test_spot_gold.py`
- **Bağımlılık:** #2, #3
- **Test:** `pytest backend/tests/test_spot_gold.py` (Gram Altın dönüşümü, ağırlıklı ortalama maliyet, kısmi/tam satış, yetersiz bakiye/adet).
- **Kapsam dışı:** Hisse senetleri Yahoo veri çekimi.

#### #7 ABD + BIST hisse veri beslemesi (`curl_cffi` Yahoo) ve spot Al/Sat  [arka uç] · Boyut: O · Durum: bekliyor
- **Amaç:** `curl_cffi` ile Yahoo `v8/finance/chart` üzerinden ABD ve BIST hisselerinin fiyatlarını rate-limit güvenli biçimde çekmek, takip listesi yönetimi ve BIST TRY→USD dönüşümlü spot Al/Sat akışını sağlamak.
- **Yapılacaklar:**
  - `curl_cffi` (`impersonate="chrome"`) asenkron Yahoo istemcisi: `https://query1.finance.yahoo.com/v8/finance/chart/{SYMBOL}?range=1d&interval=5m`.
  - Önbellek + 429 koruması: piyasa açıkken `60–120 sn` TTL, piyasa kapalıyken `15 dk` TTL, istekler arası `1–2 sn` jitter, 429 hatasında exponential backoff + son bilinen fiyatı `stale: true` ("Önbellek / Gecikmeli") etiketiyle dönme.
  - Varsayılan takip listesi tohumlama (`watchlist`): ABD (`AAPL`, `NVDA`, `MSFT`, `TSLA`, `SPY`) ve BIST (`THYAO.IS`, `ASELS.IS`, `GARAN.IS`, `BIMAS.IS`).
  - `GET /api/stocks` (tüm takip listesindeki hisseler: yerel fiyat, para birimi `USD`/`TRY`, USD karşılığı, günlük % değişim, piyasa açık/kapalı ve önbellek etiketi), `POST /api/watchlist` (yeni sembol doğrulayarak ekleme), `DELETE /api/watchlist/{symbol}`.
  - `SpotTrader` (#6) entegrasyonu: BIST hisselerinde alım/satım anlık `USDTTRY` ile USD ana nakitten çevrilerek yürütülür; pozisyonda hem yerel TRY hem USD değerleri tutulur/hesaplanır.
- **Kabul ölçütleri:**
  - [ ] Varsayılan 5 ABD ve 4 BIST hissesi `GET /api/stocks` ile fiyat, para birimi ve USD karşılığıyla döner.
  - [ ] Kullanıcı yeni bir geçerli sembol (ör. `GOOGL` veya `KCHOL.IS`) eklediğinde takip listesine kaydedilir; geçersiz sembol eklenmeye çalışıldığında anlamlı hata döner.
  - [ ] Yahoo 429 veya ağ hatası verdiğinde uygulama çökmez; varsa son önbellekteki fiyatı "Gecikmeli" bayrağıyla döner.
  - [ ] BIST hissesi alındığında USD nakitten doğru kur üzerinden düşülür ve açık pozisyonda hem TRY hem USD karşılığı gösterilir.
- **Etkilenen dosyalar:** `backend/app/services/yahoo_feed.py`, `backend/app/routers/stocks.py`, `backend/app/services/spot_trader.py`, `backend/tests/test_stocks_yahoo.py`
- **Bağımlılık:** #2, #3, #6
- **Test:** `pytest backend/tests/test_stocks_yahoo.py` (mock Yahoo JSON parse, TTL cache, 429 fallback, sembol ekleme/silme, BIST TRY→USD spot alım/satım).
- **Kapsam dışı:** Ön yüz takip listesi ve alım/satım ekranı.

#### #8 Faiz Kasası (USD / TRY sanal mevduat) ve günlük getiri tahakkuku  [arka uç] · Boyut: K · Durum: bekliyor
- **Amaç:** Kullanıcının nakdini USD ve/veya TRY faiz kasasına yatırıp çekebilmesi, yıllık faiz oranını ayarlayabilmesi ve günlük otomatik (veya manuel simüle) getiri tahakkuku alabilmesini sağlamak.
- **Yapılacaklar:**
  - Varsayılan `USD` (örn. `%4.5` yıllık) ve `TRY` (örn. `%40.0` yıllık) kasa hesaplarını tohumlama.
  - `GET /api/vault`: her iki kasanın anapara, toplam tahakkuk eden faiz, yıllık %, USD karşılığı ve son tahakkuk geçmişi.
  - `POST /api/vault/deposit` ve `POST /api/vault/withdraw`: USD kasasında doğrudan USD nakit; TRY kasasında canlı `USDTTRY` ile USD ↔ TRY dönüşümü yaparak nakit hareketi.
  - `PUT /api/vault/rate`: kasanın yıllık `%` faiz oranını güncelleme.
  - Arka plan günlük tahakkuk zamanlayıcısı (son tahakkuk tarihinden bu yana geçen her gün için `bakiye * (yıllık_oran / 100 / 365)` bileşik ekleme ve `vault_accruals` kaydı) + simülasyon/test için `POST /api/vault/accrue-day` ("+1 Gün İlerlet") ucu.
- **Kabul ölçütleri:**
  - [ ] Kullanıcı USD kasasına `$200` yatırdığında ana nakit `$200` azalır, USD kasa bakiyesi `$200` artar.
  - [ ] Kullanıcı TRY kasasına yatırma/çekme yaptığında işlem canlı `USDTTRY` kuru ile USD nakde doğru yansır.
  - [ ] "+1 Gün İlerlet" veya günlük zamanlayıcı çalıştığında `anapara × oran / 365` kadar getiri tahakkuk eder ve tahakkuk geçmişine kaydedilir.
  - [ ] Kasa bakiyesinden fazla çekim isteği `400` ile reddedilir.
- **Etkilenen dosyalar:** `backend/app/services/vault.py`, `backend/app/routers/vault.py`, `backend/tests/test_vault.py`
- **Bağımlılık:** #2, #3
- **Test:** `pytest backend/tests/test_vault.py` (USD/TRY yatırma-çekme, kur dönüşümü, günlük faiz hesabı, üst üste gün ilerletme).
- **Kapsam dışı:** Ön yüz faiz kasası ekranı.

---

### Faz 4 — Ortak Portföy Özeti, CSV Dışa Aktarım & REA Backtest

#### #9 Birleşik portföy özeti, equity eğrisi kaydı, işlem geçmişi ve CSV dışa aktarım  [arka uç] · Boyut: O · Durum: bekliyor
- **Amaç:** Tüm varlık sınıflarını (nakit, açık dijital opsiyonlar, altın, ABD/BIST hisseleri, faiz kasaları) tek bir portföy özetinde birleştirmek, periyodik portföy eğrisi kaydetmek ve filtrelenebilir pozisyon/geçmiş + CSV indirme sunmak.
- **Yapılacaklar:**
  - `GET /api/portfolio/summary`:
    - Toplam Portföy (Equity, USD), kullanılabilir nakit, başlangıca göre toplam getiri ($ ve %).
    - Net Realize K/Z ve Net Unrealize K/Z.
    - Kazanma Oranı (Win Rate, kapanan işlemler üzerinden) ve Varlık Dağılımı (`cash`, `options`, `gold`, `stocks_us`, `stocks_bist`, `vault_usd`, `vault_try` — USD ve %).
    - Risk & Koruma Kalkanları anlık özeti (açık opsiyon sayısı / limit, pencere riski / limit, Auto-Trade durumu).
  - Arka plan `equity_snapshots` kaydedicisi (örn. her 60 sn'de bir ve önemli işlem/uzlaşmalarda) + `GET /api/portfolio/equity-curve?range=1d|7d|30d|all`.
  - `GET /api/positions` ve `GET /api/trades` (`status=all|open|closed`, `asset_type=all|option|gold|stock|vault` filtreleri).
  - `GET /api/trades/export.csv`: UTF-8 BOM'lu, Excel uyumlu CSV indirme (`Content-Disposition: attachment`).
- **Kabul ölçütleri:**
  - [ ] Toplam Portföy (Equity), tüm açık varlıkların anlık USD değeri + kullanılabilir nakit toplamına eşittir.
  - [ ] Varlık dağılımı yüzdelerinin toplamı `%100`'dür (±0.1 yuvarlama).
  - [ ] İşlem geçmişi varlık türü ve durum (Tümü/Açık/Kapanan) filtrelerine göre doğru kayıtları döner.
  - [ ] `/api/trades/export.csv` geçerli CSV başlıkları ve satırlarıyla indirilebilir yanıt döner.
- **Etkilenen dosyalar:** `backend/app/services/portfolio_aggregator.py`, `backend/app/routers/portfolio.py`, `backend/tests/test_portfolio_aggregator.py`
- **Bağımlılık:** #5, #6, #7, #8
- **Test:** `pytest backend/tests/test_portfolio_aggregator.py` (karma portföy equity hesabı, win rate, filtreleme, CSV çıktı formatı).
- **Kapsam dışı:** Ön yüz grafikleri ve tabloları.

#### #10 REA Backtest & Walk-Forward doğrulama motoru (Binance REST `/api/v3/klines`)  [arka uç] · Boyut: O · Durum: bekliyor
- **Amaç:** Binance geçmiş `1m` mum verisiyle 15dk dijital opsiyon stratejisinin look-ahead bias'sız walk-forward / out-of-sample backtestini çalıştırıp özet performans raporu üretmek.
- **Yapılacaklar:**
  - `httpx` ile `https://data-api.binance.vision/api/v3/klines` (env ile yapılandırılabilir) istemcisi: sayfalama ile 3–30 günlük `1m` mum çekimi (max 1000/istek, rate-limit uyumlu).
  - Saf Python backtest motoru (`quant_engine.py` içindeki Black-Scholes + sentetik CLOB + Quarter-Kelly kurallarını paylaşarak):
    - Her 15dk slotta yalnızca o ana kadar gerçekleşmiş mumlarla `σ_RV` hesabı (sıfır look-ahead bias).
    - Kronolojik `%70` In-Sample / `%30` Out-of-Sample ayrımı (veya kayan pencereli walk-forward) ile ayrı ayrı ve birleşik metrik hesabı.
    - Metrikler: toplam işlem sayısı, Win Rate (%), Net PnL ($ ve %), Max Drawdown (%), Sharpe Oranı, equity eğrisi serisi.
  - `POST /api/backtest/run` (event loop'u bloklamadan `asyncio.to_thread` ile çalıştırıp sonucu `backtest_runs` tablosuna kaydetme), `GET /api/backtest/runs`, `GET /api/backtest/runs/{id}`.
- **Kabul ölçütleri:**
  - [ ] Kullanıcı `BTCUSDT` için 7 günlük backtest başlattığında sistem geçmiş `1m` mumları çekip In-Sample ve Out-of-Sample metriklerini (Win Rate, PnL, Max Drawdown, Sharpe) döner.
  - [ ] Backtest çalışırken canlı `/ws/market` ve diğer API uçları bloklanmaz.
  - [ ] Hesaplanan backtest sonucu SQLite'a kaydedilir ve `GET /api/backtest/runs` listesinden tekrar okunabilir.
  - [ ] Aynı veri ve parametrelerle çalıştırılan backtest deterministik olarak aynı sonucu üretir.
- **Etkilenen dosyalar:** `backend/app/services/backtest_engine.py`, `backend/app/routers/backtest.py`, `backend/tests/test_backtest_engine.py`
- **Bağımlılık:** #1, #4
- **Test:** `pytest backend/tests/test_backtest_engine.py` (sentetik 1m mum dizisiyle look-ahead bias kontrolü, drawdown/Sharpe hesabı, determinizm).
- **Kapsam dışı:** Ön yüz backtest ekranı.

---

### Faz 5 — Ön Yüz (Terminal Arayüzü)

> **Ön koşul:** Bu fazdaki tüm `[ön yüz]` işleri, `arayuz-tasarimci` tarafından hazırlanıp kullanıcının seçtiği `docs/tasarim/TASARIM.md` tasarım belirtimine göre kodlanır.

#### #11 Terminal ana kabuğu, üst KPI şeridi, WS istemcisi ve Ayarlar/Sıfırlama modalı  [ön yüz] · Boyut: O · Durum: bekliyor
- **Amaç:** Uygulamanın ana terminal yerleşimini, üst 4 KPI kartını, canlı `/ws/market` bağlantı yönetimini, sekme yapısını ve Ayarlar/Sıfırlama modalını oluşturmak.
- **Yapılacaklar:**
  - Onaylanan `docs/tasarim/TASARIM.md` doğrultusunda koyu terminal teması, üst başlık (bağlantı durumu rozeti, Auto-Trade hızlı göstergesi, Ayarlar butonu) ve görünüm sekmeleri (`Kripto 15dk Quant`, `Altın & Hisseler`, `Faiz Kasası`, `REA Backtest`).
  - Üst 4 KPI kartı: Toplam Portföy (Equity + getiri %), Net Realize/Unrealize K/Z, Kazanma Oranı & Varlık Dağılımı özeti, Risk & Koruma Kalkanları durumu.
  - `useMarketStream` hook'u: `/ws/market` bağlantısı, kopmada otomatik yeniden bağlanma, REST fallback.
  - Ayarlar & Sıfırlama modalı: başlangıç bakiyesi, risk kalkanları, TP/SL %, komisyon % düzenleme ve onaylı "Portföyü Sıfırla" akışı.
- **Kabul ölçütleri:**
  - [ ] Sayfa açıldığında üst 4 KPI kartı canlı verilerle dolar ve WS bağlantısı aktifken gerçek zamanlı güncellenir.
  - [ ] Kullanıcı sekmeler arasında sayfa yenilenmeden geçiş yapabilir; mobil ve masaüstü ekranlarda taşma/kırılma olmaz.
  - [ ] Ayarlar modalından yapılan değişiklikler kaydedilip anında yansır; "Portföyü Sıfırla" onay sonrası bakiyeyi sıfırlar.
- **Etkilenen dosyalar:** `frontend/src/App.tsx`, `frontend/src/hooks/useMarketStream.ts`, `frontend/src/api/client.ts`, `frontend/src/components/KpiHeader.tsx`, `frontend/src/components/SettingsModal.tsx`
- **Bağımlılık:** #1, #2, #3, #9 *(ve onaylı `docs/tasarim/TASARIM.md`)*
- **Test:** `npm run build` + yerel tarayıcıda canlı WS, sekme geçişi, ayar güncelleme ve reset doğrulaması.
- **Kapsam dışı:** Sekme içi varlık/grafik bileşenleri (`#12`–`#15`).

#### #12 Kripto 15dk Quant & Dijital Opsiyon paneli  [ön yüz] · Boyut: O · Durum: bekliyor
- **Amaç:** Görseldeki 15dk kripto dijital opsiyon terminalini (4 coin kartı, canlı göstergeler, sentetik CLOB, manuel UP/DOWN alım ve Auto-Trade kontrolü) oluşturmak.
- **Yapılacaklar:**
  - Üst kontrol çubuğu: Auto-Trade aç/kapa anahtarı, varsayılan tutar / Quarter-Kelly modu seçimi, aktif TP/SL göstergesi.
  - 4 coin kartı (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XRPUSDT`):
    - Canlı fiyat, saf SVG mini sparkline, 15dk pencere Strike `K` ve canlı geri sayım (`τ`).
    - `P(Up)` / `P(Down)` olasılık çubuğu ve sentetik CLOB `UP Bid/Ask` – `DOWN Bid/Ask` kotasyonları.
    - Nicel metrikler: OBI, 1dk CVD, 15sn Momentum, 1sn Volatilite, Net Edge ve Quarter-Kelly önerisi.
    - Risk kalkanı uyarısı (engel varsa nedenini gösteren rozet) ve `Paper Al: UP` / `Paper Al: DOWN` işlem butonları + anlık bildirim (toast).
- **Kabul ölçütleri:**
  - [ ] 4 coin kartında fiyat, sparkline, 15dk geri sayım, olasılık ve sentetik CLOB fiyatları sayfa yenilemeden canlı güncellenir.
  - [ ] Kullanıcı `Paper Al: UP` veya `DOWN` tıkladığında emir arka uca iletilir, başarı/hata bildirimi görünür ve nakit KPI güncellenir.
  - [ ] Auto-Trade anahtarı açılıp kapatıldığında durum kalıcı olarak güncellenir ve görsel olarak belirgin gösterilir.
- **Etkilenen dosyalar:** `frontend/src/components/CryptoQuantPanel.tsx`, `frontend/src/components/CoinOptionCard.tsx`, `frontend/src/components/SvgSparkline.tsx`
- **Bağımlılık:** #5, #11
- **Test:** `npm run build` + canlı Binance akışında manuel UP/DOWN emri, sparkline ve Auto-Trade doğrulaması.
- **Kapsam dışı:** Altın/Hisse/Faiz panelleri ve geçmiş tablosu.

#### #13 Altın, ABD & BIST Hisseleri ve Faiz Kasası panelleri  [ön yüz] · Boyut: O · Durum: bekliyor
- **Amaç:** Kullanıcının Altın (Ons/Gram), ABD & BIST hisseleri ve USD/TRY Faiz Kasası işlemlerini kolayca yönetebileceği arayüz panellerini oluşturmak.
- **Yapılacaklar:**
  - **Altın bölümü:** Ons Altın (`PAXGUSDT`) ve Gram Altın (TRY + USD karşılığı, *"Binance 7/24: PAXG×USDTTRY"* kaynak etiketi) kartları, açık pozisyon ortalama maliyet / unrealize K/Z, Al/Sat formu.
  - **Hisse Senetleri bölümü:** ABD ve BIST filtreli takip tablosu (sembol, yerel fiyat, USD karşılığı, günlük % değişim, piyasa/önbellek etiketi), yeni sembol ekleme kutusu + silme butonu, satırdan açılan Spot Al/Sat formu.
  - **Faiz Kasası bölümü:** USD ve TRY kasa kartları (anapara, toplam getiri, yıllık `%` oran düzenleme, USD karşılığı), Yatır/Çek formu, tahakkuk geçmişi listesi ve "+1 Gün İlerlet" simülasyon butonu.
- **Kabul ölçütleri:**
  - [ ] Altın kartlarında Ons ve Gram fiyatları canlı güncellenir, Gram Altın kaynak etiketi açıkça görünür ve spot Al/Sat yapılabilir.
  - [ ] Hisse listesinde BIST hisseleri hem TRY hem USD karşılığıyla gösterilir; kullanıcı yeni bir sembol ekleyip silebilir ve spot Al/Sat yapabilir.
  - [ ] Faiz Kasası ekranında USD/TRY yatırma-çekme, oran değiştirme ve "+1 Gün İlerlet" işlemleri anında kasa ve portföy bakiyesine yansır.
- **Etkilenen dosyalar:** `frontend/src/components/GoldPanel.tsx`, `frontend/src/components/StocksPanel.tsx`, `frontend/src/components/VaultPanel.tsx`, `frontend/src/components/SpotOrderModal.tsx`
- **Bağımlılık:** #6, #7, #8, #11
- **Test:** `npm run build` + yerel tarayıcıda Altın al/sat, yeni hisse ekleme + BIST al/sat, Faiz Kasası yatırma ve gün ilerletme akışı.
- **Kapsam dışı:** Kripto opsiyon paneli, ana portföy grafikleri ve Backtest ekranı.

#### #14 Canlı Portföy Eğrisi (`lightweight-charts`), Varlık Dağılımı ve Birleşik Pozisyon/Geçmiş tablosu  [ön yüz] · Boyut: O · Durum: bekliyor
- **Amaç:** Tüm varlıkları kapsayan canlı Portföy Eğrisi grafiğini, saf SVG varlık dağılımı grafiğini ve filtrelenebilir Birleşik Pozisyon Yönetimi & İşlem Geçmişi (CSV indirmeli) tablosunu oluşturmak.
- **Yapılacaklar:**
  - `lightweight-charts` v5 React sarmalayıcısı (`EquityCurveChart.tsx`): zaman aralığı seçici (`1G`, `7G`, `30G`, `Tümü`), canlı `.update()` desteği, Apache-2.0 gereği TradingView atıf logosunun korunması.
  - Saf SVG Varlık Dağılımı donut/bar grafiği (`AllocationChart.tsx`): Nakit, Dijital Opsiyon, Altın, ABD Hisse, BIST Hisse, Faiz Kasası dilimleri ve açıklama listesi.
  - Birleşik Pozisyon & İşlem Geçmişi tablosu (`PositionsHistoryTable.tsx`):
    - Sekme/filtre: `Tümü / Açık / Kapanan` ve varlık türü filtresi (`Tümü / Opsiyon / Altın / Hisse / Faiz`).
    - Açık dijital opsiyonlarda tek tıkla "Erken Kapat", spot pozisyonlarda "Sat" kısayolu.
    - "CSV İndir" butonu (`/api/trades/export.csv`).
- **Kabul ölçütleri:**
  - [ ] Portföy Eğrisi `lightweight-charts` ile hatasız çizilir, zoom/crosshair çalışır ve yeni işlem/snapshot geldikçe güncellenir.
  - [ ] Varlık dağılımı grafiği portföydeki her varlık sınıfının yüzdesini doğru gösterir.
  - [ ] Pozisyon/Geçmiş tablosunda durum ve varlık türü filtreleri doğru çalışır; açık opsiyon tek tıkla erken kapatılabilir; "CSV İndir" geçerli CSV dosyası indirir.
- **Etkilenen dosyalar:** `frontend/src/components/EquityCurveChart.tsx`, `frontend/src/components/AllocationChart.tsx`, `frontend/src/components/PositionsHistoryTable.tsx`
- **Bağımlılık:** #9, #11
- **Test:** `npm run build` + tarayıcıda grafik boyutlanma (responsive), filtreleme, erken kapatma ve CSV indirme doğrulaması.
- **Kapsam dışı:** REA Backtest ekranı.

#### #15 REA Backtest & Doğrulama arayüzü  [ön yüz] · Boyut: K · Durum: bekliyor
- **Amaç:** Kullanıcının geçmiş Binance verisiyle 15dk dijital opsiyon stratejisini arayüzden test edip walk-forward / out-of-sample sonuçlarını inceleyebilmesini sağlamak.
- **Yapılacaklar:**
  - Parametre formu: sembol (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XRPUSDT`), tarih aralığı (3 / 7 / 14 / 30 gün), başlangıç bakiyesi, min edge %, Kelly çarpanı.
  - "Backtest Çalıştır" butonu (yüklenme göstergesi ile) ve önceki çalışma geçmişi listesi.
  - Sonuç paneli: In-Sample vs Out-of-Sample özet KPI kartları (Win Rate, Toplam PnL, Max Drawdown, Sharpe Oranı, İşlem Sayısı) ve `lightweight-charts` ile backtest equity eğrisi.
- **Kabul ölçütleri:**
  - [ ] Kullanıcı parametre seçip backtest başlattığında arayüz donmadan sonucu getirir ve In-Sample / Out-of-Sample metriklerini gösterir.
  - [ ] Önceki çalıştırılmış backtest kayıtlarına tıklandığında ilgili rapor ve grafik tekrar görüntülenir.
  - [ ] Ağ/API hatası durumunda anlaşılır hata mesajı gösterilir.
- **Etkilenen dosyalar:** `frontend/src/components/BacktestPanel.tsx`
- **Bağımlılık:** #10, #11, #14 *(ortak `EquityCurveChart` bileşeni yeniden kullanılabilir)*
- **Test:** `npm run build` + yerel tarayıcıda 7 günlük `BTCUSDT` backtest çalıştırma ve geçmiş kayda tıklama doğrulaması.
- **Kapsam dışı:** Arka uç backtest hesaplama mantığı (`#10`).

---

### Faz 6 — Doğrulama, Bellek Kontrolü & Belgeler

#### #16 Uçtan uca doğrulama, Docker bellek kontrolü ve belgeler  [test] [belge] · Boyut: K · Durum: bekliyor
- **Amaç:** Uygulamanın `mem_limit: 384m` altında kararlı çalıştığını kanıtlamak, temel uçtan uca akışları doğrulamak ve kurulum/kullanım belgelerini tamamlamak.
- **Yapılacaklar:**
  - Tüm arka uç `pytest` testlerinin ve ön yüz `npm run build` derlemesinin temiz geçtiğini doğrulama.
  - `docker compose up --build` sonrası `docker stats` ile boşta ve aktif WS + backtest sırasında bellek kullanımının (RSS) `384m` limitinin güvenli altında olduğunu doğrulama.
  - Uçtan uca manuel/otomatik senaryo testi: Kripto paper al → erken kapat / settlement → Altın al/sat → BIST hisse al/sat → Faiz Kasası yatır + gün ilerlet → Backtest → CSV indir → Portföy sıfırla.
  - `README.md` yazımı: proje özeti, yerel çalıştırma, Docker Compose kurulumu, ortam değişkenleri (`.env.example`), veri kaynakları (Binance Vision, Yahoo Chart), lisans/atıf notları ve "Yalnızca sanal/simülasyon amaçlıdır, yatırım tavsiyesi değildir" uyarısı.
- **Kabul ölçütleri:**
  - [ ] Tüm birim ve entegrasyon testleri yeşil geçer.
  - [ ] Konteyner canlı WS + backtest yükü altında OOM olmadan ve `< 250 MB` beklenen bellek aralığında kararlı çalışır.
  - [ ] `README.md` ve `.env.example` yeni bir geliştiricinin tek komutla uygulamayı çalıştırmasına yetecek netliktedir.
- **Etkilenen dosyalar:** `README.md`, `.env.example`, `backend/tests/test_e2e_flow.py`
- **Bağımlılık:** #12, #13, #14, #15
- **Test:** `pytest` + `docker compose up` + `docker stats` + uçtan uca senaryo kontrol listesi.
- **Kapsam dışı:** Hostinger canlı sunucuya yayın (kullanıcı onayıyla ayrı yayın adımında yapılır).

---

## Sıra ve paralellik

```mermaid
flowchart TD
    I1["#1 İskelet, SQLite WAL & Docker"] --> I2["#2 Nakit, Ayarlar & Reset"]
    I1 --> I3["#3 Binance WS & Piyasa Deposu"]
    I3 --> I4["#4 Quant, CLOB & Kelly"]
    I1 --> I10["#10 REA Backtest Motoru"]
    I4 --> I10

    I2 --> I5["#5 Opsiyon İşlem, Auto-Trade, TP/SL & Uzlaşma"]
    I3 --> I5
    I4 --> I5

    I2 --> I6["#6 Altın & Ortak Spot Motoru"]
    I3 --> I6
    I6 --> I7["#7 ABD + BIST Yahoo & Spot"]
    I2 --> I8["#8 Faiz Kasası & Tahakkuk"]
    I3 --> I8

    I5 --> I9["#9 Birleşik Portföy, Equity & CSV"]
    I6 --> I9
    I7 --> I9
    I8 --> I9

    I9 --> I11["#11 Ön Yüz Kabuk, KPI & Ayarlar"]
    I11 --> I12["#12 Kripto 15dk Quant UI"]
    I5 --> I12
    I11 --> I13["#13 Altın, Hisse & Faiz UI"]
    I7 --> I13
    I8 --> I13
    I11 --> I14["#14 Equity Curve, Donut & Geçmiş UI"]
    I11 --> I15["#15 REA Backtest UI"]
    I10 --> I15
    I14 --> I15

    I12 --> I16["#16 E2E, Bellek Kontrolü & README"]
    I13 --> I16
    I14 --> I16
    I15 --> I16
```

**Paralel yürütülebilecek gruplar (farklı dosyalara dokunurlar):**
- **Dalga 1:** `#1` *(önce tek başına; tüm altyapıyı kurar)*
- **Dalga 2 (paralel):** `#2` + `#3`
- **Dalga 3 (paralel):** `#4` + `#6` + `#8`
- **Dalga 4 (paralel):** `#5` + `#7` + `#10`
- **Dalga 5:** `#9` *(ve paralelinde `arayuz-tasarimci` şablon seçimi tamamlanmış olmalı)*
- **Dalga 6:** `#11`
- **Dalga 7 (paralel):** `#12` + `#13` + `#14`
- **Dalga 8:** `#15` *(ortak grafik bileşeni sonrası)*
- **Dalga 9:** `#16`

---

## Riskler

1. **Hostinger / VPS IP'sinde Yahoo Finance 429 Engeli:** `curl_cffi` TLS engelini azaltsa da sık isteklerde 429 dönebilir. **Önlem:** `#7`'de hisse başına 60–120 sn önbellek, 1–2 sn jitter, 429 exponential backoff ve son bilinen fiyatı "Gecikmeli" etiketiyle gösterme.
2. **Binance Geo-Block (`451`) ve 24 Saatlik WS Kopması:** Bazı sunucu IP'lerinde `api.binance.com` engellenebilir ve tüm WS bağlantıları 24 saatte bir kesilir. **Önlem:** `#3` ve `#10`'da varsayılan olarak `data-stream.binance.vision` / `data-api.binance.vision` kullanımı, env ile değiştirilebilir URL ve 23. saatte proaktif reconnect.
3. **Sunucu Bellek Kısıtı (`mem_limit: 384m`):** Ağır veri bilim kütüphaneleri (`pandas`, `scipy`, `numba`) veya sınırsız büyüyen bellek içi listeler OOM'a yol açar. **Önlem:** Saf Python quant/backtest, sabit boyutlu `deque` ring-buffer'lar, `uvicorn --workers 1`, SQLite `cache_size = -8000` ve `#16`'da `docker stats` yük doğrulaması.
4. **SQLite Eşzamanlı Yazma Kilitlenmesi (`database is locked`):** WS uzlaşma döngüsü, equity snapshot ve kullanıcı istekleri aynı anda yazabilir. **Önlem:** `#1`'de WAL modu + `busy_timeout = 10000` + kısa transaction disiplini.
5. **Gram Altın Prim Farkı (`PAXGUSDT × USDTTRY`):** 7/24 canlı fiyat Kapalıçarşı/bankalararası fiyattan küçük sapma (%0.1–%1) gösterebilir. **Önlem:** `#6` ve `#13`'te kaynak etiketinin açıkça gösterilmesi.
6. **TradingView `lightweight-charts` Apache-2.0 Atıf Gereksinimi:** Lisans gereği atıf korunmalıdır. **Önlem:** `#14`'te `attributionLogo: true` varsayılanı kapatılmaz.
7. **Sanal / Yatırım Tavsiyesi Değildir Uyarısı:** Gerçek zamanlı fiyatlarla sanal alım/satım yapıldığı için kullanıcı yanılgısını önlemek gerekir. **Önlem:** `#11` arayüz altbilgisinde ve `#16` `README.md` içinde açık simülasyon uyarısı.

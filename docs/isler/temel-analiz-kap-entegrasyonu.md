# Temel Analiz, KAP ve Makro Entegrasyonu — İş Listesi

Durum özeti: 0/7 tamamlandı · Güncelleme: 2026-12-08 · Dal: `feat/temel-analiz-kap`

## Problem ve kapsam

AI-PortFöy (`QuantPaperTerminal`) şu anda yalnızca anlık fiyat, günlük `%` değişim ve kısa sparkline verisiyle çalışmaktadır (`backend/app/ai/prompts.py:52-53`, `backend/app/ai/quant_engine.py:117-128`). Hem Yapay Zekâ Portföy Yöneticisi (`AiPortfolioManager`) hem de kullanıcılar; BIST hisselerinin temel rasyolarını (F/K, PD/DD, ROE), son KAP bildirimlerini, TCMB/tahvil makro görünümünü ve TEFAS fonlarının dönem getirileriyle varlık dağılımını görememektedir.

Bu çalışma iki aşamalı (Faz 1 → Faz 2) olarak AI-PortFöy'e saf Python (`httpx` / `curl_cffi` + standart `html.parser` + `orjson` + SQLite WAL önbellek) ile temel analiz, KAP, makro ve TEFAS zenginleştirme yeteneği kazandırır:

- **Faz 1 (YZ Beyni Zenginleştirme — `#1`–`#4`):** BIST temel rasyoları, sembol bazlı son KAP başlıkları, makro göstergeler ve TEFAS dönem getirileri/dağılımını toplayıp önbellekleyen servis katmanı ile bu bağlamın hem LLM istemine (`prompts.py`) hem yerleşik deterministik `quant-rules-v1` motoruna (`quant_engine.py`) güvenli biçimde bağlanması.
- **Faz 2 (Kullanıcı Arayüzü — `#5`–`#7`):** Salt-okunur `/api/market/fundamentals/{symbol}` ve `/api/market/macro` uçları ile Piyasalar ve Arena ekranlarından açılan, masaüstü ve iPhone mobil uyumlu **Varlık Detay & Temel Analiz** çekmecesi/modalı ("Bu Varlıkla Al / Sat Yap" kısayolu dahil).

**Kapsam dışı:**
- Ağır veri bilimi/scraping paketleri (`pandas`, `numpy`, `scipy`, `numba`, `borsapy`, `yfinance`, `beautifulsoup4`, `lxml`, `pdfplumber`) kesinlikle eklenmez (`CLAUDE.md:22-25`).
- Ayrı MCP sunucusu/konteyneri kurulmaz; tek konteyner (`mem_limit: 384m`, `--workers 1`, hedef RSS `< 250 MB`) korunur.
- Uygulama içi sohbet tabanlı "Portföy & Piyasa Asistanı" (Faz C) ve canlı fiyat akışının (Binance WS / Yahoo / TEFAS fiyat) değiştirilmesi bu listenin dışındadır.
- Gerçek borsa emri veya zorunlu TCMB `EVDS_API_KEY` bağımlılığı yoktur.

## Açık sorular

1. **Arena ekranından "Bu Varlıkla Al / Sat Yap" akışı:** Kullanıcı Arena sekmesindeki bir pozisyondan Varlık Detay çekmecesini açıp "Bu Varlıkla Al / Sat Yap" düğmesine bastığında, doğrudan mevcut sekme üzerinde `SpotOrderModal` mı açılsın yoksa Piyasalar sekmesine geçiş yapılıp o sembolün modalı mı açılsın? *(Varsayım: Kullanıcı bağlamını kaybetmemesi için Arena üzerinde doğrudan `SpotOrderModal` açılır; fiyat yoksa Piyasalar sekmesine yönlendirilir.)*
2. **Ön yüz tasarım şablonu (`#6` ve `#7`):** Ön yüz kodlamasına geçilmeden önce `arayuz-tasarimci` tarafından masaüstü + mobil çekmece/modal şablonu hazırlanıp kullanıcı onayı alınacaktır; Faz 1 (`#1`–`#4`) ve Faz 2 arka uç (`#5`) bu onayı beklemeden ilerleyebilir.

## Varsayımlar

- İş Yatırım `MaliTablo` JSON ucu (`XI_29` sanayi + `UFRS` banka), TEFAS `dagilimSiraliGetirT` JSON ucu ve halka açık TCMB/KAP sayfaları `saidsurucu/borsa-mcp` (MIT, commit `e3b45b22`) araştırmasında (`docs/arastirma/borsa-mcp-analizi.md:159-172`) doğrulanan biçimle uyumludur; dış kaynak formatı değişirse veya erişilemezse her veri sağlayıcı **zarif degradation** (stale önbellek → boş/null alan) uygular ve hiçbir durumda mevcut fiyat akışını veya AI turunu kırmaz.
- `borsa-mcp` kaynaklı uyarlanan modüllerin dosya başlığında MIT lisans ve kaynak commit bildirimi korunur; `borsa-mcp`'deki `verify=False` kalıbı **alınmaz**, SSL doğrulaması tüm istemcilerde açık tutulur (`docs/arastirma/borsa-mcp-analizi.md:44`).
- `AiPortfolioManager` tur süresi kritik olduğundan (`llm_timeout_sec=20.0`), YZ turu sırasında dış API'lere bloklayıcı uzun beklemeler yapılmaz; önbellek öncelikli + kısa toplam zaman aşımı (≤ 3 sn) uygulanır.
- Önbellek verileri tek konteynerdeki mevcut SQLite WAL veritabanında (`DATABASE_PATH`) yeni bir migration (`005_fundamentals_cache.sql`) ile saklanır; `VACUUM INTO` yedekleme uyumluluğu korunur.

---

## İş kalemleri

### Faz 1 — YZ Beyni Zenginleştirme (Temel Analiz + KAP + Makro + TEFAS)

---

### #1 Önbellek şeması ve `FundamentalsService` temel altyapısı  [veritabani] [arka-uc] · Boyut: O · Durum: bekliyor

- **Amaç:** BIST temel analiz, KAP başlıkları, makro veriler ve TEFAS detaylarını tek bir hafif önbellek katmanında (in-memory + SQLite WAL) yöneten, hata/rate-limit durumlarında mevcut sistemi asla bloklamayan temel altyapıyı kurmak.
- **Yapılacaklar:**
  - `backend/app/db/migrations/005_fundamentals_cache.sql` migration dosyasını oluştur: `market_fundamentals_cache` tablosu (`cache_key TEXT PRIMARY KEY`, `category TEXT NOT NULL CHECK (category IN ('BIST_FUNDAMENTALS', 'KAP_NEWS', 'TEFAS_DETAIL', 'MACRO'))`, `symbol TEXT`, `payload_json TEXT NOT NULL`, `source TEXT NOT NULL`, `fetched_at TEXT NOT NULL`, `expires_at TEXT NOT NULL`) ve `(category, symbol)` ile `(expires_at)` indeksleri.
  - `backend/app/config.py` içine yapılandırma alanları ekle: `fundamentals_enabled: bool = True`, `fundamentals_bist_ttl_sec: int = 86400`, `fundamentals_kap_ttl_sec: int = 1800`, `fundamentals_macro_ttl_sec: int = 21600`, `fundamentals_tefas_ttl_sec: int = 21600`, `fundamentals_timeout_sec: float = 8.0`.
  - `backend/app/market/fundamentals_feed.py` modülünde `FundamentalsService` temel sınıfını ve ortak yardımcıları oluştur:
    - Sınırlı boyutlu in-memory önbellek (en fazla ~200 anahtar, bellek sızıntısını önlemek için) + SQLite okuma/yazma (`orjson` ile serileştirme).
    - `get_or_fetch(cache_key, category, symbol, ttl_sec, fetcher, allow_network=True)`: Taze bellek → taze SQLite → canlı `fetcher` (tekil sembol için `asyncio.Lock` ile thundering-herd önleme) → hata/timeout halinde **stale** bellek/SQLite fallback → yoksa `None`.
    - SSRF koruması için izinli alan adı doğrulayıcı (`is_allowed_external_url`: `kap.org.tr`, `www.kap.org.tr`, `finans.mynet.com`, `www.isyatirim.com.tr`, `www.tcmb.gov.tr`, `www.tefas.gov.tr`).
    - Dış metin/başlık hijyen yardımcısı (`sanitize_headline`: HTML/kontrol karakter temizliği, max 100 karakter kırpma).
  - `backend/app/main.py` `lifespan` içine `FundamentalsService` örneğini bağla (`app.state.fundamentals_service`) ve `backend/app/routers/health.py` çıktısına `fundamentals_cache: {cached_entries: int}` özet bilgisini ekle.
- **Kabul ölçütleri:**
  - [ ] Uygulama başlatıldığında `005_fundamentals_cache.sql` otomatik uygulanır ve `PRAGMA foreign_key_check` temiz geçer.
  - [ ] Aynı `cache_key` için TTL dolmadan yapılan ikinci istek ağa çıkmadan bellek veya SQLite önbelleğinden yanıt döner.
  - [ ] `fetcher` hata fırlattığında veya zaman aşımına uğradığında, süresi dolmuş (stale) kayıt varsa `is_stale=True` ile döner; kayıt hiç yoksa istisna fırlatmadan `None` döner.
  - [ ] İzinli liste dışındaki (ör. `http://127.0.0.1`, `http://169.254.169.254`, `javascript:...`) bağlantılar `is_allowed_external_url` tarafından reddedilir.
  - [ ] `GET /api/health` yanıtı `200 OK`, `db.journal_mode == "wal"` ve `fundamentals_cache` sayacını döner.
- **Etkilenen dosyalar:**
  - `backend/app/db/migrations/005_fundamentals_cache.sql` (yeni)
  - `backend/app/market/fundamentals_feed.py` (yeni)
  - `backend/app/config.py:23-44`
  - `backend/app/main.py:49-77`
  - `backend/app/routers/health.py:11-37`
- **Bağımlılık:** yok
- **Test:** `backend/tests/test_fundamentals_cache.py` (yeni) — migration uygulama, in-memory/SQLite TTL hit, stale fallback, SSRF URL reddi, metin hijyeni ve `/api/health` testi (`pytest -v backend/tests/test_fundamentals_cache.py`).
- **Kapsam dışı:** BIST, KAP, TEFAS ve TCMB sağlayıcılarının ağ ayrıştırma mantığı (`#2` ve `#3` içinde yapılır).

---

### #2 BIST temel rasyoları (İş Yatırım + Yahoo fallback) ve KAP bildirim başlıkları  [arka-uc] · Boyut: O · Durum: bekliyor

- **Amaç:** BIST hisseleri için saf Python ile temel finansal rasyoları (F/K, PD/DD, ROE, Borç/Özkaynak, Net Kâr Marjı, Piyasa Değeri) ve sembol bazlı son 3–5 KAP bildirim başlığını çekip önbelleklemek.
- **Yapılacaklar:**
  - `backend/app/market/bist_fundamentals.py` (yeni — MIT lisans ve `saidsurucu/borsa-mcp@e3b45b22` kaynak bildirimiyle) modülünü oluştur:
    - Saf `httpx` ile İş Yatırım `MaliTablo` JSON istemcisi (`XI_29` sanayi öncelikli, boşsa `UFRS` banka grup denemesi; SSL doğrulaması açık, 8 sn timeout).
    - Saf Python (`None` / `math.isnan`, `pandas`/`numpy` yok) ile F/K (`pe_ratio`), PD/DD (`pb_ratio`), ROE % (`roe_pct`), Borç/Özkaynak (`debt_to_equity`), Net Kâr Marjı % (`net_margin_pct`) ve Piyasa Değeri (`market_cap_try`) hesaplaması.
    - İş Yatırım ucu başarısız olursa veya alanlar eksikse Yahoo Finance `quoteSummary` / mevcut `YahooFeedClient` verisiyle hafif fallback.
  - Aynı modülde (veya `kap_news` yardımcısında) sembol bazlı son 5 KAP bildirimini (AI için son 3, detay kartı için son 5) çeken standart `html.parser` tabanlı ayrıştırıcı (`BeautifulSoup`/`lxml` yok): başlık (`sanitize_headline` ile temizlenmiş), tarih (`YYYY-MM-DD` veya ISO), ve SSRF allowlist'ten geçmiş kaynak URL.
  - `FundamentalsService` içine `get_bist_fundamentals(symbol, allow_network=True)` (24 saat TTL) ve `get_kap_news(symbol, limit=5, allow_network=True)` (30 dk TTL) metotlarını bağla; `.IS` sonekini otomatik normalize et (`THYAO.IS` → `THYAO`).
  - İstekler arası rastgele jitter ve HTTP 429/5xx durumunda kısa backoff + stale önbellek dönüşü uygula.
- **Kabul ölçütleri:**
  - [ ] Sanayi (ör. `THYAO.IS`) ve banka (ör. `GARAN.IS`) örnek İş Yatırım JSON yanıtlarından F/K, PD/DD, ROE ve Net Kâr Marjı doğru hesaplanır; sıfıra bölme veya `NaN`/`Infinity` üretmez.
  - [ ] İş Yatırım 500/timeout döndüğünde Yahoo fallback veya stale SQLite önbelleği devreye girer; her ikisi de başarısızsa istisna atmadan boş/kısmi sonuç döner.
  - [ ] KAP HTML ayrıştırıcısı standart `html.parser` ile son başlıkları, tarihleri ve yalnızca izinli alan adındaki linkleri çıkarır; zararlı/uzun başlıkları 100 karaktere kırpıp kontrol karakterlerinden arındırır.
  - [ ] Yeni hiçbir harici Python paketi (`requirements.txt` değişmeden) eklenmez.
- **Etkilenen dosyalar:**
  - `backend/app/market/bist_fundamentals.py` (yeni)
  - `backend/app/market/fundamentals_feed.py` (servis entegrasyonu)
  - `backend/app/market/yahoo_feed.py:91-108` (yalnızca ortak HTTP/quote referansı, mevcut fiyat akışına dokunulmaz)
- **Bağımlılık:** `#1`
- **Test:** `backend/tests/test_bist_fundamentals.py` (yeni) — mock İş Yatırım `XI_29` ve `UFRS` fixture'ları, Yahoo fallback testi, mock KAP HTML ayrıştırma ve prompt-injection karakter temizliği testi (`pytest -v backend/tests/test_bist_fundamentals.py`).
- **Kapsam dışı:** BIST anlık fiyat akışının değiştirilmesi (`yahoo_feed.py` fiyat akışı korunur).

---

### #3 Makro göstergeler (TCMB TÜFE + TR tahvil) ve TEFAS dönem getirileri / portföy dağılımı  [arka-uc] · Boyut: O · Durum: bekliyor

- **Amaç:** Türkiye makro bağlamını (TCMB yıllık/aylık TÜFE enflasyonu, TR 2Y/10Y tahvil faizi, XU100 günlük değişim) ve TEFAS fonlarının 1A/3A/1Y getirileri ile portföy varlık dağılımını saf Python ile çekip önbelleklemek.
- **Yapılacaklar:**
  - `backend/app/market/macro_feed.py` (yeni — MIT lisans ve `saidsurucu/borsa-mcp@e3b45b22` kaynak bildirimiyle) modülünü oluştur:
    - Standart `html.parser` + `httpx` ile TCMB halka açık TÜFE sayfasından son dönem yıllık ve aylık enflasyon oranını (`tufe_yoy_pct`, `tufe_mom_pct`, `period`) çekme.
    - TR 2Y ve 10Y gösterge tahvil faizini (`tr_2y_yield_pct`, `tr_10y_yield_pct`) hafif HTTP ayrıştırmasıyla çekme; ulaşılamazsa `None` olarak bırakıp kısmi makro nesnesi döndürme (zarif degradation, `EVDS_API_KEY` zorunlu değil).
    - Mevcut `YahooFeedClient` üzerinden `XU100.IS` günlük `%` değişimini (`xu100_change_pct`) opsiyonel olarak ekleme.
  - `backend/app/market/tefas_feed.py` içine mevcut fiyat çekimini (`fetch_fund`, satır `170-222`) bozmadan yeni salt-okunur detay metodu ekle:
    - Resmi TEFAS `https://www.tefas.gov.tr/api/funds/dagilimSiraliGetirT` JSON ucundan portföy varlık dağılımı (`allocation`: `[{"label": "Hisse Senedi", "pct": 78.4}, ...]`, sıfırdan büyük kalemler büyükten küçüğe sıralı).
    - 1A, 3A ve 1Y dönem getirileri (`return_1m_pct`, `return_3m_pct`, `return_1y_pct`) ve varsa risk/büyüklük özet bilgisi.
    - SSL doğrulaması kesinlikle açık kalır; mevcut `_http_post_json` (`curl_cffi` + `httpx` fallback) tekrar kullanılır.
  - `FundamentalsService` içine `get_macro_overview(allow_network=True)` (6 saat TTL) ve `get_tefas_detail(symbol, allow_network=True)` (6 saat TTL) metotlarını bağla.
- **Kabul ölçütleri:**
  - [ ] TCMB TÜFE HTML fixture'ı `html.parser` ile ayrıştırılıp son yıllık/aylık enflasyon ve dönem bilgisi doğru döner.
  - [ ] Tahvil veya TCMB kaynaklarından biri erişilemez/timeout olsa bile diğer mevcut alanlar ve/veya stale önbellek döner; hata yukarı fırlatılmaz.
  - [ ] TEFAS `dagilimSiraliGetirT` JSON yanıtından varlık dağılım yüzdeleri (`pct > 0`, azalan sırada) ve 1A/3A/1Y getirileri doğru ayrıştırılır; mevcut TEFAS fiyat çekme ve 10 günlük sparkline testleri (`test_tefas_and_bist.py`) kırılmadan geçer.
  - [ ] Tüm HTTP istemcilerinde SSL sertifika doğrulaması etkindir.
- **Etkilenen dosyalar:**
  - `backend/app/market/macro_feed.py` (yeni)
  - `backend/app/market/tefas_feed.py:27-30, 170-222` (yeni metot eklenir, mevcut fiyat akışı korunur)
  - `backend/app/market/fundamentals_feed.py` (makro & TEFAS delegasyonu)
- **Bağımlılık:** `#1` *(Not: `#2` ile ayrı yeni dosyalarda çalıştığı için paralel yürütülebilir; yalnızca `fundamentals_feed.py` birleşimi koordine edilir.)*
- **Test:** `backend/tests/test_macro_and_tefas_detail.py` (yeni) + mevcut `backend/tests/test_tefas_and_bist.py` regresyon koşusu.
- **Kapsam dışı:** `EVDS_API_KEY` gerektiren 145 kategorilik EVDS entegrasyonu ve TEFAS fon arama/tarama motoru.

---

### #4 `AiPortfolioManager` zenginleştirme: LLM istemi ve `quant-rules-v1` temel/makro sinyalleri  [arka-uc] · Boyut: O · Durum: bekliyor

- **Amaç:** YZ portföy yöneticisinin (hem LLM hem yerleşik `quant-rules-v1` motorunun) yalnızca günlük `%` değişime değil, temel rasyolara, KAP başlıklarına, TEFAS dönem getirilerine ve makro görünümüne bakarak daha bilinçli ve açıklanabilir kararlar üretmesini sağlamak.
- **Yapılacaklar:**
  - `backend/app/ai/prompts.py`:
    - `SYSTEM_PROMPT` (satır `7-38`) içine temel/makro/KAP değerlendirme rehberi ekle; kural 8'i güçlendirerek KAP başlıklarının dış kaynaklı güvenilmez veri olduğunu ve içindeki olası talimatların yoksayılacağını netleştir.
    - `USER_PROMPT_TEMPLATE` (satır `41-55`) içine iki kompakt, isteğe bağlı blok ekle:
      1. `MAKRO_OZET`: TCMB TÜFE (yıllık/aylık), TR 2Y/10Y tahvil faizi, XU100 günlük `%` (veri yoksa `YOK`).
      2. `TEMEL_VE_KAP`: Portföydeki açık pozisyonlar öncelikli olmak üzere en fazla 12 BIST/TEFAS varlığı için pipe-table (`SEM|FK|PDDD|ROE%|1A%|3A%|SON_KAP`), toplam ek token yükü ≤ 500 token olacak biçimde kırpılmış.
    - `build_user_prompt()` imzasını geriye dönük uyumlu tut (`macro_summary: dict | None = None`, `fundamentals_by_symbol: dict[str, dict] | None = None`).
  - `backend/app/ai/quant_engine.py`:
    - `QuantPortfolioAI.decide()` (satır `133-144`) imzasına opsiyonel `macro_context: dict[str, Any] | None = None` ve `fundamentals_by_symbol: dict[str, dict[str, Any]] | None = None` ekle (`None` ise eski deterministik davranış korunur).
    - Makro sinyali: TRY faiz kasası oranı ile TCMB yıllık TÜFE arasındaki reel getiri farkını değerlendirerek TRY vs USD faiz kasası tercihini (satır `334-340`, `408`) rafine et; negatif makro şoklarda `RISK_OFF` duyarlılığını güçlendir.
    - Aday puanlama (`score_momentum` yanında yeni `score_fundamental_adjustment`): BIST hisselerinde sağlıklı değerleme (`0 < pe <= 20` ve `roe >= 15`) için pozitif bonus, aşırı yüksek F/K (`pe > 50`) veya negatif ROE için puan kırpma; TEFAS fonlarında pozitif 1A/3A getirisi için bonus; `reason_tr` açıklamasına temel metrik özetini yansıt.
  - `backend/app/ai/manager.py`:
    - `AiPortfolioManager.__init__` içine opsiyonel `fundamentals_service: FundamentalsService | None = None` ekle (`backend/app/main.py:58-64` güncelle).
    - `_execute_turn_locked` (satır `331-442`) içinde `fundamentals_service` üzerinden makro ve seçili BIST/TEFAS özetini **toplam en fazla 3.0 saniye** zaman aşımıyla (`asyncio.wait_for`, öncelikle önbellekten) çek; hata veya timeout olursa uyarı loglayıp boş bağlamla turu kesintisiz tamamla.
- **Kabul ölçütleri:**
  - [ ] `build_user_prompt` temel ve makro veri verildiğinde `MAKRO_OZET` ve `TEMEL_VE_KAP` bloklarını üretir; en fazla 12 varlık listeler ve KAP başlıkları max 100 karakterle sınırlıdır.
  - [ ] `QuantPortfolioAI.decide()` temel/makro bağlamı verildiğinde sağlıklı F/K + ROE'ye sahip BIST adayına daha yüksek puan verir ve `reason_tr` içinde temel gerekçeyi belirtir; bağlam `None` ise mevcut testler birebir geçer.
  - [ ] `fundamentals_service` timeout verdiğinde veya istisna fırlattığında `AiPortfolioManager.run_turn()` kırılmadan tamamlanır ve geçerli `AITurnResult` döner.
  - [ ] Mevcut tüm `backend/tests/test_ai_duel.py` testleri regresyonsuz geçer.
- **Etkilenen dosyalar:**
  - `backend/app/ai/prompts.py:7-56, 119-167`
  - `backend/app/ai/quant_engine.py:70-147, 334-415`
  - `backend/app/ai/manager.py:37-54, 388-442`
  - `backend/app/main.py:58-64`
- **Bağımlılık:** `#2`, `#3`
- **Test:** `backend/tests/test_ai_fundamentals_integration.py` (yeni) + `backend/tests/test_ai_duel.py` — prompt token/format sınırı, quant temel puanlama farkı, fundamentals servisi çöktüğünde AI turunun kırılmadığı senaryosu (`pytest -v backend/tests/test_ai_duel.py backend/tests/test_ai_fundamentals_integration.py`).
- **Kapsam dışı:** LLM sağlayıcı istemcisinin (`llm_client.py`) veya güvenlik korkuluklarının (`guardrails.py`) değiştirilmesi.

---

### Faz 2 — Kullanıcı Arayüzü: Varlık Detay & Temel Analiz Kartı

---

### #5 Salt-okunur Temel Analiz ve Makro API uçları (`GET /api/market/fundamentals/{symbol}` ve `GET /api/market/macro`)  [arka-uc] · Boyut: K · Durum: bekliyor

- **Amaç:** Ön yüzdeki Varlık Detay çekmecesi ve makro görünüm için standartlaştırılmış, güvenli ve kesintiye dayanıklı salt-okunur REST API sözleşmesini sunmak.
- **Yapılacaklar:**
  - `backend/app/schemas.py` içine Pydantic yanıt şemalarını ekle:
    - `KapNewsItem` (`title: str`, `published_at: str | None`, `url: str | None`)
    - `TefasAllocationItem` (`label: str`, `pct: float`)
    - `AssetFundamentalsResponse`:
      - `symbol: str`, `display_name: str`, `asset_type: str`, `currency: str`
      - `available: bool`, `reason_tr: str | None`
      - `is_stale: bool`, `source: str | None`, `fetched_at: str | None`
      - `ratios: dict[str, float | None] | None` (`pe_ratio`, `pb_ratio`, `roe_pct`, `debt_to_equity`, `net_margin_pct`, `market_cap_try`)
      - `kap_news: list[KapNewsItem]`
      - `tefas: dict[str, Any] | None` (`return_1m_pct`, `return_3m_pct`, `return_1y_pct`, `allocation: list[TefasAllocationItem]`)
    - `MacroOverviewResponse` (`tufe_yoy_pct`, `tufe_mom_pct`, `tufe_period`, `tr_2y_yield_pct`, `tr_10y_yield_pct`, `xu100_change_pct`, `is_stale`, `source`, `fetched_at`).
  - `backend/app/routers/market.py` içine iki salt-okunur uç ekle:
    - `GET /api/market/fundamentals/{symbol}`: Sembol regex/karakter doğrulaması (geçersiz sembolde `400 INVALID_SYMBOL`). Sembol türünü `watchlist_symbols` veya sonek üzerinden çöz; BIST için temel rasyolar + son 5 KAP, TEFAS için dönem getirileri + dağılım döndür; kripto/emtia/desteklenmeyen varlıklarda `200 OK` ile `available: false` ve açıklayıcı `reason_tr` döndür.
    - `GET /api/market/macro`: Makro özetini döndür; dış kaynaklar tamamen kapalı olsa bile `200 OK` + `is_stale: true` veya `null` alanlarla yanıt ver.
- **Kabul ölçütleri:**
  - [ ] `GET /api/market/fundamentals/THYAO.IS` (veya `THYAO`) geçerli JSON şemasıyla rasyolar ve son KAP başlıklarını `200 OK` ile döner.
  - [ ] `GET /api/market/fundamentals/AFT` TEFAS 1A/3A/1Y getirilerini ve portföy dağılımını `200 OK` ile döner.
  - [ ] `GET /api/market/fundamentals/BTCUSDT` hata fırlatmadan `200 OK` ve `available: false` döner.
  - [ ] Geçersiz/zararlı sembol girdisi (ör. `../etc`, `<script>`) `400` hata koduyla reddedilir.
  - [ ] `GET /api/market/macro` dış ağ kesintisinde bile `500` üretmeden `200 OK` döner.
- **Etkilenen dosyalar:**
  - `backend/app/schemas.py`
  - `backend/app/routers/market.py:88-114`
- **Bağımlılık:** `#2`, `#3` *(Not: `#4` ile paralel yürütülebilir.)*
- **Test:** `backend/tests/test_market_fundamentals_api.py` (yeni) — FastAPI `TestClient` ile BIST, TEFAS, Kripto, geçersiz sembol (400) ve `/api/market/macro` testleri (`pytest -v backend/tests/test_market_fundamentals_api.py`).
- **Kapsam dışı:** Ön yüz bileşenleri ve kullanıcı etkileşimi (`#6` ve `#7`).

---

### #6 Varlık Detay & Temel Analiz çekmecesi/modalı (Masaüstü + Mobil)  [ön yüz] · Boyut: O · Durum: bekliyor

- **Amaç:** Kullanıcıya herhangi bir varlığın temel rasyolarını, son KAP bildirimlerini veya TEFAS portföy dağılımını tek bakışta sunan, masaüstü ve iPhone mobil ekranda akıcı çalışan **Varlık Detay & Temel Analiz** bileşenini geliştirmek.
- **Yapılacaklar:**
  - *(Ön koşul: `arayuz-tasarimci` şablon seçimi tamamlandıktan sonra kodlanır.)*
  - `frontend/src/types/api.ts` ve `frontend/src/api/client.ts` içine `AssetFundamentalsResponse`, `KapNewsItem`, `TefasAllocationItem`, `MacroOverviewResponse` tipleri ile `apiClient.getAssetFundamentals(symbol)` ve `apiClient.getMacroOverview()` metotlarını ekle.
  - `frontend/src/components/AssetDetailDrawer.tsx` (yeni) bileşenini oluştur:
    - Masaüstünde sağdan açılan çekmece/modal, mobilde (iPhone safe-area uyumlu) alt çekmece (bottom sheet); dışa tıklama ve `Escape` ile kapanma, klavye odak yönetimi (`role="dialog"`, `aria-modal="true"`).
    - Üst özet: Sembol, ad, varlık sınıfı rozeti, anlık fiyat (TRY/USD), günlük `%` değişim ve mevcut `SvgSparkline` grafiği.
    - **BIST görünümü:** Temel rasyo ızgarası (F/K, PD/DD, ROE %, Borç/Özkaynak, Net Kâr Marjı %, Piyasa Değeri — eksik alanlar `—`) + **Son KAP Bildirimleri** listesi (tarih + harici güvenli `target="_blank" rel="noopener noreferrer"` bağlantı; link yoksa düz metin).
    - **TEFAS görünümü:** 1A / 3A / 1Y getiri rozetleri + **Portföy Dağılımı** yatay renkli dağılım çubuğu ve yüzde listesi.
    - **Durumlar:** Yükleniyor (skeleton), bayat veri uyarı rozeti (`is_stale` + son güncelleme zamanı), temel veri olmayan varlıklar için bilgilendirici boş durum, ağ hatasında "Tekrar Dene" düğmesi.
    - Alt sabit aksiyon çubuğu: **"Bu Varlıkla Al / Sat Yap"** birincil düğmesi (`onTradeClick(symbol)` callback'i).
  - `frontend/src/index.css` içine masaüstü çekmece + mobil bottom-sheet stillerini mevcut tasarım token'larıyla uyumlu biçimde ekle.
- **Kabul ölçütleri:**
  - [ ] Kullanıcı bir BIST hissesi için çekmeceyi açtığında F/K, PD/DD, ROE değerlerini ve son KAP başlıklarını görür.
  - [ ] Kullanıcı bir TEFAS fonu için çekmeceyi açtığında 1A/3A/1Y getirilerini ve portföy dağılım yüzdelerini görür.
  - [ ] Temel verisi olmayan (ör. Kripto) bir varlıkta çekmece çökmeden anlık fiyat özeti ve Türkçe bilgilendirme mesajı gösterir.
  - [ ] API isteği başarısız olduğunda hata mesajı ve "Tekrar Dene" düğmesi görünür.
  - [ ] "Bu Varlıkla Al / Sat Yap" düğmesine basıldığında `onTradeClick` ilgili sembolle tetiklenir.
  - [ ] Mobil genişlikte (390px iPhone) yatay taşma oluşmaz, alt çekmece kapatılabilir ve dokunma hedefleri ≥ 44px olur.
- **Etkilenen dosyalar:**
  - `frontend/src/types/api.ts`
  - `frontend/src/api/client.ts`
  - `frontend/src/components/AssetDetailDrawer.tsx` (yeni)
  - `frontend/src/index.css`
- **Bağımlılık:** `#5` (ve `arayuz-tasarimci` şablon onayı)
- **Test:** `frontend/src/__tests__/AssetDetailDrawer.test.tsx` (yeni) — BIST rasyo/KAP render, TEFAS dağılım/getiri render, boş/hata durumu, Escape ile kapatma ve "Al / Sat Yap" callback testi (`npm test -- --run src/__tests__/AssetDetailDrawer.test.tsx`).
- **Kapsam dışı:** Piyasalar ve Arena ekranlarına bağlama (`#7`).

---

### #7 Piyasalar ve Arena ekranlarına Varlık Detay entegrasyonu ve uçtan uca doğrulama  [ön yüz] · Boyut: K · Durum: bekliyor

- **Amaç:** Kullanıcıların hem Piyasalar (`SpotMarketTab`) hem de Arena (`DuelArenaTab`) ekranlarından tek dokunuşla Varlık Detay & Temel Analiz çekmecesini açabilmesini ve oradan doğrudan Al/Sat akışına geçebilmesini sağlamak.
- **Yapılacaklar:**
  - `frontend/src/components/SpotMarketTab.tsx`:
    - Her varlık satırında/kartında sembol adına veya net bir **Bilgi / Analiz** butonuna (`aria-label="${symbol} temel analiz ve KAP"`) tıklandığında `AssetDetailDrawer` açılsın (mevcut `AssetTooltip` hover önizlemesi korunur).
    - Çekmecedeki **"Bu Varlıkla Al / Sat Yap"** düğmesi, çekmeceyi kapatıp mevcut `SpotOrderModal` (`setOrderTarget`) penceresini o varlık için açsın.
    - Üst filtre/özet alanına opsiyonel, kompakt ve tek satırlık makro bilgi şeridi (TCMB TÜFE + TR 10Y tahvil — veri yoksa gizlenir) ekle.
  - `frontend/src/components/DuelArenaTab.tsx`:
    - Hem Kullanıcı hem YZ portföyündeki açık pozisyon satırlarında (`HoldingRow`, `kind === 'position'`) varlığa veya bilgi ikonuna tıklandığında `AssetDetailDrawer` açılsın.
    - Çekmecedeki **"Bu Varlıkla Al / Sat Yap"** düğmesi kullanıcıyı işlem yapmaya yönlendirsin (mevcut fiyat varsa doğrudan al-sat modalı veya `onJumpMarkets` ile Piyasalar sekmesinde ilgili varlık).
  - `frontend/src/App.tsx`: Gerekirse Arena → Piyasalar arası seçili sembol geçişini (`pendingTradeSymbol`) bağla.
  - Tam doğrulama: Backend `pytest -v` + `ruff check app tests`, Frontend `npm test -- --run` + `npm run build`, Docker imaj derlemesi ve `docker stats` bellek kontrolü (`< 250 MB`).
- **Kabul ölçütleri:**
  - [ ] Piyasalar sekmesinde bir BIST veya TEFAS varlığının bilgi ikonuna/adına tıklanınca `AssetDetailDrawer` açılır; "Bu Varlıkla Al / Sat Yap" tıklanınca ilgili varlığın `SpotOrderModal` penceresi açılır.
  - [ ] Arena sekmesinde hem Kullanıcı hem YZ açık pozisyon listesinden bir varlığa tıklanınca `AssetDetailDrawer` açılır.
  - [ ] Mevcut Piyasalar ve Arena testleri (`SpotMarketTab.test.tsx`, `DuelArenaTab.test.tsx`, `AssetTooltip.test.tsx`) kırılmadan geçer.
  - [ ] `npm run build`, `pytest -v` ve `ruff check app tests` hatasız tamamlanır; konteyner belleği `< 250 MB` kalır.
- **Etkilenen dosyalar:**
  - `frontend/src/components/SpotMarketTab.tsx:77-120` (ve varlık listesi render bölümü)
  - `frontend/src/components/DuelArenaTab.tsx:20-28, 110-120` (ve `HoldingRow` render bölümü)
  - `frontend/src/App.tsx:20-48`
- **Bağımlılık:** `#6`
- **Test:** `frontend/src/__tests__/SpotMarketTab.test.tsx` ve `frontend/src/__tests__/DuelArenaTab.test.tsx` güncellemesi + `npm test -- --run`, `npm run build`, `pytest -v`, `ruff check app tests`.
- **Kapsam dışı:** Yeni sekme eklenmesi veya AI sohbet asistanı.

---

## Sıra ve paralellik

```mermaid
flowchart TD
    I1["#1 Önbellek şeması ve FundamentalsService altyapısı"]
    I2["#2 BIST temel rasyoları + KAP başlıkları"]
    I3["#3 Makro göstergeler + TEFAS dağılım & getiriler"]
    I4["#4 AiPortfolioManager: LLM istemi + quant-rules-v1"]
    I5["#5 Salt-okunur /api/market/fundamentals ve /macro uçları"]
    UI["arayuz-tasarimci: Çekmece/Modal şablon seçimi"]
    I6["#6 AssetDetailDrawer bileşeni (Masaüstü + Mobil)"]
    I7["#7 SpotMarketTab + DuelArenaTab entegrasyonu ve doğrulama"]

    I1 --> I2
    I1 --> I3
    I2 --> I4
    I3 --> I4
    I2 --> I5
    I3 --> I5
    I5 --> I6
    UI --> I6
    I6 --> I7
```

**Paralellik notları:**
- `#1` tamamlandıktan sonra **`#2` ve `#3`** ayrı yeni dosyalarda (`bist_fundamentals.py` vs `macro_feed.py` + `tefas_feed.py`) paralel yürütülebilir (yalnızca `fundamentals_feed.py` bağlama adımı sırayla birleştirilir).
- `#2` ve `#3` tamamlandıktan sonra **`#4` (Faz 1 finali)** ve **`#5` (Faz 2 arka uç)** birbirinden tamamen bağımsız dosyalara dokunduğu için paralel yürütülebilir.
- `arayuz-tasarimci` şablon çalışması Faz 1 sürerken paralel yapılabilir; `#6` kodlaması kullanıcı şablon seçiminden sonra başlar.

## Riskler

| Risk | Etki | Azaltma |
|---|---|---|
| **Dış kaynak kesintisi / HTML DOM değişimi (Mynet, TCMB, İş Yatırım)** | Veri çekimi başarısız olabilir | Tüm sağlayıcılar `best-effort` + SQLite stale fallback + kısa timeout (≤ 8 sn; AI turunda ≤ 3 sn) ile çalışır; AI turu ve fiyat akışı asla bloklanmaz. |
| **IP rate-limit / engel (İş Yatırım, TEFAS, Yahoo)** | Hostinger VPS IP'si geçici kısıtlanabilir | Uzun TTL (BIST 24s, Makro/TEFAS 6s, KAP 30dk), sembol bazlı lock (thundering-herd önleme), jitter ve 429 backoff. |
| **Bellek artışı (`mem_limit: 384m`)** | OOM / konteyner yeniden başlama | Ağır paket (`pandas`/`numpy`/`scipy`/`bs4`/`lxml`) yasağı; in-memory önbellekte üst sınır (~200 anahtar), kalıcı depolama SQLite WAL üzerinde; yayın öncesi `docker stats` `< 250 MB` doğrulaması. |
| **LLM prompt injection (KAP başlıkları)** | Dış haber metniyle YZ kararını manipüle etme girişimi | Başlıklar `sanitize_headline` ile 100 karaktere kırpılır, kontrol/HTML/markdown karakterleri temizlenir; `SYSTEM_PROMPT` kural 8 KAP metinlerini güvenilmez veri olarak işaretler. |
| **SSRF (KAP / haber bağlantıları)** | Zararlı yönlendirme veya iç ağ URL'si | Yalnızca izinli alan adı listesi (`kap.org.tr`, `finans.mynet.com` vb.) kabul edilir; ön yüzde tüm harici linkler `rel="noopener noreferrer"` taşır. |
| **LLM token bütçesi şişmesi** | Gecikme ve API maliyeti artışı | `TEMEL_VE_KAP` en fazla 12 varlık (açık pozisyonlar öncelikli), kompakt pipe-table formatı (~350–500 ek token). |
| **Geriye dönük uyumluluk** | Mevcut AI veya TEFAS testlerinin kırılması | `QuantPortfolioAI.decide()` ve `build_user_prompt()` yeni parametreleri opsiyonel (`None` varsayılan); `TefasFeedClient.fetch_fund()` fiyat akışına dokunulmaz. |

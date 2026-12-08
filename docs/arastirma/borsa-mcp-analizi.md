# Araştırma Raporu: `borsa-mcp` ve AI-PortFöy (`QuantPaperTerminal`) Entegrasyon Analizi

- **Tarih:** 2026-12-08
- **Hedef Proje:** `QuantPaperTerminal` (AI-PortFöy — `https://portfoy.appcook.store`)
- **İncelenen Ana Depo:** [`saidsurucu/borsa-mcp`](https://github.com/saidsurucu/borsa-mcp) (Commit: `e3b45b22dafa703135afa84a1dc92973603a56f1`)
- **İlişkili Çekirdek Kütüphane:** [`saidsurucu/borsapy`](https://github.com/saidsurucu/borsapy) (Apache-2.0)

---

## 1. Soru ve Kısıtlar

**Soru:** GitHub'daki `borsa-mcp` reposu hangi yetenekleri, veri kaynaklarını, bağımlılıkları ve lisansı sunuyor? **AI-PortFöy (`QuantPaperTerminal`)** yazılımında nerelerde, nasıl kullanılabilir?

**Proje Kısıtları (`CLAUDE.md` ve `backend/requirements.txt`):**
- **Tek Konteyner Mimarisi:** `python:3.12-slim` + `uvicorn --workers 1` + SPA statik sunumu (ayrı servis/konteyner eklenmemesi tercih edilir).
- **Sıkı Bellek Limiti:** `mem_limit: 384m`, `cpus: 1.0`, hedef RSS `< 250 MB` (mevcut ~100–140 MB).
- **Paket Disiplini:** `pandas`, `numpy`, `scipy`, `numba` gibi ağır kütüphaneler **eklenmez**. Mevcut bağımlılıklar yalnızca 8 hafif pakettir: `fastapi`, `uvicorn[standard]`, `websockets`, `httpx`, `curl-cffi`, `aiosqlite`, `orjson`, `pydantic-settings`.
- **Simülasyon Kapsamı:** Gerçek borsa API anahtarı veya gerçek para işlemi yoktur; çoklu varlık sanal portföy ve "Sen vs YZ" (`AiPortfolioManager`) terminali.

---

## 2. Repo Özeti, Sağlık ve Aday Karşılaştırması

### `saidsurucu/borsa-mcp` Özeti
| Özellik | Değer |
|---|---|
| **Tam URL** | `https://github.com/saidsurucu/borsa-mcp` |
| **Geliştirici** | Said Sürücü (`@saidsurucu`) |
| **Lisans** | **MIT License** (kod kopyalanabilir/uyarlanabilir; kaynak ve telif bildirimi korunmalı) |
| **Sağlık & Topluluk** | **718 yıldız**, 83 fork, 4 açık issue, arşivlenmemiş, aktif PR kabulü (son push: `2026-09-24`, `e3b45b22`) |
| **Mimari** | Python `>=3.11`, **FastMCP (`>=4.0.3`)** ASGI sunucusu (`uvicorn app:app`), `unified_mcp_server.py` + `providers/` + `models/` |
| **Test & Kalite** | `tests/` altında 30+ pytest dosyası (SSRF koruması `test_news_url_ssrf.py`, hata sözleşmesi, retry, PE fallback, response shaper, canlı/mock ayrımı) |
| **Uzak (Remote) Sunucu** | `https://borsa.surucu.dev/mcp` (üçüncü parti sponsorlu barındırma — üretim bağımlılığı olarak SLA garantisi yok) |
| **Bellek Ayak İzi** | `fly.toml` üzerinde **`memory = '1gb'`** ayrılmış; `Dockerfile`'da `gcc`/`g++` derleme araçları kuruluyor |

### Kritik Bağımlılık İncelemesi (`pyproject.toml`)
`borsa-mcp` doğrudan AI-PortFöy konteynerine kurulamayacak kadar **ağır bağımlılıklar** taşır:
- `pandas>=2.0.0` (+ `numpy`) → **`CLAUDE.md` ile doğrudan yasaklı.**
- `yfinance>=1.5.1` + `yfscreen>=0.1.1` → `pandas`/`numpy` bağımlı.
- `borsapy>=0.11.0` → Türk piyasaları için aynı geliştiricinin kütüphanesi (Apache-2.0), ancak `pandas` DataFrame döndürür.
- `pdfplumber>=0.11.0`, `openpyxl>=3.1.5`, `markitdown>=0.1.1`, `lxml>=5.2.0`, `beautifulsoup4>=4.12.3` → PDF/Excel/HTML ayrıştırma yığını (bellek ve imaj boyutunu ciddi büyütür).
- `fastmcp>=4.0.3`, `pydantic>=2.7.0`, `httpx>=0.27.0`, `requests>=2.31.0`.

> **Not (Güvenlik & Kalite):** Kod incelemesinde `providers/tefas_provider.py` satır 26'da `self.session.verify = False` (SSL doğrulaması kapalı) görülmüştür. Kendi kodumuza uyarlama yapılırken SSL doğrulaması kesinlikle kapatılmamalıdır. Öte yandan `test_news_url_ssrf.py` ile haber detay çekiminde SSRF koruması ve `ruff` kurallarında (`B904`, `B012`) sessiz hata yutmayı engelleyen disiplinli bir yaklaşım vardır.

### Ekosistem Adayları Tablosu
| Ad | Bağlantı | Lisans | Yıldız / Son Güncelleme | Güçlü Yanı | Zayıf Yanı |
|---|---|---|---|---|---|
| **saidsurucu/borsa-mcp** | [GitHub](https://github.com/saidsurucu/borsa-mcp) | MIT | 718 / 2026-09-24 | 23 birleşik araç, BIST+US+TEFAS+KAP+TCMB+EVDS, güçlü test paketi, temiz provider ayrımı | `pandas`, `yfinance`, `pdfplumber`, `borsapy` ile ağır (1 GB RAM); tek konteyner 384m sınırına sığmaz |
| **saidsurucu/borsapy** | [GitHub](https://github.com/saidsurucu/borsapy) | Apache-2.0 | 765 / 2026-12-06 | `borsa-mcp`'nin BIST/TEFAS/FX/EVDS çekirdeği; aktif bakım | `pandas` DataFrame tabanlı; AI-PortFöy paket yasağına takılır |
| **hasancagrigungor/kapmcp** | [GitHub](https://github.com/hasancagrigungor/kapmcp) | MIT | 0 / 2026-09-21 | Sadece BIST/KAP odaklı daha küçük kapsam | Topluluk ve bakım kanıtı yok |
| **ISTFIN/istfin-mcp** | [GitHub](https://github.com/ISTFIN/istfin-mcp) | Yok (Lisanssız) | 1 / 2026-12-01 | Lisanslı BIST verisi iddiası | Lisans dosyası yok (kod kopyalanamaz), ticari/kapalı veri bağımlılığı |

---

## 3. Sunduğu Yetenekler (23 Birleşik Araç & Veri Kaynakları)

> **Kod Doğrulama Notu:** `README.md` içinde yer yer "26" ve "28 araç" ifadeleri geçse de `unified_mcp_server.py` incelendiğinde fiilen **23 birleşik MCP aracı** tanımlıdır (`pyproject.toml` açıklaması olan "23 consolidated tools" ile örtüşür).

| Kategori | MCP Araçları | Veri Kaynakları | AI-PortFöy'de Şu An Var mı? |
|---|---|---|---|
| **Hisse Temel & Profil (BIST + US)** | `search_symbol`, `get_profile`, `get_quote`, `get_financial_statements`, `get_financial_ratios`, `get_corporate_actions`, `get_analyst_data`, `get_earnings`, `get_sector_comparison` | İş Yatırım `MaliTablo` JSON API (`XI_29` sanayi + `UFRS` banka), Yahoo Finance, `borsapy`, KAP (katılım finans uygunluğu) | **YOK** (AI-PortFöy sadece fiyat, günlük % değişim ve 1g sparkline çekiyor) |
| **KAP Haberleri** | `get_news` (liste + `news_id` detay) | Mynet Finans `div.card.kap` + KAP linkleri | **YOK** |
| **Teknik Analiz & Tarama** | `get_historical_data`, `get_technical_analysis` (RSI, MACD, Bollinger, Pivot), `screen_securities`, `scan_stocks`, `compare_assets` | `borsapy` (İş Yatırım tarayıcı), `yfscreen`, Yahoo Finance | **Kısmen** (kripto 15dk quant motoru var; BIST/US çoklu dönem RSI/MACD/tarayıcı yok) |
| **TEFAS Fonları** | `get_fund_data`, `screen_funds` (getiri, portföy dağılımı `dagilimSiraliGetirT`, risk değeri, yatırımcı sayısı, fon büyüklüğü) | Takasbank Excel, TEFAS JSON API (`borsapy`) | **Kısmen** (bizde yalnızca tekil fon fiyatı ve 10 günlük sparkline var; fon dağılımı, 1A/3A/1Y getiri, fon arama/tarama YOK) |
| **Makro & Tahvil & Takvim** | `get_bond_yields` (TR 2Y/5Y/10Y), `get_macro_data` (TCMB TÜFE/ÜFE + FRED CPI), `get_evds_data` (TCMB EVDS 145 kategori, politika faizi vb.), `get_economic_calendar` (TR/US/EU) | TCMB web/EVDS, `doviz.com`, FRED | **YOK** (AI-PortFöy'de USD/TRY faiz kasası oranları sabit/manuel; canlı TCMB faizi, tahvil, enflasyon ve ekonomik takvim yok) |
| **Kripto & Döviz/Emtia** | `get_crypto_market` (BtcTurk + Coinbase), `get_index_data` (XU100, XBANK, ^GSPC), `get_fx_data` (65 kur, altın, petrol) | BtcTurk v2, Coinbase, `doviz.com`, Yahoo | **Var** (Binance WS + Yahoo `GC=F`, `USDTRY=X` bizde çok daha hızlı ve canlı) |

### AI-PortFöy'de Olmayan En Değerli 5 Veri Grubu
1. **BIST Temel Veriler & Mali Tablolar (İş Yatırım `MaliTablo` API):** F/K, PD/DD, ROE, borç/özkaynak, net kâr büyümesi — üstelik `isyatirim_provider.py` **tamamen saf `httpx`** ile yazılmıştır (`pandas` gerektirmez!).
2. **KAP Bildirimleri:** BIST hisselerinde bedelsiz, temettü, bilanço, ihale, devre kesici haberleri (`AiPortfolioManager`'ın kör olduğu en büyük alan).
3. **TEFAS Zengin Fon Verisi:** 1A/3A/1Y getiriler, risk skoru (1–7), fon büyüklüğü ve varlık dağılımı (`dagilimSiraliGetirT` JSON ucu).
4. **Makro Göstergeler (TR Tahvil 2Y/5Y/10Y, TCMB Enflasyon TÜFE/ÜFE, Ekonomik Takvim):** Özellikle AI'ın "Altın mı, TRY Faiz Kasası mı, BIST mi?" kararında (`RISK_ON / RISK_OFF` rejim tespiti) kritik sinyal.
5. **BIST/US Endeks Kıyaslaması (`XU100`, `^GSPC`):** Portföy performansını yalnızca nakde göre değil, BIST100 ve S&P500 benchmark'ına göre ölçme.

---

## 4. AI-PortFöy ile Karşılaştırma ve Kısıt Uyumu

### Mevcut Veri Akışı ile Örtüşme & Tamamlayıcılık
- **Binance WebSocket (`binance_ws.py`):** Milisaniyelik canlı kripto akışı. `borsa-mcp`'nin REST tabanlı BtcTurk/Coinbase aracına göre çok üstün → **değiştirilmez.**
- **Yahoo Feed (`yahoo_feed.py`):** `curl_cffi` (Chrome TLS taklidi) + `httpx` fallback + 90 sn TTL + SQLite fallback ile BIST/US/Emtia/Kur çekiyor. `borsa-mcp` fiyat çekimi için ağır `yfinance`/`borsapy` kullanıyor → **fiyat akışında mevcut `yahoo_feed.py` korunmalı**, ancak BIST için Yahoo'nun 429/eksik kaldığı durumlarda hafif bir yedek kaynak yararlı olabilir.
- **TEFAS Feed (`tefas_feed.py`):** Zaten `curl_cffi` ile doğrudan resmi `https://www.tefas.gov.tr/api/funds/fonGnlBlgSiraliGetir` JSON ucunu çağırıyor. `borsa-mcp`'nin kullandığı `dagilimSiraliGetirT` (varlık dağılımı) ve fon bilgi/getiri uçları aynı hafif mimariye (`curl_cffi`/`httpx`) kolayca eklenebilir.
- **YZ Portföy Yöneticisi (`backend/app/ai/manager.py` ve `prompts.py`):** Şu an LLM'e gönderilen `PIYASA_TABLOSU` yalnızca 7 sütundan oluşuyor: `SEM|SINIF|PARA|FIYAT|USD|GUN%|DURUM`. LLM'in elinde **ne F/K, ne PD/DD, ne KAP haberi, ne TCMB enflasyon/tahvil faizi, ne de TEFAS 1 aylık getirisi** var. Yani YZ şu an neredeyse tamamen günlük fiyat değişimine (`GUN%`) ve hedef sınıf bantlarına bakarak karar veriyor.

### `CLAUDE.md` Kısıtlarıyla Uyumluluk Riski
| Kısıt | `borsa-mcp` Doğrudan Kurulum | Uzak MCP (`borsa.surucu.dev`) | Saf Python Uyarlama (`httpx`/`curl_cffi`) |
|---|---|---|---|
| `mem_limit: 384m` | **BAŞARISIZ** (`pandas`+`yfinance`+`pdfplumber`+`fastmcp` tek başına 250–500 MB+ ekler, OOM kesin) | **UYUMLU** (sıfır RAM yükü, sadece HTTP istemci) | **UYUMLU** (~5–15 MB ek önbellek) |
| `pandas/numpy` yasağı | **İHLAL** | **UYUMLU** | **UYUMLU** |
| Tek konteyner kuralı | Ayrı konteyner gerektirir (**İHLAL** + Hostinger VPS RAM baskısı) | Harici 3. parti sunucuya bağımlılık (SLA/kesinti riski) | **UYUMLU** |
| Gecikme & Kararlılık | Lokal ama ağır | Dış ağ + rate-limit + kapanma riski | Kontrol bizde, SQLite + TTL önbellek |

---

## 5. İyi Uygulamalar (Alandan Çıkarılan Kalıplar)

1. **Veri Kaynağı Soyutlaması ve Çoklu Fallback:** BIST mali tablolarında İş Yatırım (`XI_29` sanayi → `UFRS` banka) öncelikli, başarısızsa Yahoo Finance yedeği (`borsa-mcp`'deki `isyatirim_provider.py` deseni).
2. **Token ve Yanıt Sıkıştırma:** LLM'e ham bilanço/haber yığmak yerine kompakt özet/tablo üretmek (`borsa-mcp`'deki `response_shaper.py` ve `compact_json_optimizer.py` kalıbı; bizim `prompts.py`'deki pipe-table formatıyla tam uyumlu).
3. **SSRF ve Girdi Doğrulama:** Dış haber/KAP bağlantıları çekilirken izinli alan adı listesi (allowlist) kullanmak (`test_news_url_ssrf.py` kalıbı).
4. **Prompt Injection Koruması:** Dış kaynaklı KAP haber başlıkları/metinleri LLM prompt'una girerken açıkça "güvenilmez veri" sınırına almak (`prompts.py` kural 8 zaten bunu öngörüyor; haber eklendiğinde metin uzunluğu kırpılmalı ve kontrol karakterleri temizlenmelidir).
5. **Uzun TTL + SQLite Önbellek:** Temel finansallar (çeyreklik, 24 saat TTL), makro veriler (6–24 saat TTL), KAP başlıkları (15–30 dk TTL) ile dış sitelere yük bindirmemek.

---

## 6. AI-PortFöy'de Somut Kullanım Senaryoları (Öncelik Sıralı)

### Öncelik 1 (En Yüksek Değer / En Düşük Maliyet): `AiPortfolioManager` Karar Zenginleştirme
- **Ne değişir:** `prompts.py` içindeki `USER_PROMPT_TEMPLATE` bölümüne 2 kompakt blok eklenir:
  1. `MAKRO_OZET`: TCMB son TÜFE (yıllık/aylık), TR 2Y/10Y tahvil faizi, XU100 günlük %.
  2. `TEMEL_VE_KAP` (yalnızca portföydeki + izleme listesindeki ilk 10–15 BIST/TEFAS varlığı için): `F/K`, `PD/DD`, `ROE%`, TEFAS `1A/3A%` ve son 48 saatteki önemli KAP başlıkları (max 1 satır/hisse).
- **Etki:** YZ portföy yöneticisi "günlük % değişim tahmini" seviyesinden çıkıp gerçek temel + makro + haber bağlamıyla karar verir; `summary_tr` ve `reason_tr` açıklamaları kullanıcı için çok daha ikna edici ve eğitici olur.

### Öncelik 2 (Yüksek Kullanıcı Değeri): Varlık Detay Kartı — "Temel Analiz & KAP" Sekmesi
- **Ne değişir:** Kullanıcı bir BIST hissesine tıkladığında mevcut fiyat + sparkline grafiğinin yanında:
  - Temel rasyolar (F/K, PD/DD, ROE, Borç/Özkaynak, Net Kâr Marjı — İş Yatırım `MaliTablo` verisinden saf Python hesaplama),
  - Son 5 KAP bildirimi başlığı ve resmi KAP/kaynak bağlantısı,
  - TEFAS fonlarında: 1A / 3A / 1Y getiri ve portföy dağılımı (% Hisse, % Altın, % Repo vb.).
- **Etki:** AI-PortFöy'ü basit bir fiyat takip/sanal al-sat ekranından gerçek bir "yatırım araştırma terminali" seviyesine taşır.

### Öncelik 3 (Orta Vadeli): Doğal Dille "Portföy & Piyasa Asistanı" (Hafif Tool-Calling)
- **Ne değişir:** Uygulama içi sohbet çekmecesinde kullanıcının kendi LLM anahtarıyla "Portföyümdeki BIST hisselerinin F/K'larını ve son KAP haberlerini özetle" veya "Altın fonları içinde son 1 ayda en iyi gidenler hangileri?" sorabilmesi.
- **Nasıl:** Ağır bir MCP sunucusu kurmak yerine, FastAPI içinde AI-PortFöy'ün kendi hafif veri servislerini LLM'e (Gemini/OpenAI function calling) 4–5 araç olarak sunmak.

### Öncelik 4 (İsteğe Bağlı / Düşük Öncelik): BIST/TEFAS Veri Yedekliliği (Fallback)
- `yahoo_feed.py` BIST için 429 yediğinde veya stale kaldığında İş Yatırım / Mynet hafif fiyat ucu yedek olarak devreye alınabilir. Ancak mevcut `curl_cffi` + SQLite fallback zaten kararlı çalıştığından acil değildir.

### Öncelik 5 (Geliştirici & Araştırma Verimliliği — Sıfır Kod): Antigravity / Claude MCP
- `https://borsa.surucu.dev/mcp` uzak sunucusunu yalnızca **geliştirme/araştırma ortamında** (Antigravity/Claude MCP config'e ekleyerek) canlı BIST/TEFAS/EVDS verilerini doğrulamak ve kendi hafif adaptörlerimizi test ederken referans almak için hemen kullanabilirsiniz.

---

## 7. Entegrasyon Seçenekleri ve Net Öneri

### Seçeneklerin Karşılaştırması
1. **Seçenek 1 — `borsa-mcp`'yi Ayrı Konteyner veya Remote MCP Olarak Bağlamak:**
   - *Ayrı konteyner:* Hostinger VPS'de `pandas`+`yfinance`+`pdfplumber` yüzünden ek **512 MB–1 GB RAM** yer; `CLAUDE.md` tek konteyner ve bellek disiplinine aykırıdır. **Önerilmez.**
   - *Remote MCP (`borsa.surucu.dev/mcp`):* Ücretsiz sponsorlu bir topluluk sunucusudur; rate-limit, kesinti, API değişimi veya kapanma riski vardır. AI-PortFöy gibi canlı bir uygulamanın üretim veri hattı buna bağlanmamalıdır. **Üretim için önerilmez.**
2. **Seçenek 2 — Kaynak Veri Uçlarını ve Desenlerini Saf Python (`httpx`/`curl_cffi`) ile AI-PortFöy İçine Hafifçe Uyarlamak (ÖNERİLEN):**
   - `borsa-mcp` MIT lisanslıdır. İçindeki **İş Yatırım `MaliTablo` istemcisi** (`isyatirim_provider.py`) zaten tamamen saf `httpx` ile yazılmıştır (`pandas` yok!).
   - TCMB enflasyon tablosu, TEFAS `dagilimSiraliGetirT` dağılım ucu ve KAP haber listesi de mevcut `httpx` + `curl_cffi` + standart `html.parser` (veya hafif `re`) ile sıfır yeni ağır bağımlılıkla uyarlanabilir.
   - `mem_limit: 384m` sınırını bozmaz (~5–15 MB ek bellek), tek konteyner mimarisini korur, SQLite + TTL önbellek ile dış kaynak kesintilerine dayanıklıdır.
3. **Seçenek 3 — Yalnızca Geliştirici/Ajan Tarafında (Antigravity/Claude) Remote MCP Kullanmak:**
   - Üretim koduna dokunmadan hemen bugün eklenebilir; veri doğrulama ve prototipleme için harika bir yardımcıdır. **Seçenek 2'nin tamamlayıcısı olarak önerilir.**

### Alan Bazlı Net Karar Matrisi
| İhtiyaç | Karar | Gerekçe |
|---|---|---|
| **BIST Bilanço / Gelir Tablosu (İş Yatırım `MaliTablo`)** | **Kodu al & sadeleştir** | `providers/isyatirim_provider.py` MIT lisanslı ve zaten saf `httpx` (`pandas` yok); sanayi (`XI_29`) + banka (`UFRS`) alan eşlemesi hazır. |
| **Temel Rasyolar (F/K, PD/DD, ROE, Borç/Özkaynak)** | **Kalıbı uyarla** | `providers/financial_ratios_provider.py` formülleri alınıp `pandas.isna` bağımlılığı `None`/`math.isnan` ile değiştirilerek saf Python'a çevrilir. |
| **TEFAS Portföy Dağılımı & Dönem Getirileri** | **Kalıbı uyarla** | Mevcut `tefas_feed.py` (`curl_cffi`) üzerine TEFAS `dagilimSiraliGetirT` JSON ucu ve getiri alanları eklenir (`borsapy`/`pandas` gerekmez). |
| **TCMB TÜFE/ÜFE Enflasyon** | **Kalıbı uyarla** | `providers/tcmb_provider.py` URL ve tablo ayrıştırma mantığı `BeautifulSoup` yerine Python standart `html.parser` ile 80–100 satırda yazılır. |
| **KAP Haber Başlıkları** | **Kalıbı uyarla** | `providers/mynet_provider.py` (`get_kap_haberleri`) deseni veya doğrudan KAP JSON/RSS ucu standart `html.parser` + SSRF allowlist ile eklenir. |
| **Canlı Fiyat Akışı (Kripto, BIST, US, Altın)** | **Kendimizinki kalsın** | Mevcut `binance_ws.py` + `yahoo_feed.py` + `tefas_feed.py` çok daha hafif ve hızlı. |
| **Geliştirici / Araştırma Ortamı (Antigravity/Claude)** | **Hazır kullan** | `https://borsa.surucu.dev/mcp` remote MCP olarak geliştirme aracına eklenebilir. |

---

## 8. Alınacaklar (Commit Sabitli & Lisans Notlu)

Tüm dosyalar **MIT Lisansı** altındadır (`Copyright (c) 2025 saidsurucu`). Kopyalanan/uyarlanan modüllerin üstüne kaynak repo, commit ve MIT lisans bildirimi eklenmelidir.

- **Commit Sabitli Kök:** `https://github.com/saidsurucu/borsa-mcp/tree/e3b45b22dafa703135afa84a1dc92973603a56f1`
- **Lisans Dosyası:** `https://github.com/saidsurucu/borsa-mcp/blob/e3b45b22dafa703135afa84a1dc92973603a56f1/LICENSE`

| Kaynak Dosya (Commit Sabitli) | Alınacak İşlev / Kalıp | Uyarlama Notu |
|---|---|---|
| [`providers/isyatirim_provider.py`](https://github.com/saidsurucu/borsa-mcp/blob/e3b45b22dafa703135afa84a1dc92973603a56f1/providers/isyatirim_provider.py) | `BASE_URL` (`MaliTablo`), `FINANCIAL_GROUPS` (`XI_29`, `UFRS`), `BANK_BALANCE_SHEET_MAP`, `BANK_INCOME_STMT_MAP`, `BALANCE_SHEET_FIELD_MAP`, çeyreklik veri çekme mantığı | Zaten saf `httpx`! Yalnızca ihtiyaç duyulan 10–15 temel kalem tutulup sadeleştirilmeli. |
| [`providers/financial_ratios_provider.py`](https://github.com/saidsurucu/borsa-mcp/blob/e3b45b22dafa703135afa84a1dc92973603a56f1/providers/financial_ratios_provider.py) | ROE, ROIC, Borç/Özkaynak, F/K, PD/DD hesaplama ve kalite eşikleri | `import pandas as pd` ve `pd.isna()` kaldırılıp `None`/`math.isnan()` kullanılacak. |
| [`providers/tcmb_provider.py`](https://github.com/saidsurucu/borsa-mcp/blob/e3b45b22dafa703135afa84a1dc92973603a56f1/providers/tcmb_provider.py) | `INFLATION_URLS` (TÜFE/ÜFE) ve tarih/yüzde ayrıştırma mantığı | `BeautifulSoup` yerine standart kütüphane `html.parser` kullanılacak; 24 saat SQLite önbellek eklenecek. |
| [`providers/mynet_provider.py`](https://github.com/saidsurucu/borsa-mcp/blob/e3b45b22dafa703135afa84a1dc92973603a56f1/providers/mynet_provider.py) | `get_kap_haberleri` (`div.card.kap` -> `ul.list-type-link-box`) | `BeautifulSoup`/`lxml`/`markitdown` alınmayacak; hafif HTML parser + SSRF allowlist uygulanacak. |
| [`providers/tefas_allocation.py`](https://github.com/saidsurucu/borsa-mcp/blob/e3b45b22dafa703135afa84a1dc92973603a56f1/providers/tefas_allocation.py) | `dagilimSiraliGetirT` uç bilgisi ve `rows_from_frame` veri şekli fikri | `pandas` kullanmadan mevcut `tefas_feed.py` (`curl_cffi`) içine saf JSON ayrıştırma olarak eklenecek. |

---

## 9. Riskler ve Açık Sorular

1. **HTML Scraping Kırılganlığı (Mynet / TCMB):** Mynet Finans'ın DOM yapısı yakın zamanda (Eylül 2026) değişmiş ve `borsa-mcp`'de PR #18 ile yamalanmış. Bu nedenle dış kaynak hataları hiçbir zaman AI portföy turunu veya fiyat akışını bloklamamalı; her yeni veri beslemesi "best-effort + SQLite önbellek + sessiz fallback" ile çalışmalıdır.
2. **İş Yatırım & TEFAS Rate-Limit / IP Engeli:** Hostinger VPS IP'sinden çok sık istek atılırsa geçici engel yenebilir. Temel finansallar için **24 saat**, TCMB makro için **12–24 saat**, KAP başlıkları için **15–30 dk** TTL ve istekler arası jitter zorunlu olmalıdır.
3. **LLM Prompt Token Maliyeti ve Prompt Injection:** KAP haber başlıkları dış kaynaklı metindir; LLM'e verilirken başlık başına max 100 karakter kırpma ve kontrol/markdown karakteri temizliği uygulanmalıdır.
4. **EVDS API Anahtarı Gereksinimi:** TCMB politika faizi gibi EVDS serileri ücretsiz de olsa `EVDS_API_KEY` gerektirir. Kullanıcı anahtarsız çalışmak isterse TCMB'nin halka açık sayfaları + TR tahvil verisiyle yetinilebilir; EVDS opsiyonel tutulmalıdır.
5. **Kullanıcı Kararı Gereken Nokta:** İlk fazda hangisine öncelik verilsin?
   - **Faz A (Hızlı Kazanım):** `AiPortfolioManager` prompt'una İş Yatırım temel rasyoları (F/K, PD/DD, ROE) + TCMB enflasyon + KAP son başlıkları eklemek.
   - **Faz B (Ön Yüz):** Varlık detay kartına "Temel Analiz & KAP" sekmesi ve TEFAS fon dağılımı eklemek.
   - **Faz C (Asistan):** Uygulama içi sohbet tabanlı "Portföy & Piyasa Asistanı" eklemek.

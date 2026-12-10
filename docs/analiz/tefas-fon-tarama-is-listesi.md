# TEFAS Fon Tarama (Tüm Fonlar) — İş Listesi

**Durum özeti:** 0/7 tamamlandı · **Güncelleme:** 2026-12-10  
**Proje:** AI-Portfoy (`QuantPaperTerminal`)  
**Kaynak Belgeler:** `CLAUDE.md`, `docs/arastirma/tefas-fon-tarama.md`

---

## Problem ve Kapsam

AI-Portfoy kullanıcıları şu anda `🌐 Piyasalar` sekmesinde yalnızca kendi izleme listelerindeki (~10 varsayılan) TEFAS fonlarını görebilmektedir. Kullanıcılar, TEFAS'taki tüm fonları (~1.427 TEFAS işlem gören + isteğe bağlı ~1.053 TEFAS dışı özel/serbest fon) tek ekranda arayabilmek, fon tipine (`YAT` / `EMK` / `BYF`), şemsiye fon türüne ve risk düzeyine göre filtreleyebilmek, dönemsel getirileri (1A, 3A, 6A, YBB, 1Y, 3Y, 5Y) ile güncel fiyat/büyüklük/yatırımcı verilerini karşılaştırabilmek, herhangi bir fonun detay çekmecesini inceleyebilmek, tek tıkla izleme listesine ekleyebilmek ve `YAT`/`BYF` fonlarında sanal al/sat işlemi yapabilmek istemektedir.

### Kesinleşen Ürün Kararları
1. **Navigasyon Yerleşimi:** `🌐 Piyasalar` (`SpotMarketTab`) altında üst seviye alt-sekme (`İzleme Listem` | `📊 TEFAS Fon Tarama`). Mobil 5'li alt menü (`MobileBottomNav`) değiştirilmeden korunur.
2. **Katalog Kapsamı:** Varsayılan olarak TEFAS'ta işlem gören fonlar (`islem=1`, ~1.427 fon: `YAT` + `EMK` + `BYF`). İsteğe bağlı **"TEFAS Dışı Fonları Göster"** anahtarı açıldığında `islem=0` (+1.053 özel/serbest `YAT` fonu) listeye dahil edilir.
3. **Sanal Al/Sat Kuralı:** Yalnızca `YAT` (Yatırım Fonu) ve `BYF` (Borsa Yatırım Fonu) fonlarında sanal al/sat izni verilir. `EMK` (Emeklilik Fonu) yalnızca inceleme, detay çekmecesi ve izleme listesi için kullanılabilir; sanal al/sat hem arayüzde (devre dışı/rozetli) hem arka uçta (`SpotService`) engellenir.

### Kapsam Dışı
- Gerçek aracı kurum / Takasbank emir entegrasyonu (uygulama yalnızca sanal/simülasyon amaçlıdır).
- `GYF` (Gayrimenkul) ve `GSYF` (Girişim Sermayesi) fon tipleri (ilk fazda yalnızca `YAT`, `EMK`, `BYF`).
- Harici `pandas` / `numpy` tabanlı TEFAS kütüphanesi kurulumu (`CLAUDE.md` ve `mem_limit: 384m` gereği yasak).
- Fonların yıllık yönetim ücreti / gider kesintisi (`fonYonetimBazliBilgiGetir`) ve profil valör bilgileri (`fonProfilBilgiGetir`) — ileriki fazlara bırakılmıştır.
- AI Portföy Yöneticisi'nin (`AiPortfolioManager`) tüm katalogdan otonom fon seçmesi (mevcut watchlist/discover havuzu korunur).

---

## Açık Sorular

*(Kesinleşen 3 ürün kararı işin bölünüşünü belirleyen temel soruları yanıtlamıştır; geliştirme başlamadan önce bloklayıcı açık soru kalmamıştır. Yalnızca şu ikincil nokta uygulama sırasında varsayım üzerinden ilerleyebilir:)*

1. **TEFAS dışı (`islem=0`) fonlarda sanal al/sat:** "TEFAS Dışı Fonları Göster" anahtarı açıkken listelenen özel/serbest `YAT` fonlarında sanal al/sat izni verilsin mi, yoksa yalnızca `tefas_traded = 1` olan `YAT`/`BYF` fonlarına mı izin verilsin? *(Aşağıdaki varsayım: `YAT` ve `BYF` fonlarında güncel `price_try > 0` varsa simülasyon amaçlı al/sat izni verilir; `EMK` kesin olarak engellenir.)*

---

## Varsayımlar

- `GET /api/market/tefas/screener` varsayılan olarak `fund_type=YAT` ve `include_non_tefas=false` ile açılır; kullanıcı `ALL`, `EMK`, `BYF` seçebilir.
- Katalog arka plan senkronizasyonu `YAT (islem=1)`, `EMK (islem=1)`, `BYF (islem=1)` ve `YAT (islem=0)` kümelerini tek döngüde (aralarda 1.5–2.5 sn bekleme ile toplam ~4 getiri + ~6 fiyat isteği) çeker; böylece kullanıcı "TEFAS Dışı Fonları Göster" anahtarını açtığında ek ağ gecikmesi yaşanmaz.
- `POST /api/market/tefas/refresh` yalnızca `admin` rolüne (`require_admin`) açıktır ve kötüye kullanım / Akamai rate-limit riskine karşı en az 60 saniye cooldown uygular.
- İzleme listesinde olmayan bir `YAT`/`BYF` fonu doğrudan tarama ekranından satın alındığında, fon otomatik olarak `watchlist_symbols` tablosuna eklenmez; portföy değerlemesi (`PortfolioSummaryService`) katalog ve `TefasFeedClient` fiyatını fallback olarak kullanır.
- Hostinger VPS IP aralığından TEFAS Akamai challenge olasılığına karşı, gerektiğinde `/tr` ana sayfasına ön-GET ile cookie ısıtma (warmup) mekanizması `TefasCatalogService` içine eklenir.

---

## İş Kalemleri

### #1 Veritabanı migration (`008_tefas_catalog.sql`) ve katalog ayarları  [veritabanı] · Boyut: K · Durum: bekliyor
- **Amaç:** Tüm TEFAS fon kataloğunu SQLite (WAL) üzerinde kalıcı olarak saklayacak tabloyu, sorgu indekslerini ve katalog TTL yapılandırma ayarlarını eklemek.
- **Yapılacaklar:**
  - `backend/app/db/migrations/008_tefas_catalog.sql` dosyasını oluştur:
    - `tefas_fund_catalog` tablosu (`symbol TEXT PRIMARY KEY`, `fund_type`, `title`, `search_key`, `category`, `tefas_traded`, `risk_level`, `price_try`, `prev_price_try`, `daily_change_pct`, `price_date`, `aum_try`, `investor_count`, `return_1m_pct`, `return_3m_pct`, `return_6m_pct`, `return_ytd_pct`, `return_1y_pct`, `return_3y_pct`, `return_5y_pct`, `updated_at`).
    - İndeksler: `idx_tefas_cat_type_traded (fund_type, tefas_traded)`, `idx_tefas_cat_category (category)`, `idx_tefas_cat_ret1y (return_1y_pct DESC)`, `idx_tefas_cat_risk (risk_level)`.
    - Tüm ifadeler `IF NOT EXISTS` ile idempotent olmalı.
  - `backend/app/config.py` içine katalog ayarlarını ekle: `tefas_catalog_enabled: bool = True`, `tefas_catalog_ttl_sec: int = 7200` (2 saat), `tefas_catalog_request_delay_sec: float = 2.0`.
- **Kabul ölçütleri:**
  - [ ] Uygulama temiz veya mevcut bir SQLite veritabanıyla açıldığında `008_tefas_catalog.sql` otomatik uygulanır ve `tefas_fund_catalog` tablosu ile 4 indeks oluşur.
  - [ ] Mevcut tablolar ve veriler (`watchlist_symbols`, `spot_positions` vb.) etkilenmez; WAL modu (`journal_mode == "wal"`) korunur.
  - [ ] Migration ikinci kez çalıştırıldığında hata vermez (idempotent).
- **Etkilenen dosyalar:**
  - `backend/app/db/migrations/008_tefas_catalog.sql` *(yeni)*
  - `backend/app/config.py:54-60`
  - Referans: `backend/app/db/database.py:13, 107-109`
- **Bağımlılık:** yok
- **Test:** `pytest` ile geçici DB üzerinde `Database.connect()` çağrılıp `sqlite_master` tablo/indeks varlığı ve sütun şeması doğrulanır.
- **Kapsam dışı:** Katalog veri çekme mantığı ve API uç noktaları.

---

### #2 TEFAS katalog çekici ve önbellek servisi (`TefasCatalogService`)  [arka uç] · Boyut: O · Durum: bekliyor
- **Amaç:** `fonGetiriBazliBilgiGetir` (dönemsel getiriler + risk + kategori) ile son 2 iş günü `fonGnlBlgSiraliGetir` (fiyat, günlük % değişim, büyüklük, yatırımcı sayısı) yanıtlarını birleştiren, `384m` bellek sınırına uygun, stale-while-revalidate ve Akamai/rate-limit korumalı katalog servisini geliştirmek.
- **Yapılacaklar:**
  - `backend/app/market/tefas_catalog.py` modülünü oluştur (MIT/Apache-2.0 referans atıf yorumu ile):
    - Bellek verimli `@dataclass(slots=True)` `TefasCatalogEntry` modeli.
    - Türkçe duyarsız arama normalizasyonu `normalize_tr_search_key(text)` (`İ→i`, `I→ı→i`, `Ş→s`, `Ğ→g`, `Ü→u`, `Ö→o`, `Ç→c`, casefold, boşluk sadeleştirme).
    - HTTP katmanı: birincil `CurlAsyncSession(impersonate="chrome")`, fallback `httpx.AsyncClient`; `orjson` ile ayrıştırma; Akamai TSPD boş `200 text/html` challenge tespiti, `/tr` cookie warmup fallback'i, `HTTP 429` (`ERR-224`) durumunda üstel geri çekilme (exponential backoff) ve istekler arası `1.5–2.5 sn` bekleme.
    - Aşama 1: `POST /api/funds/fonGetiriBazliBilgiGetir` çağrısı (`YAT`/`EMK`/`BYF` `islem=1` + `YAT` `islem=0`).
    - Aşama 2: `POST /api/funds/fonGnlBlgSiraliGetir` ile her tip için son 2 geçerli iş gününün tek-günlük toplu çekimi (tatil / `"Index 0 out of bounds"` yanıtında en fazla 7 iş günü geriye kayma; fon bazında son 2 tarih eşleştirilerek `daily_change_pct` hesaplama).
    - İki aşamanın `fonKodu` anahtarında birleştirilmesi ve tek `BEGIN IMMEDIATE` transaction içinde `INSERT ... ON CONFLICT(symbol) DO UPDATE` ile SQLite'a atomik yazımı + bellek içi liste/sözlüğün atomik güncellenmesi.
    - Stale-while-revalidate + single-flight (`asyncio.Lock`): başlangıçta SQLite'tan anında belleğe yükleme; TTL (`7200s`) dolmuşsa bloklamayan arka plan yenileme; ağ hatasında son geçerli katalogu `stale=True` ile koruma.
    - Yardımcı okuma metodları: `get_entry(symbol)`, `get_fund_type(symbol)`, `query(...)`, `trigger_refresh(force=False)`.
  - `backend/app/main.py` lifespan içinde `TefasCatalogService` örneğini oluştur (`app.state.tefas_catalog`), `enable_live_feeds` altında `start()`/`stop()` bağla (SQLite'tan yükleme `enable_live_feeds=False` iken de yapılabilir).
- **Kabul ölçütleri:**
  - [ ] Uygulama açıldığında `tefas_fund_catalog` tablosundaki mevcut kayıtlar bloklamadan belleğe yüklenir; tablo boşsa veya 2 saatten eskiyse arka plan yenilemesi tetiklenir.
  - [ ] Dönemsel getiri yanıtı ile son 2 iş günü fiyat yanıtı birleştirildiğinde her fon için `price_try`, `prev_price_try`, `daily_change_pct`, `aum_try`, `investor_count`, `risk_level` ve `return_1m_pct..return_5y_pct` doğru hesaplanır.
  - [ ] Hafta sonu/tatil günü `"Index 0 out of bounds"` dönüldüğünde servis hata fırlatmaz, geriye doğru son 2 geçerli iş gününü bulur.
  - [ ] `429` veya boş HTML challenge durumunda üstel geri çekilme uygulanır; tüm denemeler başarısız olursa mevcut katalog verisi silinmez ve `stale=True` olarak raporlanır.
  - [ ] Eşzamanlı yenileme çağrıları tek uçuşta (`asyncio.Lock`) birleştirilir; TEFAS'a paralel mükerrer toplu istek atılmaz.
  - [ ] ~2.500 fonluk katalog bellekte `< 5 MB` yer kaplar; `pandas`/`numpy` kullanılmaz.
- **Etkilenen dosyalar:**
  - `backend/app/market/tefas_catalog.py` *(yeni)*
  - `backend/app/main.py:24, 60-68, 101-137`
- **Bağımlılık:** `#1`
- **Test:** Mock HTTP yanıtlarıyla birim testleri (birleştirme, tatil geri kayması, 429/HTML challenge, single-flight, SQLite kalıcılığı, Türkçe normalizasyon).
- **Kapsam dışı:** HTTP API uç noktası ve frontend ekranı.

---

### #3 TEFAS Fon Tarama API uç noktası (`GET /api/market/tefas/screener`)  [arka uç] · Boyut: O · Durum: bekliyor
- **Amaç:** Bellek içi TEFAS kataloğu üzerinde arama, filtreleme, sıralama, sayfalama ve kullanıcıya özel izleme/pozisyon zenginleştirmesi sunan REST uç noktasını oluşturmak.
- **Yapılacaklar:**
  - `backend/app/routers/market.py` içine `GET /api/market/tefas/screener` uç noktasını ekle (`require_active_user` korumalı):
    - Sorgu parametreleri ve doğrulama:
      - `q: str | None = None` (Türkçe duyarsız kod/unvan/kategori araması)
      - `fund_type: Literal["YAT", "EMK", "BYF", "ALL"] = "YAT"`
      - `category: str | None = None` (şemsiye fon türü tam/normalize eşleşme)
      - `include_non_tefas: bool = False` (`False` iken yalnızca `tefas_traded == 1`, `True` iken `tefas_traded in (0, 1)`)
      - `min_risk: int | None = Query(default=None, ge=1, le=7)`
      - `max_risk: int | None = Query(default=None, ge=1, le=7)` (`min_risk > max_risk` ise `400`)
      - `sort_by`: `return_1m | return_3m | return_6m | return_ytd | return_1y | return_3y | return_5y | daily_change | price | aum | investors | risk | symbol` (varsayılan `return_1y`)
      - `sort_dir: Literal["asc", "desc"] = "desc"` (`None` değerler her iki yönde de listenin sonuna atılır)
      - `page: int = Query(default=1, ge=1)`, `page_size: int = Query(default=50, ge=1, le=100)`
    - Kullanıcı bağlamı zenginleştirmesi (tek sorguda):
      - `in_watchlist: bool` (`watchlist_symbols` üzerinden)
      - `held_quantity: float` (`spot_positions` içinde `portfolio_id = resolve_portfolio_id(user.id, "USER")` ve `quantity > 0`)
      - `tradable: bool` (`fund_type in ("YAT", "BYF")`; `EMK` için daima `false`)
    - Yanıt gövdesi:
      - `items`, `total_count`, `page`, `page_size`, `total_pages`, `categories` (seçili `fund_type` ve `include_non_tefas` kapsamındaki benzersiz sıralı kategoriler), `counts_by_type` (`{"YAT": ..., "EMK": ..., "BYF": ...}`), `updated_at`, `stale`, `refreshing`.
    - Stale-while-revalidate tetiklemesi: katalog TTL dolmuşsa yanıtı bekletmeden arka plan yenilemeyi tetikle.
  - `POST /api/market/tefas/refresh` uç noktasını ekle (`require_admin` korumalı, 60 sn cooldown; cooldown içindeyse `429` veya mevcut durumu dön).
- **Kabul ölçütleri:**
  - [ ] Kimlik doğrulamalı kullanıcı `GET /api/market/tefas/screener` çağırdığında varsayılan olarak yalnızca `YAT` ve `tefas_traded=1` fonları `return_1y` azalan sırada, sayfa başına 50 kayıtla döner.
  - [ ] `include_non_tefas=true` gönderildiğinde `tefas_traded=0` fonlar da sonuçlara ve `total_count` değerine dahil olur.
  - [ ] `q=altin` veya `q=is portfoy` araması Türkçe karakterli (`ALTIN`, `İŞ PORTFÖY`) fonları eşleştirir.
  - [ ] `sort_by` ile sıralamada `null` getiri/fiyat değerleri hem `asc` hem `desc` yönünde daima listenin sonunda yer alır.
  - [ ] `EMK` fonları yanıtta `tradable: false`, `YAT` ve `BYF` fonları `tradable: true` döner; kullanıcının izlediği fonlarda `in_watchlist: true`, elinde tuttuğu fonlarda `held_quantity > 0` döner.
  - [ ] Geçersiz `sort_by`, `fund_type` veya `min_risk > max_risk` parametreleri anlamlı `400`/`422` hata döner.
  - [ ] `POST /api/market/tefas/refresh` admin olmayan kullanıcıya `403` döner.
- **Etkilenen dosyalar:**
  - `backend/app/routers/market.py:1-35, 340-441`
- **Bağımlılık:** `#2`
- **Test:** FastAPI `TestClient` / `httpx.AsyncClient` ile filtre, sıralama, sayfalama, yetki ve hata yolu testleri.
- **Kapsam dışı:** Frontend tüketimi ve al/sat emir yürütme kuralları.

---

### #4 Mevcut detay, grafik, izleme listesi ve sanal al/sat entegrasyonlarının genişletilmesi  [arka uç] · Boyut: O · Durum: bekliyor
- **Amaç:** İzleme listesinde henüz bulunmayan herhangi bir TEFAS katalog fonunun (`YAT`, `EMK`, `BYF`) detay çekmecesinde temel/dağılım/grafik verilerinin yüklenmesini, tek tıkla izleme listesine eklenebilmesini, `YAT`/`BYF` fonlarında sanal al/sat yapılabilmesini ve `EMK` fonlarında al/satın backend'de kesin olarak engellenmesini sağlamak.
- **Yapılacaklar:**
  - **Detay & Teknik `allow_fetch` (`backend/app/routers/market.py:135-151, 238-254`):**
    - `market_fundamentals` ve `market_technical` içindeki `tracked` SQL sorgusuna `UNION ALL SELECT 1 AS ok FROM tefas_fund_catalog WHERE symbol = ?` ekle.
  - **TEFAS `fonTipi` Desteği (`YAT` / `EMK` / `BYF`):**
    - `backend/app/market/tefas_feed.py:309-400`: `fetch_fund` ve `fetch_fund_detail` fonksiyonlarına opsiyonel `fund_type: str | None = None` parametresi ekle (verilmezse `tefas_fund_catalog`'dan oku, yoksa `"YAT"`). `_fallback_quote` içinde `tefas_fund_catalog` fiyat/unvan fallback'i ekle.
    - `backend/app/market/fundamentals_feed.py:920-935, 1277-1303`: `_resolve_asset_class` içinde `tefas_fund_catalog` sorgusu ekle; `_fetch_tefas_detail` çağrısında katalogdaki `fund_type` bilgisini `fetch_fund_detail`'e ilet.
    - `backend/app/market/history_service.py:469-587`: `_resolve_asset_meta` içinde `tefas_fund_catalog` kontrolü ekle ve `_fetch_tefas_chunk` içinde hardcoded `"YAT"` yerine fonun katalogdaki `fund_type` değerini kullan.
  - **Sanal Al/Sat & `EMK` Engel Kuralı (`backend/app/portfolio/spot.py:261-275, 566-580`):**
    - `_resolve_spot_pricing` içinde `tefas_fund_catalog` tablosunu kontrol et:
      - Fon katalogda `fund_type == 'EMK'` ise (izleme listesinde olsa bile!) `AppError("Emeklilik fonları (EMK) yalnızca inceleme amaçlıdır; sanal al/sat yapılamaz.", status_code=400, code="EMK_TRADE_NOT_ALLOWED")` fırlat.
      - Fon `watchlist_symbols`'ta olmasa bile `tefas_fund_catalog`'da `YAT` veya `BYF` olarak varsa `TefasFeedClient.get_quote(sym, allow_network=True)` (veya katalogdaki `price_try > 0` fallback) ile `("TEFAS_FUND", "TRY", price_local, fx, False)` döndür.
    - `add_watchlist_symbol` (`hint == "TEFAS"`): katalogda bulunan `YAT`/`EMK`/`BYF` fonlarını doğru `fund_type` ile doğrula; ağ erişimi geçici olarak başarısız olsa bile katalogdaki `price_try` ve `title` ile izleme listesine eklenebilmesini sağla.
    - `backend/app/schemas.py:63`: `WatchlistAddRequest.display_name` sınırını `max_length=160` yap (uzun TEFAS fon unvanları için).
  - **Portföy Değerleme Fallback (`backend/app/portfolio/summary.py:64-65, 97-98`):**
    - İzleme listesinde olmadan satın alınmış `TEFAS_FUND` pozisyonlarında `tefas.get_quote` / `tefas.get_cached` boş dönerse `tefas_fund_catalog.price_try` fallback'inin kullanılmasını doğrula (veya `TefasFeedClient` üzerinden besle).
- **Kabul ölçütleri:**
  - [ ] İzleme listesinde olmayan bir `YAT`, `EMK` veya `BYF` fonu için `GET /api/market/fundamentals/{symbol}` çağrıldığında `allow_fetch=True` olur ve `asset_class == "TEFAS_FUND"` döner.
  - [ ] İzleme listesinde olmayan bir `YAT`, `EMK` veya `BYF` fonu için `GET /api/market/history/{symbol}?range=1m` Yahoo Finance'e düşmeden doğru `fonTipi` ile TEFAS geçmişini sorgular.
  - [ ] İzleme listesinde olmayan bir `YAT` veya `BYF` fonu için `POST /api/spot/order` (`BUY`) işlemi başarıyla gerçekleşir, `spot_positions` kaydı oluşur ve portföy özetinde TRY/USD değeri doğru hesaplanır.
  - [ ] Herhangi bir `EMK` fonu için `POST /api/spot/order` (`BUY` veya `SELL`) çağrısı — fon izleme listesinde olsa bile — `400` (`code: "EMK_TRADE_NOT_ALLOWED"`) ile reddedilir.
  - [ ] Uzun unvanlı (>80 karakter) veya `EMK`/`BYF` tipindeki bir fon `POST /api/spot/watchlist` (`market_hint: "TEFAS"`) ile tek tıkla izleme listesine eklenebilir.
- **Etkilenen dosyalar:**
  - `backend/app/routers/market.py:135-151, 238-254`
  - `backend/app/market/tefas_feed.py:309-400, 440-490`
  - `backend/app/market/fundamentals_feed.py:920-935, 1277-1303`
  - `backend/app/market/history_service.py:469-587`
  - `backend/app/portfolio/spot.py:261-275, 566-580`
  - `backend/app/portfolio/summary.py:64-65, 97-98`
  - `backend/app/schemas.py:61-71`
- **Bağımlılık:** `#1`, `#2`
- **Test:** Birim ve API entegrasyon testleri (`YAT`/`BYF` alım, `EMK` ret, katalogdan fundamentals/history/watchlist doğrulaması).
- **Kapsam dışı:** Frontend bileşenleri.

---

### #5 Frontend API istemcisi, `SpotMarketTab` alt-sekme geçişi ve çekmece/alım-satım uyumu  [ön yüz] · Boyut: K · Durum: bekliyor
- **Amaç:** Frontend tip sözleşmelerini ve API çağrılarını eklemek, `🌐 Piyasalar` sekmesine `İzleme Listem | 📊 TEFAS Fon Tarama` alt-sekme geçişini yerleştirmek ve `AssetDetailDrawer` ile `SpotOrderModal` akışlarının tarama satırlarından (izleme listesinde olmayan fonlar ve `EMK` kısıtı dahil) sorunsuz çalışmasını sağlamak.
- **Not:** Görsel şablon `arayuz-tasarimci` tasarım kararına bağlıdır.
- **Yapılacaklar:**
  - `frontend/src/types/api.ts` içine `TefasFundType`, `TefasScreenerSortBy`, `TefasScreenerQuery`, `TefasScreenerItem`, `TefasScreenerResponse` tiplerini ekle.
  - `frontend/src/api/client.ts` içine `getTefasScreener(query)`, `refreshTefasCatalog()` ekle; `addWatchlistSymbol(symbol, marketHint, displayName?)` imzasını opsiyonel `displayName` destekleyecek şekilde genişlet.
  - `frontend/src/components/SpotMarketTab.tsx`:
    - Üst kısma alt-sekme geçiş çubuğu (`İzleme Listem` | `📊 TEFAS Fon Tarama`) ekle; mobil 5'li `MobileBottomNav`'a dokunma.
    - Mevcut `TEFAS` filtre görünümüne ve `DiscoverPanel` (`TEFAS En İyi`) içine **"Tüm TEFAS Fonlarını Tara →"** kısayol düğmesi ekle (tıklanınca `TEFAS Fon Tarama` alt-sekmesine geçer).
    - `handleOpenTradeFromDrawer` (`SpotMarketTab.tsx:198-244`) fonksiyonunu, `stocks` dizisinde bulunmayan ancak tarama ekranından açılmış `YAT`/`BYF` fonları için `detailAsset` verisinden `SpotOrderTarget` oluşturacak şekilde genişlet; `EMK` fonlarında al/sat açılmasını engelle.
  - `frontend/src/components/AssetDetailDrawer.tsx:12-28, 823-835`:
    - `AssetDetailContext` arayüzüne opsiyonel `fundType?: 'YAT' | 'EMK' | 'BYF'` ve `tradable?: boolean` ekle.
    - `tradable === false` (veya `fundType === 'EMK'`) olduğunda çekmece altındaki `PAPER AL / SAT` düğmesini devre dışı bırak ve yanında `"BES • Yalnızca İnceleme"` açıklayıcı rozeti göster.
- **Kabul ölçütleri:**
  - [ ] Kullanıcı `🌐 Piyasalar` sekmesine girdiğinde üstte `İzleme Listem` ve `📊 TEFAS Fon Tarama` alt-sekmelerini görür; mobil alt menü 5 sabit öğeyi korur.
  - [ ] `DiscoverPanel` veya `İzleme Listem → TEFAS` kısayoluna tıklandığında `TEFAS Fon Tarama` alt-sekmesine geçilir.
  - [ ] Tarama ekranından açılan (izleme listesinde olmayan) bir `YAT` veya `BYF` fonunun `AssetDetailDrawer` içindeki `PAPER AL / SAT` düğmesine tıklandığında `SpotOrderModal` doğru TRY/USD fiyat ve kur bilgisiyle açılır.
  - [ ] Bir `EMK` fonunun `AssetDetailDrawer` görünümünde al/sat düğmesi devre dışıdır ve açıklayıcı rozet görünür.
- **Etkilenen dosyalar:**
  - `frontend/src/types/api.ts`
  - `frontend/src/api/client.ts:260, 351-365`
  - `frontend/src/components/SpotMarketTab.tsx:17-36, 90-106, 198-255`
  - `frontend/src/components/AssetDetailDrawer.tsx:12-28, 820-840`
  - `frontend/src/components/DiscoverPanel.tsx:110-130`
- **Bağımlılık:** `#3`, `#4`
- **Test:** Vitest ile alt-sekme geçişi, drawer `EMK` devre dışı durumu ve izleme listesi dışı fon için `SpotOrderModal` açılış testi.
- **Kapsam dışı:** `TefasScreenerView` tablo/kart/filtre bileşeninin kendisi (`#6`).

---

### #6 Frontend `TefasScreenerView` ekranı (arama, filtre, sıralama, sayfalama, masaüstü & mobil)  [ön yüz] · Boyut: O · Durum: bekliyor
- **Amaç:** Tüm TEFAS fonlarını aramaya, filtrelemeye, dönemsel getirilerine göre sıralamaya, sayfalamaya, tek tıkla izleme listesine eklemeye ve `YAT`/`BYF` fonlarında sanal al/sat başlatmaya olanak tanıyan duyarlı (responsive) `TefasScreenerView` bileşenini geliştirmek.
- **Not:** Görsel şablon `arayuz-tasarimci` tasarım kararına bağlıdır.
- **Yapılacaklar:**
  - `frontend/src/components/TefasScreenerView.tsx` bileşenini oluştur ve `SpotMarketTab` içindeki `TEFAS Fon Tarama` alt-sekmesine bağla:
    - **Üst Kontrol Çubuğu:**
      - Arama kutusu (300 ms debounce; fon kodu veya adıyla Türkçe duyarsız arama).
      - Fon tipi seçici hapları: `YAT (Yatırım)` | `EMK (Emeklilik)` | `BYF (Borsa Yatırım)` | `Tümü` (her hapta `counts_by_type` sayısı).
      - Şemsiye fon türü (kategori) seçici dropdown (`Tümü` + API'den dönen `categories`).
      - Risk düzeyi filtresi (1–7 aralığı veya hızlı seçimler: `Tümü` / `Düşük 1-2` / `Orta 3-4` / `Yüksek 5-7`).
      - **"TEFAS Dışı Fonları Göster"** anahtarı (`include_non_tefas`, varsayılan kapalı).
    - **Durum & Meta Çubuğu:** Eşleşen toplam fon sayısı, son güncelleme saati, `stale` / `refreshing` bilgi rozeti ve yalnızca `isAdmin` için manuel `Yenile` düğmesi.
    - **Masaüstü Tablosu (`>= 768px`):**
      - Tıklanabilir sıralama başlıkları (`Kod / Fon Adı`, `Tip`, `Risk`, `Fiyat (₺)`, `Günlük`, `1A`, `3A`, `6A`, `YBB`, `1Y`, `3Y`, `5Y`, `Büyüklük`, `İşlemler`).
      - Pozitif/negatif getiri renkleri, risk rozeti (1–7), `TEFAS Dışı` rozeti (varsa), eldeki adet rozeti (`held_quantity > 0`).
      - Aksiyonlar: satır/isim tıklayınca `AssetDetailDrawer`; `+ İzle` / `✓ İzleniyor` düğmesi; `YAT`/`BYF` için `Al/Sat` düğmesi; `EMK` için devre dışı düğme veya `BES • İnceleme` rozeti.
    - **Mobil Kart Görünümü (`< 768px`):**
      - Yatay taşma olmadan her fonu özetleyen kart düzeni (kod + ad + tip/risk rozeti, güncel ₺ fiyat + günlük %, öne çıkan dönem getirileri 1A/3A/1Y, alt satırda `Detay`, `+ İzle`, `Al/Sat` veya `BES • İnceleme`).
    - **Sayfalama ve Durumlar:** Önceki/Sonraki sayfa, `Sayfa X / Y`, sayfa boyutu (`25` / `50` / `100`); yükleniyor iskeleti, boş sonuç ("Filtrelere uygun fon bulunamadı + Filtreleri Sıfırla"), hata + "Tekrar Dene" düğmesi.
  - Gerekli CSS sınıflarını mevcut tasarım token'larına uygun şekilde `frontend/src/styles/` altına ekle.
- **Kabul ölçütleri:**
  - [ ] Kullanıcı `📊 TEFAS Fon Tarama` alt-sekmesini açtığında varsayılan olarak TEFAS işlem gören `YAT` fonları `1Y` getiriye göre azalan sırada listelenir.
  - [ ] Arama kutusuna `"altin"` yazıldığında 300 ms debounce sonrası sorgu atılır ve yalnızca eşleşen fonlar görünür; filtre değiştiğinde sayfa otomatik `1`'e sıfırlanır.
  - [ ] **"TEFAS Dışı Fonları Göster"** anahtarı açıldığında `include_non_tefas=true` ile istek atılır ve TEFAS dışı fonlar ayırt edici rozetle listelenir.
  - [ ] Sütun başlığına tıklandığında sıralama yönü (`desc` ↔ `asc`) değişir ve görsel ok göstergesi güncellenir.
  - [ ] `+ İzle` düğmesine tıklandığında fon izleme listesine eklenir, düğme `✓ İzleniyor` durumuna geçer ve `İzleme Listem` verisi yenilenir.
  - [ ] `YAT` ve `BYF` satırlarında `Al/Sat` düğmesi `SpotOrderModal`'ı açar; `EMK` satırlarında al/sat düğmesi devre dışıdır ve açıklayıcı `BES • İnceleme` rozeti görünür.
  - [ ] 375px mobil genişlikte yatay taşma olmadan kart düzeni, 1280px masaüstünde tablo düzeni düzgün çalışır.
- **Etkilenen dosyalar:**
  - `frontend/src/components/TefasScreenerView.tsx` *(yeni)*
  - `frontend/src/components/SpotMarketTab.tsx` *(bileşeni alt-sekmede render etme)*
  - `frontend/src/styles/` *(ilgili stil dosyası)*
- **Bağımlılık:** `#5`
- **Test:** Vitest bileşen testleri + mobil/masaüstü görsel ve etkileşim kontrolü.
- **Kapsam dışı:** Backend değişiklikleri.

---

### #7 Kapsamlı Backend, Frontend ve Uçtan Uca Doğrulama Testleri  [test] · Boyut: O · Durum: bekliyor
- **Amaç:** Yeni veritabanı şeması, katalog çekici/önbellek, tarama API'si, `EMK` al/sat kısıtı, detay/grafik entegrasyonu ve frontend `TefasScreenerView` davranışlarını otomatik testlerle güvenceye almak ve `384m` bellek kısıtı altında uçtan uca doğrulamak.
- **Yapılacaklar:**
  - **Backend Testleri (`backend/tests/test_tefas_screener.py` — yeni):**
    - Migration `008_tefas_catalog.sql` şema ve indeks doğrulaması.
    - `TefasCatalogService`: iki uç noktanın birleştirilmesi, tatil günü geri kayma (`Index 0 out of bounds`), Akamai boş HTML challenge + `429` backoff, single-flight kilidi, stale-while-revalidate + SQLite kalıcılığı, Türkçe karakter normalizasyonu.
    - `GET /api/market/tefas/screener`: `q`, `fund_type`, `category`, `include_non_tefas`, `min_risk`/`max_risk`, tüm `sort_by` + `sort_dir` (null'lar sonda), sayfalama, `in_watchlist`/`held_quantity`/`tradable` doğruluğu.
    - `POST /api/market/tefas/refresh`: admin yetki + cooldown kontrolü.
    - Entegrasyon: izleme listesi dışı `YAT`/`EMK`/`BYF` fonları için `fundamentals` ve `history` çağrıları; `POST /api/spot/order` ile katalogdaki `YAT` ve `BYF` fonlarının alımı (başarılı + portföy özetinde değerleme); `EMK` fonu alımının `400 EMK_TRADE_NOT_ALLOWED` ile reddi (izleme listesinde olsa dahi); `POST /api/spot/watchlist` ile uzun unvanlı katalog fonu ekleme.
  - **Frontend Testleri (`frontend/src/__tests__/TefasScreenerView.test.tsx` — yeni, + `SpotMarketTab.test.tsx` güncellemesi):**
    - Alt-sekme geçişi (`İzleme Listem` ↔ `📊 TEFAS Fon Tarama`) ve `DiscoverPanel` kısayolu.
    - Arama debounce, fon tipi, kategori, risk, `include_non_tefas` toggle, sıralama ve sayfalama parametrelerinin API çağrısına doğru yansıması.
    - `+ İzle` tek tıkla ekleme, `AssetDetailDrawer` açılışı, `YAT`/`BYF` için `SpotOrderModal` açılışı, `EMK` için devre dışı durum ve rozet doğrulaması.
  - **Uçtan Uca ve Altyapı Doğrulaması (`test-edici` kapısı):**
    - `backend`: `pytest -v` ve `ruff check app tests`.
    - `frontend`: `npm test -- --run` ve `npm run build`.
    - Docker (`docker compose up --build -d`): `GET /api/health` (`journal_mode == "wal"`), canlı tarama + yenileme sonrası kalıcılık, `docker stats --no-stream` ile bellek tüketiminin `384m` altında (`< 250 MB` RSS) olduğunun doğrulanması.
- **Kabul ölçütleri:**
  - [ ] Tüm yeni ve mevcut backend testleri (`pytest -v`) ve `ruff check app tests` hatasız geçer.
  - [ ] Tüm yeni ve mevcut frontend testleri (`npm test -- --run`) ve `npm run build` hatasız geçer.
  - [ ] Bağımsız uçtan uca senaryoda (arama → filtre → detay → izleme listesine ekleme → `YAT`/`BYF` alım → `EMK` ret → sayfa yenileme sonrası kalıcılık) tüm adımlar doğrulanır.
  - [ ] Konteyner belleği katalog yüklü iken `< 250 MB` RSS (`384m` sınırının güvenli altında) kalır.
- **Etkilenen dosyalar:**
  - `backend/tests/test_tefas_screener.py` *(yeni)*
  - `frontend/src/__tests__/TefasScreenerView.test.tsx` *(yeni)*
  - `frontend/src/__tests__/SpotMarketTab.test.tsx` *(güncelleme)*
- **Bağımlılık:** `#1`, `#2`, `#3`, `#4`, `#5`, `#6`
- **Test:** Yukarıdaki doğrulama komutları ve canlı uçtan uca akış.
- **Kapsam dışı:** Üretim (Hostinger VPS) yayını (`yayinci` sorumluluğundadır).

---

## Sıra ve Paralellik

```mermaid
flowchart TD
    I1["#1 Migration & Ayarlar [veritabanı]"] --> I2["#2 TefasCatalogService [arka uç]"]
    I2 --> I3["#3 Screener API Uç Noktası [arka uç]"]
    I2 --> I4["#4 Mevcut Entegrasyonlar & EMK Kuralı [arka uç]"]
    I3 --> I5["#5 Frontend API, Alt-Sekme & Drawer/Order Uyumu [ön yüz]"]
    I4 --> I5
    I5 --> I6["#6 TefasScreenerView Bileşeni [ön yüz]"]
    I6 --> I7["#7 Backend, Frontend & Uçtan Uca Testler [test]"]
```

### Önerilen Uygulama Sırası ve Paralel Fırsatlar
1. **Adım 1:** `#1` (Veritabanı migration + config)
2. **Adım 2:** `#2` (`TefasCatalogService` + `main.py` lifespan)
3. **Adım 3 (Paralel yürütülebilir — dikkat: `market.py` farklı satır aralıklarına dokunduğu için tercihen ardışık veya temiz merge ile):**
   - `#3` (`GET /api/market/tefas/screener` & `POST /api/market/tefas/refresh`)
   - `#4` (Mevcut `fundamentals`/`technical`/`history`/`spot`/`summary` entegrasyonları ve `EMK` engel kuralı)
   - *Aynı sırada `arayuz-tasarimci` `#5` ve `#6` için UI şablonlarını hazırlayabilir.*
4. **Adım 4:** `#5` (Frontend tipler, API istemcisi, `SpotMarketTab` alt-sekme, `AssetDetailDrawer` & `SpotOrderModal` uyumu)
5. **Adım 5:** `#6` (`TefasScreenerView` tam ekran/mobil bileşeni)
6. **Adım 6:** `#7` (Kapsamlı test paketi + `test-edici` bağımsız uçtan uca doğrulama kapısı)

---

## Riskler ve Sınır Durumları

1. **TEFAS Akamai WAF / Veri Merkezi IP Engeli (Hostinger VPS):** Yerel geliştirmede `200 OK` dönen uç noktalar VPS IP'sinde boş `200 text/html` challenge veya `429` verebilir.
   - *Azaltma:* Birincil `curl_cffi` (`impersonate="chrome"`), istekler arası 1.5–2.5 sn bekleme, `/tr` ön-GET cookie warmup, üstel geri çekilme, 2 saat TTL ve SQLite `stale: true` fallback.
2. **`fonTipi` Uyuşmazlığı (`EMK` ve `BYF`):** Mevcut `tefas_feed.py:328,378,387` ve `history_service.py:476` `"fonTipi": "YAT"` sabit değerini kullanmaktadır. Bu düzeltilmezse `EMK` ve `BYF` fonlarının detay çekmecesi, varlık dağılımı ve fiyat grafiği boş döner.
   - *Azaltma:* `#4` içinde katalogdan `fund_type` okunarak tüm TEFAS tekil sorgularına iletilmesi zorunlu tutulmuştur.
3. **Sabah Fiyat Güncelleme Asenkronluğu (09:00–10:30 TRT):** Bazı fonların yeni gün fiyatı açıklanmışken diğerlerininki henüz açıklanmamış olabilir.
   - *Azaltma:* Günlük değişim fon bazında o fonun kendi son 2 geçerli tarih satırından hesaplanır; global tek tarih varsayımı yapılmaz.
4. **Sunucu Belleği (`mem_limit: 384m`):** Toplu 5 günlük tek istek ~1.5 MB JSON ve ayrıştırma tepe noktası oluşturabilir.
   - *Azaltma:* `@dataclass(slots=True)`, `orjson`, son 2 iş gününün iki ayrı tek-günlük istek (~400 KB) olarak çekilmesi ve işlem sonrası geçici yapıların serbest bırakılması.
5. **Uzun TEFAS Fon Unvanları ve İzleme Listesi Kısıtı:** Mevcut `WatchlistAddRequest.display_name` (`backend/app/schemas.py:63`) 80 karakterle sınırlıdır; birçok TEFAS fon unvanı 80 karakteri aşar.
   - *Azaltma:* `#4` içinde `max_length=160` olarak genişletilir.
6. **İzleme Listesindeki `EMK` Fonlarının Alım Riski:** Kullanıcı bir `EMK` fonunu izleme listesine ekleyip oradan `Al/Sat` açmaya çalışabilir.
   - *Azaltma:* Hem arayüzde (`TefasScreenerView`, `AssetDetailDrawer`) hem de arka uçta (`SpotService._resolve_spot_pricing`) katalog `fund_type == 'EMK'` kontrolü ile kesin engel uygulanır.
7. **Geriye Dönük Uyumluluk ve Geri Alma:** Yeni tablo yalnızca eklemelidir (`CREATE TABLE IF NOT EXISTS`); mevcut şemayı değiştirmez. Yayın öncesi `VACUUM INTO` yedeği önerilir (`CLAUDE.md`).

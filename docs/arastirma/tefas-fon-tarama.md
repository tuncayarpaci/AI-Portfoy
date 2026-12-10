# Araştırma Raporu: Tüm TEFAS Fonlarını Sorgulama ve Getiri Karşılaştırma (Fon Tarama / Screener)

**Tarih:** 2026-12-10  
**Proje:** AI-Portfoy (`QuantPaperTerminal`)  
**Hedef:** Tüm TEFAS fonlarını (1.400–2.500 fon) arayabilen, fon türüne/tipine göre filtreleyen, dönemsel getirileri (1A, 3A, 6A, YBB, 1Y, 3Y, 5Y) ve güncel fiyatı karşılaştıran, izleme listesi, varlık detay çekmecesi ve sanal al/sat akışlarıyla bütünleşik Fon Tarama (Screener) özelliğinin teknik altyapısını belirlemek.

---

## 1. Soru ve Kısıtlar

- **Aranan:** TEFAS'ın tüm fonlarını ve dönemsel getirilerini tek/az sayıda istekte döndüren güncel resmi API uç noktaları, açık kaynak istemci adayları, önbellek/SQLite tasarımı ve mevcut AI-Portfoy arayüz/servis entegrasyon noktaları.
- **Proje Kısıtları (`CLAUDE.md`):**
  - Tek konteyner (`python:3.12-slim` + `uvicorn --workers 1`), **`mem_limit: 384m`** (hedef çalışma belleği `< 250 MB` RSS).
  - **`pandas`, `numpy`, `scipy`, `numba` kesinlikle yasak.**
  - Mevcut onaylı yığın: `fastapi`, `httpx`, `curl-cffi`, `aiosqlite` (SQLite WAL), `orjson`, `pydantic-settings`; ön yüzde React 18 + TypeScript + Vite (ek UI tablo kütüphanesi yok).
  - Mevcut TEFAS istemcisi (`backend/app/market/tefas_feed.py`) halihazırda `curl_cffi` (`impersonate="chrome"`) + `httpx` fallback kullanmaktadır.

---

## 2. Güncel TEFAS Toplu Getiri ve Fiyat API'si (Canlı Doğrulamalı)

> **Kritik Güncelleme (2026):** TEFAS'ın eski ASP.NET/WebForms uç noktaları (`fundturkey.com.tr/api/DB/BindComparisonFundReturns`, `/api/DB/BindHistoryInfo`, `/api/DB/BindHistoryAllocation`) **2026'da kalıcı olarak emekliye ayrılmıştır**. Canlı doğrulamada `POST https://www.tefas.gov.tr/api/DB/BindComparisonFundReturns` isteği **`HTTP 404`** dönmektedir.

TEFAS'ın yeni Next.js tabanlı sitesi tüm verileri `https://www.tefas.gov.tr/api/funds/*` altındaki JSON `POST` uç noktalarından sunmaktadır. Aşağıdaki tüm şema ve sayılar 2026-12-10 tarihinde canlı salt-okunur isteklerle doğrulanmıştır.

### 2.1. Toplu Dönemsel Getiri ve Karşılaştırma Uç Noktası (Ana Kaynak)

- **Uç Nokta:** `POST https://www.tefas.gov.tr/api/funds/fonGetiriBazliBilgiGetir`
- **Gerekli Başlıklar:**
  ```http
  Content-Type: application/json
  Accept: application/json
  Origin: https://www.tefas.gov.tr
  Referer: https://www.tefas.gov.tr/tr/fon-getirileri?fundType=YAT&listingTab=return
  ```
- **İstek Gövdesi (JSON):**
  ```json
  {
    "dil": "TR",
    "fonTipi": "YAT",
    "kurucuKodu": null,
    "sfonTurKod": null,
    "fonTurAciklama": null,
    "islem": 1,
    "fonTurKod": null,
    "fonGrubu": null,
    "donemGetiri1a": "1",
    "donemGetiri3a": "1",
    "donemGetiri6a": "1",
    "donemGetiri1y": "1",
    "donemGetiriyb": "1",
    "donemGetiri3y": "1",
    "donemGetiri5y": "1",
    "basTarih": null,
    "bitTarih": null,
    "calismaTipi": 2,
    "getiriOrani": "1"
  }
  ```
  - `fonTipi`: `"YAT"` (Yatırım Fonları), `"EMK"` (Emeklilik Fonları), `"BYF"` (Borsa Yatırım Fonları). (Ayrıca `"GYF"`, `"GSYF"` de desteklenir.)
  - `islem`: `1` → **TEFAS'ta işlem gören fonlar** (`tefasDurum: true`); `0` → TEFAS'ta işlem görmeyen özel/serbest fonlar (`tefasDurum: false`).
  - `calismaTipi`: `2` → standart 1A/3A/6A/YBB/1Y/3Y/5Y dönemlik getiriler; `1` + `basTarih`/`bitTarih` → özel tarih aralığı (`getiriOrani`).

- **Canlı Doğrulanan Fon Sayıları ve Yanıt Boyutları:**
  | `fonTipi` | `islem` | Fon Sayısı | JSON Boyutu |
  |---|---:|---:|---:|
  | `YAT` | `1` (TEFAS'ta işlem gören) | **1.078** | ~332 KB |
  | `EMK` | `1` | **311** | ~103 KB |
  | `BYF` | `1` | **38** | ~12 KB |
  | **Toplam (TEFAS İşlem Gören)** | **`1`** | **1.427** | **~447 KB** |
  | `YAT` | `0` (TEFAS dışı özel/serbest) | **1.053** | ~310 KB |
  | **Genel Toplam (`YAT`+`EMK`+`BYF`)** | `1` + `0` | **~2.480** | **~760 KB** |

- **Doğrulanmış Yanıt JSON Şeması:**
  ```json
  {
    "errorCode": null,
    "errorMessage": null,
    "resultList": [
      {
        "fonKodu": "AU1",
        "fonUnvan": "A1 CAPİTAL PORTFÖY ALTIN FONU",
        "fonTurAciklama": "Kıymetli Madenler Şemsiye Fonu",
        "tefasDurum": true,
        "getiri1a": -5.7696,
        "getiri3a": -9.9483,
        "getiri6a": -2.9333,
        "getiri1y": 8.1369,
        "getiriyb": 2.9891,
        "getiri3y": null,
        "getiri5y": null,
        "getiriOrani": null,
        "riskDegeri": "6"
      }
    ]
  }
  ```
- **Önemli Eksik:** `fonGetiriBazliBilgiGetir` yanıtında **günlük fiyat (`fiyat`), günlük % değişim (`gunlukGetiri`), portföy büyüklüğü ve yatırımcı sayısı YOKTUR**. Ancak 1–7 arası resmi **`riskDegeri`** alanı mevcuttur.

### 2.2. Toplu Günlük Fiyat, Büyüklük ve Yatırımcı Sayısı Uç Noktası (Tamamlayıcı Kaynak)

- **Uç Nokta:** `POST https://www.tefas.gov.tr/api/funds/fonGnlBlgSiraliGetir` *(projede `tefas_feed.py` içinde halihazırda kullanılmaktadır)*
- **Toplu Sorgu:** `fonKodu: null`, `basTarih: "YYYYMMDD"`, `bitTarih: "YYYYMMDD"`, `basSira: 1`, `bitSira: 100000`.
- **Canlı Doğrulama (`20261210`, `YAT`):** Tek istekte **2.012 fonun** tamamı döndü.
- **Yanıt Satırı Örneği:**
  ```json
  {
    "fonKodu": "AAL",
    "fonUnvan": "ATA PORTFÖY PARA PİYASASI (TL) FONU",
    "tarih": "2026-12-10",
    "fiyat": 3.83314,
    "tedPaySayisi": 287079748,
    "kisiSayisi": 3965,
    "portfoyBuyukluk": 1100416834.9,
    "borsaBultenFiyat": null,
    "rn": 1
  }
  ```
- **Yardımcı Uç Noktalar (İsteğe Bağlı / Detay Çekmecesi İçin):**
  - `POST /api/funds/fonBilgiGetir` (`{"fonKodu": "AAL", "dil": "TR"}`): Tekil fonun anlık `sonFiyat`, `gunlukGetiri`, `fonKategori`, `kategoriDerece`, `kategoriFonSay`, `yatirimciSayi`, `pazarPayi` bilgilerini döner.
  - `POST /api/funds/fonProfilBilgiGetir`: ISIN, alış/satış valör (`fonSatisValor`, `fonGeriAlisValor`), `kapLink`, `riskDegeri`, işlem saatleri.
  - `POST /api/funds/fonYonetimBazliBilgiGetir`: Tüm fonların yıllık yönetim ücreti (`uygulananYu1Y`) ve toplam gider kesintisi (`fonTopGiderKesoran`).

### 2.3. WAF, TLS Parmak İzi, Hız Sınırı ve Kenar Durumları

- **TLS / WAF (Akamai TSPD):** Doğrudan `/api/funds/*` `POST` JSON uç noktaları canlı testte hem `curl_cffi` (`impersonate="chrome"`) hem standart `httpx` ile `200 OK` döndürdü. Ancak TEFAS HTML sayfaları ve yoğun istekler **Akamai TSPD** koruması altındadır; standart Python TLS parmak izi periyodik olarak boş `200 text/html` challenge'ına takılabilmektedir. Projede `curl-cffi` zaten kurulu olduğundan **birincil istemci olarak `CurlAsyncSession(impersonate="chrome")`** kullanmak, `httpx`'i yalnızca fallback olarak tutmak en güvenli yoldur.
- **Hız Sınırı (Rate Limit):** TEFAS yaklaşık **~6 istek/dakika** eşiğinde `HTTP 429` (`ERR-224 Throttling limit`) veya sessiz boş `200 text/html` dönebilmektedir. Toplu senkronizasyonda istekler arası **1.5–2.5 sn bekleme** ve `429` / boş HTML durumunda **üstel geri çekilme (exponential backoff)** uygulanmalıdır.
- **Tatil / Yayınlanmamış İş Günü:** Hafta sonu, resmi tatil veya sabah fiyatlar açıklanmadan önce `fonGnlBlgSiraliGetir` HTTP `200` ile `{"errorMessage": "Index 0 out of bounds for length 0", "resultList": null}` dönebilir. İstemci bunu hata değil "o gün veri yok" olarak ele alıp en fazla **5–7 iş günü geriye** kayarak son 2 geçerli iş gününü bulmalıdır.

---

## 3. Açık Kaynak Adaylar ve Lisans / Bağımlılık Karşılaştırması

| Ad | Bağlantı | Lisans | Yıldız / Son Push | Bağımlılıklar | Güçlü Yanı | Zayıf Yanı / Kısıt Uyumu |
|---|---|---|---|---|---|---|
| **borsapy** | [saidsurucu/borsapy](https://github.com/saidsurucu/borsapy) | Apache-2.0 | 766 ★ / 2026-08-07 | `pandas`, `httpx`, `beautifulsoup4` vb. | En yüksek yıldız; `fonGetiriBazliBilgiGetir` + tüm Türk piyasaları; aktif | **`pandas` bağımlılığı yasaklı**; çok geniş kapsamlı ağır paket |
| **tefas-crawler** | [burakyilmaz321/tefas-crawler](https://github.com/burakyilmaz321/tefas-crawler) | MIT | 127 ★ / 2026-07-06 | `requests`, `marshmallow`, **`pandas`**, `urllib3` | Bilinen standart paket; 2026'da yeni API'ye geçirildi | **`pandas` zorunlu**; `fetch()` fon bazlı fan-out yaptığı için toplu çekimde yavaş (50 fon sınırı); senkron (`requests`) |
| **tefasfon** | [urazakgul/tefasfon](https://github.com/urazakgul/tefasfon) | MIT | 56 ★ / 2026-05-06 | `pandas`, `requests` | Tüm yeni `/api/funds/*` uç noktalarını eşlemiş | **`pandas` zorunlu**; senkron |
| **fonlar-mcp** | [maku-cpu/fonlar-mcp](https://github.com/maku-cpu/fonlar-mcp) | MIT | 23 ★ / 2026-05-06 | `curl_cffi` (ops.), `mcp` | **`pandas` yok**; `curl_cffi` + Akamai TSPD challenge/rate-limit yönetimi ve `fonGetiriBazliBilgiGetir` en temiz belgeleyen kaynak | MCP sunucusu olarak paketlenmiş; doğrudan kütüphane değil |
| **pytefas** | [mirzazad/pytefas](https://github.com/mirzazad/pytefas) | MIT | 22 ★ / 2026-11-24 | **`pandas`**, `requests` | Temiz kod, 28 gün parçalama, `fetch_many` ile YAT/EMK/BYF desteği | **`pandas` zorunlu**; senkron; `fonGetiriBazliBilgiGetir` yok |
| **Tefas-API** | [eneshikmetkayim/Tefas-API](https://github.com/eneshikmetkayim/Tefas-API) | MIT | 11 ★ / 2026-12-07 | Python'da `requests` (hafif) | Çok dilli, mükemmel `TEFAS_API.md` + JSON fixture'lar | Senkron (`requests`), `curl_cffi` yok, `fonGetiriBazliBilgiGetir` eksik |

---

## 4. İyi Uygulamalar (Alan Kalıpları)

1. **İki Kaynağın Birleştirilmesi (Returns + Bulk NAV):** Dönemsel getiriler `fonGetiriBazliBilgiGetir`'den, güncel fiyat/günlük değişim/büyüklük/yatırımcı sayısı `fonGnlBlgSiraliGetir`'den çekilip `fonKodu` anahtarında birleştirilir. Böylece ~1.500–2.500 fon için fon başına istek (N+1) yerine toplam **4–6 HTTP isteğiyle** tam katalog oluşturulur.
2. **Stale-While-Revalidate + SQLite Kalıcılığı:** TEFAS fon fiyatları günde yalnızca **1 kez** (iş günleri sabah ~09:00–10:30 TRT) güncellenir. Başlangıçta SQLite tablosu anında belleğe yüklenir (soğuk başlangıç gecikmesi = 0 ms); TTL dolduğunda arka plan görevi veriyi sessizce günceller, ağ hatasında son geçerli anlık görüntü `stale: true` bayrağıyla sunulur.
3. **Türkçe Duyarsız Arama Normalizasyonu:** Fon adları büyük Türkçe harflerle gelir (`İ`, `I`, `Ş`, `Ğ`, `Ü`, `Ö`, `Ç`). Arama hem orijinal hem de ASCII/Türkçe katlanmış (`casefold` + `ı→i`, `İ→i`, `ş→s`, `ğ→g`, `ü→u`, `ö→o`, `ç→c`) anahtar üzerinden yapılmalıdır; böylece `"altin"` yazan kullanıcı `"ALTIN"`, `"is portfoy"` yazan `"İŞ PORTFÖY"` fonlarını bulur.
4. **Hız Sınırı Korumalı Tek Uçuş (Single-Flight) Yenileme:** Birden fazla kullanıcı aynı anda tarama sayfasını açtığında TEFAS'a eşzamanlı toplu istek atılmasını önlemek için `asyncio.Lock` ile tek uçuş (single-flight) senkronizasyon kullanılır.

---

## 5. Öneri

**Karar: Harici TEFAS kütüphanesi EKLEME; MIT/Apache-2.0 referanslardaki uç nokta ve rate-limit kalıplarını uyarlayarak mevcut `backend/app/market/tefas_feed.py` (veya yan modül `tefas_catalog.py`) içinde saf Python + `curl_cffi` + `aiosqlite` ile kendimiz yazalım.**

- **Gerekçe:**
  - Aday Python kütüphanelerinin neredeyse tamamı (`tefas-crawler`, `borsapy`, `pytefas`, `tefasfon`) **`pandas`** zorunlu kılıyor; bu proje kurallarına (`CLAUDE.md`) ve `mem_limit: 384m` sınırına doğrudan aykırıdır.
  - Kalan hafif adaylar (`Tefas-API`, `fonlar-mcp`) ya senkron `requests` kullanıyor ya da MCP sunucusu olarak yapılandırılmış.
  - Projede `curl_cffi`, `httpx`, `aiosqlite`, `orjson` ve `TefasFeedClient` altyapısı **zaten mevcut ve üretimde çalışıyor**. Toplu katalog çekimi ~200–250 satır temiz, bağımlılıksız, tamamen asenkron Python koduyla çözülebilir.
- **Vazgeçilen Seçenek:** `tefas-crawler` veya `borsapy` kurmak — ~80–120 MB ek RAM/disk (`pandas`+`numpy`), senkron bloklama riski ve gereksiz bağımlılık yüzeyi nedeniyle reddedildi.

---

## 6. Veri Saklama, Önbellek ve Performans Tasarımı

### 6.1. SQLite (WAL) Şeması (Yeni Migration: `008_tefas_catalog.sql`)

```sql
CREATE TABLE IF NOT EXISTS tefas_fund_catalog (
    symbol TEXT PRIMARY KEY,              -- 'AFT', 'MAC', 'AU1'
    fund_type TEXT NOT NULL DEFAULT 'YAT',-- 'YAT' | 'EMK' | 'BYF'
    title TEXT NOT NULL,                  -- 'AK PORTFÖY YENİ TEKNOLOJİLER...'
    search_key TEXT NOT NULL,             -- normalize edilmiş arama anahtarı (kod + unvan + kategori)
    category TEXT,                        -- fonTurAciklama ('Hisse Senedi Şemsiye Fonu' vb.)
    tefas_traded INTEGER NOT NULL DEFAULT 1, -- tefasDurum (1=TEFAS'ta işlem görür, 0=görmez)
    risk_level INTEGER,                   -- 1..7 (riskDegeri)
    price_try REAL,                       -- son fiyat (fonGnlBlgSiraliGetir)
    prev_price_try REAL,                  -- önceki iş günü fiyatı
    daily_change_pct REAL,                -- hesaplanan günlük % değişim
    price_date TEXT,                      -- 'YYYY-MM-DD'
    aum_try REAL,                         -- portfoyBuyukluk
    investor_count INTEGER,               -- kisiSayisi
    return_1m_pct REAL,                   -- getiri1a
    return_3m_pct REAL,                   -- getiri3a
    return_6m_pct REAL,                   -- getiri6a
    return_ytd_pct REAL,                  -- getiriyb
    return_1y_pct REAL,                   -- getiri1y
    return_3y_pct REAL,                   -- getiri3y
    return_5y_pct REAL,                   -- getiri5y
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tefas_cat_type_traded
    ON tefas_fund_catalog (fund_type, tefas_traded);
CREATE INDEX IF NOT EXISTS idx_tefas_cat_category
    ON tefas_fund_catalog (category);
CREATE INDEX IF NOT EXISTS idx_tefas_cat_ret1y
    ON tefas_fund_catalog (return_1y_pct DESC);
```

### 6.2. Günlük Fiyat/Değişim ile Dönemlik Getirilerin Birleştirilmesi

`fonGetiriBazliBilgiGetir` günlük fiyat/değişim döndürmediği için senkronizasyon 2 aşamada yapılır:

1. **Aşama 1 — Dönemlik Getiriler (tip başına 1 istek):**
   - `YAT` (`islem=1`), `EMK` (`islem=1`), `BYF` (`islem=1`) için `fonGetiriBazliBilgiGetir` çağrılır (toplam **3 istek**, aralarında 2 sn bekleme → 1.427 fon).
   - *(Opsiyonel faz 2 veya ayar ile `YAT` `islem=0` eklenebilir → +1 istek, +1.053 fon.)*
2. **Aşama 2 — Toplu Son 2 İş Günü Fiyatı (tip başına 1–2 istek):**
   - Her tip için `fonGnlBlgSiraliGetir` (`basTarih = bugün - 5 gün`, `bitTarih = bugün`, `basSira = 1`, `bitSira = 100000`) çağrılır.
   - Yanıtta her `fonKodu` için tarihler sıralanır: son tarih → `price_try`, `aum_try`, `investor_count`, `price_date`; sondan bir önceki tarih → `prev_price_try` ve `daily_change_pct = round((price - prev) / prev * 100, 2)`.
   - Not: 5 günlük aralıkta `YAT` için ~2.000 × 3–4 iş günü = ~6.000–8.000 satır (~1.5 MB JSON) döner. Daha da düşük bellek için son iş günü (`d0`) ve bir önceki iş günü (`d1`) ayrı iki tek-günlük istek olarak da çekilebilir (~400 KB × 2). İki tek-günlük istek bellek tepe noktasını yarıya indirir.
3. **Atomik Yazım:** Tüm birleştirilmiş kayıtlar tek bir `BEGIN IMMEDIATE` transaction içinde `INSERT ... ON CONFLICT(symbol) DO UPDATE` ile SQLite'a yazılır ve bellek içi katalog listesi atomik olarak değiştirilir.

### 6.3. Önbellek Stratejisi ve Bellek Maliyeti

- **TTL & Yenileme:**
  - Bellek içi katalog TTL: **2 saat** (`7200s`) — TEFAS verisi günde 1 kez güncellendiği için 2–4 saat fazlasıyla tazedir; sabah 09:30–11:30 TRT arası güncelleme yakalanır.
  - **Stale-While-Revalidate:** Kullanıcı isteği daima bellek içi önbellekten (`< 2 ms`) yanıtlanır; TTL dolmuşsa arka planda tek uçuş (single-flight) görev tetiklenir.
  - **Başlangıç (Startup):** Uygulama açılışında önce `tefas_fund_catalog` SQLite tablosu belleğe okunur; tablo boşsa veya `updated_at` > 2 saat eskiyse arka plan yenilemesi başlatılır (uygulama açılışını bloklamaz).
- **Tahmini Bellek ve Disk Maliyeti (`384m` Kısıtı Doğrulaması):**
  - 1.500 fon × ~700 byte (Python `@dataclass(slots=True)` + string'ler) ≈ **~1.1 MB RAM** (2.500 fon için **~1.8 MB RAM**).
  - SQLite tablo + indeksler: **~350–600 KB disk**.
  - Geçici JSON ayrıştırma tepe noktası (`orjson.loads` ile ~400 KB yanıt): **< 3 MB geçici bellek**, işlem bitince serbest kalır.
  - Sonuç: `384m` konteyner limitinin **<%1'i**; hedef `< 250 MB` RSS için tamamen güvenlidir.

### 6.4. Arama, Filtreleme, Sıralama ve Sayfalama (Backend vs Frontend)

**Öneri: Backend'de bellek içi filtreleme + sıralama + sayfalama (`GET /api/market/tefas/screener`).**

- **Neden Backend?**
  - 1.427–2.500 fonluk tam JSON (~450–800 KB) her sekme açılışında mobil istemciye indirilip tarayıcıda filtrelenmek yerine, backend bellek içi listeden `< 1–2 ms` içinde yalnızca **sayfa başına 25–50 satır (~10 KB JSON)** döndürür.
  - İzleme listesi (`in_watchlist`) ve açık pozisyon (`held_quantity`) bayrakları backend'de tek sorguda zenginleştirilir.
  - Kullanılabilir şemsiye fon kategorileri (`categories: list[str]`) ve özet istatistikler (`total_count`, `updated_at`, `stale`) aynı yanıtın meta alanında döner.
- **Önerilen Uç Nokta Sözleşmesi:**
  - `GET /api/market/tefas/screener`
  - Sorgu Parametreleri:
    - `q` (arama: fon kodu veya adında Türkçe duyarsız alt dize eşleşmesi)
    - `fund_type`: `YAT` | `EMK` | `BYF` | `ALL` (varsayılan `YAT`)
    - `category`: şemsiye fon türü (opsiyonel, ör. `"Hisse Senedi Şemsiye Fonu"`)
    - `tefas_only`: `bool` (varsayılan `true`)
    - `min_risk` / `max_risk`: `1..7` (opsiyonel)
    - `sort_by`: `return_1m` | `return_3m` | `return_6m` | `return_ytd` | `return_1y` | `return_3y` | `return_5y` | `daily_change` | `price` | `aum` | `investors` | `symbol` (varsayılan `return_1y`)
    - `sort_dir`: `desc` | `asc` (varsayılan `desc`; `null` değerler her iki yönde de sona atılır)
    - `page` (varsayılan `1`), `page_size` (varsayılan `50`, maks `100`)
  - Ek olarak `POST /api/market/tefas/refresh` (yalnızca admin veya rate-limited) isteğe bağlı manuel yenileme için düşünülebilir.

---

## 7. Mevcut AI-Portfoy Entegrasyon Noktaları

### 7.1. Navigasyon: Ayrı Ana Sekme mi, Spot Piyasa (`🌐 Piyasalar`) Altı mı?

Mevcut yapıda:
- Masaüstü `tab-bar` (`frontend/src/App.tsx`): **5 ana sekme** var (`Arena`, `🌐 Piyasalar`, `🏦 Faiz Kasası`, `⚡ Kripto 15dk Quant`, `🧪 Backtest`).
- Mobil `MobileBottomNav` (`frontend/src/components/MobileBottomNav.tsx`): **5 sabit slot** dolu (`Arena`, `Portföy`, `Al/Sat`, `Piyasalar`, `Faiz`). Yeni bir ana sekme eklemek mobil alt navigasyonu bozar veya ikincil menüye itmek zorunda bırakır.

**Öneri: `🌐 Piyasalar` (`SpotMarketTab`) içinde üst seviye alt görünüm anahtarı (`İzleme Listem` | `📊 TEFAS Fon Tarama`) eklemek.**
- Masaüstü ve mobil navigasyon düzeni bozulmaz; kullanıcı `Piyasalar` sekmesine girdiğinde tek tıkla kendi izleme listesi ile tüm TEFAS fon tarayıcısı arasında geçiş yapabilir.
- Ayrıca mevcut `SpotMarketTab` içindeki `TEFAS` filtresine ve `DiscoverPanel` (`🧭 Keşfet -> TEFAS En İyi`) başlığına **"Tüm TEFAS Fonlarını Tara →"** kısa yolu konulabilir.
- `SpotMarketTab` içindeki `AssetDetailDrawer`, `SpotOrderModal`, `openPositions`, `cashUsd`, `usdTry` ve `loadWatchlist` state'leri doğrudan paylaşılır; kod tekrarı oluşmaz.

### 7.2. İzleme Listesi, Varlık Detay Çekmecesi ve Sanal Al/Sat Entegrasyonu

Mevcut kodun incelenmesinde **3 kritik entegrasyon boşluğu** tespit edildi; geliştirme aşamasında mutlaka ele alınmalıdır:

1. **İzleme Listesine Ekleme (Hazır):**
   - Her fon satırında `+ İzle` / `✓ İzleniyor` düğmesi `POST /api/spot/watchlist` uç noktasını `{ symbol: fund.symbol, market_hint: "TEFAS", display_name: fund.title }` ile çağırır. Mevcut uç nokta bunu destekler.
2. **Varlık Detay Çekmecesi (`AssetDetailDrawer`) — `allow_fetch` Kısıtı:**
   - Mevcut `GET /api/market/fundamentals/{symbol}` ve `GET /api/market/technical/{symbol}` (`backend/app/routers/market.py`, satır 135–150 ve 238–254) yalnızca `watchlist_symbols` veya `spot_positions` içinde kayıtlı semboller için `allow_fetch = True` yapıyor.
   - **Çözüm:** Bu iki uç noktadaki `tracked` sorgusuna `UNION ALL SELECT 1 AS ok FROM tefas_fund_catalog WHERE symbol = ?` eklenmelidir. Böylece izleme listesinde henüz olmayan herhangi bir TEFAS fonuna tıklandığında `AssetDetailDrawer` açılır; 1A/3A/1Y getirileri, varlık dağılımı (`dagilimSiraliGetirT`) ve 5 yıla kadar fiyat grafiği (`history_service.py` zaten TEFAS destekliyor) sorunsuz yüklenir.
3. **Sanal Al/Sat (`SpotOrderModal`) — `_resolve_spot_pricing` ve Frontend Kısıtı:**
   - **Backend (`backend/app/portfolio/spot.py`, satır 261–275):** `_resolve_spot_pricing` şu an yalnızca `watchlist_symbols` içinde `data_source = 'TEFAS'` olan sembolleri TEFAS fonu sayıyor; aksi halde Yahoo Finance'e düşüp hata veriyor!
     - **Çözüm:** `watchlist_symbols` bulunamazsa `tefas_fund_catalog` tablosu kontrol edilmeli; fon katalogda varsa (`tefas_traded = 1` veya `fund_type = 'YAT'`), `TefasFeedClient.get_quote(sym, allow_network=True)` (veya katalogdaki güncel `price_try` fallback) ile `TEFAS_FUND` / `TRY` fiyatlaması yapılmalıdır. (İsteğe bağlı olarak ilk alımda fonu otomatik `watchlist_symbols`'a da eklemek portföy takibini kolaylaştırır.)
   - **Frontend (`SpotMarketTab.tsx`, satır 230):** `handleOpenTradeFromDrawer` şu an yalnızca `stocks` (izleme listesi) dizisinde arama yapıyor. Tarama ekranından açılan bir fon için `SpotOrderTarget` doğrudan tarama satırındaki veriden (`price_try`, `price_try / usdTry`, `displayName`, `heldQuantity`) oluşturulmalıdır.

---

## 8. Alınacaklar (Kalıp / Uyarlama ve Lisans Notları)

Doğrudan kod kopyalanmasına gerek yoktur; aşağıdaki MIT lisanslı kaynaklardaki **API uç nokta sözleşmeleri ve Akamai TSPD / rate-limit kalıpları** uyarlanacaktır:

| Kaynak | Commit (Sabitli) | Lisans | Alınacak Kalıp / Referans |
|---|---|---|---|
| `maku-cpu/fonlar-mcp` — `src/fonlar_mcp/tefas_api.py` | [`852de9ad9893`](https://github.com/maku-cpu/fonlar-mcp/blob/852de9ad9893/src/fonlar_mcp/tefas_api.py) | MIT | `fonGetiriBazliBilgiGetir` payload şeması, `curl_cffi` oturum tazeleme, Akamai TSPD boş 200 HTML challenge ve 429 backoff kalıbı |
| `eneshikmetkayim/Tefas-API` — `TEFAS_API.md` | [`972edc44a35c`](https://github.com/eneshikmetkayim/Tefas-API/blob/972edc44a35c/TEFAS_API.md) | MIT | Yeni `/api/funds/*` uç nokta dökümü, `"Index 0 out of bounds for length 0"` tatil günü kenar durumu |
| `saidsurucu/borsapy` — `borsapy/_providers/tefas.py` | [`a9e41ae398fc`](https://github.com/saidsurucu/borsapy/blob/a9e41ae398fc/borsapy/_providers/tefas.py) | Apache-2.0 | `fonGetiriBazliBilgiGetir` alan eşlemeleri (`getiri1a..getiri5y`, `getiriyb`) |

**Lisans Notu:** Tüm referans depolar izin verici (MIT / Apache-2.0) lisanslıdır. Yeni yazılacak `tefas_catalog.py` dosyasında mevcut `fundamentals_feed.py` geleneğine uygun olarak kısa bir MIT/Apache-2.0 atıf yorumu eklenmesi yeterlidir. GPL/AGPL kaynak kullanılmamıştır.

---

## 9. Riskler ve Açık Sorular

### Teknik Riskler
1. **TEFAS WAF / Rate-Limit Değişikliği:** TEFAS (Takasbank) resmi belgesiz iç API kullandığı için Akamai kurallarını sıkılaştırabilir. **Azaltma:** Düşük frekanslı (2–4 saat) senkronizasyon + `curl_cffi` Chrome TLS impersonation + SQLite kalıcı fallback (`stale: true` uyarısı).
2. **Günlük Fiyat Eşleşmesinde Gecikme:** Sabah 09:00–10:30 TRT arasında bazı fonların yeni gün fiyatı açıklanmış, bazılarınınki açıklanmamış olabilir. **Azaltma:** Her fon için son 2 geçerli tarih satırı fon bazında alınmalı, global tek tarih varsayımı yapılmamalıdır.
3. **Hostinger VPS IP'si:** Yerel makineden `200 OK` dönen TEFAS uç noktaları, veri merkezi IP aralığından (Hostinger VPS) Akamai challenge'ına daha sık düşebilir. **Azaltma:** Yayın öncesi `test-edici` / `yayinci` tarafından konteyner içinden canlı erişim testi yapılmalı; gerekirse `/tr` ana sayfasına tek ön-GET ile cookie ısıtma (warmup) fallback'i eklenmelidir.

### Kullanıcı / Ürün Kararları (Geliştirme Öncesi Netleştirilmeli)
1. **Fon Kapsamı (`islem` ve `fonTipi`):** Varsayılan olarak yalnızca TEFAS'ta işlem gören yatırım fonları (`YAT`, `islem=1`, ~1.078 fon) + `EMK` (311) + `BYF` (38) yeterli mi, yoksa TEFAS'ta işlem görmeyen özel/serbest fonlar (`islem=0`, +1.053 fon) da bir anahtar ("TEFAS dışı fonları göster") ile listelensin mi?
2. **EMK / BYF Sanal Al/Sat Kuralı:** Emeklilik fonları (`EMK`) gerçekte yalnızca BES sözleşmesiyle alınır; simülasyonda yalnızca `YAT` + `BYF` fonlarına mı al/sat izni verilsin, yoksa `EMK` fonları da simülasyon amaçlı alınabilsin mi?
3. **Navigasyon Yerleşimi:** Önerilen **`🌐 Piyasalar` altı alt-sekme (`İzleme Listem` | `📊 TEFAS Fon Tarama`)** yaklaşımı onaylanıyor mu?

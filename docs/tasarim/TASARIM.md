# Tasarım Belirtimi — QuantPaperTerminal

**Tarih:** 2026-12-06  
**Seçilen Şablon:** Seçenek A — Quant Terminal ([`sablonlar/secenek-a-quant-terminal.html`](sablonlar/secenek-a-quant-terminal.html))  
**Kapsam:** `#11`–`#15` ön yüz iş kalemleri (`frontend/` — React + Vite + TypeScript + Tailwind CSS + `lightweight-charts` v5 + saf SVG).

---

## 1. Seçilen Yön ve Gerekçe

Kullanıcı tarafından onaylanan **Seçenek A — Quant Terminal**, referans görseldeki koyu emerald/slate **Polymarket Quant Terminal** görsel kimliğini ve 4'lü Kripto 15dk kart okunurluğunu korurken, **Hibrit Çoklu Varlık Sanal Portföy** (Kripto 15dk Quant, Ons/Gram Altın, ABD & BIST Hisseleri, USD/TRY Faiz Kasası, REA Backtest) yapısını ekranı kalabalıklaştırmadan üst **Varlık Dağılımı Şeridi** ve **4 Sekmeli Çalışma Alanı** ile bütünleştirir.

- **Ana hedef:** 3 saniyede portföy sağlığını (üst 4 KPI) okutmak, aktif edge sinyali olan coin'i anında ayırt etmek ve alt dock'ta pozisyonlar ile canlı Portföy Eğrisini her sekmede görünür tutmak.
- **Tema:** Yalnızca koyu terminal teması (saf siyah `#000000` yerine derin arduvaz katmanlar; `impeccable` sonrası WCAG AA ≥4.5:1 kontrast doğrulamalı).
- **Önemli varsayılanlar (`docs/isler/quant-paper-terminal.md` uyumu):**
  - Ana portföy para birimi **USD**'dir (varsayılan başlangıç: `$1,000.00`). BIST hisseleri ve TRY Faiz Kasası yerel `₺` değerleriyle birlikte canlı `USDTTRY` üzerinden USD karşılığını da gösterir.
  - **Auto-Trade** varsayılan olarak **KAPALI** (`aria-pressed="false"`) başlar; kullanıcı açıkça etkinleştirmeden otomatik emir açılmaz.
  - Altbilgide tek satır sakin simülasyon uyarısı yer alır: *"Yalnızca sanal portföy simülasyonudur; gerçek para kullanılmaz, yatırım tavsiyesi değildir."*

---

## 2. Tasarım Belirteçleri (Design Tokens)

Tüm renkler `impeccable detect` (0 bulgu) ile WCAG AA (metin ≥4.5:1, büyük metin/UI ≥3:1) doğrulanmıştır. Renkli `box-shadow` parlamaları (`dark-glow`) **kullanılmaz**; vurgu temiz kenarlık (`1px`/`1.5px`) ve hafif yüzey tonlamasıyla verilir.

### 2.1. Renk Tokenları

| Token | HEX / Değer | Kullanım |
|---|---|---|
| `--bg-canvas` | `#080d14` | Sayfa ana zemini |
| `--bg-surface` | `#0f1622` | KPI kartları, coin kartları, ana paneller |
| `--bg-surface-2` | `#141e2e` | İkincil yüzeyler, tablo başlıkları, saat/filtre çipleri |
| `--bg-elevated` | `#1a2638` | Üzerine gelme (hover), modal zemin, toast, coin rozetleri |
| `--border` | `#223047` | Standart kart/girdi/düğme kenarlığı |
| `--border-subtle` | `#192436` | İç ayırıcılar, tablo satır çizgileri, sparkline çerçevesi |
| `--text-primary` | `#f1f5f9` | Ana başlıklar, fiyatlar, tutarlar (kontrast >14:1) |
| `--text-secondary` | `#a8b8ce` | Alt etiketler, strike/τ bilgisi, tablo başlıkları (>8.5:1) |
| `--text-muted` | `#94a3b8` | Mikro-metrik etiketleri, ikincil notlar (>6.4:1) |
| `--emerald` | `#10b981` | Aktif UP sinyal çerçevesi, pozitif segment |
| `--emerald-bright` | `#34d399` | Pozitif P&L / getiri metni, UP olasılık, canlı nokta |
| `--emerald-bg` | `rgba(16, 185, 129, 0.14)` | Pozitif rozet, aktif sekme ve UP düğme zemini |
| `--emerald-border` | `rgba(16, 185, 129, 0.45)` | Pozitif rozet ve UP düğme kenarlığı |
| `--rose` | `#ef4444` | Aktif DOWN sinyal çerçevesi, olasılık barı DN tabanı |
| `--rose-bright` | `#f87171` | Negatif P&L / zarar metni, DOWN düğme metni |
| `--rose-bg` | `rgba(239, 68, 68, 0.14)` | Negatif rozet ve DOWN düğme zemini |
| `--rose-border` | `rgba(239, 68, 68, 0.42)` | Negatif rozet ve DOWN düğme kenarlığı |
| `--amber` | `#f59e0b` | Altın varlık segmenti |
| `--amber-bright` | `#fbbf24` | Kaynak/önbellek/piyasa kapalı uyarı metni |
| `--amber-bg` | `rgba(245, 158, 11, 0.14)` | Kaynak ve uyarı rozeti zemini |
| `--amber-border` | `rgba(245, 158, 11, 0.40)` | Altın kartı ve kaynak rozeti kenarlığı |
| `--indigo-btn` | `linear-gradient(135deg, #3730a3, #4338ca)` | Birincil aksiyon (Backtest Çalıştır) — `#fff` metin ≥7:1 |
| `--brand-logo` | `linear-gradient(135deg, #1d4ed8, #047857)` | `QP` marka karesi — `#fff` metin ≥5.4:1 |
| `--sky` | `#38bdf8` | Klavye odak halkası (`:focus-visible`), ABD Hisse segmenti |
| `--indigo-alloc` | `#818cf8` | Faiz Kasası segmenti ve istatistik rozeti |

### 2.2. Tipografi Ölçeği ve Sayı Disiplini

- **Yazı Tipleri:**
  - Arayüz metni (`--font-sans`): `'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif`
  - Sayısal / finansal / kod (`--font-mono`): `'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`
- **Alt Sınır Kuralı:** Arayüzde **12px altında hiçbir fonksiyonel metin** kullanılmaz (rozetler, mikro-etiketler ve tablo başlıkları en az `12px`).
- **Ölçek:**
  - `h1` (Terminal Başlığı): `20px` / `700` (`line-height: 1.2`)
  - KPI Büyük Değer: `26px` (mobilde `23px`) / `700` monospace (`line-height: 1.15`)
  - Coin Anlık Fiyat: `19px` / `700` monospace
  - `h2` (Panel Başlığı): `16px` / `700`
  - Gövde / Form / Düğme: `14px` / `400–600` (`line-height: 1.45`)
  - Sekme / Tablo Hücresi: `13px` / `400–600`
  - Rozet / Etiket / Tablo Başlığı / Mikro-Metrik: `12px` / `600–700`
- **Finansal Sayı Kuralları:**
  - Tüm fiyat, yüzde, P&L, saat, Strike `K`, kalan `τ` ve tablo sayı hücrelerinde `font-variant-numeric: tabular-nums` + `--font-mono` zorunludur.
  - Tablo sayısal sütunları (`th.num`, `td.num`) daima **sağa hizalı** (`text-align: right`), metin sütunları sola hizalıdır.
  - Negatif değerlerde kısa tire (`-`) yerine matematiksel eksi işareti (`−`, `U+2212`) kullanılır (ör. `−$9.50`, `−2.84%`).

### 2.3. Boşluk, Köşe, Gölge ve Kırılma Noktaları

- **Kapsayıcı:** `max-width: 1480px`, masaüstü kenar boşluğu `16px 20px 36px`, mobil (`≤680px`) `10px 12px 28px`.
- **Izgara Boşlukları (`gap`):** Kart ızgaraları `12px`, alt dock `14px`, kart içi `11px–14px`, düğme/çip grupları `6px–8px`.
- **Köşe Yarıçapları:** `--radius-sm: 8px` (düğme, girdi, iç kutu), `--radius-md: 12px` (KPI kartı, dağılım şeridi), `--radius-lg: 14px` (üst bar, coin kartı, ana panel), rozetler `999px`.
- **Gölge:** Yalnızca nötr yükseltme gölgesi: aktif sinyal kartı `0 8px 24px rgba(0, 0, 0, 0.32)`, modal ve toast `0 12px 32px rgba(0, 0, 0, 0.50)`.
- **Kırılma Noktaları:**
  - **Masaüstü (`>1200px`):** 4 sütun KPI, 4 sütun Kripto Coin kartı, alt dock `1.55fr / 1fr` (Pozisyonlar + Equity Curve yan yana), Faiz Kasası 3 sütun, Backtest kontrolleri 5 sütun.
  - **Tablet (`681px–1200px`):** 2 sütun KPI, 2 sütun Coin kartı, alt dock tek sütun (alt alta), Faiz Kasası tek sütun, Backtest kontrolleri 2 sütun.
  - **Mobil (`≤680px`):** Tüm ızgaralar tek sütun (`1fr`); üst aksiyon düğmeleri tam genişlik + `min-height: 44px`; sekmeler yatay kaydırılabilir (`min-height: 44px`); tablolar `overflow-x: auto; position: relative` kapta (sayfa yatay taşmaz).

---

## 3. Bileşen Hiyerarşisi ve Ekran Yerleşimi

```text
AppShell (.container, max-width: 1480px)
├── TopHeader (Üst Bar)
│   ├── BrandGroup (QP logo, "QuantPaper Terminal v1.0", SANAL PORTFÖY, WS Durum Rozeti)
│   └── TopbarActions (Canlı UTC Saati, Auto-Trade Toggle, Ayarlar ⚙, Backtest Kısayolu)
├── KpiHeader (4 KPI Kartı — .kpi-grid)
│   ├── Kart 1: Toplam Portföy (Equity USD, DRY-RUN rozeti, Nakit USD + ₺ karşılığı)
│   ├── Kart 2: Net Realize Kâr / Zarar (+% rozet, Unrealized K/Z alt satır)
│   ├── Kart 3: Kazanma Oranı (Win Rate %, toplam işlem rozeti, W/L ve açık sayısı)
│   └── Kart 4: Risk & Koruma Kalkanı (USD/TRY canlı kuru, aktif limit / Quarter-Kelly özeti)
├── AllocationStrip (Varlık Dağılımı Şeridi — AllocationChart)
│   ├── Orantılı yatay segment barı (Kripto, Altın, ABD & BIST, Faiz, Nakit)
│   └── Tıklanabilir lejant düğmeleri (ilgili sekmeye zıplar)
├── MainTabBar (4 Sekme + WS Gecikme / Kaynak Meta Rozetleri)
│   ├── Tab 1: Kripto 15dk Quant (CryptoQuantPanel)
│   │   ├── Üst Hızlı Kontrol Bandı (Varsayılan Tutar / Quarter-Kelly modu, TP/SL özeti)
│   │   └── 4'lü CoinOptionCard Izgarası (BTC, ETH, SOL, XRP)
│   │       ├── Başlık (Coin rozet, Anlık fiyat, bps fark, Strike K + canlı τ geri sayım)
│   │       ├── Durum & Kaynak Rozeti (▲ UP +X bps / ▼ DN +X bps / SİNYAL YOK / KALKAN ENGELİ)
│   │       ├── Fair Value Kutusu (UP/DN %, BS Dijital %, çift renkli olasılık barı, UP/DN Bid-Ask)
│   │       ├── 4 Mikro-Metrik (1DK CVD, Emir Dengesi OBI, 15SN Mom., Volatilite)
│   │       ├── SvgSparkline (son 60 nokta + Strike K kesikli referans çizgisi)
│   │       └── Çift İşlem Düğmesi (▲ PAPER AL: UP (@ask) | ▼ PAPER AL: DOWN (@ask))
│   ├── Tab 2: Altın & Hisse Spot (GoldPanel + StocksPanel)
│   │   ├── Üst 2 Kart: Gram Altın (₺ + USD, "Binance 7/24: PAXG×USDTTRY") & Ons Altın (PAXGUSDT)
│   │   └── ABD & BIST İzleme Tablosu (Tümü/ABD/BIST çipleri, "+ Sembol Ekle" satırı, TRY+USD fiyat, Sparkline, Tazelik/Önbellek rozeti, AL/SAT -> SpotOrderModal)
│   ├── Tab 3: Faiz Kasası (VaultPanel)
│   │   ├── USD Kasa Kartı + TRY Kasa Kartı (Anapara, Birikmiş Faiz, Yıllık % düzenleme, "+1 Gün İlerlet")
│   │   └── Hızlı Yatır / Çek Formu + Son Tahakkuk Geçmişi
│   └── Tab 4: Backtest (BacktestPanel)
│       ├── Parametre Formu (Sembol, 3/7/14/30 Gün, Başlangıç $, Min Edge %, Kelly Çarpanı, Çalıştır)
│       ├── In-Sample vs Out-of-Sample 4 KPI Kartı (Net Getiri, Win Rate, Sharpe, Maks. DD)
│       └── Backtest EquityCurveChart + Önceki Çalışmalar Listesi
├── BottomDock (.bottom-grid — her sekmede altta görünür)
│   ├── PositionsHistoryTable (Açık / Tümü / Kapanan + Varlık Türü filtresi + Erken Kapat/Sat + CSV İndir)
│   └── EquityCurveChart (TradingView lightweight-charts v5 + 1G/7G/30G/Tümü seçici)
├── Modals & Overlays
│   ├── SettingsModal (Başlangıç bakiyesi, Risk kalkanları, TP/SL %, Komisyon % + 2 adımlı Portföyü Sıfırla)
│   ├── SpotOrderModal (Altın/Hisse Al-Sat, tutar/adet, komisyon önizleme, Piyasa Kapalı uyarısı)
│   └── Toast (Sağ altta `role="status" aria-live="polite"`, 2.6 sn)
└── Footer (Tek satır sanal simülasyon & yatırım tavsiyesi değildir notu)
```

### 3.1. `EquityCurveChart` (`lightweight-charts` v5) Entegrasyon Notu

- **Kütüphane:** `lightweight-charts` `^5.x` (Apache-2.0). React'ta `useRef<HTMLDivElement>` + `useEffect` ile sarılır, `ResizeObserver` ile konteyner genişliğine dinamik uyum sağlar (`height: 240px`).
- **Renk Eşleşmesi:**
  - `layout.background`: `{ type: ColorType.Solid, color: '#0a1019' }`
  - `layout.textColor`: `'#a8b8ce'`
  - `grid.vertLines / horzLines`: `'#192436'`
  - `AreaSeries`: `lineColor: '#34d399'`, `topColor: 'rgba(16, 185, 129, 0.30)'`, `bottomColor: 'rgba(16, 185, 129, 0.00)'`, `lineWidth: 2`.
- **Canlı Güncelleme:** Yeni equity snapshot geldiğinde tüm grafiği yeniden kurmak yerine `series.update({ time, value })` çağrılır.
- **Lisans Gereği Atıf:** `attributionLogo: true` varsayılanı **kapatılmaz** (Apache-2.0 uyumu).
- **Yeniden Kullanım:** Aynı `EquityCurveChart` bileşeni hem alt dock'taki Canlı Portföy Eğrisinde (`#14`) hem `BacktestPanel` içinde (`#15`) kullanılır.

### 3.2. `SettingsModal` ve Portföy Sıfırlama Akışı

- Üst bardaki `⚙ Ayarlar` düğmesiyle `<dialog>` (veya odak tuzaklı modal) açılır; `Esc` ile kapanır.
- **Bölüm 1 — Risk & İşlem Parametreleri:** Başlangıç bakiyesi ($), Maks. açık pozisyon, Maks. pencere riski (%), Min net edge (%), Maks. spread (%), Varsayılan TP (%), Varsayılan SL (%), Spot komisyon (%). Hatalı alanlar `422` veya istemci doğrulamasında alan altında `rose-bright` metinle gösterilir.
- **Bölüm 2 — Tehlikeli Bölge (Portföyü Sıfırla):** İç içe ikinci modal açmak yerine aynı modal içinde ikinci adıma (veya genişleyen onay kutusuna) geçilir:
  - *"Ne olacak?"* özeti: Açık pozisyonlar, tüm işlem geçmişi, faiz kasaları ve portföy eğrisi silinir; nakit seçilen başlangıç bakiyesine döner.
  - Açılışta odak **"Vazgeç"** düğmesindedir; birincil yıkıcı düğme `"Evet, Portföyü Sıfırla"` (`rose` stil).

---

## 4. Etkileşim Durumları ve Kenar Durumları

| Durum | Görsel ve Davranışsal Kural |
|---|---|
| **Hover (Üzerine Gelme)** | Düğme zeminleri `--bg-elevated` olur; tablo satırları `rgba(255,255,255,0.025)`; UP/DOWN düğmeleri `filter: brightness(1.12)`. |
| **Odak (`:focus-visible`)** | Tüm etkileşimli öğelerde `outline: 2px solid #38bdf8; outline-offset: 2px`. |
| **Aktif Sinyal Vurgusu** | Net edge eşiği geçildiğinde coin kartı kenarlığı `--emerald` (UP) veya `--rose` (DOWN) olur; üst rozet `▲ UP +256 BPS` / `▼ DN +184 BPS` gösterir (yalnız renk değil yön ikonu + metin). |
| **Risk Kalkanı Engeli** | Kalkan tetiklendiğinde (örn. son 30 sn, max pozisyon dolu, spread yüksek) kartta kehribar `⚠ KALKAN: <kısa neden>` rozeti çıkar; Auto-Trade açmaz, manuel düğmeler `disabled` olmaz ancak tıklanınca veya tooltip/alt metinde neden açıkça yazılır (yetersiz bakiyede düğme `aria-disabled` + neden). |
| **Piyasa Kapalı / Gecikmeli (Yahoo 429)** | Hisse satırında ve `SpotOrderModal` üstünde kehribar rozet: `Önbellek (Piyasa Kapalı)` veya `Gecikmeli (Önbellek)`; işlem engellenmez ama kullanıcı son bilinen fiyattan sanal emir verdiğini açıkça görür. |
| **WS Bağlantı Durumları** | Bağlı: yeşil `● CANLI AKIŞ` + `WS: 14ms`; Yeniden bağlanıyor: kehribar `● YENİDEN BAĞLANIYOR...`; Kopuk/REST Yedek: kırmızı `● BAĞLANTI YOK (REST YEDEK)`. |
| **Yükleniyor (Loading)** | Tam ekran dönen çark (spinner) kullanılmaz. İlk yüklemede KPI ve coin kartlarında sabit yükseklikli iskelet (skeleton) yer tutucular; Backtest çalışırken yalnızca "Çalıştır" düğmesi devre dışı + `"Hesaplanıyor..."` metni. |
| **Boş Durum (Empty State)** | Pozisyon yoksa: `"Henüz açık pozisyon yok. Kripto Quant veya Altın/Hisse sekmesinden ilk sanal işleminizi açabilirsiniz."` Filtrede sonuç yoksa: `"Seçili filtreye uyan işlem bulunamadı"` + `"Filtreleri Temizle"` düğmesi. |
| **Hata Durumu (API / Form)** | Emir veya API hatasında kırmızı kenarlıklı toast (`role="alert"`) + form içi alan hatası; mevcut ekran verisi silinmez. |

---

## 5. Erişilebilirlik (WCAG 2.2 AA)

- **Kontrast:** Tüm metin/zemin çiftleri ≥4.5:1 (`impeccable` ile doğrulandı).
- **Dokunma Hedefleri:** Mobil görünümde (`≤680px`) tüm düğmeler, sekmeler ve form alanları `min-height: 44px`; masaüstünde ana işlem düğmeleri `40–44px`.
- **Anlamı Yalnız Renkle Vermeme:** Pozitif/negatif değerlerde `+`/`−` ve `▲`/`▼` ikonları; durum rozetlerinde ikon + metin (`CANLI AKIŞ`, `SİNYAL YOK`, `Piyasa Kapalı`).
- **Semantik Yapı:** Tek `<h1>` (üst bar), bölüm başlıkları `<h2>`, sekmelerde `role="tablist"` / `role="tab"` / `aria-selected` / `role="tabpanel"`, Auto-Trade düğmesinde `aria-pressed`, bildirimlerde `aria-live="polite"`, dekoratif sparkline SVG'lerde `aria-hidden="true"`, Equity Curve'de açıklayıcı `aria-label`.
- **Yatay Kaydırma Koruması:** Tüm `.table-wrap` kaplarında `position: relative; overflow-x: auto;` bulunur; 390px mobilde sayfa genişliği taşmaz.

---

## 6. `kod-yazici` İçin Uygulama Notları

- **Stil Altyapısı:** Bölüm 2'deki CSS değişkenleri `frontend/src/index.css` içinde `:root` olarak tanımlanıp Tailwind v4 `@theme` (veya `tailwind.config.ts`) ile eşlenir; böylece bileşenler hem Tailwind sınıflarını hem kesin tokenları tutarlı kullanır.
- **Referans Şablon:** Görsel yerleşim ve bileşen oranları için [`docs/tasarim/sablonlar/secenek-a-quant-terminal.html`](sablonlar/secenek-a-quant-terminal.html) birebir görsel rehberdir.
- **Etkilenen / Oluşturulacak Dosyalar (`#11`–`#15`):**
  - `#11`: `frontend/src/index.css`, `frontend/src/App.tsx`, `frontend/src/hooks/useMarketStream.ts`, `frontend/src/api/client.ts`, `frontend/src/components/KpiHeader.tsx`, `frontend/src/components/SettingsModal.tsx`
  - `#12`: `frontend/src/components/CryptoQuantPanel.tsx`, `frontend/src/components/CoinOptionCard.tsx`, `frontend/src/components/SvgSparkline.tsx`
  - `#13`: `frontend/src/components/GoldPanel.tsx`, `frontend/src/components/StocksPanel.tsx`, `frontend/src/components/VaultPanel.tsx`, `frontend/src/components/SpotOrderModal.tsx`
  - `#14`: `frontend/src/components/EquityCurveChart.tsx`, `frontend/src/components/AllocationChart.tsx`, `frontend/src/components/PositionsHistoryTable.tsx`
  - `#15`: `frontend/src/components/BacktestPanel.tsx` *(ortak `EquityCurveChart` yeniden kullanılır)*
- **Dikkat Edilecek Noktalar:**
  - `SvgSparkline` ve `AllocationChart` için harici grafik kütüphanesi eklenmez (saf React + SVG, 0 KB ek yük).
  - Sayısal formatlayıcı (`formatUsd`, `formatTry`, `formatPct`, `formatBps`) tek bir `frontend/src/utils/format.ts` modülünde toplanır ve negatiflerde `−` (`\u2212`) üretir.
  - `SettingsModal` ve `SpotOrderModal` açıldığında odak ilk alana/Vazgeç'e gider, `Esc` ile kapanır.

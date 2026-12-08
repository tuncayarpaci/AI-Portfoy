# AI-PortFöy (QuantPaperTerminal) Mobil Uygulaması — Yazılım Tasarım Dokümanı

**Sürüm:** 1.0  
**Tarih:** 2026-12-07  
**Durum:** Onaylı Tasarım (Kodlama Öncesi — Faz 1 Çekirdek MVP)  
**Hedef Dizin:** `mobile/` (mevcut `backend/` ve `frontend/` dizinlerine dokunulmaz)  
**Referanslar:**
- Proje Kuralları: `CLAUDE.md`
- Teknoloji Araştırması: `docs/arastirma/ai-portfoy-mobil.md`
- İş Listesi: `docs/isler/ai-portfoy-mobil.md`
- Onaylanan Arayüz Şablonu: `docs/tasarim/sablonlar/mobil-secenek-a.html` (**Seçenek A — Koyu Terminal Pro**)
- Mevcut Web API İstemcisi & Tipleri: `frontend/src/api/client.ts`, `frontend/src/types/api.ts`
- Mevcut WebSocket & Snapshot Ucu: `backend/app/routers/market.py`
- Arka Uç / Web Tasarımı: `docs/sistem/YAZILIM_TASARIMI.md`

> **Not:** `mobile/` dizini henüz oluşturulmamıştır. Bu belgedeki tüm `mobile/` dosya yolları, bileşen imzaları ve modül sınırları kodlama öncesi kesin uygulama sözleşmesidir. Mevcut backend ve web ön yüzüne yapılan her iddia ilgili `dosya:satır` referansıyla doğrulanmıştır.

---

## 1. Amaç ve Kapsam

**AI-PortFöy Mobil**, mevcut `https://portfoy.appcook.store` FastAPI + React/Vite sanal portföy ve **Sen vs YZ** terminalinin mobil istemcisidir. Gerçek para veya borsa API anahtarı içermez; mevcut arka uç REST ve `/ws/market` uçlarına doğrudan bağlanır.

### 1.1. Kesinleşmiş Mimari ve Tasarım Kararları
- **Tasarım Sistemi:** Seçenek A (**Koyu Terminal Pro**, `docs/tasarim/sablonlar/mobil-secenek-a.html`). Sabit 5 öğeli alt çubuk: `Arena`, `Portföy`, ortada yeşil `Al / Sat` modal tetikleyicisi, `Piyasalar`, `Faiz`.
- **Teknoloji Yığını:** Expo + Expo Router (TypeScript `strict: true`, `typedRoutes`), `@tanstack/react-query` v5 (sunucu durumu) + `zustand` v5 (canlı WS/istemci durumu), `react-native-gifted-charts` (çift çizgili Sen vs YZ grafiği) + saf `react-native-svg` (`MiniSparkline`), saf `StyleSheet` + `src/theme/tokens.ts`, `jest-expo` + `@testing-library/react-native`.
- **Backend Kuralı:** `backend/` ve `frontend/` dizinlerinde hiçbir değişiklik yapılmaz. Tek konteyner (`uvicorn --workers 1`, `mem_limit: 384m`, `CLAUDE.md:18-25`) ve `MAX_WS_CONNECTIONS = 20` (`backend/app/routers/market.py:15`) sınırını korumak için mobil istemci arka plana alındığında WebSocket bağlantısını anında kapatır.
- **Test & Dağıtım:** Hızlı cihaz önizlemesi için **Expo Go**; Android dağıtımı için **EAS Build `preview` profili** (`buildType: "apk"`).

### 1.2. Faz 1 MVP Kapsamı ve Kabul Ölçütleri
1. **Sen vs YZ Arena:** Üst düello KPI şeridi (Sen vs YZ bakiye, getiri %, lider rozeti, alpha farkı), 1G/7G/30G/Tümü çift çizgili getiri grafiği, 3 adet tek-tık Hızlı Portföy Dağıtımı şablonu, manuel YZ turu tetikleme, YZ profil/aralık/otomatik anahtarı yönetimi ve Türkçe gerekçeli YZ karar akışı.
2. **Portföy:** Toplam bakiye (USD + TRY), kullanılabilir nakit, K/Z metrikleri, yatay varlık dağılım çubuğu, Açık Pozisyonlar (satırdan Hızlı Al/Sat modalına geçiş), İşlem Geçmişi, Bakiye Ekle (`top-up`) ve onaylı Portföyü Sıfırla (`reset`).
3. **Canlı Piyasalar:** 6 varlık sınıfı filtresi (`BIST`, `ABD`, `Dünya`, `Kripto`, `Altın/Emtia`, `TEFAS/Fon` + `Tümü`), anlık arama, canlı altın Ons/Gram bandı, `FlatList` satırlarında canlı fiyat + `MiniSparkline`, Yahoo/TEFAS sembol ekleme ve onaylı silme.
4. **Hızlı Al/Sat Modalı:** Her yerden (alt çubuktaki orta `Al / Sat` butonu, Piyasalar satırı veya Portföy pozisyonu) açılan `app/trade.tsx` modalı; `AL`/`SAT` yönü, `USD Tutar`/`Adet` modu, hızlı tutar/yüzde çipleri, anlık komisyon/miktar/yerel tutar hesabı, nakit/adet aşımı engeli, piyasa kapalı uyarısı ve emir gönderimi.
5. **Faiz Kasası:** USD ve TRY kasaları (anapara, biriken faiz, günlük tahmini getiri), yıllık faiz oranı güncelleme (`0–200%`), yatır/çek/tümünü çek, `+1/+7/+30 Gün` faiz işletme simülasyonu ve son kasa hareketleri.

**Üst Düzey Kabul Ölçütleri:**
- `cd mobile && npm run typecheck && npm test && npx expo install --check` sıfır hata ile geçer.
- Uygulama arka plana (`background`/`inactive`) alındığında `/ws/market` soketi anında kapanır; `1013` kodunda 5 sn aralıklı `GET /api/market/snapshot` yedeğine düşer.
- Her mutasyon (Al/Sat, Hızlı Dağıtım, YZ turu, Bakiye Ekle, Sıfırla, Faiz işlemleri) sonrası ilgili tüm TanStack Query anahtarları tutarlı biçimde tazelenir.

### 1.3. Kapsam Dışı (Faz 2 ve Sonrası)
- 15dk Kripto Dijital Opsiyonlar (`/api/options/*`).
- Walk-Forward REA Backtest (`/api/backtest/*`).
- LLM API anahtarı / sağlayıcı yapılandırma formu (`/api/ai/llm-*`); MVP'de yalnızca aktif motor/model etiketi salt okunur gösterilir.
- Çoklu kullanıcı, Google OAuth girişi, yönetici onayı, push bildirimi, offline emir kuyruğu ve CSV dışa aktarım.

---

## 2. Dizin, Modül Yapısı ve Tasarım Token'ları

### 2.1. `mobile/` Dizin Ağacı

```text
mobile/
├── app.json                                  # Expo yapılandırması (dark UI, Expo Router, typedRoutes, bundle/package ID)
├── eas.json                                  # EAS Build profilleri (development, preview APK, production)
├── package.json                              # Bağımlılıklar ve betikler (start, android, ios, test, typecheck)
├── tsconfig.json                             # strict: true, path alias (@/* -> src/*)
├── jest.config.js                            # jest-expo preset, transformIgnorePatterns, setupFilesAfterEnv
├── jest.setup.ts                             # Global mock'lar (react-native-svg, linear-gradient, gifted-charts, AppState)
├── .env.example                              # EXPO_PUBLIC_API_BASE_URL şablonu (sır içermez)
├── README.md                                 # Kurulum, Expo Go, EAS preview APK ve test kılavuzu
├── app/                                      # Expo Router dosya tabanlı rotalar
│   ├── _layout.tsx                           # Kök layout: SafeAreaProvider, QueryProvider, AppHeader, WS yaşam döngüsü, Stack
│   ├── trade.tsx                             # Modal ekranı: Hızlı Al/Sat (her yerden açılır)
│   └── (tabs)/
│       ├── _layout.tsx                       # 5 öğeli sabit alt çubuk (Arena, Portföy, [Al/Sat CTA], Piyasalar, Faiz)
│       ├── index.tsx                         # Sekme 1: Sen vs YZ Arena
│       ├── portfolio.tsx                     # Sekme 2: Portföy
│       ├── trade-trigger.tsx                 # Orta CTA için boş yer tutucu rota (press'te /trade modalını açar)
│       ├── markets.tsx                       # Sekme 4: Canlı Piyasalar
│       └── vault.tsx                         # Sekme 5: Faiz Kasası
└── src/
    ├── config/
    │   └── env.ts                            # EXPO_PUBLIC_API_BASE_URL + türetilmiş WS_URL yardımcısı
    ├── theme/
    │   └── tokens.ts                         # Seçenek A renk, boşluk (4px), yarıçap, tipografi ve tabular-nums token'ları
    ├── types/
    │   └── api.ts                            # MVP REST ve MarketTick (+ duel, ws_status) TypeScript sözleşmeleri
    ├── api/
    │   ├── client.ts                         # ApiError, 15sn timeout, normalizasyonlar ve tipli REST metotları
    │   └── queryKeys.ts                      # Merkezi TanStack Query anahtar fabrikası ve invalidation yardımcıları
    ├── providers/
    │   ├── QueryProvider.tsx                 # QueryClient, focusManager (AppState), varsayılan retry/staleTime
    │   └── ToastProvider.tsx                 # Global üst bildirim (success/error/info) context & Toast bileşeni
    ├── store/
    │   └── useMarketStore.ts                 # Singleton Zustand store: WS bağlantısı, AppState, backoff, 1013 REST fallback
    ├── utils/
    │   ├── format.ts                         # formatUsd, formatTry, formatPct, formatQty, formatTimeTr
    │   ├── orderMath.ts                      # Spot emir tahmini brüt/komisyon/adet/yerel tutar + istemci doğrulama
    │   └── marketCategories.ts               # 6 varlık sınıfı eşleme (resolveStockCategory) ve rozet etiketleri
    ├── components/
    │   ├── ui/                               # Ortak temel bileşenler
    │   │   ├── AppHeader.tsx                 # Sabit üst başlık (QP logosu, $/₺ kuru, WS gecikme/durum rozeti, fallback bandı)
    │   │   ├── ScreenContainer.tsx           # SafeArea + koyu tuval sarmalayıcısı
    │   │   ├── Card.tsx                      # Terminal kart konteyneri ve başlık şeridi
    │   │   ├── Badge.tsx                     # emerald/rose/ai/amber/neutral rozetleri
    │   │   ├── Button.tsx                    # primary/emerald/rose/outline/ghost butonları (min 44px dokunma hedefi)
    │   │   ├── ErrorBanner.tsx               # Hata bandı + "Tekrar Dene" aksiyonu
    │   │   ├── EmptyState.tsx                # Boş durum kartı + yönlendirme butonu
    │   │   └── SkeletonBox.tsx               # Yükleme yer tutucusu
    │   ├── charts/
    │   │   ├── DuelEquityChart.tsx           # react-native-gifted-charts çift çizgili Sen vs YZ eğrisi
    │   │   └── MiniSparkline.tsx             # Saf react-native-svg <Polyline /> + React.memo sparkline
    │   ├── arena/
    │   │   ├── DuelKpiHeader.tsx             # Sen vs YZ bakiye, getiri %, lider rozeti, alpha fark şeridi
    │   │   ├── QuickAllocateSection.tsx      # 3 Hızlı Dağıtım şablonu + onay diyaloğu
    │   │   ├── AiControlCard.tsx             # YZ tur çalıştır, otomatik anahtar, profil/aralık, aktif motor etiketi
    │   │   └── AiDecisionList.tsx            # Türkçe gerekçeli karar kartları + genişletilebilir aksiyon listesi
    │   ├── portfolio/
    │   │   ├── PortfolioSummaryCard.tsx      # 3'lü mini KPI + USD/TRY bakiye + realize/unrealize K/Z
    │   │   ├── AllocationBar.tsx             # Yatay varlık dağılım çubuğu ve lejant
    │   │   ├── TopUpModal.tsx                # Bakiye Ekle (hazır çipler + özel tutar)
    │   │   └── ResetPortfolioModal.tsx       # Portföyü Sıfırla (kapsam + başlangıç bakiyesi + açık onay)
    │   ├── markets/
    │   │   ├── GoldTickerStrip.tsx           # Canlı Ons USD ve Gram TRY altın kartları (WS selector)
    │   │   ├── MarketRow.tsx                 # React.memo FlatList satırı (sembol, sınıf, MiniSparkline, fiyat, %)
    │   │   └── AddSymbolModal.tsx            # Piyasa ipucu (AUTO/BIST/TEFAS/US) + sembol ekleme modalı
    │   ├── trade/
    │   │   ├── OrderSummaryBox.tsx           # Tahmini brüt, komisyon, adet, yerel tutar ve piyasa kapalı uyarısı
    │   │   └── SymbolPickerSheet.tsx         # Alt çubuktan sembolsüz açıldığında hızlı varlık seçici
    │   └── vault/
    │       ├── VaultAccountCard.tsx          # USD / TRY kasa kartı + yıllık oran düzenleme
    │       ├── VaultActionForm.tsx           # Yatır / Çek / Tümünü Çek formu
    │       └── VaultLedgerList.tsx           # Son kasa hareketleri listesi
    └── __tests__/
        ├── apiClient.test.ts
        ├── marketStore.test.ts
        ├── orderMath.test.ts
        ├── MiniSparkline.test.tsx
        ├── DuelEquityChart.test.tsx
        ├── DuelArena.test.tsx
        ├── AiControl.test.tsx
        ├── PortfolioScreen.test.tsx
        ├── MarketsScreen.test.tsx
        ├── TradeModal.test.tsx
        └── InterestVault.test.tsx
```

### 2.2. Modül Bağımlılık Yönü

Katmanlar tek yönlü bağımlılık kuralına uyar: ekranlar bileşenleri, store'u ve API/Query katmanını kullanır; `utils/`, `types/` ve `theme/` hiçbir üst katmana bağımlı değildir.

```mermaid
flowchart TD
    APP["app/ (Expo Router Ekranları & Layout)"] --> COMP["src/components/ (UI, Arena, Portföy, Piyasalar, Trade, Faiz, Grafikler)"]
    APP --> STORE["src/store/useMarketStore.ts (Zustand Singleton)"]
    APP --> PROV["src/providers/ (QueryProvider, ToastProvider)"]
    COMP --> API["src/api/ (client.ts, queryKeys.ts)"]
    COMP --> STORE
    COMP --> UTIL["src/utils/ (format, orderMath, marketCategories)"]
    COMP --> THEME["src/theme/tokens.ts"]
    STORE --> API
    STORE --> ENV["src/config/env.ts"]
    API --> ENV
    API --> TYPES["src/types/api.ts"]
    STORE --> TYPES
    UTIL --> TYPES
```

### 2.3. Seçenek A (`Koyu Terminal Pro`) Tasarım Token'ları (`src/theme/tokens.ts`)

Token değerleri onaylanan `docs/tasarim/sablonlar/mobil-secenek-a.html:11-43` dosyasından birebir alınır:

| Grup | Token | Değer | Kullanım |
| :--- | :--- | :--- | :--- |
| **Arka Plan** | `colors.bgCanvas` | `#080d14` | Ana tuval, grafik içi |
| | `colors.bgSurface` | `#0f1622` | Kart arka planı, modal |
| | `colors.bgSurface2` | `#141e2e` | İkincil blok, pozisyon kartı |
| | `colors.bgElevated` | `#1a2638` | Aktif sekme/dönem butonu, sınıf rozeti |
| | `colors.bgTabBar` | `#0b111c` | Sabit alt navigasyon çubuğu |
| **Kenarlık** | `colors.border` | `#223047` | Kart ve girdi kenarlığı |
| | `colors.borderSubtle` | `#192436` | Satır ayırıcıları |
| **Metin** | `colors.textPrimary` | `#f1f5f9` | Ana başlık ve rakamlar |
| | `colors.textSecondary` | `#a8b8ce` | Alt metinler, gerekçeler |
| | `colors.textMuted` | `#8b9bb4` | Bölüm etiketleri, zaman damgaları |
| **Anlamsal** | `colors.emerald` / `emeraldBright` | `#10b981` / `#34d399` | Pozitif getiri, AL butonu, Sen çizgisi |
| | `colors.emeraldCta` | `#047857` | Orta `Al / Sat` alt çubuk CTA'sı ve `QP` logosu |
| | `colors.rose` / `roseBright` | `#ef4444` / `#f87171` | Negatif getiri, SAT butonu, hata |
| | `colors.ai` / `aiBright` | `#8b5cf6` / `#c4b5fd` | YZ Fonu çizgisi ve rozetleri |
| | `colors.amber` / `amberBright` | `#f59e0b` / `#fbbf24` | Uyarı, WS fallback bandı, TRY faiz |
| | `colors.sky` | `#38bdf8` | Odak halkası, ABD/hisse vurgusu |
| **Ölçek** | `spacing` | `4, 8, 12, 16, 20, 24` | 4px tabanlı boşluk sistemi |
| | `radius` | `sm: 6, md: 10, lg: 12, sheet: 16` | Köşe yarıçapları |
| **Sayısal Tipografi** | `typography.monoNum` | `fontVariant: ['tabular-nums']` + platform mono (`Menlo` / `monospace`) | Tüm fiyat, bakiye, % ve adet alanlarında kaymayı önler |

---

## 3. Expo Router Navigasyon Ağacı

### 3.1. Rota Yapısı ve 5'li Alt Çubuk Tasarımı

Kullanıcı tarafından onaylanan Seçenek A tasarımındaki **5 öğeli sabit alt çubuk** düzeni Expo Router `Tabs` + kök `Stack` kombinasyonuyla kurulur:

```mermaid
flowchart TD
    ROOT["app/_layout.tsx (Root Stack + Providers + WS Lifecycle)"]
    ROOT --> TABS["app/(tabs)/_layout.tsx (5'li Sabit Alt Çubuk)"]
    ROOT --> TRADE["app/trade.tsx (presentation: 'modal' — Hızlı Al/Sat)"]

    TABS --> T1["1. index.tsx — Arena"]
    TABS --> T2["2. portfolio.tsx — Portföy"]
    TABS --> T3["3. trade-trigger.tsx — [Al / Sat] Yeşil Orta CTA"]
    TABS --> T4["4. markets.tsx — Piyasalar"]
    TABS --> T5["5. vault.tsx — Faiz"]

    T3 -. "tabPress preventDefault() -> router.push('/trade')" .-> TRADE
    T2 -. "Açık pozisyona dokunma (symbol, initialAction='SELL')" .-> TRADE
    T4 -. "Varlık satırına dokunma (symbol, initialAction='BUY')" .-> TRADE
```

### 3.2. Layout Sorumlulukları

- **`app/_layout.tsx` (Kök Layout):**
  - Sarmalayıcı sırası: `SafeAreaProvider` → `QueryProvider` → `ToastProvider` → `StatusBar style="light"`.
  - Uygulama açılışında `useMarketStore.getState().startLifecycle(queryClient)` çağrılır; unmount anında `stopLifecycle()` ile `AppState` dinleyicisi ve soket temizlenir.
  - Kök `Stack` ekranları:
    - `(tabs)`: `headerShown: false`.
    - `trade`: `presentation: 'modal'`, `headerShown: false`, `animation: 'slide_from_bottom'`, `contentStyle: { backgroundColor: 'transparent' }` (alttan açılan bottom-sheet görünümü + karartılmış backdrop).
- **`app/(tabs)/_layout.tsx` (Sekme Layout):**
  - Tüm sekmelerin üstünde ortak `AppHeader` (`QP AI-PortFöy`, canlı `$/₺` kuru, WS gecikme/durum rozeti ve `polling_fallback`/`offline` durumunda amber uyarı bandı) yer alır.
  - Sekme sırası (soldan sağa, kesinleşmiş karar):
    1. `index` → **Arena**
    2. `portfolio` → **Portföy**
    3. `trade-trigger` → **Al / Sat** (özel yeşil `#047857` yükseltilmiş/dolgun CTA stili; `listeners.tabPress` içinde `e.preventDefault()` çağırıp `router.push('/trade')` ile modalı açar, kendi boş ekranına asla geçmez)
    4. `markets` → **Piyasalar**
    5. `vault` → **Faiz**
  - Aktif sekmenin üst kenarında 2px `#34d399` vurgu çizgisi ve `rgba(16, 185, 129, 0.08)` arka plan (`mobil-secenek-a.html:859-871`). Dokunma hedefleri `minHeight: 50`.
- **`app/trade.tsx` Parametre Sözleşmesi (`useLocalSearchParams`):**
  - `symbol?: string` — Belirtilmişse (ör. `THYAO.IS`, `BTCUSDT`, `XAU_ONS`, `XAU_GRAM`) ilgili varlık `spotWatchlist` önbelleğinden + `positions` önbelleğinden yüklenir. Belirtilmemişse (alt çubuktaki orta `Al / Sat` butonuna basıldığında) varsayılan olarak `BTCUSDT` (veya portföydeki ilk açık pozisyon) seçili açılır ve üstte **Varlık Değiştir (`SymbolPickerSheet`)** düğmesi sunulur.
  - `action?: 'BUY' | 'SELL'` — Piyasalar satırından `'BUY'`, Portföy açık pozisyonundan `'SELL'` olarak gelir.

---

## 4. Veri Modeli, API İstemcisi ve Tip Sözleşmesi

### 4.1. İstemci Veri ve Durum Modeli

Mobil uygulama yerel veritabanı tutmaz; tüm kalıcı veriler FastAPI SQLite (WAL) arka ucundadır (`CLAUDE.md:27-30`). İstemcide iki ayrık durum katmanı vardır: TanStack Query önbelleği (sunucu durumu) ve Zustand `useMarketStore` (canlı WS/taşıma durumu).

```mermaid
erDiagram
    DUEL_OVERVIEW ||--|| DUEL_PORTFOLIO : "user & ai"
    DUEL_OVERVIEW ||--o| AI_CONFIG : "ai_config"
    DUEL_PORTFOLIO ||--o{ POSITION_ITEM : "open positions"
    PORTFOLIO_SUMMARY ||--o{ ALLOCATION_ITEM : "allocation"
    PORTFOLIO_SUMMARY ||--o{ POSITION_ITEM : "USER positions"
    PORTFOLIO_SUMMARY ||--o{ TRADE_ITEM : "USER trades"
    SPOT_WATCHLIST ||--o{ SPOT_STOCK_ITEM : "stocks & crypto"
    AI_DECISION_LOG ||--o{ AI_DECISION_ACTION : "actions"
    INTEREST_ACCOUNTS_RES ||--o{ INTEREST_ACCOUNT : "USD & TRY"
    INTEREST_ACCOUNTS_RES ||--o{ INTEREST_LEDGER_ITEM : "recent_ledger"
    MARKET_TICK ||--o| DUEL_BRIEF : "duel live patch"
    MARKET_TICK ||--o| GOLD_QUOTE : "gold live patch"
```

### 4.2. Mevcut REST Uçları Envanteri (MVP Kapsamı)

Tüm uçlar mevcut backend ile birebir uyumludur (`frontend/src/api/client.ts:218-446` ve `backend/app/routers/market.py:88-90` doğrulandı):

| Alan | Yöntem & Yol | İstemci Metodu | Referans |
| :--- | :--- | :--- | :--- |
| Sağlık & Canlı Yedek | `GET /api/health` | `getHealth()` | `frontend/src/api/client.ts:219` |
| | `GET /api/market/snapshot` | `getMarketSnapshot()` | `backend/app/routers/market.py:88-90` |
| Arena & YZ | `GET /api/duel/overview` | `getDuelOverview()` | `frontend/src/api/client.ts:372-390` |
| | `GET /api/duel/equity-curve?range=1d\|7d\|30d\|all` | `getDuelEquityCurve(range)` | `frontend/src/api/client.ts:392-401` |
| | `POST /api/duel/quick-allocate` | `quickAllocateUser(preset)` | `frontend/src/api/client.ts:403-407` |
| | `POST /api/duel/top-up` | `topUpBothPortfolios(amountUsd)` | `frontend/src/api/client.ts:409-413` |
| | `POST /api/ai/run` | `runAiTurn()` | `frontend/src/api/client.ts:415-420` |
| | `GET /api/ai/decisions?limit=20` | `getAiDecisions(limit)` | `frontend/src/api/client.ts:422-428` |
| | `GET /api/ai/config` | `getAiConfig()` | `frontend/src/api/client.ts:430-433` |
| | `PUT /api/ai/config` | `updateAiConfig(payload)` | `frontend/src/api/client.ts:435-446` |
| Portföy | `GET /api/portfolio/summary` | `getPortfolioSummary()` | `frontend/src/api/client.ts:223` |
| | `GET /api/portfolio/settings` | `getPortfolioSettings()` | `frontend/src/api/client.ts:225` |
| | `POST /api/portfolio/reset` | `resetPortfolio(initialBalanceUsd, scope)` | `frontend/src/api/client.ts:233-240` |
| | `GET /api/positions?status=open&asset_type=all&portfolio_id=USER` | `getPositions(status, assetType, portfolioId)` | `frontend/src/api/client.ts:247-256` |
| | `GET /api/trades?asset_type=all&limit=100&offset=0&portfolio_id=USER` | `getTrades(assetType, limit, offset, portfolioId)` | `frontend/src/api/client.ts:258-268` |
| Piyasalar & Spot | `GET /api/spot/watchlist` | `getSpotWatchlist()` | `frontend/src/api/client.ts:290` |
| | `POST /api/spot/watchlist` | `addWatchlistSymbol(symbol, marketHint)` | `frontend/src/api/client.ts:292-302` |
| | `DELETE /api/spot/watchlist/{symbol}` | `removeWatchlistSymbol(symbol)` | `frontend/src/api/client.ts:304-307` |
| | `POST /api/spot/order` | `placeSpotOrder(payload)` | `frontend/src/api/client.ts:309-313` |
| Faiz Kasası | `GET /api/interest/accounts?portfolio_id=USER` | `getInterestAccounts(portfolioId)` | `frontend/src/api/client.ts:315-318` |
| | `PUT /api/interest/accounts/{currency}` | `updateInterestRate(currency, annualRatePct)` | `frontend/src/api/client.ts:320-327` |
| | `POST /api/interest/deposit` | `depositInterest(currency, amountUsd)` | `frontend/src/api/client.ts:329-333` |
| | `POST /api/interest/withdraw` | `withdrawInterest(currency, amountLocal, withdrawAll)` | `frontend/src/api/client.ts:335-343` |
| | `POST /api/interest/accrue` | `accrueInterest(days)` | `frontend/src/api/client.ts:345-353` |

### 4.3. `mobile/src/types/api.ts` Farklılıkları ve Eklemeler
`frontend/src/types/api.ts` içindeki MVP tipleri taşınır; ek olarak `backend/app/routers/market.py:54-85` doğrulamasıyla web tipinde eksik olan canlı alanlar `MarketTick` arayüzüne eklenir:
- `ws_status?: 'CONNECTED' | 'RECONNECTING' | 'DISCONNECTED' | string` (`backend/app/routers/market.py:67`)
- `duel?: { user_equity_usd: number; ai_equity_usd: number; leader: 'USER' | 'AI' | 'TIE'; spread_pct: number }` (`backend/app/routers/market.py:54-62,84`)

### 4.4. `mobile/src/api/client.ts` Sözleşmesi (Hata, Timeout ve Normalizasyonlar)
1. **Taban URL Birleştirme:** Her istek `env.apiBaseUrl` (varsayılan `https://portfoy.appcook.store`, sondaki `/` temizlenmiş) + yol biçiminde oluşturulur.
2. **Zaman Aşımı (`AbortController`):**
   - Standart REST istekleri: `15_000 ms` (`15 sn`).
   - `POST /api/ai/run` ve `POST /api/duel/quick-allocate`: `45_000 ms` (`45 sn` — LLM çağrısı veya çoklu sembol yürütmesi sürebilir).
   - Süre aşımında `AbortError` yakalanır ve `new ApiError('Sunucu yanıt vermedi (zaman aşımı). Bağlantınızı kontrol edin.', 408, 'TIMEOUT')` fırlatılır.
   - Ağ kopukluğunda (`TypeError: Network request failed`) `new ApiError('Sunucuya ulaşılamıyor. İnternet bağlantınızı kontrol edin.', 0, 'NETWORK_ERROR')` fırlatılır.
3. **`ApiError` Ayrıştırma (`frontend/src/api/client.ts:41-79` ile birebir):**
   - `status`, `code`, `message` alanlarını taşır.
   - FastAPI `detail` alanı `string` ise doğrudan alınır; Pydantic doğrulama dizisi (`Array.isArray(body.detail)`) ise `body.detail[0]?.msg` alınır.
4. **Zorunlu Normalizasyon Fonksiyonları (`frontend/src/api/client.ts:87-179,372-446`):**
   - `normalizeAiConfig(raw)`: `ai_enabled ?? enabled`, `ai_risk_profile ?? risk_profile`, `ai_schedule_minutes ?? interval_minutes`, `llm_model ?? model_name`, `ai_last_run_at ?? last_run_at` ve `engine_mode` (`LLM_<PROVIDER>` veya `QUANT_BUILTIN`) türetimi.
   - `normalizeDecisionLog(raw)`: İç içe `raw.decision` nesnesini düzleştirir; `id ?? decision_id`, `created_at ?? ts`, `latency_ms ?? duration_ms`, `engine_mode` + `provider` birleştirmesi.
   - `normalizeEquityPoints(rawList)`: `time` (sn) veya `ts_ms` (`Math.floor(ts_ms / 1000)`) ve `value ?? equity_usd` dönüşümü; sonlu (`Number.isFinite`) olmayan noktaları eler.
   - `getDuelOverview()`: `user.open_positions_count ?? user.win_rate?.open_count` yedeği ve `ai_config` normalizasyonu.
   - `getPositions` / `getTrades` / `getAiDecisions`: Dizi veya sarılı nesne (`{ positions }`, `{ trades }`, `{ decisions }`) yanıtlarının her ikisini de kabul eder.
   - `updateAiConfig(payload)`: İstemci alan adlarını (`enabled`, `risk_profile`, `interval_minutes`) backend'in beklediği `ai_enabled`, `ai_risk_profile`, `ai_schedule_minutes` anahtarlarına çevirerek `PUT /api/ai/config` gönderir.

### 4.5. İstemci İş Mantığı Yardımcıları
- **`src/utils/orderMath.ts` (`frontend/src/components/SpotOrderModal.tsx:66-93` ile birebir):**
  - `estUsd = mode === 'usd' ? numericVal : numericVal * priceUsd`
  - `estFeeUsd = estUsd * (spotFeePct / 100)`
  - `estQty = mode === 'qty' ? numericVal : Math.max(0, (estUsd - estFeeUsd) / priceUsd)`
  - `estLocal = currency === 'TRY' ? estUsd * fxRate : estUsd`
  - Doğrulama: `numericVal <= 0` engeli; `BUY` modunda `estUsd > cashUsd` (mode `'usd'` veya `'qty'` fark etmeksizin) engeli; `SELL` modunda `estQty > heldQuantity + 1e-8` engeli.
- **`src/utils/marketCategories.ts` (`frontend/src/components/SpotMarketTab.tsx:40-75` ile birebir):**
  - `resolveStockCategory(item)` fonksiyonu `asset_type` ve `market` alanlarına göre 6 sınıfa (`BIST_STOCK`, `US_STOCK`, `WORLD_STOCK`, `CRYPTO_SPOT`, `GOLD_COMMODITY`, `TEFAS_FUND`) eşler.

---

## 5. Canlı Veri, WebSocket ve Önbellek Mimarisi

### 5.1. Singleton Zustand `useMarketStore` (`src/store/useMarketStore.ts`)

Sunucudaki `MAX_WS_CONNECTIONS = 20` (`backend/app/routers/market.py:15`) sınırını korumak ve 1 saniyelik tick'lerde tüm React ağacının yeniden çizilmesini engellemek için WebSocket yaşam döngüsü React bileşenleri dışında tekil (singleton) Zustand store'unda tutulur.

**Store Durumu (State):**
- `connectionState: 'idle' | 'connecting' | 'connected' | 'reconnecting' | 'polling_fallback' | 'background_paused' | 'offline'`
- `wsLatencyMs: number | null`
- `binanceConnected: boolean`
- `usdTry: number | null`
- `gold: MarketTick['gold'] | null`
- `duel: MarketTick['duel'] | null`
- `lastTickAtMs: number | null`
- `reconnectAttempt: number`

**Eylemler (Actions):**
- `startLifecycle(queryClient)`: `AppState.addEventListener('change', ...)` kaydını bir kez yapar (idempotent) ve uygulama `active` ise `connect()` başlatır.
- `stopLifecycle()`: Dinleyiciyi kaldırır, zamanlayıcıları (`reconnectTimer`, `pollTimer`) temizler ve soketi kapatır.
- `connect()`: Mevcut soket varsa kapatır, `env.wsUrl` (`wss://portfoy.appcook.store/ws/market`) ile yeni `WebSocket` açar.
- `retryNow()`: Kullanıcı amber uyarı bandındaki "Yeniden Dene" butonuna bastığında polling yedeğini durdurur, `reconnectAttempt = 0` yapar ve anında `connect()` dener.
- `applyTick(tick)`: Gelen `MarketTick` (WS veya REST snapshot) yükünü yalnızca değişen alanlara (`usdTry`, `gold`, `duel`, `wsLatencyMs`, `binanceConnected`, `lastTickAtMs`) yazar.

### 5.2. `AppState` ve Bağlantı Durum Makinesi

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> connecting : startLifecycle() [AppState == active]
    connecting --> connected : ws.onopen / ilk market_tick
    connecting --> polling_fallback : ws.onclose(code == 1013)
    connecting --> reconnecting : ws.onclose(code != 1013) veya onerror

    connected --> background_paused : AppState -> background / inactive [ws.close(1000)]
    connected --> polling_fallback : ws.onclose(code == 1013)
    connected --> reconnecting : ws.onclose(code != 1013)

    reconnecting --> connecting : exponential backoff (1s, 2s, 4s, 8s, 16s, 30s)
    reconnecting --> background_paused : AppState -> background / inactive [timer temizle]

    polling_fallback --> polling_fallback : her 5sn GET /api/market/snapshot
    polling_fallback --> connecting : 60sn sonra WS yeniden yoklama veya retryNow()
    polling_fallback --> background_paused : AppState -> background / inactive [pollTimer temizle]
    polling_fallback --> offline : 3 ardışık REST snapshot hatası

    offline --> connecting : retryNow() veya AppState -> active
    background_paused --> connecting : AppState -> active [+ kritik query invalidation]
```

**Kritik Koruma Kuralları:**
1. **Arka Planda Anında Kapatma:** `AppState` `'background'` veya `'inactive'` olduğunda aktif soket `ws.close(1000, 'app_background')` ile hemen kapatılır; bekleyen backoff veya polling zamanlayıcıları iptal edilir.
2. **Üstel Geri Çekilme (Exponential Backoff):** Normal kopmalarda gecikme `Math.min(30_000, 1000 * 2 ** attempt) + jitter(0..300ms)` olarak hesaplanır (1s → 2s → 4s → 8s → 16s → 30s tavan). Başarılı bağlantıda `attempt` sıfırlanır.
3. **`1013` Kodu ve 5sn REST Fallback:** `backend/app/routers/market.py:97` soketi `code=1013` ile kapattığında store yeniden WS fırtınası başlatmaz; doğrudan `polling_fallback` moduna geçip **5 saniyede bir** `GET /api/market/snapshot` çağırır ve gelen `MarketTick` yükünü aynı `applyTick()` ile işler. Her 60 saniyede bir (veya kullanıcı "Yeniden Dene"ye bastığında) WS tekrar yoklanır.
4. **Ön Plana Dönüş Tazelenmesi:** Uygulama `background_paused` durumundan `active` durumuna döndüğünde `connect()` çağrılır ve TanStack Query üzerinden `duelOverview`, `portfolioSummary`, `spotWatchlist` anahtarları `invalidateQueries` ile tazelenir.

### 5.3. Seçici Render (Selector) Disiplini
1 saniyelik tick'lerde performans kaybını önlemek için bileşenler tüm store'a abone olmaz:
- `AppHeader` → yalnızca `usdTry`, `wsLatencyMs`, `connectionState`.
- `DuelKpiHeader` → yalnızca `duel`.
- `GoldTickerStrip` → yalnızca `gold` ve `usdTry`.
- `FlatList` satırları (`MarketRow`) → store'a abone olmaz; `spotWatchlist` Query verisini `React.memo` ile alır.

### 5.4. TanStack Query Anahtarları ve Mutasyon Invalidation Matrisi

`src/api/queryKeys.ts` tek kaynaklı anahtar fabrikasını sunar. `QueryClient` varsayılanları: `staleTime: 10_000`, `gcTime: 5 * 60_000`, `retry: (count, err) => !(err instanceof ApiError && err.status >= 400 && err.status < 500) && count < 2`.

| Mutasyon | Çağrılan Uç | Invalidate Edilecek Query Anahtarları |
| :--- | :--- | :--- |
| Hızlı Al/Sat Emri | `POST /api/spot/order` | `portfolio.summary`, `portfolio.positions`, `portfolio.trades`, `duel.overview`, `duel.equityCurve` |
| Hızlı Portföy Dağıtımı | `POST /api/duel/quick-allocate` | `duel.overview`, `duel.equityCurve`, `portfolio.summary`, `portfolio.positions`, `portfolio.trades`, `interest.accounts` |
| YZ Turu Çalıştır | `POST /api/ai/run` | `duel.overview`, `duel.equityCurve`, `ai.decisions`, `ai.config` |
| YZ Ayarı Güncelle | `PUT /api/ai/config` | `ai.config`, `duel.overview` |
| Bakiye Ekle (`top-up`) | `POST /api/duel/top-up` | `duel.overview`, `duel.equityCurve`, `portfolio.summary` |
| Portföyü Sıfırla | `POST /api/portfolio/reset` | `duel.all`, `portfolio.all`, `interest.accounts`, `ai.decisions` |
| Sembol Ekle / Sil | `POST/DELETE /api/spot/watchlist` | `spot.watchlist` |
| Faiz Oran / Yatır / Çek / İşlet | `PUT/POST /api/interest/*` | `interest.accounts`, `portfolio.summary`, `duel.overview` |

---

## 6. Grafik & Sparkline Bileşen Tasarımı

### 6.1. `DuelEquityChart` (`src/components/charts/DuelEquityChart.tsx`)
- **Kütüphane:** `react-native-gifted-charts` (`LineChart`) + `react-native-svg` + `expo-linear-gradient`.
- **Seri Yapısı (`dataSet`):**
  - Seri 0 (**Sen**): `color: '#34d399'`, `thickness: 2`, alan dolgusu `rgba(16, 185, 129, 0.14)` → şeffaf.
  - Seri 1 (**YZ Fonu**): `color: '#a78bfa'`, `thickness: 2`, kesikli veya ince ikincil vurgu.
- **Zaman Hizalama:** Backend `user` ve `ai` serileri farklı uzunlukta dönerse, kısa olan seri son değeriyle veya ortak zaman damgası örneklemesiyle hizalanır; `maxPoints = 90` üstü uzun seriler görsel yoğunluğu korumak için eşit aralıklı örneklenir (downsampling, ilk ve son nokta daima korunur).
- **Dokunma ve Kenar Taşma Koruması:**
  - `ScrollView` dikey kaydırmasını bozmamak için `pointerConfig.activatePointersOnLongPress = true` ve `autoAdjustPointerLabelPosition = true` kullanılır.
  - `pointerColorsForDataSet: ['#34d399', '#a78bfa']`.
  - Son veri noktasının sağ kenarda kesilmemesi için `endSpacing={18}`, `initialSpacing={8}` ve kapsayıcı genişliğine (`onLayout`) göre dinamik `spacing` hesaplanır.
  - Özel `pointerLabelComponent`: seçili zaman damgası (`formatTimeTr`), Sen USD, YZ USD ve anlık farkı koyu kart (`#141e2e`, kenarlık `#223047`) içinde gösterir.
- **Boş ve Tek-Nokta Veri Koruması:**
  - `user.length === 0 && ai.length === 0`: Grafik yerine "Bu dönem için henüz bakiye verisi oluşmadı." boş durum kutusu render edilir (`LineChart` çağrılmaz).
  - `points.length === 1`: `LineChart` çizgi çizebilmesi için aynı değerden oluşan 2 noktalı sentetik yatay seri (`[p0, { ...p0 }]`) verilir ve kullanıcıya "Başlangıç noktası" etiketi gösterilir.
  - Tüm değerler eşitse (`min === max`): Y ekseni sıfır bölme hatasını önlemek için `yAxisOffset = min - 10`, `maxValue = 20` sentetik aralığı tanımlanır.

### 6.2. `MiniSparkline` (`src/components/charts/MiniSparkline.tsx`)
- **Kütüphane:** Saf `react-native-svg` (`<Svg>`, `<Polyline>`), `React.memo` ile sarılı (~50 satır).
- **Props:** `{ data: readonly number[]; width?: number; height?: number; positive?: boolean; strokeWidth?: number }` (varsayılan `62 × 24`, `strokeWidth: 1.8`).
- **Renk:** `positive === true` → `#34d399`, `positive === false` → `#f87171`; belirtilmemişse `data[last] >= data[0]` kuralıyla otomatik belirlenir.
- **Boş / Tek-Nokta / Sabit Veri Koruması:**
  - `data` sonlu sayılara filtrelenir (`Number.isFinite`).
  - `valid.length < 2`: Sabit yatay nötr çizgi (`#475569`, `y = height / 2`) render edilir; asla `NaN` koordinat üretilmez.
  - `max === min`: Tüm noktalar dikey ortada (`y = height / 2`) çizilir (sıfıra bölme yok).
  - Üst/alt `2px` iç boşluk (`padding = 2`) bırakılır ki uç noktalar SVG kenarında kırpılmasın.

---

## 7. Ana Akışlar

### 7.1. Açılış, WebSocket Yaşam Döngüsü ve `1013` Yedek Akışı

```mermaid
sequenceDiagram
    participant App as App (_layout.tsx)
    participant Store as useMarketStore (Zustand)
    participant QC as TanStack Query
    participant API as FastAPI (portfoy.appcook.store)

    App->>QC: GET /api/duel/overview & /api/spot/watchlist (Hydrate)
    App->>Store: startLifecycle(queryClient)
    Store->>API: WS /ws/market bağlan
    alt Bağlantı başarılı (< 20 istemci)
        API-->>Store: market_tick (1sn aralıkla: duel, gold, usd_try)
        Store-->>App: Seçici selector'lar güncellenir
    else Sunucu limiti dolu (code 1013)
        API-->>Store: onclose(code=1013)
        Store->>Store: connectionState = 'polling_fallback'
        loop Her 5 saniyede (AppState == active)
            Store->>API: GET /api/market/snapshot
            API-->>Store: MarketTick JSON
            Store-->>App: applyTick() + uyarı bandı görünür
        end
    end
    Note over App,Store: Kullanıcı uygulamayı arka plana alır
    App->>Store: AppState -> 'background'
    Store->>API: ws.close(1000) + zamanlayıcıları durdur
```

### 7.2. Hızlı Al/Sat Emir Akışı

```mermaid
sequenceDiagram
    participant User as Kullanıcı
    participant Screen as Piyasalar / Portföy / Alt Çubuk
    participant Modal as app/trade.tsx
    participant Math as orderMath.ts
    participant API as POST /api/spot/order
    participant QC as QueryClient

    User->>Screen: Varlığa dokunur (veya orta Al/Sat CTA)
    Screen->>Modal: router.push({ pathname: '/trade', params: { symbol, action } })
    Modal->>QC: portfolioSettings (spot_fee_pct), portfolioSummary (cash_usd), positions (heldQty) oku
    User->>Modal: Yön (AL/SAT), mod (USD/Adet) ve tutar/çip seçer
    Modal->>Math: calculateOrderPreview() & validateOrder()
    Math-->>Modal: estUsd, estFeeUsd, estQty, estLocal, error?
    User->>Modal: Onay butonuna basar
    Modal->>API: POST /api/spot/order { symbol, action, amount_usd, quantity }
    alt 200 OK
        API-->>Modal: SpotOrderResponse
        Modal->>QC: invalidateQueries(portfolio, positions, trades, duel)
        Modal-->>User: Toast (Türkçe özet) + router.back()
    else ApiError (4xx / 5xx / Timeout)
        API-->>Modal: ApiError.message
        Modal-->>User: Modal içinde hata bandı (modal açık kalır)
    end
```

---

## 8. Yetkilendirme ve Güvenlik Notları

- **AppCook Standardı Notu:** AppCook standart uygulamalarında Google girişi + yönetici onayı uygulanır; ancak **AI-PortFöy (QuantPaperTerminal)** mevcut backend'inde kimlik doğrulama katmanı yoktur ve tek paylaşımlı sanal simülasyon terminali olarak çalışır (`docs/sistem/YAZILIM_TASARIMI.md:35`, `docs/isler/ai-portfoy-mobil.md:24`). Bu nedenle Faz 1 MVP'de giriş ekranı ve rol matrisi bulunmaz.
- **Sır Yönetimi:** Mobil uygulamada API anahtarı, gizli belirteç veya borsa anahtarı bulunmaz. `EXPO_PUBLIC_API_BASE_URL` yalnızca herkese açık taban URL'dir ve `.env` dosyası git'e eklenmez (yalnızca `.env.example` depoda tutulur).
- **Canlı Veri Koruma Kuralı:** `https://portfoy.appcook.store` tek paylaşımlı portföy tuttuğu için yıkıcı testler (`Portföyü Sıfırla`, `Bakiye Ekle`, deneme emirleri) geliştirme sırasında yerel backend (`EXPO_PUBLIC_API_BASE_URL=http://<LAN_IP>:8000`) üzerinde yürütülmelidir (`docs/isler/ai-portfoy-mobil.md:321`). "Portföyü Sıfırla" akışında kullanıcıdan açık onay (`confirm: true`) ve kapsam seçimi alınmadan istek gönderilmez.
- **Taşıma Güvenliği:** Prodüksiyon varsayılan adresi `https://` ve `wss://` zorunludur. Yerel geliştirme için `http://` / `ws://` yalnızca geliştirici ortamında `EXPO_PUBLIC_API_BASE_URL` ile açıkça tanımlandığında kullanılır.

---

## 9. Hata Yönetimi ve Sınır Durumları

| Senaryo | Tespit | İstemci Davranışı |
| :--- | :--- | :--- |
| **İnternet yok / Sunucu kapalı** | `fetch` `TypeError` (`ApiError.code = 'NETWORK_ERROR'`) | Ekran içi `ErrorBanner` + "Tekrar Dene" butonu; önbellekte veri varsa veri korunur ve üstte uyarı gösterilir. |
| **İstek zaman aşımı** | `AbortController` (15sn / AI 45sn, `code = 'TIMEOUT'`) | Türkçe zaman aşımı mesajı; mutasyonlarda buton yeniden etkinleştirilir. |
| **HTTP 4xx iş kuralı hatası** | `ApiError(detail, 400/422)` | FastAPI'den gelen Türkçe `detail` mesajı doğrudan form/modal içinde gösterilir (ör. geçersiz sembol, yetersiz nakit). |
| **WS `1013` (20 bağlantı dolu)** | `ws.onclose(code === 1013)` | `polling_fallback` modu (5sn `GET /api/market/snapshot`) + `AppHeader` altında amber bilgi bandı ve "Yeniden Dene" butonu. |
| **Piyasa kapalı / Bayat fiyat** | `SpotStockItem.market_open === false` veya `stale === true` | Piyasalar satırında rozet; `trade.tsx` modalında bilgilendirici uyarı bandı (backend son kapanış fiyatıyla emre izin verir, `market_closed_warning` döner). |
| **Çift tıklama (double-submit)** | `mutation.isPending` | Tüm mutasyon butonları (`Al/Sat`, `YZ Turu Çalıştır`, `Hızlı Dağıtım`, `Yatır/Çek`, `Sıfırla`) istek süresince `disabled` + `ActivityIndicator` gösterir. |
| **Virgül / nokta ondalık girişi** | Türk klavyesi `,` ayırıcısı | Tüm sayısal girdi yardımcıları gönderimden önce `,` karakterini `.` ile normalize eder (`"100,50" -> 100.5`). |
| **Boş / tek-nokta grafik verisi** | `points.length < 2` | `DuelEquityChart` ve `MiniSparkline` çökmeden güvenli boş/yatay çizgi görünümüne düşer. |

---

## 10. Yapılandırma, Expo / EAS Build ve Dağıtım

### 10.1. Ortam Değişkenleri (`mobile/.env.example` & `src/config/env.ts`)

| Değişken | Varsayılan | Açıklama |
| :--- | :--- | :--- |
| `EXPO_PUBLIC_API_BASE_URL` | `https://portfoy.appcook.store` | REST API kök adresi. Yerel fiziksel cihaz testinde `http://<LAN_IP>:8000` verilir. |

`src/config/env.ts` içindeki `wsUrl` otomatik türetilir: `https://` → `wss://`, `http://` → `ws://` + `/ws/market`.

### 10.2. `mobile/app.json` Yapılandırma Özeti
- `expo.name`: `"AI-PortFöy"`
- `expo.slug`: `"ai-portfoy-mobile"`
- `expo.scheme`: `"aiportfoy"`
- `expo.userInterfaceStyle`: `"dark"`
- `expo.backgroundColor`: `"#080d14"`
- `expo.plugins`: `["expo-router"]`
- `expo.experiments`: `{ "typedRoutes": true }`
- `expo.android`: `{ "package": "store.appcook.portfoy", "adaptiveIcon": { "backgroundColor": "#080d14" } }`
- `expo.ios`: `{ "bundleIdentifier": "store.appcook.portfoy", "supportsTablet": false }`

### 10.3. `mobile/eas.json` Profil Yapılandırması
- **`development`:** `developmentClient: true`, `distribution: "internal"` (gerekirse Faz 2'de Skia/Dev Build geçişine hazır).
- **`preview` (Android APK dağıtım profili):** `distribution: "internal"`, `android: { "buildType": "apk" }`, `env: { "EXPO_PUBLIC_API_BASE_URL": "https://portfoy.appcook.store" }`.
- **`production`:** `android: { "buildType": "app-bundle" }`, `env: { "EXPO_PUBLIC_API_BASE_URL": "https://portfoy.appcook.store" }`.

### 10.4. Expo Go Uyumluluk ve Kurulum Disiplini
- Tüm yerel modül içeren paketler (`expo-router`, `react-native-svg`, `expo-linear-gradient`, `react-native-safe-area-context`, `react-native-screens`) `npx expo install` ile kurulur ve `npx expo install --check` ile doğrulanır.
- Kurulum başlangıcında fiziksel cihazdaki mağaza Expo Go sürümünün desteklediği SDK kontrol edilir (SDK 58 veya mağaza gerideyse SDK 57; mimari ve kod yapısı her ikisinde de aynıdır).

---

## 11. Test Stratejisi

### 11.1. Test Altyapısı ve Mock Stratejisi
- **Koşucu:** `jest` + `jest-expo` preset + `@testing-library/react-native` + `tsc --noEmit` (`strict: true`).
- **`mobile/jest.setup.ts` Mock Kuralları:**
  - `react-native-svg`: Hafif test bileşenleri (`Svg`, `Polyline`, `Line`, `Rect`, `Path`) `testID` ve `points` prop'larını koruyacak şekilde mock'lanır; böylece `MiniSparkline` ürettiği `points` koordinatları doğrudan doğrulanabilir.
  - `expo-linear-gradient`: `<View>` döndüren minimal mock.
  - `react-native-gifted-charts`: `LineChart` bileşeni alınan `dataSet` uzunluğunu ve seri sayısını `testID="gifted-line-chart"` ile erişilebilir kılan hafif mock (gerçek hesaplama ve boş/tek-nokta koruması `DuelEquityChart` içinde test edilir).
  - `expo-router`: `useRouter` (`push`, `back`, `replace`) ve `useLocalSearchParams` için `jest.fn()` mock'ları.
  - `WebSocket` ve `AppState`: `marketStore.test.ts` içinde sahte `MockWebSocket` sınıfı + `jest.useFakeTimers()` ile `onopen`, `onmessage`, `onclose(1013)`, `AppState` geçişleri ve 5sn polling deterministik test edilir.
  - Ağ istekleri: `global.fetch` spy ile mock'lanır; hiçbir birim/bileşen testi canlı sunucuya istek atmaz.

### 11.2. Kritik Test Senaryoları Matrisi

| Test Dosyası | Kapsam | Kritik Senaryolar |
| :--- | :--- | :--- |
| `apiClient.test.ts` | Birim | `ApiError` (string & array `detail`), `AbortController` timeout, `normalizeAiConfig`, `normalizeDecisionLog`, `normalizeEquityPoints` (`ts_ms`→`time`), `updateAiConfig` alan eşlemesi |
| `marketStore.test.ts` | Birim | `AppState` `background`→`ws.close(1000)`, `active`→reconnect + invalidation, exponential backoff süreleri, `1013`→5sn `/api/market/snapshot` fallback, `retryNow()` |
| `orderMath.test.ts` | Birim | USD/Adet modu brüt/komisyon/adet/TRY hesabı, nakit aşımı, elde tutulan adet aşımı, virgüllü ondalık normalizasyonu |
| `MiniSparkline.test.tsx` | Bileşen | Boş dizi, 1 eleman, tümü eşit değer (`NaN` yok), pozitif/negatif renk seçimi |
| `DuelEquityChart.test.tsx` | Bileşen | Boş veri mesajı, 1 nokta sentetik yatay seri, 1G/7G/30G/Tümü geçişi, 2 seri `dataSet` aktarımı |
| `DuelArena.test.tsx` | Ekran | KPI render, lider rozeti, Hızlı Dağıtım onay diyaloğu + mutasyon, hata durumunda "Tekrar Dene" |
| `AiControl.test.tsx` | Ekran | Manuel YZ turu çift tıklama kilidi, profil/aralık güncelleme, `summary_tr` ve `reason_tr` render |
| `PortfolioScreen.test.tsx` | Ekran | Özet & dağılım çubuğu, pozisyon/geçmiş geçişi, pozisyondan `/trade` yönlendirme, TopUp doğrulama, Reset onay kilidi |
| `MarketsScreen.test.tsx` | Ekran | 6 kategori filtresi, anlık arama, sembol ekleme/hata, silme onayı, satırdan `/trade` yönlendirme |
| `TradeModal.test.tsx` | Ekran | AL/SAT ve USD/Adet geçişi, hızlı çipler, aşım uyarısı, piyasa kapalı uyarısı, başarılı emirde toast + kapanma |
| `InterestVault.test.tsx` | Ekran | USD/TRY kasa render, `0–200%` oran doğrulama, yatır/çek/tümünü çek, `+1/+7/+30 Gün` faiz işletme |

---

## 12. Uygulama Planı

Geliştirme, `docs/isler/ai-portfoy-mobil.md` iş listesiyle birebir hizalı 4 fazda yürütülür:

1. **Faz 0 (Altyapı — Sıralı):**
   - **#1:** `mobile/` Expo + Expo Router iskeleti, `tsconfig.json` strict, `src/config/env.ts`, `src/theme/tokens.ts`, `src/components/ui/*`, `app/_layout.tsx`, `app/(tabs)/_layout.tsx` (5'li alt çubuk), `app/trade.tsx` iskeleti ve Jest kurulumu.
   - **#2:** `src/types/api.ts`, `src/api/client.ts`, `src/api/queryKeys.ts`, `src/utils/format.ts`, `src/providers/QueryProvider.tsx`, `src/store/useMarketStore.ts` ve birim testleri (`apiClient.test.ts`, `marketStore.test.ts`).
2. **Faz 1 (Çekirdek Ekranlar — Paralel yürütülebilir):**
   - **#3:** Arena KPI, `DuelEquityChart`, `QuickAllocateSection` (`app/(tabs)/index.tsx`).
   - **#5:** Portföy ekranı, `AllocationBar`, `TopUpModal`, `ResetPortfolioModal` (`app/(tabs)/portfolio.tsx`).
   - **#6:** Canlı Piyasalar, `MiniSparkline`, `GoldTickerStrip`, `MarketRow`, `AddSymbolModal` (`app/(tabs)/markets.tsx`).
   - **#7:** Hızlı Al/Sat modalı, `orderMath.ts`, `OrderSummaryBox`, `SymbolPickerSheet` (`app/trade.tsx`).
   - **#8:** Faiz Kasası ekranı ve alt bileşenleri (`app/(tabs)/vault.tsx`).
3. **Faz 2 (Arena Tamamlama):**
   - **#4:** `AiControlCard` ve `AiDecisionList` bileşenlerinin `app/(tabs)/index.tsx` içine entegrasyonu.
4. **Faz 3 (Kapanış & Dağıtım Hazırlığı):**
   - **#9:** `mobile/eas.json`, `mobile/.env.example`, `mobile/README.md`, kök `CLAUDE.md` mobil komutları güncellemesi, tam kalite kapısı (`typecheck`, `test`, `npx expo install --check`) ve cihaz duman doğrulaması.

---

## 13. Varsayımlar, Açık Konular ve Değişiklik Geçmişi

### 13.1. Varsayımlar
- **Expo Router orta CTA deseni (Varsayım):** 5'li alt çubukta ortadaki yeşil `Al / Sat` butonu, `trade-trigger.tsx` yer tutucu sekmesi + `listeners.tabPress` (`preventDefault()` → `router.push('/trade')`) kalıbıyla gerçek bir modal açar; böylece kullanıcının aktif sekmesi (ör. Piyasalar veya Arena) kaybolmaz.
- **Orta CTA'dan sembolsüz açılış (Varsayım):** Alt çubuktaki `Al / Sat` butonuna doğrudan basıldığında modal varsayılan olarak `BTCUSDT` seçili açılır ve üstte `SymbolPickerSheet` ile izleme listesindeki herhangi bir varlığa tek dokunuşla geçilebilir.
- **Android yerel/bulut derleme (Varsayım):** EAS Build ücretsiz kotasını (15 Android/ay) korumak için ilk testler Expo Go ile yürütülür; paylaşılabilir `.apk` üretimi `eas build --profile preview --platform android` ile alınır.

### 13.2. Açık Konular
1. **Fiziksel Cihaz Expo Go SDK Sürümü:** `#1` başlatılmadan önce test cihazındaki Expo Go uygulamasının SDK 58'i destekleyip desteklemediği doğrulanmalı; desteklemiyorsa proje SDK 57 ile kurulmalıdır.
2. **iOS Dağıtım Kapsamı:** Faz 1 MVP'de iOS için yalnızca Expo Go mu yeterli, yoksa Apple Developer Program gerektiren TestFlight/Ad-Hoc profili de `eas.json`'a eklenecek mi?
3. **Fiziksel Cihazda Grafik Dokunma Ayarı:** `DuelEquityChart` içindeki `activatePointersOnLongPress` ve `endSpacing` değerleri küçük ekranlı (375–390px) gerçek cihazda `#3` / `#9` aşamasında doğrulanmalıdır.

### 13.3. Değişiklik Geçmişi

| Sürüm | Tarih | Özet |
| :--- | :--- | :--- |
| 1.0 | 2026-12-07 | Faz 1 Çekirdek MVP mobil yazılım tasarımı (Seçenek A — Koyu Terminal Pro, 5'li alt çubuk, singleton WS + `AppState` + `1013` fallback, `DuelEquityChart` + `MiniSparkline`, test ve EAS Build yapılandırması) oluşturuldu. |

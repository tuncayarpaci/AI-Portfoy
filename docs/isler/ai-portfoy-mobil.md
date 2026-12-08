# AI-PortFöy Mobil Uygulaması (Çekirdek MVP) — İş Listesi

Durum özeti: 0/9 tamamlandı · Güncelleme: 2026-12-07

---

## Problem ve kapsam

**Problem:** AI-PortFöy (`QuantPaperTerminal`, `https://portfoy.appcook.store`) kullanıcıları, sanal portföylerini ve **Sen vs YZ** yarışmasını şu anda yalnızca web tarayıcısından takip edip yönetebilmektedir. Mobil cihazlardan canlı piyasaları izlemek, hızlı alım/satım emri vermek, YZ hamlelerini Türkçe gerekçeleriyle incelemek ve USD/TRY faiz kasasını yönetmek için `mobile/` dizininde ayrı bir React Native (Expo, TypeScript) çekirdek MVP uygulaması geliştirilecektir.

**Kapsam (Faz 1 — Çekirdek MVP):**
- Teknoloji yığını (`docs/arastirma/ai-portfoy-mobil.md` kararlarına göre): Expo (SDK 58 / Expo Go uyumlu SDK 57) + Expo Router + TypeScript `strict: true` + TanStack Query v5 + Zustand v5 + saf `StyleSheet` + tema token'ları + `react-native-gifted-charts` + saf `react-native-svg` sparkline.
- 5 çekirdek ekran/akış:
  1. **Sen vs YZ Arena** (Üst KPI şeridi, lider ve fark, 1G/7G/30G/Tümü çift çizgili getiri grafiği, Hızlı Portföy Dağıtımı şablonları, YZ turunu şimdi çalıştır, YZ karar geçmişi Türkçe gerekçelerle, YZ profil/aralık ayarı).
  2. **Portföy** (Toplam bakiye, nakit, açık pozisyonlar, K/Z, işlem geçmişi, portföyü sıfırla / bakiye ekle).
  3. **Canlı Piyasalar** (6 varlık sınıfı filtresi: BIST, ABD, Dünya, Kripto, Altın/Emtia, TEFAS/Fon; arama, canlı fiyat + sparkline, yeni Yahoo/TEFAS sembol ekleme/çıkarma).
  4. **Hızlı Al/Sat** (Herhangi bir varlığa dokununca açılan alım/satım bottom-sheet veya modal ekranı; USD/adet tutar girişi, komisyon özeti, hızlı tutar çipleri, anlık doğrulama ve emir gönderimi).
  5. **Faiz Kasası** (USD ve TRY faiz kasaları, yıllık oran, yatır/çek, faiz işletme, son hareketler).
- Doğrudan mevcut `https://portfoy.appcook.store` API'sine (ve geliştirme ortamında `EXPO_PUBLIC_API_BASE_URL` ile yapılandırılabilir adrese) bağlanma; mevcut `backend/` ve `frontend/` kodlarına dokunmama.

**Kapsam dışı (Faz 2 ve sonrası):**
- 15dk Kripto Dijital Opsiyonlar (`POST /api/options/order`, `POST /api/options/close/{id}`, `PUT /api/options/auto-trade`).
- Walk-Forward REA Backtest (`/api/backtest/*`).
- Çoklu kullanıcı, Google girişi, kimlik doğrulama / AppCook yönetim onayı.
- LLM API anahtarı / sağlayıcı yapılandırma formu (`/api/ai/llm-settings`, `/api/ai/llm-test`, `/api/ai/llm-models`) — MVP'de YZ ayarlarında yalnızca profil/aralık/açık-kapalı yönetimi ve aktif motor bilgisi (salt okunur) yer alır.
- Push bildirimleri, offline emir kuyruğu, CSV dışa aktarım.

---

## Açık sorular

1. **Expo Go hedef SDK sürümü:** Fiziksel test cihazlarındaki mağaza Expo Go sürümü SDK 58'i destekliyor mu, yoksa kurulum Expo SDK 57 (`--template default@sdk-57`) ile mi sabitlenmeli? *(Cevap #1 kurulum komutunu belirler; kod mimarisini değiştirmez.)*
2. **iOS dağıtım hedefi:** MVP fazında iOS için yalnızca Expo Go üzerinden test mi yeterli, yoksa TestFlight / Ad-Hoc (Apple Developer Program gerektirir) profili de #9 kapsamına alınacak mı?
3. **Alt sekme düzeni (4 sekme + modal mı, 5 sekme mi?):** Hızlı Al/Sat bir varlığa dokununca açılan bottom-sheet/modal ekranı olduğu için alt çubukta 4 sekme (`Arena`, `Portföy`, `Piyasalar`, `Faiz`) + her yerden açılabilen `trade` modalı mı, yoksa alt çubukta 5. sekme olarak sabit bir `Al/Sat` sekmesi mi tercih edilecek? *(Aşağıdaki iş kalemleri 4 sekme + modal varsayımıyla yazılmıştır; `arayuz-tasarimci` şablon seçiminde kesinleşir.)*

---

## Varsayımlar

- **Mevcut API sözleşmesi yeterlidir (doğrulandı):** `frontend/src/api/client.ts:218-446` ve `backend/app/routers/market.py:19-111` incelenmiştir; MVP'deki 5 ekranın tamamı mevcut REST uçları ve `/ws/market` ile backend değişikliği yapılmadan karşılanabilir.
- **WebSocket `duel` özeti mevcuttur (doğrulandı):** `backend/app/routers/market.py:54-62,84` her `market_tick` içinde `duel: { user_equity_usd, ai_equity_usd, leader, spread_pct }` ve `ws_status` alanlarını gönderir; mobil `MarketTick` tipi bu alanları içerecektir.
- **Native mobil istemcide CORS engeli yoktur (doğrulandı):** `backend/app/main.py:118-120` CORS ara katmanı yalnızca tarayıcı kökenli istekleri (ör. Expo Web) etkiler; iOS/Android native `fetch` ve `WebSocket` doğrudan `https://portfoy.appcook.store` adresine bağlanabilir.
- **Alt navigasyon (Varsayım):** Alt sekme çubuğu 4 sekmeden (`Arena`, `Portföy`, `Piyasalar`, `Faiz`) oluşur; Hızlı Al/Sat, Piyasalar veya Portföy ekranında bir varlığa dokunulduğunda Expo Router modal/bottom-sheet rotası (`app/trade.tsx`) olarak açılır.
- **Tasarım bağımlılığı (Varsayım):** `[on-yuz]` etiketli iş kalemleri (#1 temel tema sonrası #3–#8), `arayuz-tasarimci` tarafından üretilecek mobil şablonun kullanıcı tarafından seçilmesinden sonra kodlanacaktır.
- **LLM ayarları kapsamı (Varsayım):** MVP'de Arena ekranında YZ'nin risk profili (`CONSERVATIVE`/`BALANCED`/`AGGRESSIVE`), çalışma aralığı (`0`/`15`/`60`/`1440` dk) ve etkin/pasif durumu değiştirilebilir; API anahtarı girişi web panelinden yapılmaya devam eder.

---

## İş kalemleri

### #1 Mobil proje iskeleti, tema token'ları ve Expo Router sekme yapısı  `[altyapi]` `[on-yuz]` · Boyut: O · Öncelik: P0 · Durum: bekliyor
- **Amaç:** `mobile/` altında TypeScript strict, Expo Router, Jest test altyapısı, ortak karanlık finans terminali tasarım token'ları ve 4 sekmeli + modal navigasyon iskeletini kurmak.
- **Bağlı olduğu API uçları:** Yok (yalnızca `EXPO_PUBLIC_API_BASE_URL` yapılandırması ve `GET /api/health` duman kontrolü hazırlığı).
- **Yapılacaklar:**
  - `mobile/` dizininde Expo + Expo Router projesini oluştur (`tsconfig.json` `strict: true`, `typedRoutes` etkin).
  - Temel bağımlılıkları `npx expo install` ile kur (`expo-router`, `react-native-svg`, `expo-linear-gradient`, `react-native-safe-area-context`, `react-native-screens`, `@tanstack/react-query`, `zustand`, `react-native-gifted-charts`).
  - Test altyapısını kur (`jest-expo`, `@testing-library/react-native`, `npm test` ve `npm run typecheck` betikleri).
  - `src/config/env.ts` ile `EXPO_PUBLIC_API_BASE_URL` (varsayılan `https://portfoy.appcook.store`) ve türetilmiş `WS_URL` yardımcısını oluştur.
  - `src/theme/tokens.ts` (renkler, 4px boşluk ölçeği, tipografi, `tabular-nums` sayı stili) ve temel UI bileşenlerini (`ScreenContainer`, `Card`, `Badge`, `Button`, `Toast`, `ErrorBanner`, `EmptyState`) oluştur.
  - `app/_layout.tsx`, `app/(tabs)/_layout.tsx` (Arena, Portföy, Piyasalar, Faiz sekmeleri), 4 boş/yer tutucu sekme ekranı ve `app/trade.tsx` modal rotasını tanımla.
- **Kabul ölçütleri:**
  - [ ] `mobile/` içinde `npx expo install --check` sürüm uyumsuzluğu bildirmeden geçer.
  - [ ] `npm run typecheck` (`tsc --noEmit`) ve `npm test` sıfır hata ile tamamlanır.
  - [ ] Uygulama Expo Go'da açıldığında 4 alt sekme arasında geçiş yapılır ve yer tutucu ekranlar güvenli alan (`SafeAreaView`) taşması olmadan görünür.
  - [ ] `EXPO_PUBLIC_API_BASE_URL` verilmediğinde varsayılan adres `https://portfoy.appcook.store` olarak çözümlenir; özel URL verildiğinde o adres kullanılır.
- **Etkilenen dosyalar:** `mobile/package.json`, `mobile/app.json`, `mobile/tsconfig.json`, `mobile/app/_layout.tsx`, `mobile/app/(tabs)/_layout.tsx`, `mobile/src/config/env.ts`, `mobile/src/theme/tokens.ts`, `mobile/src/components/ui/*`
- **Bağımlılık:** yok
- **Test:** `cd mobile && npm run typecheck && npm test` + Expo Go ile cihaz/emülatörde sekme geçişi duman testi.
- **Kapsam dışı:** Ekran iş mantığı, canlı veri çekimi ve API mutasyonları.

---

### #2 Tipli API istemcisi, TanStack Query katmanı ve AppState korumalı WebSocket store  `[arka-uc]` `[altyapi]` · Boyut: O · Öncelik: P0 · Durum: bekliyor
- **Amaç:** Mevcut FastAPI sözleşmesine uyumlu, hata/zaman aşımı yönetimli REST istemcisini ve sunucudaki `MAX_WS_CONNECTIONS = 20` limitini koruyan tekil (singleton) WebSocket + `AppState` store'unu kurmak.
- **Bağlı olduğu API uçları:**
  - `GET /api/health`
  - `GET /api/market/snapshot`
  - `WS /ws/market`
  - MVP'deki tüm REST uçlarının istemci metotları (`frontend/src/api/client.ts:218-446` referans alınarak).
- **Yapılacaklar:**
  - `mobile/src/types/api.ts` içinde MVP'de kullanılan tipleri (`DuelOverviewResponse`, `DuelEquityCurveResponse`, `AIDecisionLog`, `AIConfig`, `PortfolioSummary`, `PortfolioSettings`, `PositionItem`, `TradeItem`, `SpotWatchlistResponse`, `SpotOrderRequest/Response`, `InterestAccountsResponse`, `MarketTick` + `duel` brief + `ws_status`) tanımla.
  - `mobile/src/api/client.ts` içinde `ApiError`, istek zaman aşımı (`AbortController`, ör. 15sn), `normalizeAiConfig`, `normalizeDecisionLog`, `normalizeEquityPoints` normalizasyonlarıyla tam tipli REST istemcisini yaz.
  - `mobile/src/utils/format.ts` (USD, TRY, yüzde, adet ve tarih/saat biçimleyicileri) oluştur.
  - `mobile/src/providers/QueryProvider.tsx` içinde `QueryClient`, `focusManager` (`AppState` entegrasyonu) ve makul varsayılan `staleTime` / `retry` politikasını kur.
  - `mobile/src/store/useMarketSocketStore.ts` (Zustand singleton) yaz:
    - Uygulama `background` veya `inactive` olunca `/ws/market` soketini anında kapat.
    - `active` olunca üstel geri çekilme (1s → 2s → 4s … tavan 30s) ile yeniden bağlan ve kritik sorguları tazele.
    - Kapanış kodu `1013` (sunucu WS limiti dolu) gelirse 5sn aralıklı `GET /api/market/snapshot` REST polling yedeğine geç ve bağlantı durumunu (`connected` / `reconnecting` / `polling_fallback` / `offline`) dışa aç.
- **Kabul ölçütleri:**
  - [ ] REST istemcisi HTTP 4xx/5xx yanıtlarını `ApiError(message, status, code)` olarak fırlatır; zaman aşımında kullanıcı dostu Türkçe hata üretir.
  - [ ] `normalizeAiConfig`, `normalizeDecisionLog` ve `normalizeEquityPoints` fonksiyonları backend'in farklı alan adlarını (`ts_ms` vs `time`, `ai_enabled` vs `enabled`) hatasız dönüştürür.
  - [ ] `AppState` `background` durumuna geçtiğinde aktif WebSocket bağlantısı anında kapatılır; `active` olunca yeniden bağlanma tetiklenir.
  - [ ] WebSocket `1013` kodu ile kapandığında store otomatik olarak `polling_fallback` moduna geçip `GET /api/market/snapshot` ile canlı fiyat/özet güncellemesini sürdürür.
- **Etkilenen dosyalar:** `mobile/src/types/api.ts`, `mobile/src/api/client.ts`, `mobile/src/utils/format.ts`, `mobile/src/providers/QueryProvider.tsx`, `mobile/src/store/useMarketSocketStore.ts`, `mobile/src/__tests__/apiClient.test.ts`, `mobile/src/__tests__/marketSocketStore.test.ts` (referans: `frontend/src/api/client.ts:87-446`, `backend/app/routers/market.py:15-111`)
- **Bağımlılık:** #1
- **Test:** Jest birim testleri (normalizasyon, `ApiError`, mock WebSocket + `AppState` geçişleri, `1013` fallback polling).
- **Kapsam dışı:** Faz 2 uçları (`/api/options/*`, `/api/backtest/*`, `/api/ai/llm-*`).

---

### #3 Sen vs YZ Arena: Üst KPI şeridi, çift çizgili getiri grafiği ve Hızlı Portföy Dağıtımı  `[on-yuz]` · Boyut: B · Öncelik: P1 · Durum: bekliyor
- **Amaç:** Kullanıcıya açılış ekranında kendi portföyü ile YZ portföyünün anlık yarış durumunu, dönemlik çift çizgili getiri grafiğini ve tek dokunuşla portföy dağıtım şablonlarını sunmak.
- **Bağlı olduğu API uçları:**
  - `GET /api/duel/overview`
  - `GET /api/duel/equity-curve?range=1d|7d|30d|all`
  - `POST /api/duel/quick-allocate`
  - `WS /ws/market` (`duel` brief ve bağlantı durumu)
- **Yapılacaklar:**
  - `app/(tabs)/index.tsx` ekranının üst ve orta bölümlerini geliştir (pull-to-refresh destekli `ScrollView`).
  - Üst KPI şeridi: Sen ve YZ toplam bakiyesi (USD), toplam getiri %, kullanılabilir nakit, lider rozeti (`Sen Öndesin` / `YZ Önde` / `Berabere`) ve USD/% farkı; WS `duel` tick'i geldiğinde seçici selector ile canlı güncelleme.
  - `DuelEquityChart` bileşeni (`react-native-gifted-charts` `LineChart`): `1G`, `7G`, `30G`, `Tümü` zaman aralığı seçicisi; 2 seri (`dataSet`: Kullanıcı ve YZ), dokunmatik imleç (`pointerConfig`, `pointerColorsForDataSet`, `activatePointersOnLongPress`), sağ kenar taşmasını önleyen `endSpacing` ayarı ve boş/tek nokta veri durumu.
  - Hızlı Portföy Dağıtımı kartı: 3 şablon (`BALANCED_TR_GLOBAL`, `AGGRESSIVE_CRYPTO_TECH`, `DEFENSIVE_GOLD_FAIZ`) açıklamalarıyla birlikte; seçimde onay diyaloğu, işlem sonrası başarı toast'ı (`summary_tr`) ve `duel/overview`, `portfolio`, `positions` sorgularının tazelenmesi.
  - Bağlantı durumu göstergesi (Canlı / Yeniden Bağlanıyor / Yedek Mod).
- **Kabul ölçütleri:**
  - [ ] Arena ekranı açıldığında Sen ve YZ bakiye, getiri %, lider rozeti ve fark değerleri görünür.
  - [ ] Kullanıcı `1G` / `7G` / `30G` / `Tümü` sekmelerine dokunduğunda grafik ilgili dönemin çift çizgili verisiyle güncellenir.
  - [ ] Grafik üzerinde uzun basılıp sürüklendiğinde her iki portföyün seçili zamandaki değeri tooltip'te taşma olmadan görünür ve dikey kaydırma bozulmaz.
  - [ ] Kullanıcı bir Hızlı Portföy Dağıtımı şablonunu onayladığında `POST /api/duel/quick-allocate` çağrılır, sonuç bildirimi gösterilir ve üst KPI bakiye/nakit değerleri güncellenir.
  - [ ] Sunucu erişilemezse anlaşılır Türkçe hata mesajı ve "Tekrar Dene" butonu gösterilir.
- **Etkilenen dosyalar:** `mobile/app/(tabs)/index.tsx`, `mobile/src/components/arena/DuelKpiHeader.tsx`, `mobile/src/components/arena/DuelEquityChart.tsx`, `mobile/src/components/arena/QuickAllocateSection.tsx`, `mobile/src/__tests__/DuelArena.test.tsx` (referans: `frontend/src/components/DuelArenaTab.tsx:30-78`)
- **Bağımlılık:** #2 (ve `arayuz-tasarimci` şablon onayı)
- **Test:** Jest + `@testing-library/react-native` (KPI render, dönem geçişi, quick-allocate onay & mutasyon) + fiziksel cihazda grafik dokunma/tooltip kontrolü.
- **Kapsam dışı:** YZ tur çalıştırma, YZ ayarları ve karar geçmişi (#4'te ele alınır).

---

### #4 YZ kontrol paneli ve Türkçe gerekçeli karar geçmişi  `[on-yuz]` · Boyut: O · Öncelik: P1 · Durum: bekliyor
- **Amaç:** Kullanıcının YZ portföy yöneticisini anlık tetikleyebilmesini, risk profili/çalışma aralığını değiştirebilmesini ve YZ'nin tüm geçmiş hamlelerini Türkçe gerekçeleriyle inceleyebilmesini sağlamak.
- **Bağlı olduğu API uçları:**
  - `POST /api/ai/run`
  - `GET /api/ai/decisions?limit=20`
  - `GET /api/ai/config`
  - `PUT /api/ai/config`
- **Yapılacaklar:**
  - `AiControlCard` bileşeni:
    - "YZ Turunu Şimdi Çalıştır" butonu (istek sürerken yükleme göstergesi ve çift gönderim koruması; tamamlanınca `duel/overview`, `duel/equity-curve` ve `ai/decisions` sorgularını tazele).
    - Otomatik çalışma anahtarı (`enabled`), risk profili seçici (`Defansif` / `Dengeli` / `Agresif`), aralık seçici (`Kapalı` / `15dk` / `60dk` / `Günlük`) ve kaydetme geri bildirimi.
    - Aktif motor etiketi (örn. `QUANT_BUILTIN` veya `LLM_GEMINI` + `model_name` salt okunur rozet, son çalışma zamanı).
  - `AiDecisionList` bileşeni:
    - Karar kartları: tarih/saat, piyasa rejimi rozeti (`RISK_ON` / `NEUTRAL` / `RISK_OFF`), motor/model etiketi, Türkçe özet (`summary_tr`), önceki/sonraki bakiye ve gecikme süresi (`latency_ms`).
    - Genişletilebilir veya satır içi aksiyon listesi (`SPOT_BUY`, `SPOT_SELL`, `INTEREST_DEPOSIT`, `INTEREST_WITHDRAW`, `HOLD`, sembol, USD tutar ve `reason_tr`).
  - Bileşenleri `app/(tabs)/index.tsx` içine entegre et.
- **Kabul ölçütleri:**
  - [ ] Kullanıcı "YZ Turunu Şimdi Çalıştır" butonuna dokunduğunda buton devre dışı kalıp yükleme durumu gösterir; tur tamamlanınca yeni karar listenin en üstünde Türkçe gerekçesiyle belirir ve KPI şeridi güncellenir.
  - [ ] Kullanıcı risk profilini veya çalışma aralığını değiştirdiğinde `PUT /api/ai/config` çağrılır, başarı bildirimi görünür ve ekran yenilendiğinde yeni ayar korunur.
  - [ ] Karar geçmişi boşsa uygun boş durum metni, doluysa her kararda `summary_tr` ve ilgili aksiyonların `reason_tr` metinleri eksiksiz görüntülenir.
- **Etkilenen dosyalar:** `mobile/src/components/arena/AiControlCard.tsx`, `mobile/src/components/arena/AiDecisionList.tsx`, `mobile/app/(tabs)/index.tsx`, `mobile/src/__tests__/AiControl.test.tsx` (referans: `frontend/src/components/DuelArenaTab.tsx:37-49`, `frontend/src/api/client.ts:415-446`)
- **Bağımlılık:** #3 (aynı `index.tsx` ekranına yerleştiği için #3 sonrası entegre edilir; bileşenler #2 sonrasında paralel hazırlanabilir)
- **Test:** Jest + RNTL (manuel tur tetikleme, çift tıklama kilidi, profil/aralık güncelleme, karar aksiyonlarının render edilmesi).
- **Kapsam dışı:** LLM API anahtarı ekleme/test etme ekranı (`/api/ai/llm-*`).

---

### #5 Portföy ekranı: Bakiye özeti, açık pozisyonlar, işlem geçmişi ve bakiye/sıfırlama işlemleri  `[on-yuz]` · Boyut: O · Öncelik: P1 · Durum: bekliyor
- **Amaç:** Kullanıcının kendi sanal portföyünün varlık dağılımını, açık pozisyon K/Z durumunu, işlem geçmişini takip edebilmesini; ayrıca bakiye ekleyip portföyü güvenle sıfırlayabilmesini sağlamak.
- **Bağlı olduğu API uçları:**
  - `GET /api/portfolio/summary`
  - `GET /api/positions?status=open&asset_type=all&portfolio_id=USER`
  - `GET /api/trades?asset_type=all&limit=100&offset=0&portfolio_id=USER`
  - `POST /api/duel/top-up`
  - `POST /api/portfolio/reset`
- **Yapılacaklar:**
  - `app/(tabs)/portfolio.tsx` ekranı:
    - Özet kartı: Toplam bakiye (USD ve TRY karşılığı), kullanılabilir nakit, toplam getiri (USD & %), gerçekleşmiş / gerçekleşmemiş K/Z, yatay varlık dağılım çubuğu (`allocation`).
    - Alt sekme / segmented control: **Açık Pozisyonlar** ve **İşlem Geçmişi**.
    - Açık pozisyon satırları: sembol, varlık sınıfı rozeti, adet, ortalama giriş fiyatı, güncel piyasa değeri ve K/Z (USD & %). Satıra dokununca ilgili sembolle Hızlı Al/Sat modalını (`app/trade.tsx`, varsayılan `SELL`) aç.
    - İşlem geçmişi satırları: tarih, sembol, işlem yönü (AL/SAT), adet, yerel fiyat, brüt USD, komisyon ve gerçekleşmiş K/Z.
    - "Bakiye Ekle" modal/sheet: hazır tutar çipleri (`+$1.000`, `+$5.000`, `+$10.000`, `+$50.000`) + özel USD tutar girişi (`POST /api/duel/top-up`, her iki portföye eşit eklendiği açıklamasıyla).
    - "Portföyü Sıfırla" modal/sheet: kapsam seçimi (`Her İkisi` / `Yalnızca Sen` / `Yalnızca YZ`), başlangıç bakiyesi girişi (varsayılan `$10.000`) ve açık onay adımı (`confirm: true`).
- **Kabul ölçütleri:**
  - [ ] Portföy ekranında toplam bakiye (USD + TRY), kullanılabilir nakit, K/Z metrikleri ve varlık dağılımı doğru biçimlendirilmiş şekilde görünür.
  - [ ] Açık pozisyon satırına dokunulduğunda Hızlı Al/Sat modalı o sembol ve elde tutulan adet bilgisiyle açılır.
  - [ ] Kullanıcı "Bakiye Ekle" ile geçerli bir tutar gönderdiğinde `POST /api/duel/top-up` çalışır, nakit ve toplam bakiye anında güncellenir.
  - [ ] Kullanıcı "Portföyü Sıfırla" akışında onay vermeden işlem yapılmaz; onaylandığında `POST /api/portfolio/reset` çağrılır ve açık pozisyonlar/bakiye sıfırlanmış haliyle yenilenir.
  - [ ] Açık pozisyon veya işlem yoksa bilgilendirici boş durum ve Piyasalar sekmesine yönlendiren aksiyon gösterilir.
- **Etkilenen dosyalar:** `mobile/app/(tabs)/portfolio.tsx`, `mobile/src/components/portfolio/PortfolioSummaryCard.tsx`, `mobile/src/components/portfolio/AllocationBar.tsx`, `mobile/src/components/portfolio/TopUpModal.tsx`, `mobile/src/components/portfolio/ResetPortfolioModal.tsx`, `mobile/src/__tests__/PortfolioScreen.test.tsx` (referans: `frontend/src/api/client.ts:223-268,409-413`)
- **Bağımlılık:** #2 (Hızlı Al/Sat'a yönlendirme #7 tamamlandığında tam akışa kavuşur; #5 bağımsız geliştirilip test edilebilir)
- **Test:** Jest + RNTL (özet render, pozisyon/geçmiş geçişi, top-up doğrulama, reset onay akışı).
- **Kapsam dışı:** CSV dışa aktarım, YZ portföyünün tekil pozisyon/işlem filtresi (yalnızca `USER` portföyü).

---

### #6 Canlı Piyasalar ekranı, saf SVG Sparkline ve izleme listesi yönetimi  `[on-yuz]` · Boyut: O · Öncelik: P1 · Durum: bekliyor
- **Amaç:** Kullanıcının 6 varlık sınıfında canlı fiyatları ve mini eğilim grafiklerini (sparkline) akıcı biçimde izlemesini, metinle aramasını ve Yahoo/TEFAS sembollerini ekleyip çıkarabilmesini sağlamak.
- **Bağlı olduğu API uçları:**
  - `GET /api/spot/watchlist`
  - `POST /api/spot/watchlist`
  - `DELETE /api/spot/watchlist/{symbol}`
  - `WS /ws/market` (altın ons/gram ve `usd_try` canlı güncellemesi)
- **Yapılacaklar:**
  - `mobile/src/components/Sparkline.tsx`: `react-native-svg` `<Polyline />` + `React.memo` ile hafif (~50 satır) sparkline bileşeni (pozitif yeşil, negatif kırmızı, tek/boş veri korumalı).
  - `app/(tabs)/markets.tsx`:
    - Yatay kaydırılabilir 6 varlık sınıfı filtresi (`Tümü`, `BIST`, `ABD`, `Dünya`, `Kripto`, `Altın/Emtia`, `TEFAS/Fon`) — kategori eşleme mantığı `frontend/src/components/SpotMarketTab.tsx:40-58` ile birebir uyumlu.
    - Anlık arama çubuğu (sembol ve `display_name` üzerinde büyük/küçük harf duyarsız).
    - Altın (Ons USD + Gram TRY) canlı fiyat kartları (`WS /ws/market` seçici selector'ıyla güncellenir) ve `FlatList` varlık satırları (`React.memo` satır bileşeni, canlı fiyat, günlük % değişim, `<Sparkline />`, piyasa kapalı / bayat veri rozeti, elde tutulan adet rozeti).
    - Satıra dokununca Hızlı Al/Sat modalını (`app/trade.tsx`, varsayılan `BUY`) aç.
    - "Sembol Ekle" alanı/modalı: piyasa ipucu seçimi (`AUTO`, `BIST`, `TEFAS`, `US`) + sembol girişi (`POST /api/spot/watchlist`); satırdan veya uzun basmayla sembol silme onayı (`DELETE /api/spot/watchlist/{symbol}`).
- **Kabul ölçütleri:**
  - [ ] Kullanıcı 6 varlık sınıfı filtresinden birini seçtiğinde yalnızca o sınıfa ait varlıklar listelenir; arama kutusuna yazıldığında liste anlık filtrelenir.
  - [ ] Her varlık satırında fiyat, günlük % değişim ve saf SVG sparkline görüntülenir; 15+ varlıkta kaydırma akıcı kalır.
  - [ ] Geçerli bir Yahoo (örn. `AMD`) veya TEFAS (örn. `AFT`) sembolü eklendiğinde liste güncellenir; geçersiz sembolde sunucudan dönen Türkçe hata mesajı gösterilir.
  - [ ] Kullanıcı bir sembolü izleme listesinden çıkardığında onay sonrası satır listeden kalkar.
  - [ ] Herhangi bir varlık satırına dokunulduğunda Hızlı Al/Sat ekranı o varlık bilgileriyle açılır.
- **Etkilenen dosyalar:** `mobile/src/components/Sparkline.tsx`, `mobile/app/(tabs)/markets.tsx`, `mobile/src/components/markets/MarketRow.tsx`, `mobile/src/components/markets/AddSymbolModal.tsx`, `mobile/src/__tests__/MarketsScreen.test.tsx` (referans: `frontend/src/components/SpotMarketTab.tsx:24-99`)
- **Bağımlılık:** #2
- **Test:** Jest + RNTL (6 kategori filtresi, arama, Sparkline boş/tek nokta kenar durumları, sembol ekleme/silme).
- **Kapsam dışı:** Detaylı mum/indikatör grafiği (Faz 2).

---

### #7 Hızlı Al/Sat modal / bottom-sheet akışı  `[on-yuz]` · Boyut: O · Öncelik: P1 · Durum: bekliyor
- **Amaç:** Piyasalar veya Portföy ekranından herhangi bir varlığa dokunulduğunda tek ekranda hızlı, doğrulanmış ve komisyon özetli sanal alım/satım emri gönderilmesini sağlamak.
- **Bağlı olduğu API uçları:**
  - `GET /api/portfolio/settings` (`spot_fee_pct` için)
  - `POST /api/spot/order`
- **Yapılacaklar:**
  - `app/trade.tsx` (Expo Router `presentation: 'modal'` veya bottom-sheet düzeni):
    - Üst bilgi: varlık adı, sembol, güncel yerel ve USD fiyat, kur (`usd_try`), kullanılabilir nakit (AL modunda) ve elde tutulan adet (SAT modunda).
    - `AL` / `SAT` sekme geçişi ve `USD Tutar` / `Adet` giriş modu geçişi (`frontend/src/components/SpotOrderModal.tsx:42-78` hesaplama formülüyle birebir uyumlu).
    - Hızlı tutar çipleri: AL modunda `$100`, `$500`, `$1.000`, `%25`, `%50`, `Tümü`; SAT modunda `%25`, `%50`, `%100`.
    - Canlı emir özeti: tahmini brüt USD, komisyon (`spot_fee_pct` üzerinden `estFeeUsd`), tahmini net adet / yerel tutar; piyasa kapalıysa uyarı bandı (`marketOpen === false`).
    - Anlık istemci doğrulaması: pozitif sayı kontrolü, AL modunda nakit aşımı engeli, SAT modunda elde tutulan adet aşımı engeli; geçersiz durumda gönderim butonu devre dışı ve neden metni görünür.
    - Emir gönderimi (`POST /api/spot/order`): başarıda Türkçe özet toast'ı, modal kapatma ve `portfolio/summary`, `positions`, `trades`, `duel/overview` sorgularını otomatik tazeleme; sunucu hatasında (`ApiError`) modal içinde hata gösterimi.
- **Kabul ölçütleri:**
  - [ ] Kullanıcı USD tutar veya adet girdiğinde tahmini komisyon, tahmini adet ve yerel tutar anlık olarak doğru hesaplanır.
  - [ ] Hızlı tutar çiplerine dokunulduğunda giriş alanı seçilen tutar/oranla otomatik dolar.
  - [ ] Kullanılabilir nakitten fazla alış veya elde tutulan adetten fazla satış girildiğinde uyarı gösterilir ve emir gönderilemez.
  - [ ] Geçerli bir AL veya SAT emri gönderildiğinde `POST /api/spot/order` çağrılır, modal kapanır, başarı bildirimi gösterilir ve Portföy / Arena nakit ve pozisyon verileri güncellenir.
  - [ ] Piyasa kapalı varlıklarda kullanıcıya bilgilendirici uyarı bandı gösterilir.
- **Etkilenen dosyalar:** `mobile/app/trade.tsx`, `mobile/src/components/trade/OrderSummaryBox.tsx`, `mobile/src/utils/orderMath.ts`, `mobile/src/__tests__/TradeModal.test.tsx` (referans: `frontend/src/components/SpotOrderModal.tsx:5-100`, `frontend/src/api/client.ts:309-313`)
- **Bağımlılık:** #2 (Piyasalar #6 ve Portföy #5 ile entegre çalışır)
- **Test:** Jest + RNTL (komisyon & adet hesabı birim testi, hızlı çipler, nakit/adet aşım doğrulaması, başarılı ve hatalı emir akışı).
- **Kapsam dışı:** Limit/stop emir tipleri (backend yalnızca piyasa emri destekler).

---

### #8 Faiz Kasası ekranı (USD & TRY kasaları, oran, yatır/çek ve faiz işletme)  `[on-yuz]` · Boyut: O · Öncelik: P2 · Durum: bekliyor
- **Amaç:** Kullanıcının nakit fazlasını sanal USD ve TRY faiz kasalarında değerlendirmesini, yıllık faiz oranlarını ayarlamasını, günlük faiz işletimini simüle etmesini ve kasa defterini takip etmesini sağlamak.
- **Bağlı olduğu API uçları:**
  - `GET /api/interest/accounts?portfolio_id=USER`
  - `PUT /api/interest/accounts/{currency}`
  - `POST /api/interest/deposit`
  - `POST /api/interest/withdraw`
  - `POST /api/interest/accrue`
- **Yapılacaklar:**
  - `app/(tabs)/vault.tsx`:
    - USD ve TRY kasa kartları: anapara, biriken faiz, toplam yerel ve USD değer, günlük getiri (`daily_yield_local`), aktif yıllık oran (%) ve kur bilgisi (`usd_try_rate`).
    - Yıllık oran güncelleme alanı (`0–200%` aralığı doğrulaması + kaydetme).
    - Yatır / Çek formu: para birimi seçici (`USD` / `TRY`), tutar girişi (yatırmada USD, çekmede yerel tutar bilgisi açıkça etiketlenir), "Yatır", "Çek" ve "Tümünü Çek" (`withdraw_all: true`) butonları.
    - Faiz işletme çubuğu: `+1 Gün`, `+7 Gün`, `+30 Gün` simülasyon butonları (`POST /api/interest/accrue`) ve işletilen toplam USD geri bildirimi.
    - Son kasa hareketleri listesi (`recent_ledger`: tarih, para birimi, işlem türü, yerel/USD tutar, simüle rozeti).
    - Tüm mutasyonlar sonrası `interest/accounts`, `portfolio/summary` ve `duel/overview` sorgularının tazelenmesi.
- **Kabul ölçütleri:**
  - [ ] Faiz Kasası ekranında USD ve TRY kasa bakiyeleri, biriken faiz ve günlük getiri değerleri doğru para birimi biçimiyle görünür.
  - [ ] Kullanıcı USD veya TRY yıllık oranını `0–200` arasında güncelleyebilir; aralık dışı değerde istemci uyarısı alır.
  - [ ] Kullanıcı kasaya para yatırdığında veya çektiğinde (ya da "Tümünü Çek" seçtiğinde) kasa bakiyesi, kullanılabilir portföy nakdi ve son hareketler listesi güncellenir.
  - [ ] Kullanıcı `+1 Gün` / `+7 Gün` / `+30 Gün` butonuna dokunduğunda `POST /api/interest/accrue` çağrılır, işletilen faiz bildirimi gösterilir ve kasa bakiyeleri artar.
- **Etkilenen dosyalar:** `mobile/app/(tabs)/vault.tsx`, `mobile/src/components/vault/VaultAccountCard.tsx`, `mobile/src/components/vault/VaultActionForm.tsx`, `mobile/src/components/vault/VaultLedgerList.tsx`, `mobile/src/__tests__/InterestVault.test.tsx` (referans: `frontend/src/components/InterestVaultTab.tsx:12-90`, `frontend/src/api/client.ts:315-353`)
- **Bağımlılık:** #2
- **Test:** Jest + RNTL (oran sınır doğrulaması, yatır/çek/tümünü çek, faiz işletme, defter listesi render).
- **Kapsam dışı:** YZ portföyünün faiz kasasına manuel müdahale.

---

### #9 Uçtan uca kalite kapısı, EAS Build yapılandırması ve mobil çalıştırma belgeleri  `[altyapi]` `[belge]` · Boyut: K · Öncelik: P2 · Durum: bekliyor
- **Amaç:** Tüm MVP ekranlarının birlikte sorunsuz çalıştığını doğrulamak, Android preview APK derleme profilini hazırlamak ve geliştirici/test kılavuzlarını tamamlamak.
- **Bağlı olduğu API uçları:** `GET /api/health` + canlı/yerel API ile uçtan uca duman doğrulaması.
- **Yapılacaklar:**
  - `mobile/eas.json` (`development`, `preview` APK, `production` profilleri) ve `mobile/.env.example` (`EXPO_PUBLIC_API_BASE_URL`) dosyalarını oluştur.
  - Eksik entegrasyon/ekran testlerini tamamla; tüm test paketini (`npm test`), tip kontrolünü (`npm run typecheck`) ve Expo paket hizalamasını (`npx expo install --check`) yeşil hale getir.
  - `mobile/README.md` yaz: kurulum, Expo Go ile yerel/canlı API'ye bağlanma, Android preview APK derleme (`eas build --profile preview --platform android` ve lokal alternatif), test komutları ve bilinen sınırlar (WS limiti / Faz 2 kapsamı).
  - Kök `CLAUDE.md`'ye mobil test ve çalıştırma komutları alt bölümünü ekle.
  - Fiziksel cihaz / emülatör duman kontrol listesini doğrula (arka plana alınca WS kapanması, `1013` fallback, küçük ekranda grafik tooltip kırpılmaması, canlı API ile okuma/yazma akışı).
- **Kabul ölçütleri:**
  - [ ] `cd mobile && npm run typecheck && npm test && npx expo install --check` komutlarının tamamı sıfır hata ile geçer.
  - [ ] `mobile/eas.json` geçerli JSON ve `preview` profilinde Android `apk` çıktısı tanımlıdır.
  - [ ] `mobile/README.md` takip edilerek yeni bir makinede Expo Go ile uygulamayı ayağa kaldırmak için gereken tüm adımlar eksiksizdir.
  - [ ] Mevcut `backend/` ve `frontend/` dizinlerinde istenmeyen hiçbir değişiklik yoktur (`git status` ile doğrulanır).
- **Etkilenen dosyalar:** `mobile/eas.json`, `mobile/.env.example`, `mobile/README.md`, `CLAUDE.md`
- **Bağımlılık:** #3, #4, #5, #6, #7, #8
- **Test:** Tam Jest paketi + `tsc --noEmit` + `npx expo install --check` + canlı `https://portfoy.appcook.store` üzerinde cihaz duman testi.
- **Kapsam dışı:** Play Store / App Store mağaza yayını ve CI/CD otomatik mağaza gönderimi.

---

## Sıra ve paralellik

```mermaid
flowchart LR
    I1["#1 Proje İskeleti ve Tema"] --> I2["#2 API İstemcisi ve WS Store"]
    I2 --> I3["#3 Arena KPI, Grafik ve Hızlı Dağıtım"]
    I3 --> I4["#4 YZ Kontrol ve Karar Geçmişi"]
    I2 --> I5["#5 Portföy Ekranı"]
    I2 --> I6["#6 Canlı Piyasalar ve Sparkline"]
    I2 --> I7["#7 Hızlı Al/Sat Modalı"]
    I2 --> I8["#8 Faiz Kasası Ekranı"]
    I4 --> I9["#9 Kalite Kapısı, EAS ve Belgeler"]
    I5 --> I9
    I6 --> I9
    I7 --> I9
    I8 --> I9
```

**Önerilen yürütme fazları:**
- **Faz 0 (Ön koşul — Sıralı):** `#1` → `#2`. *(Bu sırada paralel olarak `arayuz-tasarimci` mobil şablonları hazırlayıp kullanıcı onayına sunabilir.)*
- **Faz 1 (Çekirdek ekranlar — Paralel yürütülebilir):** `#3`, `#5`, `#6`, `#7`, `#8` farklı dosya ağaçlarına dokunduğu için paralel ilerleyebilir (en yüksek kullanıcı değeri sırasıyla: `#3` + `#6` + `#7`, ardından `#5` + `#8`).
- **Faz 2 (Arena tamamlama):** `#4` (`index.tsx` üzerinde `#3` ile aynı dosyaya dokunduğu için `#3` bittikten sonra entegre edilir).
- **Faz 3 (Kapanış):** `#9` (tüm ekranlar tamamlandıktan sonra).

---

## Riskler

| Risk | Etki | Olasılık | Önlem |
| :--- | :--- | :--- | :--- |
| **Sunucu WebSocket limiti (`MAX_WS_CONNECTIONS = 20`) ve `384m` bellek sınırı** (`backend/app/routers/market.py:15`, `CLAUDE.md:22`) | Arka planda açık kalan mobil soketler web ve diğer mobil kullanıcıları `1013` hatasıyla düşürür | Yüksek | `#2`'de tekil Zustand WS store + `AppState` arka planında anında `close()` + `1013` kodunda 5sn REST polling (`/api/market/snapshot`) yedeği zorunlu tutulur. |
| **Expo Go mağaza sürüm gecikmesi (SDK 58 vs 57)** | Fiziksel cihazda Expo Go projeyi açmayı reddeder | Orta | `#1` başlamadan test cihazındaki Expo Go SDK sürümü doğrulanır; gerekirse SDK 57 ile kurulur. |
| **`react-native-gifted-charts` + `ScrollView` dokunma çakışması ve tooltip kırpması** | Grafik üzerinde parmak kaydırırken ekran kayar veya son nokta tooltip'i ekran dışına taşar | Orta | `#3`'te `activatePointersOnLongPress: true`, `endSpacing` ve `pointerLabelComponent` dinamik sola kaydırma uygulanır; `#9`'da küçük ekran cihazda doğrulanır. |
| **Sık WS tick'lerinde (1sn) gereksiz yeniden çizim** | `FlatList` kaydırma takılması ve grafik etkileşiminin bozulması | Orta | `#2` ve `#6`'da seçici Zustand selector'ları (`useMarketSocketStore(s => s.gold.gram_try)`) ve `React.memo` satır/sparkline bileşenleri zorunlu tutulur. |
| **Mutasyon sonrası bayat bakiye/pozisyon gösterimi** | Al/Sat, Faiz yatır/çek veya Hızlı Dağıtım sonrası farklı sekmelerde tutarsız bakiye görünmesi | Orta | `#2`'de merkezi query key sabiti tanımlanır; her mutasyon ilgili tüm anahtarları (`portfolio`, `positions`, `trades`, `duel`, `interest`) topluca `invalidateQueries` ile tazeler. |
| **Canlı sunucu verisine yanlışlıkla sıfırlama/işlem testi** | `https://portfoy.appcook.store` tek paylaşımlı portföy tuttuğu için geliştirme sırasındaki "Portföyü Sıfırla" testleri canlı simülasyonu sıfırlayabilir | Yüksek | Geliştirme ve yıkıcı testlerde (`reset`, `top-up`, `spot/order`) yerel backend (`EXPO_PUBLIC_API_BASE_URL=http://<LAN_IP>:8000`) kullanılması `mobile/README.md`'de açıkça vurgulanır. |
| **iOS dağıtım kısıtı** | Apple Developer Program olmadan TestFlight/Ad-Hoc derleme alınamaz | Düşük | Açık soru #2 ile MVP hedefi netleştirilir; Android için ücretsiz EAS `preview` APK hazırdır. |

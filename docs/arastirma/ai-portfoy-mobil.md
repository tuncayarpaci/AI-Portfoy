# AI-PortFöy (QuantPaperTerminal) Mobil Uygulaması — Teknoloji ve Kütüphane Araştırması

Tarih: 2026-12-07
Kapsam: `C:\Projects\QuantPaperTerminal\mobile` altında geliştirilecek React Native (Expo) çekirdek MVP mobil uygulaması
Hedef Ekranlar (Faz 1 MVP): **Sen vs YZ Arena**, **Portföy**, **Canlı Piyasalar**, **Hızlı Al/Sat**, **Faiz Kasası** *(Backtest ve 15dk Opsiyon 2. fazda)*

---

## 1. Soru ve Kısıtlar

Mevcut FastAPI + React/Vite sanal portföy ve Sen vs YZ terminali (`https://portfoy.appcook.store`) için `mobile/` dizininde sıfırdan kurulacak React Native (Expo) uygulamasının en düşük kurulum riski, yüksek bakım kolaylığı, Expo Go uyumluluğu ve temiz lisans profiliyle hangi yığınla geliştirilmesi gerektiği araştırıldı.

**Proje ve Altyapı Kısıtları (`CLAUDE.md` ve `backend/` incelemesinden):**
- **Arka uç kaynak sınırı:** Tek konteyner, `uvicorn --workers 1`, `mem_limit: 384m`.
- **WebSocket bağlantı limiti:** `backend/app/routers/market.py` içinde `MAX_WS_CONNECTIONS = 20` sabiti bulunuyor (`/ws/market`). Mobil istemcilerin arka planda açık soket bırakması sunucu kapasitesini hızla tüketebilir.
- **Mevcut API sözleşmesi:** REST uçları (`/api/duel/overview`, `/api/duel/equity-curve?range=1d|7d|30d|all`, `/api/market/snapshot`, spot/faiz/portföy uçları) ve tek yönlü canlı yayın soketi (`/ws/market`) hazır; backend ve web frontend kodlarına dokunulmayacak.
- **Geliştirme ortamı:** Windows üzerinde geliştirme; hızlı önizleme için **Expo Go** uyumu, dağıtım için Android APK ve iOS derleme yolu gerekli.
- **Lisans disiplini:** MIT / Apache-2.0 / BSD / ISC dışındaki lisanslar kopyalanmayacak; tüm adaylar npm kayıtları ve GitHub API üzerinden doğrulandı.

---

## 2. Adaylar ve Karşılaştırma

*(Veriler 2026-12-07 itibarıyla npm kayıtları ve GitHub API'den doğrudan doğrulanmıştır.)*

### 2.1. Expo SDK & Navigasyon

| Aday | Bağlantı | Lisans | Sürüm / Yıldız / Son Commit | Güçlü Yanı | Zayıf Yanı |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Expo SDK 58 + Expo Router** | [expo/expo](https://github.com/expo/expo) | MIT | `expo@58.1.1`, `expo-router@58.0.34` / 54.0k ★ / 2026-12-07 | Dosya tabanlı yönlendirme (`app/(tabs)/`), yerleşik tipli rotalar (`typedRoutes`), otomatik deep-link, React Navigation 7 üzerine kurulu resmi Expo standardı, Expo Go ile tam uyumlu. | Yeni çıkan SDK sürümlerinde mağazadaki Expo Go uygulaması birkaç hafta geriden gelebilir (gerekirse bir önceki kararlı SDK olan 57'ye sabitlenebilir). |
| **Saf React Navigation v7** | [react-navigation/react-navigation](https://github.com/react-navigation/react-navigation) | MIT | `@react-navigation/native@7.5.3` / 24.5k ★ / 2026-12-07 | Olgun, esnek, Expo Router'ın zaten altında çalışan motor; özel dinamik rota yapılarında tam kontrol. | Manuel `NavigationContainer`, `ParamList` tip tanımları ve deep-link şablonu gerektirir; Expo şablonlarının varsayılan akışından sapar. |

### 2.2. Finansal Grafikler (Kritik)

| Aday | Bağlantı | Lisans | Sürüm / Yıldız / Son Commit | Expo Go Uyumu | Güçlü Yanı | Zayıf Yanı |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **react-native-gifted-charts** | [Abhinandan-Kushwaha/react-native-gifted-charts](https://github.com/Abhinandan-Kushwaha/react-native-gifted-charts) | MIT | `1.4.83` / 1.38k ★ / 2026-12-02 | **Tam uyumlu** (`react-native-svg` + `expo-linear-gradient`) | `dataSet` + `pointerConfig` + `pointerColorsForDataSet` ile çift çizgili Sen vs YZ eğrisi ve dokunmatik tooltip kutudan çıkar; Skia/Worklets gerektirmez; Jest testleri kolay (`__tests__` ve TypeScript mevcut). | Çok büyük veri setlerinde (binlerce canlı tick) Skia kadar hızlı değil; yatay scroll ile `pointerConfig` çakışmasını önlemek için `activatePointersOnLongPress` ve sağ kenar kırpması için `endSpacing` ayarı gerekir. |
| **Saf `react-native-svg` özel bileşen** | [software-mansion/react-native-svg](https://github.com/software-mansion/react-native-svg) | MIT | `15.16.2` / 8.0k ★ / 2026-12-06 | **Tam uyumlu** (Expo Go'da `15.16.1` gömülü) | Sparkline için (~50 satır `<Svg><Polyline/>`) 60fps FlatList performansı, sıfır ek bağımlılık, tam görsel kontrol. | Etkileşimli çift çizgili ana grafik (eksenler, dokunmatik imleç, kenar taşma hesabı, formatlama) sıfırdan yazılırsa ~250–350 satır bakım yükü getirir. |
| **victory-native (XL) + Skia** | [FormidableLabs/victory-native-xl](https://github.com/FormidableLabs/victory-native-xl) | MIT | `44.0.0` / 1.24k ★ / 2026-12-01 | **Sürüm sürtünmeli** *(Expo Go 58'de `@shopify/react-native-skia@2.14.0` gömülü, ancak `victory-native@44.0.0` `peerDependencies` olarak `>=2.15.5` istiyor)* | GPU hızlandırmalı 60fps+ çizim, yoğun canlı veri ve karmaşık finansal grafikler için en güçlü motor. | Peer bağımlılık çakışması nedeniyle Development Build gerektirir; Jest ortamında Skia + Reanimated + Worklets mocklaması zahmetli; 20–200 noktalık portföy eğrisi için aşırı mühendislik. |
| **react-native-wagmi-charts** | [coinjar/react-native-wagmi-charts](https://github.com/coinjar/react-native-wagmi-charts) | MIT *(GitHub `LICENSE.md`; npm metadata alanı boş)* | `3.0.1` / 715 ★ / 2026-09-07 | Kısmi (Reanimated + Gesture Handler sürüm eşleşmesi hassas) | Tek çizgili kripto fiyat grafiği ve parmakla tarama (scrubbing) hissi çok akıcı. | **Çift çizgili karşılaştırma (Sen vs YZ)** desteği zayıf; eski `d3-scale@^2` ve `react-native-redash` bağımlılığı taşıyor; bakım temposu daha düşük. |
| **WebView + `lightweight-charts`** | [react-native-webview](https://github.com/react-native-webview/react-native-webview) | MIT (`webview`) / Apache-2.0 (`lightweight-charts`) | `14.0.1` / 7.2k ★ / 2026-11-14 | Tam uyumlu (Expo Go'da `14.0.1` gömülü) | Mevcut web arayüzündeki `lightweight-charts@^5.0.0` mantığı teorik olarak tekrar kullanılabilir; Faz 2 mum/indikatör grafikleri için güçlü. | Her grafik için ayrı WebView bellek yükü, açılışta yanıp sönme (flash), `postMessage` serileştirme gecikmesi ve `ScrollView` içi dokunma çakışması; MVP'de ağır kaçar. |

### 2.3. Veri Çekme, Canlı Akış & Durum Yönetimi

| Aday | Bağlantı | Lisans | Sürüm / Yıldız / Son Commit | Güçlü Yanı | Zayıf Yanı |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **TanStack Query v5 + Zustand v5** | [TanStack/query](https://github.com/TanStack/query) & [pmndrs/zustand](https://github.com/pmndrs/zustand) | MIT / MIT | `5.108.6` (50.9k ★) & `5.1.0` (59.2k ★) / 2026-12 | Sunucu durumu (REST cache, yeniden deneme, `invalidateQueries`) ile istemci/WS taşıma durumu (bağlantı durumu, canlı tick, UI filtreleri) net ayrılır; React Native `focusManager`/`onlineManager` ve `AppState` ile uyumlu; çok hafif. | İki küçük paket birlikte yönetilir (ancak sorumluluk sınırları çok net olduğundan öğrenme maliyeti düşüktür). |
| **Redux Toolkit + RTK Query** | [reduxjs/redux-toolkit](https://github.com/reduxjs/redux-toolkit) | MIT | Olgun / 10k+ ★ | Tek çatı altında store + API cache + middleware. | 5 ekranlık MVP için gereksiz şablon (boilerplate) ve kavram yükü. |
| **Sadece React Context + `fetch`** | Yerleşik | MIT | — | Sıfır ek bağımlılık. | Önbellekleme, istek tekilleştirme, mutasyon sonrası yeniden çekme (Al/Sat sonrası portföy güncelleme) ve seçici render optimizasyonu elde yazılmak zorunda kalır; 1sn'lik WS tick'lerinde tüm ağaç gereksiz render olur. |

### 2.4. Stil & Tasarım Sistemi

| Aday | Bağlantı | Lisans | Sürüm / Yıldız / Son Commit | Güçlü Yanı | Zayıf Yanı |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Saf `StyleSheet` + tipli Tema Token'ları** | React Native yerleşik | MIT | Yerleşik | Sıfır bağımlılık ve sıfır SDK yükseltme riski; New Architecture / Fabric ile doğrudan uyumlu; Metro/Babel eklentisi gerektirmez; Jest testlerinde ek kurulum yok; performans öngörülebilir. | Utility sınıflara kıyasla biraz daha fazla satır yazılır (ancak küçük bir `theme/tokens.ts` ve 5–6 temel bileşenle hızlıca standardize edilir). |
| **NativeWind v4** | [nativewind/nativewind](https://github.com/nativewind/nativewind) | MIT | `4.2.7` / 8.1k ★ / 2026-12-04 | Web'deki Tailwind alışkanlığını doğrudan taşır; hızlı prototipleme. | Expo SDK yükseltmelerinde `react-native-reanimated` / `react-native-worklets` / Metro önbelleği ile kırılma geçmişi yüksek (`withNativeWind` + Tailwind v3 peer `>3.3.0` vs web'deki Tailwind v4 farkı); hata ayıklamada ek soyutlama katmanı. |

### 2.5. Test & Dağıtım

| Aday | Bağlantı | Lisans | Sürüm / Yıldız / Son Commit | Güçlü Yanı | Zayıf Yanı |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Jest + `jest-expo` + `@testing-library/react-native`** | [callstack/react-native-testing-library](https://github.com/callstack/react-native-testing-library) | MIT | `jest-expo@58.0.16`, `@testing-library/react-native@14.1.1` / 3.4k ★ / 2026-12 | Expo'nun resmi test standardı; mevcut web projesindeki `@testing-library/react` alışkanlığıyla birebir aynı sorgu API'si (`screen.getByText`, `fireEvent.press`); CI'da emülatörsüz hızlı koşar. | Yerel (native) modül eklenince `transformIgnorePatterns` ve temel mock bakımı gerekir. |
| **EAS Build (Free Tier) + Lokal Android Build** | [expo/eas-cli](https://github.com/expo/eas-cli) | MIT | Resmi Expo hizmeti | Bulutta sıfır Android Studio / macOS kurulumuyla APK/AAB ve iOS derlemesi; `preview` profili ile doğrudan test APK'sı üretir. | Ücretsiz planda ayda **15 Android + 15 iOS** derleme limiti ve düşük öncelikli kuyruk bulunur; Android için lokal derleme (`eas build --platform android --local` veya `expo prebuild` + Gradle) kota dışıdır, ancak iOS lokal derlemesi macOS + Xcode gerektirir. |

---

## 3. İyi Uygulamalar (Adaylardan Bağımsız Kalıplar)

1. **"HTTP ile Doldur, WebSocket ile Yama Yap" (Hydrate via HTTP, Patch via WS):**
   - Ekran açılışında başlangıç verisi her zaman TanStack Query (`GET /api/duel/overview`, `GET /api/market/snapshot`) ile çekilir; `/ws/market` akışı geldiğinde yalnızca canlı fiyat/özet alanları Zustand store'una (veya seçici olarak `queryClient.setQueryData` ile) işlenir.
2. **Sıkı `AppState` WebSocket Yaşam Döngüsü (Sunucu Koruma Kuralı):**
   - Arka uçta `MAX_WS_CONNECTIONS = 20` limiti olduğu için WebSocket bileşen içinde değil, React ağacı dışındaki **tekil (singleton) bir Zustand store** içinde tutulmalıdır.
   - `AppState` `background` veya `inactive` durumuna geçtiğinde soket **anında kapatılmalı**; `active` durumuna dönüldüğünde üstel geri çekilme (exponential backoff, ör. 1s → 2s → 4s … tavan 30s) ile yeniden bağlanıp kritik sorgular `invalidateQueries` ile tazelenmelidir.
3. **Seçici Render (Selector) Disiplini:**
   - `/ws/market` her ~1 saniyede bir tick gönderir. Bileşenler tüm store'u değil, yalnızca ihtiyacı olan alanı seçmelidir (`useMarketStore(s => s.gold.gram_try)`). Aksi halde saniyede 1 kez tüm ekran yeniden çizilir ve dokunmatik etkileşim (özellikle grafik tooltip'i) bozulur.
4. **Sparkline ve Ana Grafik Ayrımı:**
   - `FlatList` içindeki piyasa satırlarında (15+ varlık) ağır grafik bileşenleri kullanılmaz; hafif saf SVG `<Polyline />` + `React.memo` kullanılır. Tam özellikli grafik bileşeni yalnızca detay/arena ekranında tekil olarak render edilir.
5. **Expo Sürüm Hizalama (`npx expo install`):**
   - Yerel modül içeren tüm paketler (`react-native-svg`, `expo-linear-gradient`, `react-native-safe-area-context`, `react-native-screens` vb.) `npm install` yerine `npx expo install` ile kurulmalı ve `npx expo install --check` ile doğrulanmalıdır.

---

## 4. Öneri (Net Yol Haritası)

Her başlık için tek bir net karar:

1. **Expo SDK & Navigasyon — Hazır kütüphane olarak kullan:**
   - **Seçim:** **Expo SDK 58** (`expo@~58.1.1`) + **Expo Router** (`expo-router@~58.0.34`, TypeScript `strict: true`).
   - **Düzen:** `app/(tabs)/` altında 5 sekme (`index` Arena, `portfolio` Portföy, `markets` Piyasalar, `trade` Hızlı Al/Sat, `vault` Faiz Kasası) + detay/işlem onay modalları.
   - **Vazgeçilen:** Saf React Navigation (gereksiz manuel yapılandırma). *Not: Fiziksel cihazdaki Expo Go mağaza sürümü SDK 58'i henüz desteklemiyorsa proje kurulumu `sdk-57` şablonuyla başlatılmalıdır.*

2. **Finansal Grafikler — Hibrit (Hazır kütüphane + Küçük özel SVG bileşen):**
   - **Sen vs YZ Çift Çizgili Getiri Eğrisi (1G/7G/30G/Tümü):** **Hazır kütüphane olarak kullan** → **`react-native-gifted-charts`** (`^1.4.83`, MIT) + `react-native-svg` + `expo-linear-gradient`. `dataSet` (2 seri: Kullanıcı ve YZ) + `pointerConfig` + `pointerColorsForDataSet` + `endSpacing` ile Expo Go'da ek derleme gerektirmeden çalışır.
   - **Varlık Sparkline Grafikleri:** **Kendimiz yazalım** → `react-native-svg` ile ~50 satırlık saf, memoize edilmiş `<Sparkline data={...} color={...} />` bileşeni.
   - **Vazgeçilenler:** `victory-native` XL (Expo 58 Skia `2.14.0` vs `>=2.15.5` peer çatışması + Jest mock yükü; Faz 2'de yoğun 15dk opsiyon tick/mum grafiği gerekirse yeniden değerlendirilir), `WebView + lightweight-charts` (bellek ve dokunma maliyeti), `react-native-wagmi-charts` (çift seri kısıtı).

3. **Veri Çekme, Canlı Akış & Durum Yönetimi — Hazır kütüphane kullan + kalıbı uyarla:**
   - **Seçim:** **`@tanstack/react-query`** (`^5.108.6`, MIT) + **`zustand`** (`^5.1.0`, MIT) + yukarıda tanımlanan singleton WebSocket + `AppState` kalıbı.
   - **Vazgeçilenler:** Redux Toolkit (fazla şablon), saf Context (sık tick'lerde yeniden çizim sorunu).

4. **Stil & Tasarım Sistemi — Kendimiz yazalım (yerleşik API):**
   - **Seçim:** **Saf `StyleSheet`** + `src/theme/tokens.ts` (karanlık finans terminali renk paleti, 4px tabanlı boşluk ölçeği, tipografi, tabular-nums sayı stili).
   - **Vazgeçilen:** NativeWind v4 (Expo SDK / Reanimated / Metro önbellek sürtünme riski ve web'deki Tailwind v4 ile v3 uyumsuzluğu).

5. **Test & Dağıtım — Hazır kütüphane kullan + hibrit derleme:**
   - **Test:** `jest-expo` + `@testing-library/react-native` + `tsc --noEmit` (`strict: true`).
   - **Dağıtım:** Hızlı cihaz testi için **Expo Go**; Android APK dağıtımı için **EAS Build (`preview` profili, `buildType: "apk"`)** ve ücretsiz 15/ay kotasını korumak için gerektiğinde lokal Android derlemesi (`eas build --platform android --local`); iOS için EAS Build.

---

## 5. Alınacaklar ve Lisans Notları

Bu çalışmada üçüncü parti bir depodan **doğrudan kaynak kod dosyası kopyalanması önerilmemektedir**. Önerilen tüm bileşenler npm üzerinden kurulan, izin verici (**MIT**) lisanslı paketler ve proje içinde yazılacak iki küçük modülden oluşur:

| Bileşen / Kalıp | Tür | Kaynak / Referans | Lisans |
| :--- | :--- | :--- | :--- |
| `expo`, `expo-router`, `expo-linear-gradient`, `jest-expo` | npm paketi | [expo/expo](https://github.com/expo/expo) | MIT |
| `react-native-gifted-charts` | npm paketi | [Abhinandan-Kushwaha/react-native-gifted-charts](https://github.com/Abhinandan-Kushwaha/react-native-gifted-charts) | MIT |
| `react-native-svg` | npm paketi | [software-mansion/react-native-svg](https://github.com/software-mansion/react-native-svg) | MIT |
| `@tanstack/react-query` | npm paketi | [TanStack/query](https://github.com/TanStack/query) | MIT |
| `zustand` | npm paketi | [pmndrs/zustand](https://github.com/pmndrs/zustand) | MIT |
| `@testing-library/react-native` | npm paketi | [callstack/react-native-testing-library](https://github.com/callstack/react-native-testing-library) | MIT |
| `Sparkline.tsx` (~50 satır) | Kendimiz yazalım | `react-native-svg` `<Polyline>` + `React.memo` | Proje lisansı |
| `useMarketSocketStore.ts` (~100 satır) | Kalıbı uyarla | Zustand singleton + `AppState` + exponential backoff + TanStack Query senkronizasyonu | Proje lisansı |

*Lisans özeti: Önerilen yığının tamamı **MIT** lisanslıdır; GPL/AGPL/LGPL veya ticari kısıtlı bağımlılık yoktur.*

---

## 6. Riskler ve Açık Sorular

1. **Expo Go Mağaza Sürüm Gecikmesi:** Uygulama mağazalarındaki (Play Store / App Store) Expo Go ikilisi yeni çıkan Expo SDK 58'in birkaç hafta gerisinde kalabilir. Kurulum aşamasında fiziksel test cihazındaki Expo Go'nun desteklediği SDK sürümü kontrol edilmeli; gerekiyorsa SDK 57 (`--template default@sdk-57`) seçilmelidir.
2. **Arka Uç WebSocket Limiti (`MAX_WS_CONNECTIONS = 20`):** `backend/app/routers/market.py` en fazla 20 eşzamanlı bağlantıya izin veriyor ve sunucu `384m` bellek sınırında. Mobil uygulamada `AppState` arka plan kapatması zorunlu tutulmalı; ayrıca `1013` (Too many active WebSocket connections) kapanış kodunda kullanıcıya zarif bir durum gösterilip REST polling (`/api/market/snapshot`, ör. 5sn) yedeğine düşülmesi (fallback) planlanmalıdır.
3. **CORS ve Yerel Ağ Erişimi:** Mobil uygulama doğrudan native `fetch`/`WebSocket` kullandığı için tarayıcı CORS kısıtına takılmaz, ancak **Expo Web** test edilecekse veya yerel geliştirme sırasında fiziksel telefondan `localhost:8000`'e erişilecekse `EXPO_PUBLIC_API_BASE_URL` ortam değişkeniyle LAN IP veya `https://portfoy.appcook.store` hedeflenmelidir.
4. **Grafik Dokunma ve Kenar Kırpma Testi:** `react-native-gifted-charts` içinde `dataSet` + `pointerConfig` kombinasyonu `ScrollView` içindeyken dokunma çakışması ve son veri noktasında tooltip kırpması yaratabilir; fiziksel cihazda (küçük ekran iOS/Android) `activatePointersOnLongPress` ve `endSpacing` ayarları erken doğrulanmalıdır.
5. **iOS Dağıtımı (Kullanıcı Kararı Gerektirir):** Android `.apk` ücretsiz ve doğrudan cihazlara kurulabilir; ancak iOS cihazlara Expo Go dışında bağımsız uygulama (TestFlight / Ad-Hoc) dağıtmak için ücretli **Apple Developer Program** üyeliği ($99/yıl) gerekir. MVP fazında iOS için yalnızca Expo Go mu hedeflenecek yoksa TestFlight mı açılacak netleştirilmelidir.
6. **Faz 2 (Backtest & 15dk Opsiyon) Grafik Geçişi:** 2. fazda 15dk dijital opsiyon için saniyelik canlı tick/mum grafiği eklendiğinde `react-native-gifted-charts` yetersiz kalabilir; bu aşamada Expo Development Build'e geçilerek `victory-native` (XL) + Skia'ya terfi etmek mimari olarak sorunsuz olacaktır (yalnızca grafik bileşeni değişir, geri kalan yığın korunur).

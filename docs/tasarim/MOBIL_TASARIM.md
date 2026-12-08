# AI-PortFöy Mobil — Tasarım Belirtimi (MOBIL_TASARIM.md)

- **Durum:** Onaylandı (Kullanıcı seçimi: **Seçenek A — Koyu Terminal Pro**)
- **Tarih:** 2026-12-07
- **Hedef Platform & Dağıtım:** React Native (Expo SDK 58/57 + Expo Router), **Expo Go** + **Android APK (EAS Build)**
- **Referans Şablon:** `docs/tasarim/sablonlar/mobil-secenek-a.html` (`impeccable` 0 hata / 0 uyarı doğrulamalı son sürüm)
- **Teknoloji Yığını Referansı:** `docs/arastirma/ai-portfoy-mobil.md` (Saf `StyleSheet` + `src/theme/tokens.ts`, `react-native-gifted-charts`, saf `react-native-svg` Sparkline, TanStack Query v5 + Zustand v5)

---

## 1. Seçilen Yön ve Tasarım İlkeleri

**Yön:** **Koyu Terminal Pro** — `https://portfoy.appcook.store` web uygulamasının koyu nicel (quant) terminal görsel dilinin mobil başparmak ergonomisine uyarlanmış, yüksek kontrastlı ve yüksek bilgi yoğunluklu sürümü.

**Temel Kurallar:**
1. **Saf Siyah Yok:** Zemin derin arduvaz `#080d14`, kartlar `#0f1622`, iç bloklar `#141e2e` katmanlarıyla ayrılır.
2. **Keskin 1px Disiplin:** Kartlarda renkli parlama (`glow`) veya sol şerit (`side-tab`) kullanılmaz; ayrım `1px` kenarlık (`#223047` / `#192436`) ve zemin tonuyla verilir.
3. **Titremeyen Sayılar:** Tüm fiyat, bakiye, adet, yüzde, kur ve K/Z değerlerinde `fontVariant: ['tabular-nums']` ve monospace yazı tipi zorunludur. Negatif değerlerde ASCII tire (`-`) değil matematiksel eksi (`−`) kullanılır.
4. **Yalnız Renkle Anlam Verme:** Artış/azalış, liderlik ve durum rozetleri her zaman renk + sembol/metin (`▲ +`, `▼ −`, `● Canlı`, `⚠ REST 5s`) ikilisiyle sunulur.
5. **Okunabilirlik Tabanı:** Hiçbir işlevsel arayüz metni (etiket, rozet, alt sekme adı, meta) **`11px` altında** olamaz.
6. **Başparmak ve Dokunma Hedefi:** Tüm etkileşimli öğeler en az **`44×44pt`** dokunma hedefine sahiptir; piyasa/pozisyon satırları `minHeight: 58pt` olur.

---

## 2. Tasarım Belirteçleri (`src/theme/tokens.ts`)

`kod-yazici` bu belirteçleri doğrudan `mobile/src/theme/tokens.ts` içine `as const` tipli nesne olarak aktarır.

### 2.1. Renkler (`colors`)

| Token | Hex / Değer | Kullanım | Kontrast Notu (WCAG AA) |
| :--- | :--- | :--- | :--- |
| `bgCanvas` | `#080d14` | Ekran ana zemini, grafik içi, girdi alanı | — |
| `bgSurface` | `#0f1622` | Ana kartlar, alt çekmece gövdesi | — |
| `bgSurface2` | `#141e2e` | İç kutular, pozisyon kartları, ikincil buton | — |
| `bgElevated` | `#1a2638` | Aktif dönem düğmesi, rozet dolgusu, basılı durum | — |
| `bgNav` | `#0b111c` | Alt sekme çubuğu zemini | — |
| `border` | `#223047` | Ana kart ve buton kenarlığı (`1px`) | — |
| `borderSubtle` | `#192436` | Satır ayırıcıları, grafik kılavuz çizgisi (`1px`) | — |
| `borderSheet` | `#2e405e` | Alt çekmece üst kenarlığı | — |
| `textPrimary` | `#f1f5f9` | Ana başlık, fiyat, bakiye, değer | `16.8:1` (`bgCanvas`) |
| `textSecondary` | `#a8b8ce` | Açıklama, gerekçe metni, alt etiket | `9.2:1` (`bgSurface`) |
| `textMuted` | `#8b9bb4` | Bölüm başlığı, saat, pasif sekme | `6.4:1` (`bgSurface`) |
| `emerald` | `#10b981` | Alış onay butonu (`#04130d` koyu metinle), grafik çizgisi | `9.3:1` (`#04130d` metin) |
| `emeraldCta` | `#047857` | Beyaz metinli Al/Sat alt çubuk CTA ve logo | `5.48:1` (`#ffffff` metin) |
| `emeraldBright` | `#34d399` | Pozitif K/Z, aktif sekme metni, pozitif sparkline | `9.9:1` (`bgSurface`) |
| `emeraldBg` | `rgba(16, 185, 129, 0.14)` | Pozitif rozet, lider kart üst tonu, Yatır butonu | — |
| `emeraldBorder` | `rgba(16, 185, 129, 0.42)` | Pozitif vurgu ve aktif filtre kenarlığı | — |
| `rose` | `#ef4444` | Satış onay butonu (`#ffffff` metin + kalın) | `4.52:1` (büyük/kalın) |
| `roseCta` | `#dc2626` | Beyaz metinli küçük Satış sekmesi/butonu | `4.83:1` (`#ffffff` metin) |
| `roseBright` | `#f87171` | Negatif K/Z metni, negatif sparkline | `6.4:1` (`bgSurface`) |
| `roseBg` | `rgba(239, 68, 68, 0.14)` | Negatif rozet zemini | — |
| `roseBorder` | `rgba(239, 68, 68, 0.40)` | Negatif kenarlık | — |
| `amber` | `#f59e0b` | Altın/Emtia dağılım segmenti | — |
| `amberBright` | `#fbbf24` | TRY Faiz rozeti, TUT aksiyonu, WS Koptu uyarı metni | `10.9:1` (`bgSurface`) |
| `amberBg` | `rgba(245, 158, 11, 0.14)` | Uyarı bandı ve kehribar rozet zemini | — |
| `amberBorder` | `rgba(245, 158, 11, 0.40)` | Uyarı bandı kenarlığı | — |
| `aiPrimary` | `#3730a3` | "YZ Turunu Çalıştır" birincil aksiyon butonu | `8.9:1` (`#ffffff` metin) |
| `aiPrimaryBorder` | `#4f46e5` | YZ aksiyon butonu kenarlığı | — |
| `aiAccent` | `#a78bfa` | YZ grafik çizgisi | — |
| `aiBright` | `#c4b5fd` | YZ rozet ve rejim etiketi metni | `9.7:1` (`bgSurface`) |
| `aiBg` | `rgba(139, 92, 246, 0.15)` | YZ rozet zemini | — |
| `aiBorder` | `rgba(139, 92, 246, 0.45)` | YZ kart kenarlığı | — |
| `sky` | `#38bdf8` | Odak halkası / Hisse dağılım segmenti | — |
| `backdrop` | `rgba(4, 7, 12, 0.72)` | Alt çekmece (Bottom Sheet) arka karartma | — |

**Varlık Dağılımı Segment Renkleri (`allocationColors`):**
- Kripto: `#22d3ee` · Hisse (BIST/ABD): `#38bdf8` · Altın/Emtia: `#f59e0b` · Nakit: `#64748b` · Faiz Kasası: `#818cf8` · Fon: `#14b8a6`

### 2.2. Boşluk Ölçeği (`spacing`, 4pt tabanlı)

| Token | Değer | Kullanım |
| :--- | :--- | :--- |
| `xs` | `4` | İkon–etiket arası, mini rozet içi |
| `sm` | `6` | Sıkı grid boşlukları (`kpi-3`, `preset-grid`, filtre çipleri) |
| `md` | `8` | Düello sütun aralığı, liste içi dikey boşluk |
| `base` | `10` | Kartlar arası dikey boşluk (`marginBottom: 10`), kart içi bloklar |
| `lg` | `12` | Ekran yatay kenar boşluğu (`paddingHorizontal: 12`), kart `padding: 12` |
| `xl` | `14` | Üst başlık ve alt çekmece yatay kenar boşluğu |
| `2xl` | `20` | Ekran alt kaydırma boşluğu, boş durum dikey boşluğu |

### 2.3. Köşe Yarıçapları (`radius`)

| Token | Değer | Kullanım |
| :--- | :--- | :--- |
| `xs` | `4` | Mini rozetler, aktif dönem düğmesi, dağılım çubuğu |
| `sm` | `6` | İç bloklar, butonlar, girdi kutusu, pozisyon satırı |
| `md` | `10` | Ana kartlar, piyasa listesi kapsayıcısı, alt çekmece kapatma |
| `lg` | `16` | Alt çekmece (Bottom Sheet) üst köşeleri (`borderTopLeftRadius`/`Right`) |
| `pill` | `999` | Yalnızca sürükleme tutamacı ve canlı durum noktası |

### 2.4. Tipografi Ölçeği (`typography`)

- **Sans Ailesi:** Android `Roboto` / iOS `System` (veya `@expo-google-fonts/inter` ile `Inter_400Regular`, `Inter_600SemiBold`, `Inter_700Bold`).
- **Monospace Ailesi:** Android `monospace` / iOS `Menlo` (veya `@expo-google-fonts/jetbrains-mono` ile `JetBrainsMono_600SemiBold`, `JetBrainsMono_700Bold`).
- **Sayısal Yardımcı Stil (`numericStyle`):** `{ fontFamily: fonts.mono, fontVariant: ['tabular-nums'] }`.

| Rol | Boyut (`fontSize`) | Satır (`lineHeight`) | Ağırlık | Aile | Kullanım |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `amountInput` | `24` | `30` | `700` | Mono (`tabular-nums`) | Al/Sat tutar girişi |
| `kpiHero` | `22` | `26` | `700` | Mono (`tabular-nums`) | Faiz kasası ana bakiyesi |
| `duelValue` | `19` | `24` | `700` | Mono (`tabular-nums`) | Sen vs YZ bakiye değerleri |
| `sheetTitle` | `16` | `22` | `700` | Mono | Alt çekmece varlık sembolü |
| `brandTitle` | `15` | `18` | `700` | Sans | Üst çubuk "AI-PortFöy" |
| `kpiMini` | `14` | `18` | `700` | Mono (`tabular-nums`) | Portföy 3'lü özet değerleri |
| `bodyStrong` | `13` | `18` | `600`/`700` | Sans / Mono | Sembol, fiyat, şablon adı, buton metni |
| `body` | `12` | `17` | `400`/`600` | Sans / Mono | YZ gerekçe metni, işlem satırı, değişim % |
| `label` *(Taban)* | `11` | `15` | `600`/`700` | Sans / Mono | Bölüm başlığı (uppercase), alt sekme adı, rozet, saat |

---

## 3. Sabit Kabuk ve 5'li Alt Sekme Düzeni

### 3.1. Üst Durum Çubuğu (`AppHeader`, sabit yükseklik ~52pt + `SafeAreaInsets.top`)
- **Sol:** `30×30` kare marka işareti (`#047857`, beyaz `QP` mono) + başlık `AI-PortFöy` + alt satır `SANAL QUANT TERMİNAL` (`11px`, `textMuted`).
- **Sağ:** Canlı kur çipi (`$/₺ 38,42`, `bgSurface2`, `1px` `border`) + bağlantı durumu rozeti:
  - Bağlı: `● 28ms` (`emeraldBg` / `emeraldBright`)
  - Yeniden bağlanıyor / REST yedek: `● REST 5s` (`amberBg` / `amberBright`)

### 3.2. 5'li Alt Sekme Çubuğu (`BottomTabBar`)
- **Zemin:** `#0b111c`, üst kenar `1px solid #223047`, alt iç boşluk `Math.max(insets.bottom, 10)`.
- **Düzen (`5 eşit sütun`, `minHeight: 50pt` her düğme):**
  1. **Arena** (`index`) — İkon + `Arena` (`11px`)
  2. **Portföy** (`portfolio`) — İkon + `Portföy` (`11px`)
  3. **[Al / Sat]** *(Modal / Bottom Sheet Tetikleyici — rota değil)* — Dolgulu `#047857` zemin, `#ffffff` ikon+metin (`Al / Sat`), `borderRadius: 8`, `marginHorizontal: 3`, `minHeight: 46pt`. Dokunulduğunda aktif seçili varlıkla (varsayılan `BTCUSDT`) Hızlı Al/Sat alt çekmecesini açar.
  4. **Piyasalar** (`markets`) — İkon + `Piyasalar` (`11px`)
  5. **Faiz** (`vault`) — İkon + `Faiz` (`11px`)
- **Etkin Sekme İşareti:** Yalnız renk değil, sekmenin üst kenarında `2px` yüksekliğinde `#34d399` çizgi + hafif `rgba(16,185,129,0.08)` dolgu + `#34d399` metin/ikon + `accessibilityState={{ selected: true }}`.

---

## 4. Bileşen Listesi ve Durumları

| Bileşen | Varyantlar | Durumlar | Dokunma / Erişilebilirlik |
| :--- | :--- | :--- | :--- |
| `Card` | `default` (`bgSurface`), `inner` (`bgSurface2`), `leader` (`emeraldBorder`), `ai` (`aiBorder`) | Statik / basılabilir (`Pressable`) | Basılabilirse `minHeight: 48` |
| `Badge` | `emerald`, `rose`, `ai`, `amber`, `neutral` | Statik | Metin ≥ `11px`, renk + sembol (`▲`/`▼`) |
| `PrimaryButton` | `ai` (`#3730a3`), `emeraldCta` (`#047857`), `buy` (`#10b981` + `#04130d`), `sell` (`#dc2626` + `#fff`), `outline` (`bgSurface2`) | `default`, `pressed` (`opacity: 0.85`), `disabled` (`opacity: 0.55`), `loading` (`ActivityIndicator` + metin) | `minHeight: 44` (onay butonunda `48`) |
| `FilterChip` | `unselected`, `selected` (`emeraldBg` + `emeraldBorder`) | `accessibilityState={{ selected }}` | `minHeight: 36` (dikey hitSlop `+4` ile `44pt`) |
| `SegmentedControl` | `AL / SAT`, `1G / 7G / 30G / Tümü` | Aktif segment zemin + kontrast değişimi | `minHeight: 40` (Al/Sat), `32` + hitSlop (dönem) |
| `Sparkline` | `positive` (`#34d399`), `negative` (`#f87171`) | `React.memo` ile sarılı saf `react-native-svg` `<Polyline />` | `accessibilityElementsHidden={true}` (değer metinde okunur) |
| `QuickTradeSheet` | `BUY`, `SELL` | `closed`, `open`, `submitting`, `error` | `Modal` + `KeyboardAvoidingView` + Kapat (`44×44`) + donanım geri tuşu |
| `ToastBanner` | `success` (`#0c221b` + `emeraldBorder`), `error` (`#2a0f14` + `roseBorder`) | 2.8 sn sonra otomatik kapanır | `accessibilityLiveRegion="polite"` |

---

## 5. Ekran Ekran Bileşen Hiyerarşisi

### 5.1. Arena (Sen vs YZ) — `app/(tabs)/index.tsx`
`ScrollView` (RefreshControl pull-to-refresh destekli), `padding: 12`:
1. **Sen vs YZ Düello Kartı (`DuelHeroCard`):**
   - Üst satır: `SEN VS YZ DÜELLO` (`label`) + Lider rozeti (`▲ LİDER: SEN` veya `▲ LİDER: YZ`).
   - 2 sütunlu grid (`gap: 8`): Sol **SEN** (`leader` vurgulu, `$11.482,40`, `▲ +%14,82`) · Sağ **YZ FONU** (`ai` vurgulu, `$11.195,10`, `▲ +%11,95`).
   - Alt şerit (`bgCanvas`): `Net Fark (Alpha)` ↔ `+$287,30 (+%2,87)`.
2. **Getiri Eğrisi Kartı (`DuelCurveCard`):**
   - Başlık + sağda 4'lü dönem seçici (`1G`, `7G`, `30G`, `Tümü`).
   - `react-native-gifted-charts` `<LineChart>` (`dataSet` ile 2 seri: Sen `#34d399` düz çizgi, YZ `#a78bfa` kesikli çizgi; `activatePointersOnLongPress`, `endSpacing: 16`).
   - Alt lejant: `— Sen`, `-- YZ` + sağda seçili dönemin net farkı (`7G Fark: +%2,87`).
3. **Hızlı Portföy Dağıtımı Kartı (`QuickAllocateCard`):**
   - 3 dikey tam genişlikli buton satırı (`minHeight: 48`): `Dengeli TR + Global`, `Agresif Kripto + Tech`, `Defansif Altın + Faiz` (sol ad + varlık dağılım özeti, sağ `UYGULA →`).
4. **YZ Karar Akışı Kartı (`AiDecisionFeedCard`):**
   - Üst satır: `YZ KARAR AKIŞI` + piyasa rejimi rozeti (`Rejim: Risk İştahı`).
   - Tam genişlik **`⚡ YZ Turunu Çalıştır`** butonu (`#3730a3`, `minHeight: 44`, çalışırken spinner + `YZ analiz yapıyor...`).
   - Karar kartları (`bgSurface2`, `1px` `border` — sol şerit yok): üstte aksiyon rozeti (`AL · BTCUSDT`, `TUT · XAU`, `AZALT · THYAO.IS`) + saat; altta 2–3 satırlık Türkçe gerekçe metni.

### 5.2. Portföy — `app/(tabs)/portfolio.tsx`
1. **3'lü KPI Şeridi:** `TOPLAM` (`$11.482`), `NAKİT` (`$2.140`), `NET K/Z` (`+$1.482`, renkli).
2. **Varlık Dağılımı Kartı:** Yatay segmentli `8pt` dağılım çubuğu + çok satırlı renkli lejant (`■ Kripto %28`, `■ Hisse %26`, `■ Altın %18`, `■ Nakit %19`, `■ Faiz %9`).
3. **Açık Pozisyonlar Kartı:** Her satır (`minHeight: 58`, basınca o varlıkla `QuickTradeSheet` açar): Sol sembol + varlık sınıfı rozeti + adet & ortalama maliyet; Sağ güncel değer (`tabular-nums`) + K/Z rozeti (`▲ +$234,65 (+%7,9)`).
4. **Son İşlemler Kartı:** Kompakt satırlar: `AL`/`SAT`/`FAİZ` rozeti + sembol ↔ tutar + saat.

### 5.3. Piyasalar — `app/(tabs)/markets.tsx`
- Üstte sabit arama alanı (`TextInput`, `minHeight: 44`, placeholder: `Sembol veya varlık ara (THYAO, BTC, AAPL)...`, temizle `×` butonu).
- Yatay kaydırılabilir (`ScrollView horizontal`) varlık sınıfı filtre çipleri: `Tümü`, `BIST`, `ABD`, `Kripto`, `Emtia`, `Fon` (sabit konumlu, seçili çip başa zıplamaz).
- `FlatList` (performans için `keyExtractor` + memoize satır):
  - Her satır (`minHeight: 58`, 3 bölge):
    - Sol (`flex: 1.35`): Sembol (`13px` bold mono) + sınıf etiketi (`11px`) + alt satırda tek satır kısaltılmış varlık adı (`numberOfLines={1}`).
    - Orta (`width: 62`): Memoize `<Sparkline />` (`62×24`).
    - Sağ (`flex: 1`, sağa hizalı): Canlı fiyat (`13px` bold mono) + değişim rozeti (`▲ +%2,41` / `▼ −%0,92`).
  - Satıra dokunulduğunda doğrudan o varlıkla `QuickTradeSheet` açılır.

### 5.4. Hızlı Al/Sat Alt Çekmecesi (`QuickTradeSheet`)
- Ekranın altından kayarak açılır (`Modal transparent animationType="slide"` + `KeyboardAvoidingView`), üstte `38×4` tutamaç.
- **Başlık:** Varlık sembolü (`16px` mono) + sınıf rozeti + canlı fiyat ve gün içi değişim + sağda `44×44` Kapat (`×`) butonu.
- **Yön Seçici:** 2'li `AL` / `SAT` bölümlü kontrol (`minHeight: 40`).
- **Tutar Girişi:** `bgCanvas` kutu içinde `24px` bold mono `TextInput` (`keyboardType="decimal-pad"`) + sağda `USD` etiketi.
- **Hızlı Tutar Butonları (5 sütun):** `$50`, `$100`, `$250`, `%50`, `Tümü` (`minHeight: 38`, `hitSlop: 4`).
- **Emir Özeti Kutusu (`bgSurface2`):**
  - `Kullanılabilir Nakit` (veya Sat modunda `Mevcut Pozisyon`)
  - `Tahmini Miktar` (canlı hesaplanan adet)
  - `Tahmini Komisyon (%0,10)` (canlı hesaplanan USD)
- **Sabit Alt Onay Butonu (`minHeight: 48`):**
  - Al modunda `#10b981` zemin + `#04130d` metin: `$100,00 ile BTCUSDT Al`
  - Sat modunda `#dc2626` zemin + `#ffffff` metin: `$100,00 ile BTCUSDT Sat`
  - Tutar `0` veya nakit/pozisyon yetersizse `disabled` + üstte tek satır kırmızı uyarı (`Yetersiz bakiye`).

### 5.5. Faiz Kasası — `app/(tabs)/vault.tsx`
1. **USD Faiz Kasası Kartı:** Başlık `USD FAİZ KASASI`, sağda `%4,75 / Yıl` (`emerald` rozet), büyük bakiye `$1.250,00`, alt satır `Günlük tahmini getiri: +$0,16`, altta 2 sütunlu `+ Yatır` (`emeraldBg`/`emeraldBright`, `minHeight: 44`) ve `− Çek` (`bgSurface2`, `minHeight: 44`) butonları.
2. **TRY Faiz Kasası Kartı:** Başlık `TRY FAİZ KASASI`, sağda `%46,50 / Yıl` (`amber` rozet), büyük bakiye `₺48.500`, alt satır `≈ $1.262,36 · Günlük: +₺61,78`, altta `+ Yatır` ve `− Çek` butonları.
3. **Yatır / Çek Tutar Çekmecesi (veya kart içi açılır satır):** Hızlı tutar çipleri (`$50`, `$100`, `$250`, `Tümü`) + onay butonu.
4. **Son Tahakkuklar Kartı:** Günlük bileşik faiz ve aktarım geçmişi satırları.

---

## 6. Sistem Durumları (Yükleniyor, Boş, Hata, WS Koptu)

| Durum | Görsel Davranış | Metin / Eylem |
| :--- | :--- | :--- |
| **İlk Yükleme (Skeleton)** | Ekran yapısını taklit eden koyu arduvaz (`#0f1622` ↔ `#182336`) nabızlı iskelet kutuları (Arena'da 4 blok, Piyasalar'da 6 satır iskeleti). | Tam ekran boş spinner yerine içerik düzeni korunur. |
| **Arka Plan Yenileme** | Eski veri ekranda kalır; yalnızca `RefreshControl` göstergesi döner. | Kullanıcı okuma bağlamını kaybetmez. |
| **Boş Durum (Arama/Filtre)** | Piyasa listesi içinde ortalanmış sade kutu (`paddingVertical: 28`). | `Aramanızla eşleşen varlık bulunamadı.` + `Filtreyi Temizle` (`minHeight: 44`). |
| **Boş Durum (Pozisyon/İşlem Yok)** | Portföy kartında tek sade blok. | `Henüz açık pozisyonunuz yok.` + `Piyasalara Git` düğmesi. |
| **API / Ağ Hatası** | `roseBg` + `roseBorder` çerçeveli uyarı kutusu (`role="alert"`). | Türkçe kısa neden (örn. `Sunucuya ulaşılamadı.`) + `Tekrar Dene` (`minHeight: 44`). |
| **WS Koptu → 5sn REST Yedek** *(Kritik: `MAX_WS_CONNECTIONS = 20`)* | Üst başlığın hemen altında tam genişlik `amberBg` + `amberBorder` bant; sağ üst rozet `● REST 5s` olur. | `WS sınırı doldu — 5sn REST yedek aktif` + sağda `Yeniden Dene` düğmesi. Uygulama arka plana geçince soket sessizce kapatılır, öne gelince otomatik bağlanır. |

---

## 7. Erişilebilirlik Kontrol Listesi (WCAG 2.2 AA)

- Tüm metin/zemin çiftleri ≥ `4.5:1` (büyük/kalın ≥ `3:1`) kontrast sağlar (`#047857` / `#fff`, `#3730a3` / `#fff`, `#f1f5f9` / `#080d14`).
- Tüm işlevsel metinler ≥ `11px`; dinamik yazı ölçeklemesi (`allowFontScaling`) ana metinlerde açık kalır, alt sekme çubuğunda taşmayı önlemek için `maxFontSizeMultiplier={1.25}` verilir.
- Her sekme, filtre çipi ve buton `accessibilityRole` (`tab`, `button`, `switch`), `accessibilityLabel` (ör. `"THYAO.IS, Türk Hava Yolları, 314,50 TL, yüzde 2,41 artış, işlem yapmak için dokunun"`) ve `accessibilityState` taşır.
- Alt çekmece açıldığında `accessibilityViewIsModal={true}` kullanılır; kapatma düğmesi her zaman görünürdür (`44×44pt`).

---

## 8. `kod-yazici` İçin Uygulama Notları

1. **Dosya Yapısı:**
   - `mobile/src/theme/tokens.ts` — Bölüm 2'deki tüm renk, boşluk, yarıçap, tipografi ve `numericStyle` sabitleri.
   - `mobile/src/components/` — `AppHeader.tsx`, `WsFallbackBanner.tsx`, `Sparkline.tsx` (saf SVG + `React.memo`), `QuickTradeSheet.tsx`, `SkeletonBlock.tsx`, `ToastBanner.tsx`.
   - `mobile/app/(tabs)/_layout.tsx` — 5'li alt sekme düzeni (`Arena`, `Portföy`, ortada `Al/Sat` modal tetikleyicisi, `Piyasalar`, `Faiz`).
2. **Performans Disiplini:**
   - `/ws/market` 1sn tick güncellemelerinde yalnızca değişen fiyat satırı/değeri yeniden çizilsin (Zustand seçici: `useMarketStore(s => s.prices[symbol])`).
   - `FlatList` satırlarında inline fonksiyon/stil nesnesi üretmekten kaçının; `StyleSheet.create` kullanın.
3. **Web ve Backend'e Dokunma Yok:**
   - Mevcut REST uçları (`/api/duel/overview`, `/api/duel/equity-curve`, `/api/market/snapshot`, spot/faiz/portföy uçları) ve `/ws/market` doğrudan tüketilir; `backend/` ve `frontend/` değiştirilmez.

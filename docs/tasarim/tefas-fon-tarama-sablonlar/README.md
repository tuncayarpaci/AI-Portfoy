# TEFAS Fon Tarama (Tüm Fonlar) — Tasarım Şablonları

Bu klasör, `AI-Portfoy` (`QuantPaperTerminal`) projesinde `🌐 Piyasalar` sekmesi altına eklenecek **`📊 TEFAS Fon Tarama`** alt-sekmesi için hazırlanmış 3 etkileşimli statik HTML tasarım şablonunu içerir.

## Dosyalar
- [`index.html`](./index.html) — 3 seçeneğin yan yana karşılaştırma ve giriş sayfası
- [`a-terminal-tablo.html`](./a-terminal-tablo.html) — **Seçenek A:** Kompakt Bloomberg / Terminal Tablosu
- [`b-kategorik-ozet.html`](./b-kategorik-ozet.html) — **Seçenek B:** Kategorik Özet + Akıllı Tablo *(Önerilen)*
- [`c-donem-karsilastirma.html`](./c-donem-karsilastirma.html) — **Seçenek C:** Dönem Odaklı Karşılaştırma Görünümü

Her şablon tek başına tarayıcıda açılabilir; üst kontrol çubuğundan **Masaüstü (1440px) ↔ Mobil (390px)** geçişi ve **Normal / Yükleniyor / Boş / Gecikmeli (Stale)** durum simülasyonları yapılabilir.

---

## Seçeneklerin Değerlendirmesi

### Seçenek A — Kompakt Bloomberg / Terminal Tablosu
- **Fikir:** Maksimum veri yoğunluğu. Üstte tek satır arama/filtre çubuğu, altında sol fon sütunu sabit (`position: sticky; left: 0`) ve tüm dönem getirileri (`1A, 3A, 6A, YBB, 1Y, 3Y, 5Y`), risk ve fon büyüklüğü yan yana dizili kompakt tablo.
- **Güçlü Yanı:** Aynı anda en fazla fonu ve 7 dönemin tamamını tek bakışta karşılaştırma imkânı verir; kod/filtre bilen ileri düzey kullanıcılar için en hızlı akıştır.
- **Zayıf Yanı:** İlk kez giren kullanıcıya hangi kategorinin öne çıktığını göstermez. Mobilde 390 px genişlikte yatay tablo kaydırma gerektirir.
- **Kime Uygun:** Sürekli fon tarayan, Excel/Bloomberg alışkanlığı olan masaüstü ağırlıklı kullanıcılar.

### Seçenek B — Kategorik Özet + Akıllı Tablo *(★ Önerilen)*
- **Fikir:** Üstte 4 etkileşimli kategori özet kartı (Hisse Senedi, Altın/Maden, Para Piyasası, Fon Sepeti — her birinde lider fon ve 1Y getiri; tıklanınca altındaki listeyi anında filtreler), altında hızlı tip çipleri ve masaüstünde okunaklı tablo; **mobilde 2 sütunlu kompakt fon kartları**.
- **Güçlü Yanı:**
  - Mevcut `SpotMarketTab` içindeki `movers-strip` + `panel-card` + `filter-chips` görsel diliyle en doğal bütünleşmeyi sağlar.
  - "Görselleştirme = Filtre" yaklaşımıyla 1.427 fon arasında sıfır arama yapmadan tek tıkla kategori keşfi sunar.
  - Mobilde yatay kaydırma zahmeti olmadan 2 sütunlu kartlarda hem seçili dönemi hem 1A/3A/YBB özetini ve Al/İnceleme aksiyonunu başparmakla rahatça sunar.
- **Zayıf Yanı:** Masaüstünde üstteki kategori şeridi yaklaşık ~85 px dikey alan kaplar (istenirse daraltılabilir).
- **Kime Uygun:** Hem masaüstünde detaylı analiz hem telefonda hızlı keşif/sanal alım yapan genel AI-Portfoy kullanıcıları.

### Seçenek C — Dönem Odaklı Karşılaştırma Görünümü
- **Fikir:** Üstte belirgin bir **Ana Karşılaştırma Dönemi** seçicisi (`1A | 3A | 6A | YBB | 1Y | 3Y | 5Y`). Seçili dönem her satırda orantılı performans çubuğu (bar) ve sıralama numarasıyla vurgulanır; kalan 6 dönem sağda kompakt matris kutucukları olarak gösterilir.
- **Güçlü Yanı:** Belirli bir vadedeki (örn. son 3 ay veya 1 yıl) getiri farkını gözle anında algılatır; yeni fonlarda (`3Y`/`5Y` verisi `null`) kesik çerçeveli "veri yok" göstergesi çok nettir. Mobilde tek sütunlu kartlara pürüzsüz dönüşür.
- **Zayıf Yanı:** Aynı anda iki farklı sütunu dikey hizada kıyaslamak klasik tablodan biraz daha yavaştır; mevcut `index.css` üzerine yeni bar/kart bileşeni yazmayı gerektirir.
- **Kime Uygun:** Görsel kıyaslamayı ve modern fintech/screener deneyimini seven, tek bir yatırım vadesine odaklanan kullanıcılar.

---

## Önerimiz: **Seçenek B (Kategorik Özet + Akıllı Tablo)**

**Gerekçe:**
1. **Mevcut Tasarım Diline En Yüksek Uyum:** `AI-Portfoy`'un `SpotMarketTab` ekranında zaten üstte özet/hareketli şeridi (`movers-strip`) ve altında `panel-card` tablosu vardır. Seçenek B bu mimariyi bozmadan genişletir.
2. **En İyi Masaüstü + Mobil Dengesi:** Masaüstünde tüm 7 dönemi (`1A..5Y`) klasik tablo verimliliğiyle sunarken, mobilde 390 px ekranda yatay tablo kaydırma yorgunluğu yerine 2 sütunlu kompakt kartlarla yüksek kullanılabilirlik sağlar.
3. **1.427 Fonluk Katalogda Keşif Kolaylığı:** Kullanıcı fon kodu bilmese bile üstteki kategori liderlerine tek dokunuşla odaklanabilir; `EMK` fonlarının "Sadece İnceleme" durumu hem tabloda hem kartta açıkça ayrışır.

*(Not: İstenirse Seçenek B'nin masaüstü tablosuna Seçenek A'daki `sticky` ilk sütun davranışı kolayca eklenebilir.)*

---

## Esinlenilen Kaynaklar
- AI-Portfoy mevcut tasarım sistemi (`frontend/src/index.css`, `frontend/src/components/SpotMarketTab.tsx`)
- Finansal ETF / Fon Tarama (Screener) UX kalıpları: sabit ilk sütun + yatay kaydırma, `tabular-nums` sağa hizalı sayısal sütunlar, işaretli (`+`/`-`) renk erişilebilirliği, kademeli açılım (Ramotion, Setproduct, Orbix Studio, WCAG 2.2)

# AI-PortFöy Mobil (React Native / Expo) — UI/UX Şablon Seçenekleri

Tarih: 2026-12-07
Kapsam: `C:\Projects\QuantPaperTerminal\mobile` çekirdek MVP (Arena, Piyasalar, Hızlı Al/Sat Alt Çekmecesi, Portföy, Faiz Kasası).

Tüm seçenekler tek başına tarayıcıda açılabilen, etkileşimli (alt sekme geçişleri, zaman aralığı grafiği, piyasa arama/filtreleme, YZ turu çalıştırma, Hızlı Al/Sat alt çekmecesi ve Canlı / Yükleniyor / WS Koptu durum önizlemeli) statik HTML dosyalarıdır.

- **Yan yana karşılaştırma:** [`mobil-karsilastirma.html`](./mobil-karsilastirma.html)
- **Seçenek A:** [`mobil-secenek-a.html`](./mobil-secenek-a.html)
- **Seçenek B:** [`mobil-secenek-b.html`](./mobil-secenek-b.html)
- **Seçenek C:** [`mobil-secenek-c.html`](./mobil-secenek-c.html)

---

## Seçenekler

### Seçenek A — Koyu Terminal Pro *(Önerilen)*
- **Fikir:** Mevcut web uygulaması (`portfoy.appcook.store`) koyu quant terminal dilini (`#080d14` / `#0f1622` / `#10b981` / `#8b5cf6`) mobil başparmak ergonomisine uyarlar. Keskin 1px kenarlıklar, yüksek kontrast, `tabular-nums` monospace sayılar ve 5'li sabit alt gezinme (ortada Hızlı Al/Sat).
- **Güçlü yanları:**
  - Web'den mobile geçen kullanıcıda sıfır alışma maliyeti (tam marka sürekliliği).
  - Yüksek bilgi yoğunluğu sayesinde Piyasalar ve Portföy ekranlarında daha az kaydırma.
  - Saf React Native `StyleSheet` ile ek blur/gölge maliyeti olmadan Android ve iOS'ta 60fps tutarlı görünüm.
- **Zayıf yanları:** Gündüz dış mekân güneş altında aydınlık temaya göre biraz daha sert kalabilir (2. fazda isteğe bağlı açık tema eklenebilir).
- **Kime uygun:** Aktif piyasa ve Sen vs YZ takibi yapan, hız ve net veri isteyen kullanıcılar.
- **Esinlenilen kaynaklar:** TradingView Mobil, Hyperliquid, mevcut QuantPaperTerminal web arayüzü.

### Seçenek B — Aydınlık Modern Fintech
- **Fikir:** Kırık beyaz zemin (`#f4f6fa`), saf beyaz yuvarlak kartlar, geniş nefes alanı, Arena'da yatay kaydırılabilir portföy şablonları, 4'lü Material 3 hap (pill) alt çubuk ve sağ altta yüzen "Hızlı Al / Sat" düğmesi (FAB).
- **Güçlü yanları:**
  - Gün ışığında çok yüksek okunabilirlik; yeni başlayan yatırımcılar için samimi ve erişilebilir his.
  - 4 sekmeli alt çubuk çok sade; başparmak hizasındaki FAB her ekranda hızlı işlem açar.
- **Zayıf yanları:** Mevcut koyu web terminalinden görsel olarak kopar; aynı ekranda daha az varlık/metrik sığar.
- **Kime uygun:** Günlük sade yatırım uygulaması (Midas, Revolut) alışkanlığı olan kullanıcılar.
- **Esinlenilen kaynaklar:** Midas, Revolut, Robinhood Light, Material 3 Navigation Bar.

### Seçenek C — Gece Zümrüt & Kart Odaklı Arena
- **Fikir:** Derin lacivert-gece zemin (`#060b18`), cam/yükseltilmiş kart katmanları, Arena'da ortada `VS` madalyonlu ve çekişme çubuklu (tug-of-war) düello kartı, 3'lü bento şablon ızgarası ve yüzen ada (floating dock) alt çubuğu.
- **Güçlü yanları:**
  - "Sen vs YZ" fikrini ilk saniyede en güçlü ve akılda kalıcı biçimde sahneler.
  - Modern, enerjik ve farklılaşan ürün kimliği.
- **Zayıf yanları:** Cam (`blur`) ve yüzen ada çubuğu alt içerik boşluğu/Android performansı açısından ekstra özen gerektirir; yoğun tablo/piyasa taramasında A kadar keskin değildir.
- **Kime uygun:** Yarışma/düello heyecanını ve modern kart estetiğini öne çıkarmak isteyen kullanıcılar.
- **Esinlenilen kaynaklar:** CoinGecko / Phantom koyu kart estetiği, modern bento fintech panoları.

---

## Önerim

**Seçenek A — Koyu Terminal Pro** öneriyorum.

**Gerekçe:**
1. Mevcut `https://portfoy.appcook.store` web uygulaması ile birebir renk ve tipografi sürekliliği sağlar.
2. Araştırma raporunda (`docs/arastirma/ai-portfoy-mobil.md`) kararlaştırılan **saf `StyleSheet` + tipli tema token'ları** yaklaşımıyla en temiz, en öngörülebilir ve düşük bakım maliyetli uygulamayı verir.
3. İstenirse Seçenek C'deki **VS Düello çekişme çubuğu** küçük bir melez dokunuş olarak Seçenek A'nın Arena üst kartına eklenebilir.

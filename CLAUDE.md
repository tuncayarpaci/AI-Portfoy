# QuantPaperTerminal — Proje Kuralları

Hibrit Çoklu Varlık Sanal Portföy & Quant Terminali (Kripto 15dk dijital opsiyon motoru + Altın + ABD/BIST hisseleri + USD/TRY Faiz Kasası + Walk-Forward REA Backtest). Yalnızca sanal/simülasyon amaçlıdır; gerçek borsa API anahtarı veya gerçek para işlemi yoktur.

Referans belgeler:
- Araştırma: `docs/arastirma/quant-paper-terminal.md`
- Yazılım Tasarımı: `docs/sistem/YAZILIM_TASARIMI.md`

---

## Mimari Kurallar

1. **Tek Konteyner Mimarisi:**
   - Multi-stage `Dockerfile`: Stage 1 (`node:20-alpine`) React+Vite ön yüzünü `frontend/dist` olarak derler; Stage 2 (`python:3.12-slim`) FastAPI arka ucunu kurar ve `dist/` çıktısını `/app/static` dizinine kopyalar.
   - Prodüksiyonda SPA dosyaları FastAPI üzerinden sunulur; ayrı Nginx konteyneri eklenmez.
   - Konteyner `appuser` (non-root) ile çalışır; veritabanı `/app/data` named volume (`quant_data`) içinde tutulur.

2. **`uvicorn --workers 1` Zorunluluğu:**
   - Uygulama **mutlaka tek worker** (`--workers 1`) ile çalıştırılmalıdır.
   - Nedeni: Canlı Binance Combined WebSocket bağlantısı ve `MarketStore` ring-buffer'ları süreç içi (in-memory) tutulur; çoklu worker durumu parçalar, Binance bağlantı limitini zorlar ve bellek tüketimini çarpar.

3. **Bellek Kısıtı ve Paket Disiplini (`mem_limit: 384m`):**
   - `docker-compose.yml` üzerinde servis `mem_limit: 384m` ve `cpus: 1.0` ile sınırlandırılmıştır.
   - `pandas`, `scipy`, `numpy`, `numba` gibi ağır kütüphaneler **eklenmez**. Nicel hesaplamalar saf Python (`math.erf`, `collections.deque`), JSON işleme `orjson`, Yahoo veri çekimi `curl_cffi`, veritabanı `aiosqlite` ile yapılır.
   - Hedef çalışma belleği: `< 250 MB` RSS (beklenen ~100–140 MB).

4. **SQLite WAL ve Yedekleme:**
   - Veritabanı yolu: `DATABASE_PATH=/app/data/quant_terminal.db` (named volume üzerinde).
   - Açılışta `PRAGMA journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=10000`, `cache_size=-8000`, `foreign_keys=ON` uygulanır.
   - Canlı yedekleme doğrudan dosya kopyalamasıyla değil `VACUUM INTO` ile atomik alınır.

---

## Yerel Çalıştırma

### Docker Compose ile (WSL Docker)
```bash
# Yapılandırmayı doğrula
docker compose config

# Derle ve ayağa kaldır
docker compose up --build -d

# Sağlık ve bellek kontrolü
curl http://localhost:8000/api/health
docker stats --no-stream quant-paper-terminal-quant-terminal-1
```

### Geliştirme Modu (Backend + Frontend Ayrı)
Backend (`backend/`):
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# WSL/Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --workers 1
```

Frontend (`frontend/`):
```bash
cd frontend
npm ci
npm run dev
```

---

## Test ve Doğrulama Komutları

Backend:
```bash
cd backend
pytest -v
ruff check app tests
```

Frontend:
```bash
cd frontend
npm test -- --run
npm run build
```

Altyapı duman testi:
```bash
docker compose config
docker compose up --build -d
curl -f http://localhost:8000/api/health
```

---

## Yayın (Hostinger VPS)

- Hedef sunucu: Hostinger VPS (`2.24.62.11`), ortak Caddy platformu (`/opt/platform`) arkasında çalışır.
- Compose proje adı: `quant-paper-terminal` (diğer AppCook projeleriyle çakışmaz).
- Yayın öncesi daima `origin/main` çekilir; ardından `docker compose up -d --build`.
- Yalnızca Caddy üzerinden uygulamanın HTTP/WS portu (`8000`, host'ta `127.0.0.1:<PORT>:8000` önerilir) dışarı çıkar; veritabanı dosyası dışa açılmaz.
- Yayın sonrası kontroller:
  1. `GET /api/health` → `200 OK` ve `db.journal_mode == "wal"`.
  2. `docker stats --no-stream` → bellek kullanımının `384m` limitinin güvenli altında (`< 250 MB`) olması.
  3. `docker compose logs --tail=50 quant-terminal` → hata/OOM olmaması.
- Geri alma: `git checkout <onceki_commit>` + `docker compose up -d --build`. (Şema değişikliği içeren sürümlerde geri alma öncesi `/app/data/quant_terminal.db` için `VACUUM INTO` yedeği alınmalıdır.)

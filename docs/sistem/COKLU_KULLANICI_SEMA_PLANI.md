# Çoklu Kullanıcı & Google Auth Veritabanı Şema ve Migration Planı

**Proje:** AI-PortFöy (`QuantPaperTerminal`)  
**Veritabanı:** SQLite 3 (WAL modu, `aiosqlite`, tek worker `--workers 1`, `mem_limit: 384m`)  
**Migration Aracı:** Yerleşik SQL runner (`backend/app/db/database.py:118-150`, `schema_migrations` tablosu)  
**Hedef Migration:** `backend/app/db/migrations/007_users_and_multiuser.sql`  
**Hedef Dal:** `feat/google-auth-multiuser`

---

## Özet

- **Genel Durum:** Mevcut şema 6 migration dosyasından (`001`–`006`) oluşmakta ve tek kullanıcılı düello (`USER` / `AI`) mimarisine göre tasarlanmıştır. `portfolios.id` üzerinde `CHECK (id IN ('USER', 'AI'))` kısıtı (`002_ai_duel.sql:7`) ve `portfolio_settings.id` üzerinde `CHECK (id = 1)` singleton kısıtı (`001_initial_schema.sql:10`) bulunmaktadır.
- **Yayına Engel / Riskler:**
  1. **Otomatik Yedekleme Eksik:** Depoda (`docker-compose.yml`) zamanlanmış bir SQLite yedekleme mekanizması veya geri yükleme tatbikatı bulunmamaktadır. Yayın öncesi canlı veritabanından `VACUUM INTO` ile atomik yedek alınması zorunludur.
  2. **Kısmi Benzersiz İndeks Çakışması (Kritik):** `option_positions` tablosundaki `uq_option_positions_auto_window` indeksi (`001_initial_schema.sql:51-53`) yalnızca `(symbol, window_end_ms)` sütunları üzerindedir. Çoklu kullanıcıda iki farklı kullanıcı aynı 15 dk pencerede otomatik opsiyon açarsa `UNIQUE constraint failed` hatası oluşur. `007` içinde `(portfolio_id, symbol, window_end_ms)` olarak yeniden kurulmalıdır.
  3. **Büyük Harf (`.upper()`) Uyumluluğu (Yüksek):** `database.py:242,277,302` ve `interest.py:33,90,148,237,265` tüm `portfolio_id` değerlerini `.upper()` ile normalleştirmektedir. Bu nedenle yeni kullanıcı portföy kimlikleri küçük `u` (`u2:USER`) yerine **büyük `U` (`U2:USER`, `U2:AI`)** formatında olmalıdır.
  4. **Sıfır Veri Kaybı Garantisi:** Yönetici (`user_id = 1`, `tuncay.arpaci@gmail.com`) için mevcut `'USER'` ve `'AI'` portföy kimlikleri korunur. Böylece 7 alt tablodaki (`spot_positions`, `option_positions`, `interest_accounts`, `interest_ledger`, `trades`, `equity_snapshots`, `ai_decision_logs`) hiçbir mevcut satır güncellenmeden %100 sıfır veri kaybı ile yeni şemaya geçilir.

---

## 1. Veri Modeli (Mermaid ER Diyagramı)

```mermaid
erDiagram
    users ||--|| portfolio_settings : "sahip (1:1)"
    users ||--o{ portfolios : "sahip (USER + AI)"
    users ||--o{ price_alerts : "sahip"
    users ||--o{ backtest_runs : "sahip"
    users ||--o{ used_tokens : "onay tokenleri"
    users ||--o{ users : "approved_by"

    portfolios ||--o{ spot_positions : "portfolio_id"
    portfolios ||--o{ option_positions : "portfolio_id"
    portfolios ||--o{ interest_accounts : "portfolio_id"
    portfolios ||--o{ trades : "portfolio_id"
    portfolios ||--o{ equity_snapshots : "portfolio_id"
    portfolios ||--o{ ai_decision_logs : "portfolio_id"

    interest_accounts ||--o{ interest_ledger : "(portfolio_id, currency)"

    users {
        INTEGER id PK
        TEXT google_sub UK "NULL olabilir (seed)"
        TEXT email UK "COLLATE NOCASE"
        TEXT name
        TEXT avatar_url
        TEXT role "admin | user"
        TEXT status "pending | active | rejected"
        TEXT created_at
        TEXT approved_at
        INTEGER approved_by FK
        TEXT last_login_at
    }

    used_tokens {
        TEXT token_hash PK "SHA-256 hex"
        TEXT purpose "approval"
        INTEGER user_id FK
        TEXT used_at
        TEXT expires_at
    }

    portfolios {
        TEXT id PK "USER | AI | U{N}:USER | U{N}:AI"
        INTEGER user_id FK "NOT NULL DEFAULT 1"
        TEXT slot "USER | AI"
        TEXT display_name
        REAL initial_balance_usd
        REAL cash_usd
        INTEGER ai_enabled
        TEXT ai_risk_profile
        INTEGER ai_schedule_minutes
        TEXT ai_last_run_at
        TEXT created_at
        TEXT updated_at
    }

    portfolio_settings {
        INTEGER user_id PK "FK -> users(id)"
        REAL initial_balance_usd
        REAL cash_usd
        REAL spot_fee_pct
        INTEGER auto_trade_enabled
        INTEGER max_open_positions
        REAL max_window_risk_usd
        REAL kelly_fraction
        REAL tp_pct
        REAL sl_pct
        REAL min_edge_bps
        REAL max_spread_pct
        REAL default_trade_usd
        TEXT updated_at
    }

    price_alerts {
        INTEGER id PK
        INTEGER user_id FK "NOT NULL DEFAULT 1"
        TEXT symbol
        TEXT condition
        REAL target_value
        TEXT status
        TEXT triggered_at
        REAL triggered_price
        TEXT note
        TEXT created_at
    }

    backtest_runs {
        INTEGER id PK
        INTEGER user_id FK "NOT NULL DEFAULT 1"
        TEXT symbol
        TEXT interval
        INTEGER days
        REAL initial_balance_usd
        REAL min_edge_bps
        REAL kelly_fraction
        INTEGER candles_used
        TEXT metrics_json
        TEXT equity_curve_json
        TEXT created_at
    }
```

---

## 2. Tablo Sınıflandırması: Kullanıcıya Özel vs Sistem Geneli

| Tablo | Kapsam | İzolasyon Anahtarı | Gerekçe |
|---|---|---|---|
| `users` | Auth / Sistem | `id` (PK) | Kullanıcı kimliği, rol ve onay durumu. |
| `used_tokens` | Auth / Sistem | `token_hash` (PK) | HMAC imzalı tek kullanımlık e-posta onay/ret token'larının tekrar kullanımını engeller (AppCook standardı, bkz. `AI-RepoRadar/app/auth/approval.py`). |
| `portfolios` | **Kullanıcıya Özel** | `id` (PK) + `UNIQUE(user_id, slot)` | Her kullanıcının 1 `USER` + 1 `AI` portföyü bulunur. |
| `portfolio_settings` | **Kullanıcıya Özel** | `user_id` (PK) | Her kullanıcının kendi opsiyon/risk parametreleri (`kelly_fraction`, `tp_pct`, `sl_pct`, `auto_trade_enabled` vb.) vardır. |
| `spot_positions` | **Kullanıcıya Özel** | `portfolio_id` → `portfolios(id)` | Zaten `portfolio_id` FK'si ile izole; ek `user_id` sütunu çift gerçek kaynağı yaratacağından eklenmez. |
| `option_positions` | **Kullanıcıya Özel** | `portfolio_id` → `portfolios(id)` | Zaten `portfolio_id` FK'si ile izole; ancak kısmi unique indeks güncellenmelidir. |
| `interest_accounts` | **Kullanıcıya Özel** | `(portfolio_id, currency)` (PK) | Zaten `portfolio_id` FK'si ile izole; her kullanıcının USER ve AI portföyüne USD/TRY kasaları açılır. |
| `interest_ledger` | **Kullanıcıya Özel** | `(portfolio_id, currency)` FK | `interest_accounts` üzerinden `portfolio_id` ile izole. |
| `trades` | **Kullanıcıya Özel** | `portfolio_id` → `portfolios(id)` | Zaten `portfolio_id` FK'si ile izole. |
| `equity_snapshots` | **Kullanıcıya Özel** | `portfolio_id` → `portfolios(id)` | Zaten `UNIQUE(portfolio_id, ts_ms)` ile izole. |
| `ai_decision_logs` | **Kullanıcıya Özel** | `portfolio_id` → `portfolios(id)` | Not: Gerçek tablo adı `ai_decision_logs` (`004_llm_settings.sql:21`). Her kullanıcının kendi AI portföy kararları tutulur. |
| `price_alerts` | **Kullanıcıya Özel** | `user_id` (FK) | `portfolio_id` sütunu yoktur; kullanıcıya özel fiyat/sinyal alarmları için `user_id` eklenir. |
| `backtest_runs` | **Kullanıcıya Özel** | `user_id` (FK) | `portfolio_id` sütunu yoktur; kullanıcının çalıştırdığı geçmiş backtest sonuçları kendi ekranında görünür. |
| `ai_llm_settings` | **Sistem Geneli (Ortak)** | `id = 1` (singleton) | Gerçek tablo adı `ai_llm_settings` (`004_llm_settings.sql:8`). Fernet ile şifreli LLM API anahtarı ve sağlayıcı/model seçimi yalnızca yönetici tarafından merkezi yönetilir. |
| `watchlist_symbols` | **Sistem Geneli (Ortak)** | `symbol` (PK) | Tek worker + `384m` bellek sınırı altında Yahoo/Binance/TEFAS fiyat önbelleğini (`last_price`, `prev_close`) taşır. Kullanıcı bazlı çoğaltılması dış API rate-limit'lerini ve belleği şişirir. |
| `fundamentals_cache` | **Sistem Geneli (Ortak)** | `symbol` (PK) | F/K, PD/DD, ROE, piyasa değeri gibi halka açık piyasa verileridir; kullanıcıdan bağımsızdır. |
| `kap_disclosures_cache` | **Sistem Geneli (Ortak)** | `id` (PK), `symbol` | BIST KAP bildirimleri tüm kullanıcılar için ortaktır. |
| `macro_cache` | **Sistem Geneli (Ortak)** | `key` (PK) | TCMB faizi, enflasyon, kur vb. makro göstergeler sistem genelidir. |
| `schema_migrations` | **Sistem Tablosu** | `version` (PK) | Uygulanan migration kayıtları. |

---

## 3. Kritik Tasarım Kararları

### 3.1. `portfolios.id` Formatı ve Sıfır Veri Kayıplı Geçiş

Mevcut veritabanında 7 tablo `portfolio_id` değerini `'USER'` veya `'AI'` olarak tutmaktadır. İki seçenek değerlendirildi:

- **Seçenek 1 (ÖNERİLEN — Mevcut Yönetici ID'lerini Koru + Yeni Kullanıcılarda `U{user_id}:{SLOT}`):**
  - `user_id = 1` (yönetici): `id = 'USER'` (`slot = 'USER'`) ve `id = 'AI'` (`slot = 'AI'`).
  - `user_id >= 2` (yeni kullanıcılar): `id = 'U2:USER'`, `'U2:AI'`, `'U3:USER'`, `'U3:AI'`, ...
  - **Neden bu seçenek?**
    1. **0 satır rewrite:** `spot_positions`, `option_positions`, `interest_accounts`, `interest_ledger`, `trades`, `equity_snapshots`, `ai_decision_logs` tablolarındaki mevcut hiçbir kayda dokunulmaz.
    2. **`.upper()` uyumu:** Mevcut kod (`database.py:242`, `interest.py:33`) her yerde `portfolio_id.upper()` çağırır. Büyük `U` (`U2:USER`) kullanıldığı için `.upper()` kimliği bozmaz.
    3. **Mevcut servislerle tam uyum:** Tüm servisler (`summary.py`, `interest.py`, `spot.py`, `ai/manager.py`) zaten `WHERE portfolio_id = ?` şeklinde çalışır. API katmanı giriş yapan kullanıcıdan `portfolio_id = portfolio_id_for(user.id, slot)` ürettiği anda 7 tablonun tamamında otomatik veri izolasyonu sağlanır.
    4. **Geriye dönük test uyumu:** Varsayılan `portfolio_id="USER"` / `"AI"` kullanan mevcut birim testleri kırılmaz.
  - **Uygulama yardımcı fonksiyonu (`kod-yazici` için):**
    ```python
    def portfolio_id_for(user_id: int, slot: str = "USER") -> str:
        s = slot.upper()
        if s not in ("USER", "AI"):
            raise ValueError(f"Geçersiz portföy slotu: {slot}")
        return s if user_id == 1 else f"U{user_id}:{s}"
    ```
  - **Silme davranışı (ON DELETE):** `portfolios.user_id` üzerinde `ON DELETE RESTRICT` önerilir; kullanıcı silme yerine `status = 'rejected'` ile pasifleştirme yapılır, böylece yanlışlıkla finansal geçmişin kaskad silinmesi önlenir.

### 3.2. Onay Token Stratejisi: `used_tokens` (AppCook Standardı)

`AI-RepoRadar` referans uygulamasında (`C:\Projects\AI-RepoRadar\app\auth\approval.py`) kullanılan **HMAC-SHA256 imzalı token (14 gün TTL) + `used_tokens` replay koruma tablosu** önerilir:
- Ham token veritabanında saklanmaz, yalnızca SHA-256 hex özeti (`token_hash`) saklanır.
- E-posta gönderiminde DB yazma gerekmez; token yalnızca tıklandığında `BEGIN IMMEDIATE` içinde `INSERT INTO used_tokens` ile atomik olarak tüketilir (`PRIMARY KEY` çakışması paralel çift tıklamayı engeller).
- Süresi dolmuş kayıtlar periyodik olarak `DELETE FROM used_tokens WHERE expires_at < ?` ile temizlenir.

### 3.3. `portfolio_settings` Geçişi

Mevcut `portfolio_settings` tablosunda `id INTEGER PRIMARY KEY CHECK (id = 1)` kısıtı vardır (`001_initial_schema.sql:10`). Tablo yeniden kurularak birincil anahtar `user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE` yapılır; mevcut `id = 1` satırı doğrudan `user_id = 1` olarak aktarılır.

> **Uygulama Notu (`kod-yazici` için):**
> - `database.py:263-267, 294-298, 308-312` ve `portfolio.py:75`, `options.py:46`, `duel.py:140`, `summary.py:616` içindeki `WHERE id = 1` sorguları `WHERE user_id = ?` olarak güncellenmelidir.
> - `engine.py:94,103,374` ve `market.py:40` içindeki `option_positions` sorgularına `AND portfolio_id = ?` filtresi eklenmelidir (aksi hâlde bir kullanıcının açık opsiyonları diğerinin `max_open_positions` limitini tüketir).
> - `ai/manager.py:299-300,356-359,665-677` içindeki sabit `'AI'` / `'USER'` string'leri `portfolio_id_for(user_id, ...)` ile parametreleştirilmelidir.

---

## 4. Migration Planı: `007_users_and_multiuser.sql`

> **SQLite Güvenlik Uyarısı:** `database.py:138` dosyayı `executescript()` ile çalıştırır. `PRAGMA foreign_keys = OFF;` mutlaka `BEGIN IMMEDIATE;` **öncesinde** yer almalıdır. Mevcut tablolar yeniden kurulurken asla `ALTER TABLE <tablo> RENAME TO <tablo>_old` yapılmamalıdır (SQLite 3.26+ varsayılan `legacy_alter_table = OFF` modunda tüm alt tabloların FK referanslarını `_old` adına çevirip bozar). Bunun yerine `002`–`004`'teki güvenli kalıp (`CREATE *_v7` → `INSERT SELECT` → `DROP eski` → `ALTER *_v7 RENAME TO eski`) uygulanmalıdır.

### Önerilen SQL (`backend/app/db/migrations/007_users_and_multiuser.sql`)

```sql
-- QuantPaperTerminal / AI-Portfoy Migration v7: Google Auth & Multi-User Portfolios

PRAGMA foreign_keys = OFF;

BEGIN IMMEDIATE;

-- 1. Users table (AppCook Google OAuth + Admin Approval standard)
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    google_sub      TEXT UNIQUE,
    email           TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name            TEXT NOT NULL DEFAULT '',
    avatar_url      TEXT,
    role            TEXT NOT NULL DEFAULT 'user'
                        CHECK (role IN ('admin', 'user')),
    status          TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'active', 'rejected')),
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    approved_at     TEXT,
    approved_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    last_login_at   TEXT
);

CREATE INDEX IF NOT EXISTS idx_users_status
    ON users (status, created_at DESC);

-- Seed bootstrap admin (id = 1) so all existing data maps cleanly to user_id = 1
INSERT OR IGNORE INTO users (
    id, google_sub, email, name, avatar_url, role, status, created_at, approved_at
) VALUES (
    1,
    NULL,
    'tuncay.arpaci@gmail.com',
    'Tuncay Arpacı',
    NULL,
    'admin',
    'active',
    strftime('%Y-%m-%dT%H:%M:%SZ', 'now'),
    strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
);

-- 2. Single-use approval/reject token replay protection (14-day HMAC tokens)
CREATE TABLE IF NOT EXISTS used_tokens (
    token_hash      TEXT PRIMARY KEY,
    purpose         TEXT NOT NULL DEFAULT 'approval',
    user_id         INTEGER REFERENCES users(id) ON DELETE CASCADE,
    used_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    expires_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_used_tokens_expires
    ON used_tokens (expires_at);

-- 3. Rebuild portfolios: remove CHECK(id IN ('USER', 'AI')), add user_id & slot
CREATE TABLE portfolios_v7 (
    id                  TEXT PRIMARY KEY CHECK (
                            id IN ('USER', 'AI')
                            OR id GLOB 'U[0-9]*:USER'
                            OR id GLOB 'U[0-9]*:AI'
                        ),
    user_id             INTEGER NOT NULL DEFAULT 1 REFERENCES users(id) ON DELETE RESTRICT,
    slot                TEXT NOT NULL CHECK (slot IN ('USER', 'AI')),
    display_name        TEXT NOT NULL,
    initial_balance_usd REAL NOT NULL DEFAULT 1000.0 CHECK (initial_balance_usd > 0),
    cash_usd            REAL NOT NULL DEFAULT 1000.0 CHECK (cash_usd >= 0),
    ai_enabled          INTEGER NOT NULL DEFAULT 1 CHECK (ai_enabled IN (0, 1)),
    ai_risk_profile     TEXT NOT NULL DEFAULT 'BALANCED'
                            CHECK (ai_risk_profile IN ('CONSERVATIVE', 'BALANCED', 'AGGRESSIVE')),
    ai_schedule_minutes INTEGER NOT NULL DEFAULT 60
                            CHECK (ai_schedule_minutes >= 5 AND ai_schedule_minutes <= 1440),
    ai_last_run_at      TEXT,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    UNIQUE (user_id, slot)
);

INSERT INTO portfolios_v7 (
    id, user_id, slot, display_name, initial_balance_usd, cash_usd,
    ai_enabled, ai_risk_profile, ai_schedule_minutes, ai_last_run_at,
    created_at, updated_at
)
SELECT
    id,
    1,
    CASE WHEN id = 'AI' THEN 'AI' ELSE 'USER' END,
    display_name,
    initial_balance_usd,
    cash_usd,
    ai_enabled,
    ai_risk_profile,
    ai_schedule_minutes,
    ai_last_run_at,
    created_at,
    updated_at
FROM portfolios;

DROP TABLE portfolios;
ALTER TABLE portfolios_v7 RENAME TO portfolios;

CREATE INDEX IF NOT EXISTS idx_portfolios_ai_enabled
    ON portfolios (slot, ai_enabled)
    WHERE slot = 'AI' AND ai_enabled = 1;

-- 4. Rebuild portfolio_settings: singleton (id=1) -> per-user (user_id PK)
CREATE TABLE portfolio_settings_v7 (
    user_id             INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    initial_balance_usd REAL NOT NULL DEFAULT 1000.0 CHECK (initial_balance_usd > 0),
    cash_usd            REAL NOT NULL DEFAULT 1000.0 CHECK (cash_usd >= 0),
    spot_fee_pct        REAL NOT NULL DEFAULT 0.10 CHECK (spot_fee_pct >= 0 AND spot_fee_pct <= 5.0),
    auto_trade_enabled  INTEGER NOT NULL DEFAULT 0 CHECK (auto_trade_enabled IN (0, 1)),
    max_open_positions  INTEGER NOT NULL DEFAULT 3 CHECK (max_open_positions >= 1 AND max_open_positions <= 20),
    max_window_risk_usd REAL NOT NULL DEFAULT 100.0 CHECK (max_window_risk_usd > 0),
    kelly_fraction      REAL NOT NULL DEFAULT 0.25 CHECK (kelly_fraction > 0 AND kelly_fraction <= 1.0),
    tp_pct              REAL NOT NULL DEFAULT 35.0 CHECK (tp_pct > 0 AND tp_pct <= 500.0),
    sl_pct              REAL NOT NULL DEFAULT 25.0 CHECK (sl_pct > 0 AND sl_pct <= 95.0),
    min_edge_bps        REAL NOT NULL DEFAULT 250.0 CHECK (min_edge_bps >= 0 AND min_edge_bps <= 3000.0),
    max_spread_pct      REAL NOT NULL DEFAULT 8.0 CHECK (max_spread_pct > 0 AND max_spread_pct <= 50.0),
    default_trade_usd   REAL NOT NULL DEFAULT 25.0 CHECK (default_trade_usd > 0),
    updated_at          TEXT NOT NULL
);

INSERT INTO portfolio_settings_v7 (
    user_id, initial_balance_usd, cash_usd, spot_fee_pct, auto_trade_enabled,
    max_open_positions, max_window_risk_usd, kelly_fraction,
    tp_pct, sl_pct, min_edge_bps, max_spread_pct, default_trade_usd, updated_at
)
SELECT
    id, initial_balance_usd, cash_usd, spot_fee_pct, auto_trade_enabled,
    max_open_positions, max_window_risk_usd, kelly_fraction,
    tp_pct, sl_pct, min_edge_bps, max_spread_pct, default_trade_usd, updated_at
FROM portfolio_settings;

DROP TABLE portfolio_settings;
ALTER TABLE portfolio_settings_v7 RENAME TO portfolio_settings;

-- 5. Fix option_positions partial unique index for multi-portfolio auto-trading
DROP INDEX IF EXISTS uq_option_positions_auto_window;
CREATE UNIQUE INDEX IF NOT EXISTS uq_option_positions_auto_window
    ON option_positions (portfolio_id, symbol, window_end_ms)
    WHERE is_auto = 1 AND status = 'OPEN';

-- 6. Add composite index on ai_decision_logs for per-user AI log queries
CREATE INDEX IF NOT EXISTS idx_ai_decision_logs_portfolio_created
    ON ai_decision_logs (portfolio_id, created_at DESC);

-- 7. Add user_id to price_alerts (default 1 = existing admin alerts)
ALTER TABLE price_alerts
    ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1 REFERENCES users(id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS idx_alerts_user_status
    ON price_alerts (user_id, status);

-- 8. Add user_id to backtest_runs (default 1 = existing admin runs)
ALTER TABLE backtest_runs
    ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1 REFERENCES users(id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS idx_backtest_runs_user_created
    ON backtest_runs (user_id, created_at DESC);

COMMIT;

PRAGMA foreign_keys = ON;
```

### İndeks Özeti (Neden Eklendi?)

| İndeks | Tablo | Sütun Sırası | Hedef Sorgu |
|---|---|---|---|
| `idx_users_status` | `users` | `(status, created_at DESC)` | Admin panelinde bekleyen (`pending`) kullanıcıları sıralı listeleme. |
| `idx_used_tokens_expires` | `used_tokens` | `(expires_at)` | Süresi dolan token'ların periyodik temizliği. |
| `idx_portfolios_ai_enabled` | `portfolios` | `(slot, ai_enabled) WHERE slot='AI' AND ai_enabled=1` | Arka plan AI zamanlayıcısının aktif AI portföylerini taraması. |
| `uq_option_positions_auto_window` | `option_positions` | `(portfolio_id, symbol, window_end_ms) WHERE is_auto=1 AND status='OPEN'` | Kullanıcı başına aynı 15 dk pencerede çift otomatik opsiyon açılmasını engelleme. |
| `idx_ai_decision_logs_portfolio_created` | `ai_decision_logs` | `(portfolio_id, created_at DESC)` | Kullanıcının kendi AI karar geçmişini sayfalı çekmesi (`WHERE portfolio_id = ? ORDER BY created_at DESC`). |
| `idx_alerts_user_status` | `price_alerts` | `(user_id, status)` | Kullanıcının kendi alarmlarını listelemesi ve aktif alarm sayısı kontrolü (`alerts.py:190`). Mevcut `idx_alerts_status(status)` arka plan fiyat tarayıcısı için korunur. |
| `idx_backtest_runs_user_created` | `backtest_runs` | `(user_id, created_at DESC)` | Kullanıcının geçmiş backtest koşularını tarih sırasıyla listelemesi. |

*(Mevcut `spot_positions`, `interest_accounts`, `interest_ledger`, `trades`, `equity_snapshots` tablolarında `portfolio_id` önde olacak şekilde gerekli indeksler `002` ve `003` migration'larında zaten tanımlanmıştır; ek indeks gerekmez.)*

---

## 5. Yeni Kullanıcı Seed Stratejisi (`ensure_user_portfolios`)

Yeni bir kullanıcı (`user_id = N`) yönetici tarafından onaylandığında (`status` → `'active'`), **aynı `BEGIN IMMEDIATE` transaction içinde** (veya bağımsız çağrıldığında kendi `BEGIN IMMEDIATE` transaction'ında) idempotent olarak şu kayıtlar oluşturulur:

```python
async def ensure_user_portfolios_in_tx(
    self,
    conn: aiosqlite.Connection,
    user_id: int,
    initial_balance_usd: float = 1000.0,
) -> tuple[str, str]:
    """Kullanıcı için USER + AI portföylerini, ayarlarını ve USD/TRY faiz kasalarını idempotent oluşturur."""
    now = utc_now_iso()
    today = utc_today_str()
    user_pid = portfolio_id_for(user_id, "USER")
    ai_pid = portfolio_id_for(user_id, "AI")

    # 1. portfolio_settings
    await conn.execute(
        """
        INSERT OR IGNORE INTO portfolio_settings (
            user_id, initial_balance_usd, cash_usd, spot_fee_pct, auto_trade_enabled,
            max_open_positions, max_window_risk_usd, kelly_fraction,
            tp_pct, sl_pct, min_edge_bps, max_spread_pct, default_trade_usd, updated_at
        ) VALUES (?, ?, ?, 0.10, 0, 3, 100.0, 0.25, 35.0, 25.0, 250.0, 8.0, 25.0, ?)
        """,
        (user_id, initial_balance_usd, initial_balance_usd, now),
    )

    # 2. USER & AI portfolios
    for pid, slot, title, ai_en in (
        (user_pid, "USER", "Senin Portföyün", 0),
        (ai_pid, "AI", "Yapay Zekâ Portföyü", 1),
    ):
        await conn.execute(
            """
            INSERT OR IGNORE INTO portfolios (
                id, user_id, slot, display_name, initial_balance_usd, cash_usd,
                ai_enabled, ai_risk_profile, ai_schedule_minutes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'BALANCED', 60, ?, ?)
            """,
            (pid, user_id, slot, title, initial_balance_usd, initial_balance_usd, ai_en, now, now),
        )

    # 3. USD & TRY interest accounts for both portfolios (4 rows)
    for pid in (user_pid, ai_pid):
        for currency, rate in DEFAULT_INTEREST_ACCOUNTS:
            await conn.execute(
                """
                INSERT OR IGNORE INTO interest_accounts (
                    portfolio_id, currency, principal_local, accrued_interest_local,
                    annual_rate_pct, last_accrual_date, updated_at
                ) VALUES (?, ?, 0.0, 0.0, ?, ?, ?)
                """,
                (pid, currency, rate, today, now),
            )

    return user_pid, ai_pid
```

- **Çağrı noktaları:**
  1. `Database.seed_defaults()` açılışta `ensure_user_portfolios_in_tx(conn, user_id=1)` çağırır.
  2. Yönetici onay işlemi (hem `/onay` e-posta linki hem admin paneli `POST /api/admin/users/{id}/approve`) `UPDATE users SET status='active', approved_at=?, approved_by=?` ile **aynı transaction içinde** `ensure_user_portfolios_in_tx(conn, user_id)` çağırır.
  3. Yarış durumu / çifte onayda `INSERT OR IGNORE` sayesinde güvenle idempotent çalışır.

---

## 6. Yedekleme Durumu, Canlı Geçiş ve Geri Alma Planı

### 6.1. Mevcut Yedekleme Durumu
- **Uyarı:** `docker-compose.yml` ve depo içinde otomatik yedekleme betiği veya geri yükleme testi kaydı bulunmamaktadır. Canlıya geçişten önce manuel `VACUUM INTO` yedeği alınması zorunludur.

### 6.2. Yayın Öncesi Atomik Yedekleme (Hostinger VPS)
Konteynerde `sqlite3` CLI kurulu olmayabileceğinden konteyner içi Python ile atomik WAL-uyumlu yedek alınır:

```bash
# 1. Konteyner içinde atomik VACUUM INTO yedeği al
docker compose exec -T quant-terminal python -c "
import sqlite3, datetime
ts = datetime.datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
dst = f'/app/data/backup_pre_v7_{ts}.db'
conn = sqlite3.connect('/app/data/quant_terminal.db')
conn.execute(f\"VACUUM INTO '{dst}'\")
conn.close()
print('Yedek alindi:', dst)
"

# 2. Yedeğin bütünlüğünü doğrula ve host'a kopyala
docker compose exec -T quant-terminal python -c "
import glob, sqlite3
b = sorted(glob.glob('/app/data/backup_pre_v7_*.db'))[-1]
conn = sqlite3.connect(b)
print(b, 'integrity:', conn.execute('PRAGMA integrity_check').fetchone()[0])
print('portfolios:', conn.execute('SELECT id, cash_usd FROM portfolios').fetchall())
conn.close()
"
```

### 6.3. Yayın Sırası ve Doğrulama
1. Yukarıdaki `VACUUM INTO` yedeğini al ve doğrula.
2. `git pull origin main` ve `docker compose up -d --build`.
3. Açılışta `Database._run_migrations()` otomatik olarak `007_users_and_multiuser.sql` dosyasını uygular ve ardından `PRAGMA foreign_key_check;` çalıştırır (`database.py:140-145`).
4. Doğrulama kontrolleri:
   - `GET /api/health` → `200 OK`, `db.journal_mode == "wal"`.
   - `schema_migrations` tablosunda `version = 7` kaydı var.
   - `SELECT id, email, role, status FROM users;` → `(1, 'tuncay.arpaci@gmail.com', 'admin', 'active')`.
   - `SELECT id, user_id, slot, cash_usd FROM portfolios;` → mevcut `'USER'` ve `'AI'` bakiyeleri değişmeden duruyor.
   - `docker stats --no-stream` → bellek `< 250 MB` (`384m` limiti altında).

### 6.4. Geri Alma (Rollback) Planı
Eski sürüm kod `portfolio_settings.id = 1` beklediği için şema geri alınmadan yalnızca kodun geri alınması yeterli olmaz. Geri alma adımları:

1. Konteyneri durdur: `docker compose stop quant-terminal`
2. Önceki commit'e dön: `git checkout <onceki_commit>`
3. Volume içindeki migrate edilmiş DB'yi (`quant_terminal.db`, `-wal`, `-shm`) yedek bir isimle sakla ve `backup_pre_v7_*.db` dosyasını `/app/data/quant_terminal.db` olarak geri kopyala (geçici konteyner veya `docker compose run --rm --entrypoint sh quant-terminal` ile `appuser` sahipliğini koruyarak).
4. Konteyneri başlat: `docker compose up -d --build`
5. `GET /api/health` + `PRAGMA integrity_check` + mevcut portföy bakiyelerini doğrula.

---

## 7. Varsayımlar ve Bakılamayan Alanlar

- **Varsayım 1:** Google OAuth istemci bilgileri (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SMTP_*`, `APP_BASE_URL`, `SESSION_SECRET`) `.env` / ortam değişkenlerinden okunacaktır; bu nedenle ek bir `settings` tablosu eklenmedi (YAGNI). İstenirse yönetici panelinden düzenlenebilir ayarlar için ileride `app_settings` tablosu ayrı bir migration (`008`) ile eklenebilir.
- **Varsayım 2:** Çoklu kullanıcıda arka plan AI zamanlayıcısı (`ai/manager.py`) ve equity snapshot kaydedicisi (`summary.py`) tüm aktif kullanıcıların portföylerini döngüyle işleyecektir. Bellek (`384m`) ve dış LLM API maliyeti açısından kullanıcı başına AI çalıştırma aralığı (`ai_schedule_minutes`) ve günlük rate-limit uygulama katmanında kontrol edilmelidir.
- **Bakılamayan Alan:** Canlı Hostinger sunucusundaki veritabanına bağlanılmadı (salt okunur tasarım görevi). Mevcut tablo satır sayıları ve gerçek `quant_terminal.db` dosya boyutu kontrol edilmedi; yayın öncesi `VACUUM INTO` adımında satır sayıları doğrulanacaktır.

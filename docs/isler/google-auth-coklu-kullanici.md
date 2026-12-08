# Google ile Giriş, Yönetici Onayı ve Çoklu Kullanıcı Portföy İzolasyonu — İş Listesi

Durum özeti: 0/8 tamamlandı · Güncelleme: 2026-12-08

## Problem ve kapsam

**Problem:** AI-Portföy (`QuantPaperTerminal`) şu anda kimlik doğrulamasız ve tek kullanıcılı çalışmaktadır (`portfolios.id IN ('USER', 'AI')`, `portfolio_settings.id = 1`, `ai_llm_settings.id = 1`, `price_alerts` ve `backtest_runs` kullanıcı bağımsız). Uygulamanın `appcook.store` üzerinde birden fazla kullanıcıya güvenle açılabilmesi için:
1. AppCook yönetim standardına uygun **Google OAuth 2.0 ile giriş + yönetici onayı** (`tuncay.arpaci@gmail.com` otomatik yönetici; yeni kullanıcılar `pending` başlar, yönetici onaylayınca `active` olur; yöneticiye 2FA yok),
2. Onaylı her kullanıcıya **bağımsız portföy ve bağımsız YZ rakibi** (açık/kapalı pozisyonlar, işlemler, faiz kasası, opsiyonlar, alarmlar, backtest geçmişi, YZ karar günlüğü ve kişiselleştirilmiş `/ws/market` akışı),
3. **Rol bazlı gizleme ve sıkı RBAC/IDOR koruması** (yönetici olmayanlarda API/LLM ayarları, YZ sistem ayarları, Risk/Otomatik işlem ve Yönetim paneli ön yüzde gizlenir ve arka uçta `403 Forbidden` döner) eklenmesi gerekmektedir.

### Yetki Matrisi

| Rol / Durum | Erişebildiği Uçlar | Engellenen Uçlar ve Yanıt Kodu |
|---|---|---|
| **Girişsiz (Anonim)** | `GET /api/health`, `GET /auth/google/login`, `GET /auth/google/callback`, `GET /auth/me`, `POST /auth/logout`, statik giriş sayfası (SPA) | Diğer tüm `/api/*` → **`401 Unauthorized`**; `/ws/market` → bağlantı reddi (`4401`) |
| **Onay Bekleyen (`pending`) / Reddedilen (`rejected`)** | `GET /api/health`, `GET /auth/me`, `POST /auth/logout` | Tüm `/api/*` → **`403 Forbidden`**; `/ws/market` → bağlantı reddi (`4403`) |
| **Onaylı Normal Kullanıcı (`role='user'`, `status='active'`)** | Kendi portföyü (`USER` & `AI` rakibi): `/api/portfolio/summary`, `/api/portfolio/equity-curve`, `/api/portfolio/reset` (yalnız kendi portföyü), `/api/positions`, `/api/trades`, `/api/trades/export.csv`, `/api/duel/*`, `/api/spot/*` (okuma + kendi emirleri), `/api/interest/*` (kendi kasası), `/api/options/order`, `/api/options/close/{id}` (kendi pozisyonu), `/api/alerts/*` (kendi alarmları), `/api/backtest/*` (kendi koşuları), `POST /api/ai/run` (kendi YZ portföyü + günlük limit), `GET /api/ai/decisions` (kendi YZ kararları), `POST /api/ai/ask` (kendi portföy bağlamı), `/api/market/*` (ortak piyasa verisi), `/ws/market` (kendi portföy tick'i) | **`403 Forbidden`:** `/api/ai/llm-settings` (GET/PUT), `/api/ai/llm-test`, `/api/ai/llm-models`, `/api/ai/config` (GET/PUT), `/api/portfolio/settings` (GET/PUT), `/api/options/auto-trade` (PUT), `/api/admin/*`. Başka kullanıcının kaydına erişim (IDOR) → **`403` / `404`** |
| **Yönetici (`tuncay.arpaci@gmail.com`, `role='admin'`, `status='active'`)** | Yukarıdakilerin tamamı + `/api/admin/users` (listele, onayla, reddet) + tüm LLM/API/YZ/Risk/Auto-Trade ayar uçları | Yalnızca kendi yönetici hesabını reddetme/pasife alma engellenir (`400`) |

### Kapsam dışı
- E-posta + şifre ile kayıt/giriş (yalnızca Google OAuth 2.0).
- Yönetici veya kullanıcı için 2FA / TOTP (AppCook standardı gereği yöneticiye 2FA yok).
- Kullanıcı bazlı kendi LLM API anahtarı girme (LLM anahtarı sistem genelidir ve yalnızca yönetici tarafından yönetilir).
- Kullanıcılar arası ortak liderlik tablosu (leaderboard) veya portföy paylaşımı.
- Gerçek borsa entegrasyonu veya ödeme/abonelik sistemi.

---

## Açık sorular

1. **Normal kullanıcı kendi portföyünü sıfırlayabilmeli mi (`POST /api/portfolio/reset`)?**
   - Şu an sıfırlama formu `SettingsModal.tsx` içindeki "Risk, Komisyon & Sıfırlama" sekmesinde yer alıyor. Normal kullanıcıda `SettingsModal` tamamen gizlenecekse, kendi portföyünü sıfırlama aksiyonu ya Arena/Profil menüsüne küçük bir buton olarak taşınmalı ya da normal kullanıcıya sıfırlama da kapatılmalıdır. *(Varsayım: Normal kullanıcı kendi portföyünü Arena/Profil menüsünden sıfırlayabilir, ancak sistem risk/komisyon ayarlarını göremez.)*
2. **İzleme listesi (`POST/DELETE /api/spot/watchlist`) ortak mı, yalnız yönetici mi?**
   - `watchlist_symbols` tablosu şu an tüm sistemde ortak ve Yahoo/TEFAS arka plan çekim yükünü doğrudan etkiliyor (`backend/app/routers/spot.py:22-39`). Normal kullanıcıların yeni sembol ekleyebilmesi ortak listeyi ve Yahoo hız limitini etkileyebilir. *(Varsayım: Okuma herkese açık; sembol ekleme/silme başlangıçta yalnız `admin` veya onaylı kullanıcıya açık ama üst sınırlı — karar netleşene kadar `watchlist_symbols` ortak kalır, ekleme/silme yalnız admin veya mevcut davranış korunur.)*
3. **E-posta içinde tek tık `/onay` sayfası (AI-RepoRadar kalıbı) ilk sürümde gerekli mi?**
   - Brief'te `/api/admin/users` (listele, onayla, reddet) ve opsiyonel SMTP belirtildi; `AI-RepoRadar`'daki gibi e-posta içi tek kullanımlık `/onay` token sayfası istenip istenmediği net değil. *(Varsayım: İlk sürümde yönetici paneli `/api/admin/users` + opsiyonel bilgilendirme e-postası yeterli; tek tık `/onay` bağlantısı istenirse küçük ek iş olarak açılır.)*
4. **Normal kullanıcılar için günlük `POST /api/ai/run` limiti kaç olmalı?**
   - *(Varsayım: Varsayılan `AI_DAILY_MANUAL_LIMIT=3` tur/gün, ortam değişkeniyle ayarlanabilir; yönetici limitsiz.)*

---

## Varsayımlar

- **Portföy kimliği (`portfolios.id`) stratejisi:** Mevcut canlı veritabanı ve 101 backend testinin kırılmaması için, bootstrap edilen ilk yönetici (`id=1`, `tuncay.arpaci@gmail.com`) mevcut `'USER'` ve `'AI'` portföylerinin sahibi yapılır. Onaylanan her yeni kullanıcı (`id=N`) için `U{N}_USER` (`kind='USER'`) ve `U{N}_AI` (`kind='AI'`) portföyleri + USD/TRY `interest_accounts` kayıtları otomatik oluşturulur. Dış API sözleşmesindeki `portfolio_id: Literal["USER", "AI"]` parametresi korunur; arka uç bu parametreyi oturumdaki kullanıcının gerçek `portfolios.id` değerine çevirir.
- **Test modu ve geriye dönük uyumluluk:** `Settings.auth_enabled` varsayılan olarak prodüksiyonda `True` (`.env` / `docker-compose.yml`), `backend/tests/conftest.py` test fixture'ında ise `False` olarak verilir. `auth_enabled=False` iken tüm `require_*` bağımlılıkları otomatik olarak `id=1` bootstrap admin kullanıcısını döndürür; böylece mevcut 101 backend testi sıfır kırılmayla geçer.
- **JWT / Oturum kütüphanesi:** `backend/requirements.txt` şu an yalnızca 8 hafif paket içerir (`mem_limit: 384m`). Oturum çerezi için saf Python `PyJWT>=2.9.0,<3.0.0` (HS256) veya stdlib HMAC-SHA256 imzalı JSON token kullanılır; ek ağır kütüphane (`cryptography` vb.) eklenmez.
- **Arka plan YZ zamanlayıcısı:** Yeni onaylanan kullanıcıların `U{N}_AI` portföyü varsayılan `ai_enabled=0` olarak açılır; böylece yönetici açıkça etkinleştirmedikçe çoklu kullanıcıda kontrolsüz LLM token maliyeti oluşmaz.
- **Faiz oranı değişikliği (`PUT /api/interest/rate`, `PUT /api/interest/accounts/{currency}`):** Her kullanıcının kendi `interest_accounts` satırı olduğundan normal kullanıcı kendi faiz kasasına yatır/çek/simüle et işlemlerini yapabilir; yıllık faiz oranı düzenleme yalnızca kendi kasasını etkiler (sistem genelini etkilemez).
- **Ön yüz yerleşimi:** Mevcut uygulama `TopBar` + yatay sekme düzenini kullanır; yönetici paneli (`AdminUsersPanel`) mevcut tasarıma uyumlu şekilde yalnız admin'e görünen bir sekme/görünüm olarak eklenir ve ön yüz işleri `arayuz-tasarimci` şablon seçimine bağlıdır.

---

## İş kalemleri

### #1 Veritabanı v7 migration, `users` tablosu ve çoklu kullanıcı portföy eşlemesi  `[veritabani]` `[arka uc]` · Boyut: O · Durum: bekliyor
- **Amaç:** Mevcut tek-kullanıcılı SQLite şemasını veri kaybı olmadan çoklu kullanıcı yapısına taşımak, ortam değişkenlerini (`config.py`) tanımlamak ve mevcut 101 testin kırılmadan çalışmasını güvence altına almak.
- **Yapılacaklar:**
  - `backend/app/db/migrations/007_multiuser_auth.sql` dosyasını oluştur:
    - `users` tablosu (`id`, `google_sub UNIQUE`, `email UNIQUE COLLATE NOCASE`, `full_name`, `avatar_url`, `role CHECK (role IN ('admin','user'))`, `status CHECK (status IN ('pending','active','rejected'))`, `approved_by`, `approved_at`, `rejected_at`, `last_login_at`, `created_at`, `updated_at`).
    - `portfolios` tablosunu `PRAGMA foreign_keys = OFF` ile güvenli şekilde yeniden oluştur: `id TEXT PRIMARY KEY` üzerindeki `CHECK (id IN ('USER', 'AI'))` kısıtını kaldır; `user_id INTEGER NOT NULL REFERENCES users(id)` ve `kind TEXT NOT NULL CHECK (kind IN ('USER', 'AI'))` + `UNIQUE (user_id, kind)` ekle. Mevcut `'USER'` ve `'AI'` satırlarını bootstrap admin (`id=1`) kullanıcısına bağla.
    - `price_alerts` ve `backtest_runs` tablolarına `user_id INTEGER NOT NULL DEFAULT 1 REFERENCES users(id)` kolonunu ve ilgili indeksleri (`idx_alerts_user_status`, `idx_backtest_runs_user_created`) ekle.
  - `backend/app/config.py` içine auth ve opsiyonel SMTP ayarlarını ekle: `auth_enabled: bool = True`, `google_client_id: str = ""`, `google_client_secret: str = ""`, `app_base_url: str = "http://localhost:8000"`, `session_secret: str = ""`, `admin_email: str = "tuncay.arpaci@gmail.com"`, `session_ttl_hours: int = 168`, `ai_daily_manual_limit: int = 3`, `smtp_host: str = ""`, `smtp_port: int = 587`, `smtp_user: str = ""`, `smtp_password: str = ""`, `smtp_from: str = ""`, `smtp_use_tls: bool = True`.
  - `backend/app/db/database.py` içine:
    - `seed_defaults(..., admin_email=...)`: id=1 bootstrap admin kullanıcısını (`email=admin_email`, `role='admin'`, `status='active'`) oluşturur ve `'USER'`/`'AI'` portföylerini `user_id=1` ile bağlar.
    - `provision_user_portfolios(user_id: int, initial_balance_usd: float)`: `user_id > 1` için idempotent şekilde `U{user_id}_USER` (`ai_enabled=0`) ve `U{user_id}_AI` (`ai_enabled=0`) portföylerini ve USD/TRY `interest_accounts` satırlarını oluşturur.
    - `resolve_portfolio_id(user_id: int, kind: Literal["USER", "AI"]) -> str`: kullanıcının ilgili `kind` portföyünün gerçek `portfolios.id` değerini döndürür.
  - `backend/tests/conftest.py` içinde test ayarlarına `auth_enabled=False` ekle.
- **Kabul ölçütleri:**
  - [ ] Mevcut v6 veritabanı üzerine v7 migration uygulandığında mevcut tüm pozisyon, işlem, faiz, alarm, backtest ve YZ karar verileri korunur ve `PRAGMA foreign_key_check` hatasız geçer.
  - [ ] `provision_user_portfolios(user_id=2)` çağrıldığında `U2_USER` ve `U2_AI` portföyleri + her biri için USD/TRY faiz hesapları oluşur; ikinci çağrı hata vermez (idempotent).
  - [ ] `resolve_portfolio_id(1, "USER") == "USER"`, `resolve_portfolio_id(1, "AI") == "AI"`, `resolve_portfolio_id(2, "USER") == "U2_USER"`, `resolve_portfolio_id(2, "AI") == "U2_AI"` döner.
  - [ ] Mevcut 101 backend testi sıfır kırılmayla geçer.
- **Etkilenen dosyalar:**
  - `backend/app/db/migrations/007_multiuser_auth.sql` (yeni)
  - `backend/app/db/database.py:152-204`, `backend/app/db/database.py:235-312`
  - `backend/app/config.py:6-58`
  - `backend/app/main.py:48-51`
  - `backend/tests/conftest.py:16-25`
- **Bağımlılık:** yok
- **Test:** `cd backend && pytest -v` (101/101 yeşil) + migration ve `provision_user_portfolios` birim testi.
- **Kapsam dışı:** OAuth uçları, router yetki kapıları ve ön yüz.

---

### #2 Google OAuth 2.0 giriş akışı, imzalı oturum çerezi ve yetki bağımlılıkları  `[arka uc]` · Boyut: O · Durum: bekliyor
- **Amaç:** `AI-RepoRadar` kalıbına uygun Google OAuth 2.0 giriş/çıkış uçlarını, HttpOnly imzalı oturum çerezini, FastAPI/WebSocket yetki bağımlılıklarını ve opsiyonel SMTP bildirimlerini eklemek.
- **Yapılacaklar:**
  - `backend/app/auth/session.py` (yeni): `SESSION_COOKIE_NAME = "qpt_session"`, `OAUTH_STATE_COOKIE_NAME = "qpt_oauth_state"`; `SESSION_SECRET` ile HMAC-SHA256/JWT (HS256) token üretme ve doğrulama, `HttpOnly`, `SameSite=Lax`, prodüksiyonda `Secure=True` çerez yardımcıları. `SESSION_SECRET` boşsa prodüksiyonda uyarı + güvenli rastgele anahtar (veya hata).
  - `backend/app/auth/oauth.py` (yeni): `AI-RepoRadar/app/auth/oauth.py` kalıbını `aiosqlite` (`Database`) ile async olarak uyarla (`generate_oauth_state`, `build_google_authorize_url`, `exchange_code_for_userinfo` + `email_verified is True` kontrolü, `upsert_google_user`). `ADMIN_EMAIL` ile eşleşen ilk kullanıcı `role='admin', status='active'`, diğer yeni kullanıcılar `role='user', status='pending'` kaydedilir.
  - `backend/app/auth/mailer.py` (yeni): Opsiyonel SMTP e-posta gönderici (`send_new_user_pending_email`, `send_user_decision_email`). `smtp_host` boşsa hata fırlatmaz, yalnızca `INFO` loglayıp döner.
  - `backend/app/auth/deps.py` (yeni):
    - `get_current_user_optional(request)` (`auth_enabled=False` iken bootstrap admin `id=1` döner; `True` iken çerezden doğrular ve DB'den güncel `role`/`status` okur).
    - `require_authenticated_user` (yoksa `401`).
    - `require_active_user` (girişsiz → `401`; `pending`/`rejected` → `403`).
    - `require_admin` (girişsiz → `401`; `status != 'active'` veya `role != 'admin'` → `403`).
    - `require_ws_active_user(websocket)` (WebSocket çerezinden kullanıcı doğrulaması; girişsiz → `4401`, onaysız → `4403`).
  - `backend/app/routers/auth.py` (yeni):
    - `GET /auth/google/login` (CSRF `state` çerezi set eder, Google'a 302 yönlendirir; OAuth ayarları eksikse `503`).
    - `GET /auth/google/callback` (`state` doğrulaması `secrets.compare_digest`, `code` değişimi, `upsert_google_user`, yeni `pending` ise opsiyonel admin e-postası, oturum çerezi yazma ve `/` adresine 302 yönlendirme).
    - `GET /auth/me` (girişsizse `{"authenticated": false, "auth_enabled": ..., "user": null, "pending_users_count": 0}`; girişliyse kullanıcı profili + admin için `pending_users_count`).
    - `POST /auth/logout` (oturum çerezini siler, `200 {"ok": true}`).
  - `backend/app/main.py`: `auth.router` ekle; `CORSMiddleware` üzerinde `allow_credentials=True` yap (`backend/app/main.py:145-151`); SPA catch-all içinde `auth/` önekini bilinmeyen yollar için 404 koruma altına al (`backend/app/main.py:180-192`).
  - `backend/requirements.txt`: Gerekirse `PyJWT>=2.9.0,<3.0.0` ekle.
- **Kabul ölçütleri:**
  - [ ] `GET /auth/google/login` geçerli OAuth yapılandırmasıyla Google yetkilendirme URL'sine `302` döner ve `HttpOnly` `state` çerezi bırakır; ayarlar eksikse `503` döner.
  - [ ] `GET /auth/google/callback` geçersiz veya eksik `state` ile `400` döner; geçerli `code`+`state` ile `ADMIN_EMAIL` kullanıcısını `admin/active`, yeni başka e-postayı `user/pending` kaydedip `HttpOnly` oturum çereziyle `/` adresine yönlendirir.
  - [ ] `GET /auth/me` girişsiz istekte `authenticated: false`, girişli istekte kullanıcının `id, email, full_name, avatar_url, role, status` bilgilerini (admin için `pending_users_count` dahil) döner.
  - [ ] `POST /auth/logout` oturum çerezini temizler; sonraki `GET /auth/me` isteği `authenticated: false` döner.
  - [ ] SMTP ayarları boşken giriş/onay akışı hata vermeden çalışır.
- **Etkilenen dosyalar:**
  - `backend/app/auth/__init__.py` (yeni)
  - `backend/app/auth/session.py` (yeni)
  - `backend/app/auth/oauth.py` (yeni)
  - `backend/app/auth/mailer.py` (yeni)
  - `backend/app/auth/deps.py` (yeni)
  - `backend/app/routers/auth.py` (yeni)
  - `backend/app/main.py:30`, `backend/app/main.py:145-193`
  - `backend/requirements.txt` (PyJWT eklenirse)
- **Bağımlılık:** #1
- **Test:** Mock `httpx` ile `/auth/google/login`, `/auth/google/callback` (state hatası, admin bootstrap, yeni pending kullanıcı), `/auth/me`, `/auth/logout` ve `deps` birim/entegrasyon testleri.
- **Kapsam dışı:** Mevcut `/api/*` router'larına yetki bağımlılığı takılması (#4A, #4B) ve ön yüz.

---

### #3 Yönetici kullanıcı onay/ret API'si (`/api/admin/users`)  `[arka uc]` · Boyut: K · Durum: bekliyor
- **Amaç:** Yöneticinin bekleyen, aktif ve reddedilen kullanıcıları listeleyebilmesi, tek işlemle onaylayıp (bağımsız portföylerini oluşturarak) veya reddedebilmesi.
- **Yapılacaklar:**
  - `backend/app/routers/admin.py` (yeni): Router düzeyinde `dependencies=[Depends(require_admin)]`.
    - `GET /api/admin/users?status=all|pending|active|rejected`: Kullanıcı listesi (`id, email, full_name, avatar_url, role, status, created_at, approved_at, rejected_at, last_login_at`) + durum sayıları (`counts: {pending, active, rejected, total}`).
    - `POST /api/admin/users/{user_id}/approve`: Kullanıcıyı `status='active'`, `approved_by=admin["id"]`, `approved_at=now` günceller; `db.provision_user_portfolios(user_id, settings.default_initial_balance_usd)` çağırır; opsiyonel onay e-postası gönderir.
    - `POST /api/admin/users/{user_id}/reject`: Kullanıcıyı `status='rejected'`, `rejected_at=now` günceller; yöneticinin kendi hesabını reddetmesini `400` ile engeller; opsiyonel ret e-postası gönderir.
  - `backend/app/main.py`: `admin.router` kaydını ekle.
- **Kabul ölçütleri:**
  - [ ] Girişsiz istek `/api/admin/users` → `401`; normal onaylı kullanıcı → `403`.
  - [ ] Yönetici `POST /api/admin/users/{id}/approve` çağırdığında kullanıcı `active` olur, kendi `U{id}_USER` ve `U{id}_AI` portföyleri + USD/TRY faiz hesapları oluşur.
  - [ ] Yönetici `POST /api/admin/users/{id}/reject` çağırdığında kullanıcı `rejected` olur ve bir sonraki API isteğinde `403` alır.
  - [ ] Yönetici kendi `user_id`'sini reddetmeye çalıştığında `400` hatası alır ve durumu değişmez.
- **Etkilenen dosyalar:**
  - `backend/app/routers/admin.py` (yeni)
  - `backend/app/main.py:30`, `backend/app/main.py:160-170`
- **Bağımlılık:** #1, #2
- **Test:** `AUTH_ENABLED=true` ile admin onay/ret, portföy oluşumu, self-reject engeli ve normal kullanıcı `403` testleri.
- **Kapsam dışı:** Ön yüz yönetim paneli (#6).

---

### #4A Portföy, işlem, faiz, opsiyon, alarm ve backtest uçlarında RBAC ve kullanıcı izolasyonu (IDOR koruması)  `[arka uc]` · Boyut: O · Durum: bekliyor
- **Amaç:** Tüm portföy ve işlem uçlarını kimlik/onay kapısı arkasına almak, sistem ayarlarını yalnız yöneticiye kilitlemek ve her kullanıcının yalnızca kendi portföy/pozisyon/işlem/alarm/backtest verisine erişmesini sağlamak.
- **Yapılacaklar:**
  - **Admin-only (`Depends(require_admin)`):**
    - `GET /api/portfolio/settings`, `PUT /api/portfolio/settings` (`backend/app/routers/portfolio.py:23-79`)
    - `PUT /api/options/auto-trade` (`backend/app/routers/options.py:38-52`)
  - **Active-user (`Depends(require_active_user)`) + kullanıcı kapsamı:**
    - `portfolio.py`: `summary`, `reset`, `equity-curve`, `positions`, `trades`, `trades/export.csv` → oturumdaki `user["id"]` + `portfolio_id` (`"USER"`|`AI`) değerini `db.resolve_portfolio_id(user["id"], portfolio_id)` ile çözerek `summary_service`'e ilet. `summary` yanıtına `spot_fee_pct` ekle (normal kullanıcı `/api/portfolio/settings` çağırmadan komisyon oranını görebilsin). `reset` yalnızca çağırıcının kendi `USER`/`AI` portföylerini sıfırlasın (başka kullanıcıların portföylerine asla dokunmasın!).
    - `duel.py`: `overview`, `equity-curve`, `top-up`, `quick-allocate` → oturumdaki kullanıcının `USER` ve `AI` portföy ID'leriyle çalışsın (`WHERE id IN ('USER', 'AI')` gibi sabit string'ler kaldırılsın, `backend/app/routers/duel.py:128-147` yalnızca ilgili kullanıcının portföylerini güncellesin; `portfolio_settings` güncellemesi yalnız admin'in `'USER'` portföyü için yapılsın).
    - `spot.py`: `quotes`, `watchlist` okuma ve `POST /api/spot/order` → oturumdaki kullanıcının `USER` portföy ID'si ile çalışsın. (Watchlist ekleme/silme: `require_admin` veya karar doğrultusunda `require_active_user`.)
    - `interest.py`: `accounts`, `deposit`, `withdraw`, `rate`, `accounts/{currency}`, `accrue` → oturumdaki kullanıcının ilgili `portfolio_id` kaydı üzerinde çalışsın.
    - `options.py` & `quant/engine.py`: `place_order(..., portfolio_id=...)` ve `close_position(position_id, portfolio_id=...)` → `close_position` pozisyonun `portfolio_id`'sinin çağırıcıya ait olduğunu doğrular (başkasının pozisyonunu kapatmaya çalışırsa `403`/`404`). Arka plan settlement/TP-SL döngüsü tüm açık opsiyonların kendi `portfolio_id`'sine `credit_cash_in_tx` uygular (`portfolio_id="USER"` sabitini kaldır).
    - `alerts.py` & `portfolio/alerts.py`: `list_alerts(user_id)`, `create_alert(..., user_id)`, `delete_alert(alert_id, user_id)`, `acknowledge_alert(alert_id, user_id)` → yalnız kendi alarmları görünür ve değiştirilebilir; başkasının alarmına `404`/`403`.
    - `backtest.py` & `quant/backtest.py`: `run_and_save(..., user_id)`, `list_runs(user_id, limit)`, `get_run(run_id, user_id)` → kullanıcı yalnız kendi backtest koşularını görür.
  - `portfolio/summary.py`: `reset_portfolio` ve `record_equity_snapshot` çoklu portföy ID'lerini (`user_pid`, `ai_pid`) destekleyecek şekilde güncelle; arka plan snapshot döngüsü tüm aktif portföyleri tarasın.
- **Kabul ölçütleri:**
  - [ ] Normal onaylı kullanıcı `GET/PUT /api/portfolio/settings` ve `PUT /api/options/auto-trade` çağırdığında `403` alır; yönetici `200` alır.
  - [ ] Kullanıcı A'nın açtığı spot/opsiyon pozisyonu, faiz bakiyesi, alarmı ve backtest koşusu Kullanıcı B'nin listelerinde görünmez.
  - [ ] Kullanıcı B, Kullanıcı A'nın `option_position_id`, `alert_id` veya `backtest_run_id` değerini bilerek kapatma/silme/okuma isteği attığında `403` veya `404` alır ve Kullanıcı A'nın verisi değişmez.
  - [ ] Kullanıcı B `POST /api/portfolio/reset` veya `POST /api/duel/top-up` çağırdığında yalnızca Kullanıcı B'nin portföyü değişir; Kullanıcı A ve Yönetici portföyleri etkilenmez.
- **Etkilenen dosyalar:**
  - `backend/app/routers/portfolio.py:15-148`
  - `backend/app/routers/duel.py:50-257`
  - `backend/app/routers/spot.py:12-52`
  - `backend/app/routers/interest.py:18-83`
  - `backend/app/routers/options.py:13-52`
  - `backend/app/routers/alerts.py:27-54`
  - `backend/app/routers/backtest.py:15-56`
  - `backend/app/portfolio/summary.py:97-670`
  - `backend/app/portfolio/alerts.py:120-351`
  - `backend/app/quant/engine.py:53-473`
  - `backend/app/quant/backtest.py`
- **Bağımlılık:** #1, #2
- **Test:** Mevcut 101 testin tamamı yeşil + çoklu kullanıcı IDOR/izolasyon testleri (`AUTH_ENABLED=true`).
- **Kapsam dışı:** `/api/ai/*` ve `/api/market/*`, `/ws/market` (#4B).

---

### #4B Piyasa akışı (`/ws/market`), YZ motoru (`/api/ai/*`) izolasyonu ve günlük YZ limiti  `[arka uc]` · Boyut: O · Durum: bekliyor
- **Amaç:** Canlı piyasa uçlarını ve WebSocket akışını oturum bazlı korumak/kişiselleştirmek, LLM/YZ sistem ayarlarını yalnız yöneticiye kilitlemek ve her kullanıcının kendi YZ rakibi için sınırlı tur çalıştırabilmesini sağlamak.
- **Yapılacaklar:**
  - `backend/app/routers/market.py`:
    - Tüm REST uçlarına (`/api/market/snapshot`, `fundamentals`, `technical`, `macro`, `discover`, `calendar`) `Depends(require_active_user)` ekle.
    - `build_market_tick_payload(app_state, user_id: int)` imzasını güncelle: `portfolio_summary` ve `ai_summary` yalnızca `user_id`'nin portföylerinden (`resolve_portfolio_id`) ve açık opsiyon sayısı yalnızca o kullanıcının `USER` portföyünden hesaplansın (`backend/app/routers/market.py:29-95`).
    - `@router.websocket("/ws/market")` (`backend/app/routers/market.py:334-352`): Bağlantı açılışında `require_ws_active_user(websocket)` çalıştır; girişsizse `4401`, onaysızsa `4403` ile kapat; onaylıysa her tick'te `build_market_tick_payload(websocket.app.state, user_id=user["id"])` gönder.
  - `backend/app/routers/ai.py` ve `backend/app/ai/manager.py`:
    - **Admin-only (`Depends(require_admin)`):** `GET /api/ai/llm-settings`, `PUT /api/ai/llm-settings`, `POST /api/ai/llm-test`, `POST /api/ai/llm-models`, `GET /api/ai/config`, `PUT /api/ai/config`.
    - **Active-user (`Depends(require_active_user)`):**
      - `POST /api/ai/run`: Kullanıcının kendi `AI` portföy ID'si (`resolve_portfolio_id(user["id"], "AI")`) için `ai_manager.run_turn(portfolio_id=ai_pid, ...)` çalıştır. `user["role"] != "admin"` ise bugünkü (`UTC`) `ai_decision_logs` kayıt sayısını kontrol et; `>= settings.ai_daily_manual_limit` ise `429 Too Many Requests` (`AI_DAILY_LIMIT_EXCEEDED`) döndür.
      - `GET /api/ai/decisions`: Yalnızca kullanıcının kendi `AI` portföyüne ait `ai_decision_logs` kayıtlarını döndür.
      - `POST /api/ai/ask`: `client_key` olarak `f"user:{user['id']}"` kullan ve asistan bağlamını oturumdaki kullanıcının kendi `USER`/`AI` portföylerinden oluştur.
    - `ai_manager.get_config(portfolio_id)` metodunu parametreli yap (`duel.py` overview içinde salt okunur `ai_config` özeti için güvenli, hassas API anahtarı içermez).
    - `ai_manager` arka plan döngüsünde yalnız `kind='AI' AND ai_enabled=1` olan portföyleri çalıştır (her portföy için ayrı lock veya sırayla güvenli yürütme).
- **Kabul ölçütleri:**
  - [ ] Girişsiz `/api/market/snapshot` → `401`; girişsiz `/ws/market` → bağlantı kabul edilmeden/anında `4401` ile kapanır; `pending` kullanıcı → `4403`.
  - [ ] `/ws/market` üzerinde Kullanıcı A ve Kullanıcı B eşzamanlı bağlıyken her biri yalnızca kendi portföy bakiyesini ve düello özetini alır.
  - [ ] Normal kullanıcı `/api/ai/llm-settings`, `/api/ai/llm-test`, `/api/ai/llm-models`, `/api/ai/config` uçlarına `403` alır.
  - [ ] Normal kullanıcı `POST /api/ai/run` çağırdığında yalnızca kendi `U{id}_AI` portföyünde karar üretilir; günlük limit (`ai_daily_manual_limit`) aşıldığında `429` döner; yönetici limitsiz çalıştırır.
  - [ ] `GET /api/ai/decisions` ve `POST /api/ai/ask` yalnızca çağırıcının kendi portföy verilerini kullanır.
- **Etkilenen dosyalar:**
  - `backend/app/routers/market.py:29-101`, `backend/app/routers/market.py:334-352`
  - `backend/app/routers/ai.py:19-117`
  - `backend/app/ai/manager.py:44-867`
  - `backend/app/routers/duel.py:50-75`
- **Bağımlılık:** #1, #2 (ve #4A ile `duel.py` ortak satırı nedeniyle #4A sonrası veya koordine)
- **Test:** `AUTH_ENABLED=true` ile `/ws/market` 4401/4403 + iki farklı kullanıcı tick izolasyonu, `/api/ai/*` 403/429 ve karar izolasyonu testleri.
- **Kapsam dışı:** Ön yüz UI değişiklikleri (#5, #6).

---

### #5 Ön yüz oturum kapısı (Giriş / Beklemede / Reddedildi) ve API istemci güncellemeleri  `[ön yüz]` · Boyut: O · Durum: bekliyor
> **Not:** Bu iş `[ön yüz]` etiketlidir; kodlamadan önce `arayuz-tasarimci` şablon seçimi gerektirir.
- **Amaç:** Tarayıcı açılışında oturum durumunu `/auth/me` üzerinden doğrulamak; girişsiz, onay bekleyen ve reddedilen kullanıcıları uygun ekranlarda tutmak ve yalnızca aktif kullanıcılar için piyasa/portföy akışını başlatmak.
- **Yapılacaklar:**
  - `frontend/vite.config.ts`: `/auth` için `http://localhost:8000` proxy kuralı ekle (`frontend/vite.config.ts:9-18`).
  - `frontend/src/types/api.ts`: `AuthUser`, `AuthMeResponse`, `AdminUserItem`, `AdminUsersResponse` tiplerini ekle.
  - `frontend/src/api/client.ts`: `fetch` çağrılarına `credentials: 'include'` ekle (`client.ts:66-73`); `getMe()`, `logout()`, `adminListUsers(status)`, `adminApproveUser(id)`, `adminRejectUser(id)` metodlarını ekle.
  - `frontend/src/hooks/useAuth.ts` (yeni): Açılışta `apiClient.getMe()` çağırır; `loading | unauthenticated | pending | rejected | active` durumlarını ve `isAdmin`, `pendingUsersCount`, `refreshMe()`, `logout()` işlevlerini sunar.
  - `frontend/src/components/AuthGateScreens.tsx` (yeni):
    - **Giriş Ekranı:** AI-Portföy marka başlığı, sanal simülasyon açıklaması ve "Google ile Giriş Yap" düğmesi (`/auth/google/login` tam sayfa yönlendirme).
    - **Onay Bekleniyor Ekranı (`pending`):** Kullanıcının adı/e-postası, "Hesabınız yönetici onayı bekliyor" bilgilendirmesi, "Durumu Yenile" ve "Çıkış Yap" düğmeleri.
    - **Reddedildi Ekranı (`rejected`):** "Başvurunuz onaylanmadı" bilgilendirmesi ve "Çıkış Yap" düğmesi.
  - `frontend/src/hooks/useMarketStream.ts` ve `frontend/src/hooks/usePortfolio.ts`: `enabled: boolean` ve `isAdmin: boolean` parametreleri ekle; `enabled=false` iken WS ve API sorguları hiç başlamasın; `isAdmin=false` iken `getPortfolioSettings()` çağrılmasın (`usePortfolio.ts:58`).
  - `frontend/src/App.tsx`: `useAuth()` ile ekran kapısını bağla; `status !== 'active'` iken terminal yerine ilgili `AuthGateScreens` ekranını göster.
- **Kabul ölçütleri:**
  - [ ] Girişsiz kullanıcı uygulamayı açtığında terminal yerine "Google ile Giriş Yap" ekranını görür ve arka planda `/api/*` veya `/ws/market` 401/403 hata döngüsü oluşmaz.
  - [ ] `pending` kullanıcı "Yönetici Onayı Bekleniyor" ekranını, `rejected` kullanıcı "Başvurunuz Reddedildi" ekranını görür; "Çıkış Yap" ile oturum kapanır ve Giriş ekranına döner.
  - [ ] `active` normal kullanıcı terminali açtığında tarayıcı ağ sekmesinde `/api/portfolio/settings` için `403` isteği oluşmaz.
  - [ ] `auth_enabled: false` (yerel test/geliştirme) durumunda terminal doğrudan açılır.
- **Etkilenen dosyalar:**
  - `frontend/vite.config.ts:9-18`
  - `frontend/src/types/api.ts`
  - `frontend/src/api/client.ts:66-98`
  - `frontend/src/hooks/useAuth.ts` (yeni)
  - `frontend/src/hooks/useMarketStream.ts:19-172`
  - `frontend/src/hooks/usePortfolio.ts:30-101`
  - `frontend/src/components/AuthGateScreens.tsx` (yeni)
  - `frontend/src/App.tsx:22-190`
- **Bağımlılık:** #2, #4B (tasarım için `arayuz-tasarimci`)
- **Test:** `cd frontend && npm test -- --run && npm run build` + `useAuth` / `AuthGateScreens` Vitest testleri.
- **Kapsam dışı:** Rol bazlı terminal içi gizleme ve Yönetici Kullanıcı Paneli (#6).

---

### #6 Ön yüz rol bazlı gizleme ve Yönetici Kullanıcı Onay Paneli  `[ön yüz]` · Boyut: O · Durum: bekliyor
> **Not:** Bu iş `[ön yüz]` etiketlidir; kodlamadan önce `arayuz-tasarimci` şablon seçimi gerektirir.
- **Amaç:** Yönetici olmayan kullanıcıların arayüzünde API/LLM ayarları, YZ sistem ayarları, Risk/Otomatik işlem ve Yönetim panelini tamamen gizlemek; yöneticiye kullanıcı onay/ret paneli ve kullanıcı profil/çıkış menüsü sunmak.
- **Yapılacaklar:**
  - `frontend/src/components/TopBar.tsx`:
    - `user`, `isAdmin`, `pendingUsersCount`, `onLogout`, `onOpenAdmin` prop'larını ekle.
    - Kullanıcı profil çipi (avatar/baş harf + isim + "Yönetici" rozeti + "Çıkış" düğmesi).
    - `isAdmin === false` iken "Otomatik İşlem" (`btn-auto`, satır 110-118) ve "⚙ Ayarlar" (`onOpenSettings`, satır 119-121) düğmelerini gizle.
    - `isAdmin === true` iken "Yönetim" düğmesini/sekmesini ve `pendingUsersCount > 0` ise bildirim rozetini göster.
  - `frontend/src/components/DuelArenaTab.tsx`:
    - `isAdmin` prop'unu ekle.
    - `isAdmin === false` iken "LLM Ayarları" düğmesini (`satır 891`) ve YZ sistem ayar kontrollerini (risk profili, çalışma aralığı, Otomatik YZ aç/kapa, `satır 1133-1177`) gizle; kullanıcının kendi YZ turunu çalıştırma düğmesi ("YZ Turu Çalıştır") görünür kalsın.
  - `frontend/src/components/SettingsModal.tsx` & `frontend/src/App.tsx`:
    - `SettingsModal` yalnızca `isAdmin === true` iken mount edilsin/açılabilsin (normal kullanıcıda `/api/ai/llm-settings` isteği tetiklenmez).
    - Açık soru #1 kararı doğrultusunda normal kullanıcıya kendi portföyünü sıfırlama aksiyonu verilecekse Arena/Profil alanında küçük bir onaylı "Portföyümü Sıfırla" kontrolü ekle.
  - `frontend/src/components/AdminUsersPanel.tsx` (yeni):
    - Yalnız `isAdmin === true` iken erişilebilir "👥 Yönetim" sekmesi/paneli.
    - Durum filtre sekmeleri (`Bekleyen`, `Aktif`, `Reddedilen`, `Tümü`), kullanıcı tablosu/kartları (mobil uyumlu), tek tık **Onayla** ve **Reddet** düğmeleri, işlem sonrası toast ve `pendingUsersCount` güncellemesi.
- **Kabul ölçütleri:**
  - [ ] Normal onaylı kullanıcı (`role='user'`) giriş yaptığında üst çubukta "Otomatik İşlem", "Ayarlar" ve "Yönetim" düğmelerini görmez; Arena sekmesinde "LLM Ayarları" ve YZ risk/zamanlama/otomatik YZ kontrollerini görmez.
  - [ ] Normal kullanıcı kendi profil adını ve "Çıkış Yap" düğmesini görür; "YZ Turu Çalıştır" ve "Asistan" düğmelerini kullanabilir.
  - [ ] Yönetici (`role='admin'`) giriş yaptığında tüm ayar sekmelerini (LLM/API, Risk/Komisyon, Otomatik İşlem) ve "Yönetim" panelini (bekleyen kullanıcı rozetiyle) görür.
  - [ ] Yönetici panelden bekleyen bir kullanıcıyı onayladığında satır "Aktif" durumuna geçer, bekleyen sayacı 1 azalır; reddettiğinde "Reddedilen" durumuna geçer.
- **Etkilenen dosyalar:**
  - `frontend/src/components/TopBar.tsx:5-125`
  - `frontend/src/components/DuelArenaTab.tsx:23-33`, `frontend/src/components/DuelArenaTab.tsx:880-900`, `frontend/src/components/DuelArenaTab.tsx:1125-1185`
  - `frontend/src/components/SettingsModal.tsx` (yalnız admin mount)
  - `frontend/src/components/AdminUsersPanel.tsx` (yeni)
  - `frontend/src/App.tsx:174-391`
  - `frontend/src/types/api.ts` (`TabId`'ye `'admin'` eklenirse)
- **Bağımlılık:** #3, #5 (tasarım için `arayuz-tasarimci`)
- **Test:** `cd frontend && npm test -- --run && npm run build` + normal kullanıcı vs yönetici rol bazlı görünürlük Vitest testleri.
- **Kapsam dışı:** Arka uç yetki kontrolü (#3, #4A, #4B).

---

### #7 Kapsamlı Auth/RBAC/IDOR güvenlik test paketi  `[test]` `[arka uc]` · Boyut: O · Durum: bekliyor
- **Amaç:** `AUTH_ENABLED=true` modunda tüm yetki matrisini, oturum güvenliğini ve iki kullanıcı arası veri izolasyonunu (IDOR) otomatik testlerle kanıtlamak.
- **Yapılacaklar:**
  - `backend/tests/test_auth_rbac_idor.py` (yeni) oluştur:
    - **Girişsiz erişim:** `/api/health` → `200`; `/auth/me` → `200 (authenticated=false)`; temsili tüm `/api/*` uçları (portfolio, duel, spot, interest, options, alerts, backtest, ai, market, admin) → `401`; `/ws/market` → reddedilir (`4401`).
    - **OAuth & CSRF:** Eksik/uyuşmayan `state` → `400`; `email_verified=False` → hata; `ADMIN_EMAIL` otomatik `admin/active`; yeni kullanıcı `user/pending`.
    - **Pending & Rejected:** Her iki durumdaki kullanıcının `/auth/me` ve `/auth/logout` dışında tüm `/api/*` uçlarında `403` ve `/ws/market` üzerinde `4403` aldığını doğrula.
    - **RBAC (Normal kullanıcı vs Admin):** Normal kullanıcının `/api/ai/llm-settings` (GET/PUT), `/api/ai/llm-test`, `/api/ai/llm-models`, `/api/ai/config` (GET/PUT), `/api/portfolio/settings` (GET/PUT), `/api/options/auto-trade`, `/api/admin/users*` uçlarında `403` aldığını; admin'in `200` aldığını doğrula.
    - **IDOR / Çoklu kullanıcı izolasyonu:** İki onaylı normal kullanıcı (A ve B) oluştur; A'nın spot emri, opsiyon emri, faiz yatırması, alarmı, backtest koşusu, YZ turu ve `/ws/market` tick'inin B'ye sızmadığını; B'nin A'ya ait `position_id`/`alert_id`/`run_id` üzerinde işlem yapamadığını (`403`/`404`) ve B'nin `reset`/`top-up` işlemlerinin A'yı etkilemediğini doğrula.
    - **Günlük YZ limiti:** Normal kullanıcı `ai_daily_manual_limit` (örn. 2 veya 3) kez `POST /api/ai/run` çalıştırdıktan sonraki denemede `429` alır; admin etkilenmez.
    - **Geriye dönük uyumluluk:** `pytest -v` ile mevcut 101 test + yeni testlerin tamamının yeşil geçtiğini ve `ruff check app tests` temiz olduğunu doğrula.
- **Kabul ölçütleri:**
  - [ ] `backend/tests/test_auth_rbac_idor.py` içindeki tüm senaryolar `AUTH_ENABLED=true` ile geçer.
  - [ ] Mevcut 101 backend testinin tamamı sıfır regresyonla geçer.
  - [ ] `ruff check app tests` sıfır uyarıyla tamamlanır.
- **Etkilenen dosyalar:**
  - `backend/tests/test_auth_rbac_idor.py` (yeni)
- **Bağımlılık:** #1, #2, #3, #4A, #4B
- **Test:** `cd backend && pytest -v && ruff check app tests`
- **Kapsam dışı:** Üretim sunucusuna yayın.

---

### #8 Altyapı ortam değişkenleri, Docker Compose ve dokümantasyon güncellemesi  `[altyapi]` `[belge]` · Boyut: K · Durum: bekliyor
- **Amaç:** Yeni Google OAuth, oturum ve opsiyonel SMTP ortam değişkenlerini `.env.example` ve `docker-compose.yml` içine güvenli varsayılanlarla eklemek; kurulum/işletim ve yazılım tasarımı belgelerini güncellemek.
- **Yapılacaklar:**
  - `.env.example` güncelle: `AUTH_ENABLED=true`, `ADMIN_EMAIL=tuncay.arpaci@gmail.com`, `APP_BASE_URL=https://...`, `SESSION_SECRET=` (üretimde en az 32 byte rastgele değer notu), `GOOGLE_CLIENT_ID=`, `GOOGLE_CLIENT_SECRET=`, `AI_DAILY_MANUAL_LIMIT=3`, opsiyonel `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_USE_TLS`.
  - `docker-compose.yml` (`docker-compose.yml:17-35`): Aynı ortam değişkenlerini `environment:` bölümüne ekle; `mem_limit: 384m` ve `healthcheck` (`/api/health` girişsiz erişilebilir) bozulmadığını doğrula.
  - `docs/sistem/YAZILIM_TASARIMI.md` ve `CLAUDE.md` (gerekirse) içine çoklu kullanıcı kimlik doğrulama ve yetki matrisi özetini ekle.
  - Google Cloud Console'da eklenecek Authorized Redirect URI (`{APP_BASE_URL}/auth/google/callback`) kurulum notunu belgeye yaz.
- **Kabul ölçütleri:**
  - [ ] `docker compose config` hatasız doğrulanır; yeni auth ortam değişkenleri konteynere doğru aktarılır.
  - [ ] Canlı konteynerde `GET /api/health` girişsiz `200 OK` döner (Docker healthcheck çalışır) ve bellek kullanımı `384m` limitinin güvenli altındadır (`< 250 MB`).
  - [ ] `.env.example` içinde gerçek sır/anahtar bulunmaz; tüm yeni değişkenler açıklamalıdır.
- **Etkilenen dosyalar:**
  - `.env.example:1-42`
  - `docker-compose.yml:17-46`
  - `docs/sistem/YAZILIM_TASARIMI.md`
- **Bağımlılık:** #1, #2 (belge son kontrolü için #6, #7 sonrası)
- **Test:** `docker compose config` + (yerel Docker duman testi) `docker compose up --build -d` ve `curl -f http://localhost:8000/api/health`.
- **Kapsam dışı:** Hostinger sunucusuna canlı yayın (`yayinci` ayrı görevdir).

---

## Sıra ve paralellik

```mermaid
flowchart LR
    I1["#1 DB v7 Migration & Config"] --> I2["#2 Google OAuth, Session & Deps"]
    I2 --> I3["#3 Admin Users API"]
    I2 --> I4A["#4A Portföy/İşlem/Alarm RBAC & IDOR"]
    I4A --> I4B["#4B WS/Market & AI RBAC + Günlük Limit"]
    I3 --> I7["#7 Auth/RBAC/IDOR Test Paketi"]
    I4B --> I7
    I2 --> I5["#5 Ön Yüz Oturum Kapısı [ön yüz]"]
    I4B --> I5
    I3 --> I6["#6 Ön Yüz Rol Gizleme & Admin Paneli [ön yüz]"]
    I5 --> I6
    I6 --> I8["#8 Compose, .env & Dokümantasyon"]
    I7 --> I8
```

**Paralellik notları:**
- `#1` tamamlandıktan sonra `#2` başlar.
- `#2` tamamlandıktan sonra **`#3` (`/api/admin/users`)** ile **`#4A` (Portföy/İşlem RBAC & IDOR)** birbirinden farklı dosyalara dokunduğu için **paralel** yürütülebilir (`main.py` satır çakışmasını önlemek için router kaydı sırayla birleştirilir).
- `#4A` bitince `#4B` çalışır (`duel.py` ortak dosya olduğu için `#4A` ve `#4B` paralel koşmaz).
- Ön yüz şablonları (`arayuz-tasarimci`) `#2`–`#4` sürerken paralel hazırlanabilir; kullanıcı şablonu seçtikten sonra `#5` → `#6` sırayla kodlanır.
- `#7` (backend güvenlik testi) ile `#5`/`#6` (ön yüz) farklı dizinlerde (`backend/tests/` vs `frontend/`) olduğu için **paralel** yürütülebilir.

---

## Riskler

1. **Veri kaybı ve FK kırılması (v7 migration):** `portfolios` tablosu 7 farklı tablo tarafından `FOREIGN KEY` ile referanslanıyor (`spot_positions`, `interest_accounts`, `interest_ledger`, `trades`, `equity_snapshots`, `option_positions`, `ai_decision_logs`). Rebuild sırasında `PRAGMA foreign_keys = OFF` + transaction + sonrasında `PRAGMA foreign_key_check` zorunludur. Canlıya almadan önce `VACUUM INTO` ile yedek alınmalıdır.
2. **WebSocket veri sızıntısı (IDOR):** Mevcut `/ws/market` herkes için sabit `"USER"` ve `"AI"` portföyünü yayınlıyor (`backend/app/routers/market.py:60-61`). Çoklu kullanıcıda her WS bağlantısı mutlaka kendi `user_id` bağlamıyla tick üretmeli ve bağlantıda oturum çerezi doğrulanmalıdır.
3. **LLM maliyet ve kota patlaması:** Çoklu kullanıcıda her onaylı kullanıcının arka plan YZ zamanlayıcısı otomatik açık başlarsa LLM API maliyeti katlanır. Yeni kullanıcıların `U{id}_AI` portföyü varsayılan `ai_enabled=0` açılmalı ve manuel `POST /api/ai/run` günlük limitle (`AI_DAILY_MANUAL_LIMIT`) sınırlandırılmalıdır.
4. **Geriye dönük uyumluluk (101 test ve frontend polling):** `AUTH_ENABLED=false` test modu olmazsa mevcut 101 test kırılır. Ayrıca normal kullanıcıda `usePortfolio.ts:58` hâlâ `/api/portfolio/settings` çağırırsa her 10 saniyede bir `403` hata fırtınası oluşur; bu çağrı `isAdmin` ile koşullandırılmalı ve `spot_fee_pct` bilgisi `/api/portfolio/summary` içinde dönmelidir.
5. **Oturum çerezi ve ters vekil (Caddy / CORS):** Prodüksiyonda Caddy arkasında HTTPS sonlandırıldığı için `Secure=True` çerezler yalnızca HTTPS üzerinden gönderilir; `APP_BASE_URL` `https://` değilse yerel geliştirmede `Secure` bayrağı `app_base_url.startswith("https://")` ile otomatik ayarlanmalıdır.
6. **Sunucu bellek kısıtı (`mem_limit: 384m`):** Ek ağır bağımlılık (örn. `cryptography`, `passlib`, `authlib`) eklenmemeli; saf Python `PyJWT` (veya stdlib `hmac`) + mevcut `httpx` kullanılmalıdır. Çoklu kullanıcı `equity_snapshots` ve WS döngüleri hafif tutulmalıdır.
7. **Admin kendini kilitleme:** Yönetici yanlışlıkla kendi hesabını reddederse sisteme kimse erişemez; `POST /api/admin/users/{id}/reject` içinde kendi hesabını reddetme engeli zorunludur.

import React, { useCallback, useEffect, useState } from 'react';
import type { AuthUser } from '../types/api';

export type AuthGateMode = 'login' | 'pending' | 'rejected';

export interface AuthGateScreenProps {
  mode: AuthGateMode;
  user?: AuthUser | null;
  googleConfigured?: boolean;
  busy?: boolean;
  onRefresh?: () => void;
  onLogout?: () => void;
}

type AuthTheme = 'koyu' | 'acik';

const THEME_STORAGE_KEY = 'ai-portfoy-auth-theme';

function readInitialTheme(): AuthTheme {
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === 'acik' || saved === 'koyu') {
      return saved;
    }
  } catch {
    // localStorage erişilemezse koyu varsayılan
  }
  return 'koyu';
}

const GoogleColorIcon: React.FC = () => (
  <svg
    className="google-login-icon"
    viewBox="0 0 24 24"
    width="20"
    height="20"
    aria-hidden="true"
    focusable="false"
  >
    <path
      fill="#4285F4"
      d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.51h6.45c-.28 1.48-1.12 2.74-2.38 3.58v2.98h3.85c2.25-2.07 3.57-5.13 3.57-8.8z"
    />
    <path
      fill="#34A853"
      d="M12 24c3.24 0 5.95-1.07 7.93-2.91l-3.85-2.98c-1.07.72-2.44 1.15-4.08 1.15-3.14 0-5.8-2.12-6.75-4.97H1.27v3.08C3.24 21.3 7.31 24 12 24z"
    />
    <path
      fill="#FBBC05"
      d="M5.25 14.29A7.18 7.18 0 0 1 4.87 12c0-.79.14-1.56.38-2.29V6.63H1.27A11.98 11.98 0 0 0 0 12c0 1.94.46 3.77 1.27 5.37l3.98-3.08z"
    />
    <path
      fill="#EA4335"
      d="M12 4.75c1.76 0 3.34.61 4.59 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0 7.31 0 3.24 2.7 1.27 6.63l3.98 3.08C6.2 6.87 8.86 4.75 12 4.75z"
    />
  </svg>
);

const BrandMarkIcon: React.FC = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <polyline points="3 17 9 11 13 15 21 7" />
    <polyline points="15 7 21 7 21 13" />
  </svg>
);

const AppCookMarkIcon: React.FC = () => (
  <svg
    className="ac-appcook-isaret"
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 64 64"
    width="24"
    height="24"
    aria-hidden="true"
    focusable="false"
  >
    <rect width="64" height="64" rx="14" fill="#ff8a3d" />
    <path
      fill="#16151d"
      d="M14 32h36v10a8 8 0 0 1-8 8H22a8 8 0 0 1-8-8zM10 24h18v-4h8v4h18v4H10zM40 12h8v8h-8zM48 4h4v4h-4z"
    />
  </svg>
);

function getUserInitial(user?: AuthUser | null): string {
  const src = (user?.name || user?.email || '?').trim();
  return src ? src[0].toUpperCase() : '?';
}

export const AuthGateScreen: React.FC<AuthGateScreenProps> = ({
  mode,
  user,
  googleConfigured = true,
  busy = false,
  onRefresh,
  onLogout,
}) => {
  const [theme, setTheme] = useState<AuthTheme>(() => readInitialTheme());

  useEffect(() => {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // yoksay
    }
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === 'koyu' ? 'acik' : 'koyu'));
  }, []);

  const [brokenAvatar, setBrokenAvatar] = useState<string>();
  const isLight = theme === 'acik';

  return (
    <div
      className="ac-auth-root"
      data-tema={theme}
      data-testid={`auth-gate-${mode}`}
    >
      <div className="ac-sahne">
        <main className="ac-sag" role="main" aria-labelledby="auth-gate-heading">
          <div className="ac-ust-sag">
            <button
              type="button"
              className="ac-tema-btn"
              onClick={toggleTheme}
              data-testid="auth-theme-toggle"
              aria-label={isLight ? 'Koyu temaya geç' : 'Açık temaya geç'}
              title={isLight ? 'Koyu temaya geç' : 'Açık temaya geç'}
            >
              <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                {isLight ? <path d="M21 14A9 9 0 0 1 10 3a9 9 0 1 0 11 11z" /> : (
                  <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1" /></>
                )}
              </svg>
            </button>
          </div>

          <a className="ac-marka" href="/" aria-label="AI-Portföy">
            <span className="ac-isaret" aria-hidden="true">
              <BrandMarkIcon />
            </span>
            <span>
              AI-<b>Portföy</b>
            </span>
          </a>

          <div className="ac-kutu ac-form">
            {mode === 'login' && (
              <>
                <h1 id="auth-gate-heading">Sanal portföyüne giriş yap</h1>
                <p className="ac-alt-baslik">
                  Gerçek piyasa fiyatlarıyla alım satımı dene. Getirini yapay zekâyla karşılaştır.
                </p>

                {googleConfigured === false && (
                  <div className="auth-gate-warning" role="alert">
                    Google OAuth yapılandırılmamış. Lütfen sistem yöneticisiyle iletişime geçin.
                  </div>
                )}

                <a
                  href="/auth/google/login"
                  className="ac-google-btn"
                  data-testid="google-login-btn"
                >
                  <GoogleColorIcon />
                  <span>Google ile devam et</span>
                </a>

                <p className="ac-form-not">
                  Yeni hesaplar yönetici onayından sonra açılır.
                </p>
              </>
            )}

            {mode === 'pending' && (
              <>
                <h1 id="auth-gate-heading">Yönetici Onayı Bekleniyor</h1>

                {user && (
                  <div className="auth-gate-user-box">
                    {user.avatar_url && user.avatar_url !== brokenAvatar ? (
                      <img
                        src={user.avatar_url}
                        alt=""
                        onError={() => setBrokenAvatar(user.avatar_url ?? undefined)}
                        className="auth-gate-avatar"
                        referrerPolicy="no-referrer"
                      />
                    ) : (
                      <div className="auth-gate-avatar auth-gate-avatar-fallback" aria-hidden="true">
                        {getUserInitial(user)}
                      </div>
                    )}
                    <div className="auth-gate-user-meta">
                      <strong className="auth-gate-user-name">{user.name || 'Kullanıcı'}</strong>
                      <span className="auth-gate-user-email mono">{user.email}</span>
                    </div>
                  </div>
                )}

                <p className="auth-gate-desc">
                  Yönetici onayladığında kendi sanal portföyünüz ve YZ rakibiniz otomatik
                  oluşturulacaktır.
                </p>

                <div className="auth-gate-actions">
                  {onRefresh && (
                    <button
                      type="button"
                      className="ac-btn-birincil auth-gate-action-btn"
                      disabled={busy}
                      onClick={onRefresh}
                    >
                      {busy ? 'Kontrol Ediliyor...' : 'Durumu Yenile'}
                    </button>
                  )}
                  {onLogout && (
                    <button
                      type="button"
                      className="ac-btn-ikincil auth-gate-action-btn"
                      disabled={busy}
                      onClick={onLogout}
                    >
                      Çıkış Yap
                    </button>
                  )}
                </div>
              </>
            )}

            {mode === 'rejected' && (
              <>
                <h1 id="auth-gate-heading">Başvuru Onaylanmadı</h1>

                {user && (
                  <div className="auth-gate-user-box">
                    {user.avatar_url && user.avatar_url !== brokenAvatar ? (
                      <img
                        src={user.avatar_url}
                        alt=""
                        onError={() => setBrokenAvatar(user.avatar_url ?? undefined)}
                        className="auth-gate-avatar"
                        referrerPolicy="no-referrer"
                      />
                    ) : (
                      <div className="auth-gate-avatar auth-gate-avatar-fallback" aria-hidden="true">
                        {getUserInitial(user)}
                      </div>
                    )}
                    <div className="auth-gate-user-meta">
                      <strong className="auth-gate-user-name">{user.name || 'Kullanıcı'}</strong>
                      <span className="auth-gate-user-email mono">{user.email}</span>
                    </div>
                  </div>
                )}

                <p className="auth-gate-desc">
                  Hesap başvurunuz yönetici tarafından onaylanmadı. Detaylı bilgi için yöneticiyle
                  iletişime geçebilirsiniz.
                </p>

                <div className="auth-gate-actions">
                  {onLogout && (
                    <button
                      type="button"
                      className="ac-btn-ikincil auth-gate-action-btn"
                      disabled={busy}
                      onClick={onLogout}
                    >
                      Çıkış Yap
                    </button>
                  )}
                </div>
              </>
            )}
          </div>

          <p className="ac-not">
            Tüm işlemler sanaldır. Gerçek para kullanılmaz.
          </p>

          <a
            className="ac-appcook"
            href="https://appcook.store"
            target="_blank"
            rel="noopener noreferrer"
            aria-label="AppCook"
          >
            <AppCookMarkIcon />
            <span>
              <span className="ac-appcook-app">App</span>Cook
            </span>
          </a>
        </main>
      </div>
    </div>
  );
};

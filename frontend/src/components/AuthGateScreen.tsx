import React from 'react';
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
  return (
    <div className="auth-gate-page" data-testid={`auth-gate-${mode}`}>
      <main className="auth-gate-card" role="main" aria-labelledby="auth-gate-heading">
        <div className="auth-gate-brand">
          <div className="auth-gate-logo mono" aria-hidden="true">
            QP
          </div>
          <div>
            <h1 id="auth-gate-heading" className="auth-gate-title">
              AI-PortFöy
            </h1>
            <p className="auth-gate-subtitle">
              Çoklu Varlık Sanal Portföy &amp; Sen vs YZ Terminali
            </p>
          </div>
        </div>

        {mode === 'login' && (
          <div className="auth-gate-body">
            {googleConfigured === false && (
              <div className="auth-gate-warning" role="alert">
                Google OAuth yapılandırılmamış. Lütfen sistem yöneticisiyle iletişime geçin.
              </div>
            )}

            <a
              href="/auth/google/login"
              className="google-login-btn"
              data-testid="google-login-btn"
            >
              <GoogleColorIcon />
              <span>Google ile Giriş Yap</span>
            </a>

            <p className="auth-gate-note">
              Sanal portföy simülasyonudur; yeni üyelikler yönetici onayı gerektirir.
            </p>
          </div>
        )}

        {mode === 'pending' && (
          <div className="auth-gate-body">
            <span className="pill pill-amber auth-gate-status-pill">
              Yönetici Onayı Bekleniyor
            </span>

            {user && (
              <div className="auth-gate-user-box">
                {user.avatar_url ? (
                  <img
                    src={user.avatar_url}
                    alt={user.name || user.email}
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
                  className="btn btn-auto auth-gate-action-btn"
                  disabled={busy}
                  onClick={onRefresh}
                >
                  {busy ? 'Kontrol Ediliyor...' : 'Durumu Yenile'}
                </button>
              )}
              {onLogout && (
                <button
                  type="button"
                  className="btn auth-gate-action-btn"
                  disabled={busy}
                  onClick={onLogout}
                >
                  Çıkış Yap
                </button>
              )}
            </div>
          </div>
        )}

        {mode === 'rejected' && (
          <div className="auth-gate-body">
            <span className="pill pill-rose auth-gate-status-pill">Başvuru Onaylanmadı</span>

            {user && (
              <div className="auth-gate-user-box">
                <div className="auth-gate-avatar auth-gate-avatar-fallback" aria-hidden="true">
                  {getUserInitial(user)}
                </div>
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
                  className="btn auth-gate-action-btn"
                  disabled={busy}
                  onClick={onLogout}
                >
                  Çıkış Yap
                </button>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  );
};

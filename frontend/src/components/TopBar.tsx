import React, { useEffect, useRef, useState } from 'react';
import type { StreamStatus } from '../hooks/useMarketStream';
import type { AuthUser } from '../types/api';
import { formatUtcTime } from '../utils/format';

interface TopBarProps {
  children: React.ReactNode;
  streamStatus: StreamStatus;
  usdTryRate: number | null;
  autoTradeEnabled: boolean;
  autoTradeBusy: boolean;
  aiRunBusy: boolean;
  triggeredAlertsCount?: number;
  isAdmin?: boolean;
  authEnabled?: boolean;
  user?: AuthUser | null;
  pendingUsersCount?: number;
  onRunAiTurn: () => void;
  onToggleAutoTrade: () => void;
  onOpenSettings: () => void;
  onOpenAdminUsers?: () => void;
  onLogout?: () => void;
  onOpenAssistant?: () => void;
  onOpenAlerts?: () => void;
}

export const TopBar: React.FC<TopBarProps> = ({
  children,
  streamStatus,
  usdTryRate,
  autoTradeEnabled,
  autoTradeBusy,
  aiRunBusy,
  triggeredAlertsCount = 0,
  isAdmin = true,
  authEnabled = false,
  user = null,
  pendingUsersCount = 0,
  onRunAiTurn,
  onToggleAutoTrade,
  onOpenSettings,
  onOpenAdminUsers,
  onLogout,
  onOpenAssistant,
  onOpenAlerts,
}) => {
  const [open, setOpen] = useState(false);
  const [broken, setBroken] = useState<string>();
  const [utcNow, setUtcNow] = useState(formatUtcTime);
  const menu = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const initials = (user?.name || user?.email || 'Hesap').trim().split(/\s+/)
    .slice(0, 2).map(part => part.charAt(0)).join('').toLocaleUpperCase('tr-TR');

  useEffect(() => {
    if (!open) return;
    setUtcNow(formatUtcTime());
    const timer = window.setInterval(() => setUtcNow(formatUtcTime()), 1000);
    const dismiss = (event: Event) => {
      if (!menu.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('focusin', dismiss);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('pointerdown', dismiss);
      document.removeEventListener('focusin', dismiss);
    };
  }, [open]);

  function closeMenu() {
    setOpen(false);
    trigger.current?.focus();
  }

  return (
    <>
      <header className="app-head">
        <h1 className="app-brand">
          <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M3 17l6-6 4 4 8-8m-6 0h6v6" />
          </svg>
          <span>AI-Portföy<small>Sanal portföy</small></span>
        </h1>
        {children}
        <div className="app-actions">
          {onOpenAlerts && (
            <button type="button" onClick={onOpenAlerts} aria-label="Fiyat ve Teknik Alarmlar"
              title="Alarmlar" data-testid="topbar-alerts-btn">
              <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M6 9a6 6 0 0 1 12 0c0 6 3 7 3 8H3c0-1 3-2 3-8M10 21h4" />
              </svg>
              {triggeredAlertsCount > 0 && (
                <span className="app-count" data-testid="topbar-alerts-badge">
                  {triggeredAlertsCount > 99 ? '99+' : triggeredAlertsCount}
                </span>
              )}
            </button>
          )}
          {onOpenAssistant && (
            <button type="button" className="app-assistant" onClick={onOpenAssistant}
              aria-label="Portföy ve Piyasa Asistanı" title="Asistan">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" aria-hidden="true">
                <path d="M10 4q1 8 9 9-8 1-9 9-1-8-9-9 8-1 9-9zM19 1v7m-3.5-3.5h7" />
              </svg>
              <span>Asistan</span>
            </button>
          )}
          <div className="account" ref={menu} onKeyDown={event => {
            if (event.key === 'Escape' && open) closeMenu();
          }}>
            <button type="button" aria-label="Hesap menüsü" title="Hesap menüsü"
              ref={trigger} aria-expanded={open} aria-controls={open ? 'account-options' : undefined}
              data-testid="topbar-user-pill" onClick={() => setOpen(value => !value)}>
              {user?.avatar_url && broken !== user.avatar_url ? (
                <img src={user.avatar_url} alt="" onError={() => setBroken(user.avatar_url ?? undefined)} referrerPolicy="no-referrer" />
              ) : <span className="account-initials">{initials}</span>}
              <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M3 6l5 5 5-5" /></svg>
              {isAdmin && pendingUsersCount > 0 && (
                <span className="app-count" data-testid="topbar-admin-badge">{pendingUsersCount}</span>
              )}
            </button>
            {open && (
              <div className="account-options" id="account-options" onClick={event => {
                if ((event.target as Element).closest('button')) closeMenu();
              }}>
                <strong>{user?.name || user?.email || 'Hesap'}</strong>
                {isAdmin && <button type="button" onClick={onOpenSettings}>Ayarlar</button>}
                {isAdmin && authEnabled && onOpenAdminUsers && (
                  <button type="button" onClick={onOpenAdminUsers} data-testid="topbar-admin-btn">
                    Kullanıcı Yönetimi {pendingUsersCount > 0 && <span>({pendingUsersCount})</span>}
                  </button>
                )}
                <button type="button" disabled={aiRunBusy} onClick={onRunAiTurn}>
                  {aiRunBusy ? 'YZ çalışıyor…' : 'YZ Turu Çalıştır'}
                </button>
                {isAdmin && (
                  <button type="button" disabled={autoTradeBusy} onClick={onToggleAutoTrade}>
                    {autoTradeEnabled ? 'Otomatik işlemi durdur' : 'Otomatik işlemi başlat'}
                  </button>
                )}
                <div className="account-info">
                  <span>{utcNow}</span>
                  {usdTryRate != null && usdTryRate > 0 && <span>USD/TRY {usdTryRate.toFixed(2)}</span>}
                </div>
                {authEnabled && onLogout && (
                  <button type="button" onClick={onLogout} data-testid="topbar-logout-btn">Çıkış Yap</button>
                )}
              </div>
            )}
          </div>
        </div>
      </header>
      {(streamStatus !== 'live' || (isAdmin && autoTradeEnabled)) && (
        <div className="app-status">
          {streamStatus !== 'live' && (
            <span role="status">{streamStatus === 'reconnecting'
              ? 'Canlı fiyatlara yeniden bağlanılıyor…' : 'Canlı bağlantı kesildi. Fiyatlar gecikebilir.'}</span>
          )}
          {isAdmin && autoTradeEnabled && (
            <button type="button" disabled={autoTradeBusy} onClick={onToggleAutoTrade}>
              Otomatik işlem açık <strong>Durdur</strong>
            </button>
          )}
        </div>
      )}
    </>
  );
};

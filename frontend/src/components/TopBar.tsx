import React, { useEffect, useState } from 'react';
import type { StreamStatus } from '../hooks/useMarketStream';
import type { AuthUser } from '../types/api';
import { formatUtcTime } from '../utils/format';

interface TopBarProps {
  compact?: boolean;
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
  compact = false,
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
  const [utcNow, setUtcNow] = useState<string>(() => formatUtcTime());

  useEffect(() => {
    if (compact) return;
    const id = window.setInterval(() => {
      setUtcNow(formatUtcTime());
    }, 1000);
    return () => window.clearInterval(id);
  }, [compact]);

  const streamBadge =
    streamStatus === 'live'
      ? { cls: 'pill-live', label: 'CANLI AKIŞ' }
      : streamStatus === 'reconnecting'
        ? { cls: 'pill-reconnecting', label: 'YENİDEN BAĞLANIYOR' }
        : { cls: 'pill-offline', label: 'BAĞLANTI YOK (REST YEDEK)' };

  return (
    <header className="topbar">
      <div className="brand-group">
        <div className="brand-logo" aria-hidden="true">
          AP
        </div>
        <div>
          <div className="brand-title-row">
            <h1 className="brand-title">AI-Portföy</h1>
            <span className="pill pill-neutral">SANAL PORTFÖY</span>
            <span className={`pill ${streamBadge.cls}`}>{streamBadge.label}</span>
          </div>
        </div>
      </div>

      <div className="topbar-actions">
        {!compact && <div className="clock-chip" aria-label="UTC Saati">
          {utcNow}
        </div>}
        {!compact && typeof usdTryRate === 'number' && usdTryRate > 0 && (
          <span className="pill pill-amber mono" aria-label="Canlı USD TRY Kuru">
            USD/TRY {usdTryRate.toFixed(2)}
          </span>
        )}
        {onOpenAlerts && (
          <button
            type="button"
            className="btn btn-alerts"
            onClick={onOpenAlerts}
            aria-label="Fiyat ve Teknik Alarmlar"
            title="Fiyat ve Teknik Alarmlar"
            data-testid="topbar-alerts-btn"
          >
            <span aria-hidden="true">🔔</span>
            {triggeredAlertsCount > 0 && (
              <span className="alert-badge-dot mono" data-testid="topbar-alerts-badge">
                {triggeredAlertsCount > 99 ? '99+' : triggeredAlertsCount}
              </span>
            )}
          </button>
        )}
        {onOpenAssistant && (
          <button
            type="button"
            className="btn btn-assistant"
            onClick={onOpenAssistant}
            aria-label="Portföy ve Piyasa Asistanı"
          >
            ✨ Asistan
          </button>
        )}
        {!compact && (
          <button
            type="button"
            className="btn btn-ai"
            disabled={aiRunBusy}
            onClick={onRunAiTurn}
          >
            {aiRunBusy ? 'YZ Çalışıyor...' : 'YZ Turu Çalıştır'}
          </button>
        )}
        {isAdmin && (!compact || autoTradeEnabled) && (
          <button
            type="button"
            className="btn btn-auto"
            aria-pressed={autoTradeEnabled}
            disabled={autoTradeBusy}
            onClick={onToggleAutoTrade}
          >
            {autoTradeEnabled ? '⚡ Otomatik İşlem: AKTİF' : '⏸ Otomatik İşlem: KAPALI'}
          </button>
        )}
        {isAdmin && authEnabled && onOpenAdminUsers && (
          <button
            type="button"
            className="btn btn-admin"
            onClick={onOpenAdminUsers}
            aria-label="Kullanıcı Yönetimi"
            data-testid="topbar-admin-btn"
          >
            <span>👥 Yönetim</span>
            {pendingUsersCount > 0 && (
              <span className="admin-badge-dot mono" data-testid="topbar-admin-badge">
                {pendingUsersCount > 99 ? '99+' : pendingUsersCount}
              </span>
            )}
          </button>
        )}
        {isAdmin && (
          <button type="button" className="btn" onClick={onOpenSettings} aria-label="Ayarlar">
            ⚙ Ayarlar
          </button>
        )}
        {authEnabled && user && (
          <div className="user-pill" data-testid="topbar-user-pill">
            {user.avatar_url ? (
              <img
                src={user.avatar_url}
                alt={user.name || user.email}
                className="user-pill-avatar"
                referrerPolicy="no-referrer"
              />
            ) : (
              <span className="user-pill-avatar user-pill-avatar-fallback" aria-hidden="true">
                {(user.name || user.email || '?').trim().charAt(0).toUpperCase()}
              </span>
            )}
            <span className="user-pill-name">{user.name || user.email}</span>
            {onLogout && (
              <button
                type="button"
                className="user-pill-logout"
                onClick={onLogout}
                aria-label="Çıkış Yap"
                data-testid="topbar-logout-btn"
              >
                Çıkış
              </button>
            )}
          </div>
        )}
      </div>
    </header>
  );
};

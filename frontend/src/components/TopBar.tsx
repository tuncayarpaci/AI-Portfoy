import React, { useEffect, useState } from 'react';
import type { StreamStatus } from '../hooks/useMarketStream';
import { formatUtcTime } from '../utils/format';

interface TopBarProps {
  streamStatus: StreamStatus;
  usdTryRate: number | null;
  autoTradeEnabled: boolean;
  autoTradeBusy: boolean;
  aiRunBusy: boolean;
  onRunAiTurn: () => void;
  onToggleAutoTrade: () => void;
  onOpenSettings: () => void;
  onOpenAssistant?: () => void;
}

export const TopBar: React.FC<TopBarProps> = ({
  streamStatus,
  usdTryRate,
  autoTradeEnabled,
  autoTradeBusy,
  aiRunBusy,
  onRunAiTurn,
  onToggleAutoTrade,
  onOpenSettings,
  onOpenAssistant,
}) => {
  const [utcNow, setUtcNow] = useState<string>(() => formatUtcTime());

  useEffect(() => {
    const id = window.setInterval(() => {
      setUtcNow(formatUtcTime());
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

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
          <p className="brand-sub">
            BIST • Dünya Borsaları • Kripto • Altın &amp; Emtia • Faiz • Sen vs YZ
          </p>
        </div>
      </div>

      <div className="topbar-actions">
        <div className="clock-chip" aria-label="UTC Saati">
          {utcNow}
        </div>
        {typeof usdTryRate === 'number' && usdTryRate > 0 && (
          <span className="pill pill-amber mono" aria-label="Canlı USD TRY Kuru">
            USD/TRY {usdTryRate.toFixed(2)}
          </span>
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
        <button
          type="button"
          className="btn btn-ai"
          disabled={aiRunBusy}
          onClick={onRunAiTurn}
        >
          {aiRunBusy ? 'YZ Çalışıyor...' : 'YZ Turu Çalıştır'}
        </button>
        <button
          type="button"
          className="btn btn-auto"
          aria-pressed={autoTradeEnabled}
          disabled={autoTradeBusy}
          onClick={onToggleAutoTrade}
        >
          {autoTradeEnabled ? '⚡ Otomatik İşlem: AKTİF' : '⏸ Otomatik İşlem: KAPALI'}
        </button>
        <button type="button" className="btn" onClick={onOpenSettings} aria-label="Ayarlar">
          ⚙ Ayarlar
        </button>
      </div>
    </header>
  );
};

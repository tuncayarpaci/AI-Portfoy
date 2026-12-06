import React, { useEffect, useRef, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { PortfolioSettings, ResetScope } from '../types/api';

interface SettingsModalProps {
  open: boolean;
  settings: PortfolioSettings | null;
  onClose: () => void;
  onSaved: (message: string) => void;
  onResetDone: (message: string) => void;
  onError: (message: string) => void;
}

export const SettingsModal: React.FC<SettingsModalProps> = ({
  open,
  settings,
  onClose,
  onSaved,
  onResetDone,
  onError,
}) => {
  const [form, setForm] = useState<PortfolioSettings>({
    initial_balance_usd: 1000,
    max_open_positions: 4,
    max_window_risk_usd: 100,
    min_edge_bps: 250,
    max_spread_pct: 6,
    tp_pct: 35,
    sl_pct: 40,
    spot_fee_pct: 0.1,
    kelly_fraction: 0.25,
    default_trade_usd: 25,
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  const [resetStep, setResetStep] = useState<0 | 1>(0);
  const [resetBalance, setResetBalance] = useState<number>(1000);
  const [resetScope, setResetScope] = useState<ResetScope>('BOTH');
  const [resetting, setResetting] = useState(false);

  const firstInputRef = useRef<HTMLInputElement | null>(null);
  const cancelResetRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!open) return;
    if (settings) {
      setForm({
        initial_balance_usd: settings.initial_balance_usd,
        max_open_positions: settings.max_open_positions,
        max_window_risk_usd: settings.max_window_risk_usd,
        min_edge_bps: settings.min_edge_bps,
        max_spread_pct: settings.max_spread_pct,
        tp_pct: settings.tp_pct,
        sl_pct: settings.sl_pct,
        spot_fee_pct: settings.spot_fee_pct,
        kelly_fraction: settings.kelly_fraction,
        default_trade_usd: settings.default_trade_usd,
      });
      setResetBalance(settings.initial_balance_usd || 1000);
    }
    setErrors({});
    setResetStep(0);
    setResetScope('BOTH');
    window.setTimeout(() => firstInputRef.current?.focus(), 0);
  }, [open, settings]);

  useEffect(() => {
    if (resetStep === 1) {
      window.setTimeout(() => cancelResetRef.current?.focus(), 0);
    }
  }, [resetStep]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const validate = (): boolean => {
    const next: Record<string, string> = {};
    if (form.max_open_positions < 1 || form.max_open_positions > 20) {
      next.max_open_positions = '1 ile 20 arasında olmalı';
    }
    if (form.max_window_risk_usd <= 0 || form.max_window_risk_usd > 100000) {
      next.max_window_risk_usd = '0 ile 100,000 arasında olmalı';
    }
    if (form.min_edge_bps < 0 || form.min_edge_bps > 3000) {
      next.min_edge_bps = '0 ile 3000 bps arasında olmalı';
    }
    if (form.max_spread_pct < 0.5 || form.max_spread_pct > 50) {
      next.max_spread_pct = '0.5 ile 50 arasında olmalı';
    }
    if (form.tp_pct < 5 || form.tp_pct > 500) {
      next.tp_pct = '5 ile 500 arasında olmalı';
    }
    if (form.sl_pct < 5 || form.sl_pct > 95) {
      next.sl_pct = '5 ile 95 arasında olmalı';
    }
    if (form.spot_fee_pct < 0 || form.spot_fee_pct > 5) {
      next.spot_fee_pct = '0 ile 5 arasında olmalı';
    }
    if (form.kelly_fraction <= 0 || form.kelly_fraction > 1) {
      next.kelly_fraction = '0.01 ile 1.0 arasında olmalı';
    }
    if (form.default_trade_usd <= 0 || form.default_trade_usd > 100000) {
      next.default_trade_usd = 'Pozitif bir USD tutarı olmalı';
    }
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validate()) return;
    setSaving(true);
    try {
      await apiClient.updatePortfolioSettings({
        max_open_positions: form.max_open_positions,
        max_window_risk_usd: form.max_window_risk_usd,
        min_edge_bps: form.min_edge_bps,
        max_spread_pct: form.max_spread_pct,
        tp_pct: form.tp_pct,
        sl_pct: form.sl_pct,
        spot_fee_pct: form.spot_fee_pct,
        kelly_fraction: form.kelly_fraction,
        default_trade_usd: form.default_trade_usd,
      });
      onSaved('Risk kalkanları ve işlem parametreleri güncellendi');
      onClose();
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Ayarlar kaydedilemedi');
    } finally {
      setSaving(false);
    }
  };

  const scopeLabel =
    resetScope === 'BOTH'
      ? 'İki portföy (Sen + Yapay Zekâ)'
      : resetScope === 'USER'
        ? 'Sadece senin portföyün'
        : 'Sadece Yapay Zekâ portföyü';

  const handleConfirmReset = async () => {
    if (!Number.isFinite(resetBalance) || resetBalance < 50) {
      onError('Başlangıç bakiyesi en az $50 olmalıdır.');
      return;
    }
    setResetting(true);
    try {
      await apiClient.resetPortfolio(resetBalance, resetScope);
      onResetDone(`${scopeLabel} $${resetBalance.toFixed(2)} nakit ile sıfırlandı`);
      onClose();
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Portföy sıfırlanamadı');
    } finally {
      setResetting(false);
    }
  };

  const updateNum = (field: keyof PortfolioSettings, raw: string) => {
    setForm((prev) => ({ ...prev, [field]: Number(raw) }));
  };

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="settings-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-card">
        <div className="modal-header">
          <h2 id="settings-modal-title" className="panel-title">
            ⚙ Terminal &amp; Risk Kalkanı Ayarları
          </h2>
          <button type="button" className="btn" onClick={onClose} aria-label="Kapat">
            ✕
          </button>
        </div>

        <form onSubmit={handleSave}>
          <div className="form-row" style={{ marginBottom: 10 }}>
            <div className="field">
              <label htmlFor="setMaxOpen">Maks. Açık Opsiyon (1–20)</label>
              <input
                ref={firstInputRef}
                id="setMaxOpen"
                type="number"
                value={form.max_open_positions}
                onChange={(e) => updateNum('max_open_positions', e.target.value)}
              />
              {errors.max_open_positions && <div className="field-error">{errors.max_open_positions}</div>}
            </div>
            <div className="field">
              <label htmlFor="setWinRisk">Maks. Pencere Riski ($)</label>
              <input
                id="setWinRisk"
                type="number"
                step="5"
                value={form.max_window_risk_usd}
                onChange={(e) => updateNum('max_window_risk_usd', e.target.value)}
              />
              {errors.max_window_risk_usd && <div className="field-error">{errors.max_window_risk_usd}</div>}
            </div>
          </div>

          <div className="form-row" style={{ marginBottom: 10 }}>
            <div className="field">
              <label htmlFor="setMinEdge">Min Net Edge (bps)</label>
              <input
                id="setMinEdge"
                type="number"
                step="10"
                value={form.min_edge_bps}
                onChange={(e) => updateNum('min_edge_bps', e.target.value)}
              />
              {errors.min_edge_bps && <div className="field-error">{errors.min_edge_bps}</div>}
            </div>
            <div className="field">
              <label htmlFor="setMaxSpread">Maks. Spread (%)</label>
              <input
                id="setMaxSpread"
                type="number"
                step="0.5"
                value={form.max_spread_pct}
                onChange={(e) => updateNum('max_spread_pct', e.target.value)}
              />
              {errors.max_spread_pct && <div className="field-error">{errors.max_spread_pct}</div>}
            </div>
          </div>

          <div className="form-row" style={{ marginBottom: 10 }}>
            <div className="field">
              <label htmlFor="setTp">Opsiyon TP (%)</label>
              <input
                id="setTp"
                type="number"
                step="1"
                value={form.tp_pct}
                onChange={(e) => updateNum('tp_pct', e.target.value)}
              />
              {errors.tp_pct && <div className="field-error">{errors.tp_pct}</div>}
            </div>
            <div className="field">
              <label htmlFor="setSl">Opsiyon SL (%)</label>
              <input
                id="setSl"
                type="number"
                step="1"
                value={form.sl_pct}
                onChange={(e) => updateNum('sl_pct', e.target.value)}
              />
              {errors.sl_pct && <div className="field-error">{errors.sl_pct}</div>}
            </div>
          </div>

          <div className="form-row" style={{ marginBottom: 10 }}>
            <div className="field">
              <label htmlFor="setSpotFee">Spot Komisyon (%)</label>
              <input
                id="setSpotFee"
                type="number"
                step="0.01"
                value={form.spot_fee_pct}
                onChange={(e) => updateNum('spot_fee_pct', e.target.value)}
              />
              {errors.spot_fee_pct && <div className="field-error">{errors.spot_fee_pct}</div>}
            </div>
            <div className="field">
              <label htmlFor="setKelly">Kelly Oranı (0.05–1.0)</label>
              <input
                id="setKelly"
                type="number"
                step="0.05"
                value={form.kelly_fraction}
                onChange={(e) => updateNum('kelly_fraction', e.target.value)}
              />
              {errors.kelly_fraction && <div className="field-error">{errors.kelly_fraction}</div>}
            </div>
          </div>

          <div className="field" style={{ marginBottom: 14 }}>
            <label htmlFor="setDefaultTrade">Varsayılan İşlem Tutarı ($)</label>
            <input
              id="setDefaultTrade"
              type="number"
              step="5"
              value={form.default_trade_usd}
              onChange={(e) => updateNum('default_trade_usd', e.target.value)}
            />
            {errors.default_trade_usd && <div className="field-error">{errors.default_trade_usd}</div>}
          </div>

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginBottom: 18 }}>
            <button type="button" className="btn" onClick={onClose}>
              Kapat
            </button>
            <button type="submit" className="btn btn-auto" disabled={saving}>
              {saving ? 'Kaydediliyor...' : 'Ayarları Kaydet'}
            </button>
          </div>
        </form>

        {/* Tehlikeli Bölge: 2 Adımlı Portföy Sıfırlama */}
        <div
          style={{
            borderTop: '1px solid var(--border)',
            paddingTop: 14,
          }}
        >
          <div className="kpi-label" style={{ color: 'var(--rose-bright)', marginBottom: 8 }}>
            Tehlikeli Bölge — Portföyü Sıfırla
          </div>

          {resetStep === 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div>
                <div style={{ fontSize: 12, color: 'var(--text-secondary)', fontWeight: 600, marginBottom: 6 }}>
                  Sıfırlama Kapsamı
                </div>
                <div className="filter-chips" role="group" aria-label="Sıfırlama kapsamı">
                  {(
                    [
                      ['BOTH', 'İkisini de Sıfırla'],
                      ['USER', 'Sadece Benim'],
                      ['AI', 'Sadece YZ'],
                    ] as const
                  ).map(([scopeKey, label]) => (
                    <button
                      key={scopeKey}
                      type="button"
                      className={`chip ${resetScope === scopeKey ? 'active' : ''}`}
                      aria-pressed={resetScope === scopeKey}
                      onClick={() => setResetScope(scopeKey)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div style={{ display: 'flex', gap: 10, alignItems: 'flex-end', flexWrap: 'wrap' }}>
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="resetBal">Yeni Başlangıç Bakiyesi (USD)</label>
                  <input
                    id="resetBal"
                    type="number"
                    min={50}
                    step={50}
                    value={resetBalance}
                    onChange={(e) => setResetBalance(Number(e.target.value))}
                  />
                </div>
                <button
                  type="button"
                  className="btn btn-danger"
                  onClick={() => setResetStep(1)}
                >
                  Portföyü Sıfırla...
                </button>
              </div>
            </div>
          ) : (
            <div
              className="fv-box"
              style={{ borderColor: 'var(--rose-border)', background: 'rgba(239, 68, 68, 0.08)' }}
            >
              <p style={{ margin: '0 0 10px', fontSize: 13 }}>
                <strong>Ne olacak?</strong> <strong>{scopeLabel}</strong> için açık pozisyonlar, işlem geçmişi,
                faiz kasaları ve portföy eğrisi silinir; nakit{' '}
                <strong className="mono">${resetBalance.toFixed(2)}</strong> olarak yeniden başlar ve
                Otomatik İşlem kapatılır.
              </p>
              <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                <button
                  ref={cancelResetRef}
                  type="button"
                  className="btn"
                  onClick={() => setResetStep(0)}
                >
                  Vazgeç
                </button>
                <button
                  type="button"
                  className="btn btn-danger"
                  disabled={resetting}
                  onClick={() => void handleConfirmReset()}
                >
                  {resetting ? 'Sıfırlanıyor...' : 'Evet, Portföyü Sıfırla'}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { AlertCondition, PriceAlertItem } from '../types/api';

export interface AlertsDrawerProps {
  open: boolean;
  initialSymbol?: string;
  onClose: () => void;
  onAlertsChanged?: (triggeredCount: number, activeCount: number) => void;
  onSuccess?: (message: string) => void;
  onError?: (message: string) => void;
}

const CONDITION_OPTIONS: Array<{ value: AlertCondition; label: string; needsPrice: boolean }> = [
  { value: 'PRICE_ABOVE', label: 'Fiyat Üstüne Çıkarsa', needsPrice: true },
  { value: 'PRICE_BELOW', label: 'Fiyat Altına İnerse', needsPrice: true },
  { value: 'TECH_STRONG_BUY', label: 'Teknik: Güçlü Al', needsPrice: false },
  { value: 'TECH_STRONG_SELL', label: 'Teknik: Güçlü Sat', needsPrice: false },
];

function getConditionLabel(cond: AlertCondition | string): string {
  return CONDITION_OPTIONS.find((c) => c.value === cond)?.label ?? cond;
}

function isPriceCondition(cond: AlertCondition): boolean {
  return cond === 'PRICE_ABOVE' || cond === 'PRICE_BELOW';
}

function formatPriceValue(val: number | null | undefined): string {
  if (typeof val !== 'number' || !Number.isFinite(val)) return '—';
  const decimals = Math.abs(val) < 10 ? 4 : 2;
  return val.toLocaleString('tr-TR', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

function formatAlertTime(iso?: string | null): string {
  if (!iso) return '';
  return iso.replace('T', ' ').slice(0, 16);
}

export const AlertsDrawer: React.FC<AlertsDrawerProps> = ({
  open,
  initialSymbol = '',
  onClose,
  onAlertsChanged,
  onSuccess,
  onError,
}) => {
  const [alerts, setAlerts] = useState<PriceAlertItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [symbol, setSymbol] = useState(initialSymbol);
  const [condition, setCondition] = useState<AlertCondition>('PRICE_ABOVE');
  const [targetValue, setTargetValue] = useState('');
  const [note, setNote] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);

  const onAlertsChangedRef = useRef(onAlertsChanged);
  onAlertsChangedRef.current = onAlertsChanged;
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  const syncCounts = useCallback((list: PriceAlertItem[]) => {
    const triggeredCount = list.filter((a) => a.status === 'TRIGGERED').length;
    const activeCount = list.filter((a) => a.status === 'ACTIVE').length;
    onAlertsChangedRef.current?.(triggeredCount, activeCount);
  }, []);

  const loadAlerts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.getAlerts();
      const list = Array.isArray(res.alerts) ? res.alerts : [];
      setAlerts(list);
      onAlertsChangedRef.current?.(
        typeof res.triggered_count === 'number'
          ? res.triggered_count
          : list.filter((a) => a.status === 'TRIGGERED').length,
        typeof res.active_count === 'number'
          ? res.active_count
          : list.filter((a) => a.status === 'ACTIVE').length,
      );
    } catch (err: unknown) {
      const msg = err instanceof ApiError ? err.message : 'Alarmlar yüklenemedi.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    if (initialSymbol) {
      setSymbol(initialSymbol.trim().toUpperCase());
    }
    void loadAlerts();
  }, [open, initialSymbol, loadAlerts]);

  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onCloseRef.current();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open]);

  if (!open) return null;

  const needsPrice = isPriceCondition(condition);
  const triggeredAlerts = alerts.filter((a) => a.status === 'TRIGGERED');
  const activeAlerts = alerts.filter((a) => a.status === 'ACTIVE');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanSymbol = symbol.trim().toUpperCase();
    if (!cleanSymbol) {
      setError('Lütfen bir varlık sembolü girin (örn: THYAO.IS, NVDA, BTCUSDT).');
      return;
    }

    let parsedTarget: number | null = null;
    if (needsPrice) {
      const normalized = targetValue.trim().replace(',', '.');
      const num = Number(normalized);
      if (!normalized || !Number.isFinite(num) || num <= 0) {
        setError("Fiyat alarmları için 0'dan büyük geçerli bir hedef fiyat girin.");
        return;
      }
      parsedTarget = num;
    }

    setSubmitting(true);
    setError(null);
    try {
      const created = await apiClient.createAlert({
        symbol: cleanSymbol,
        condition,
        target_value: needsPrice ? parsedTarget : null,
        note: note.trim(),
      });
      setAlerts((prev) => {
        const next = [created, ...prev];
        syncCounts(next);
        return next;
      });
      setTargetValue('');
      setNote('');
      onSuccess?.(`${created.symbol} için alarm kuruldu`);
    } catch (err: unknown) {
      const msg = err instanceof ApiError ? err.message : 'Alarm oluşturulamadı.';
      setError(msg);
      onError?.(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const handleAcknowledge = async (alertId: number) => {
    if (busyId !== null) return;
    setBusyId(alertId);
    setError(null);
    try {
      const updated = await apiClient.acknowledgeAlert(alertId);
      setAlerts((prev) => {
        const next = prev.map((a) => (a.id === alertId ? updated : a));
        syncCounts(next);
        return next;
      });
      onSuccess?.('Alarm okundu olarak işaretlendi');
    } catch (err: unknown) {
      const msg = err instanceof ApiError ? err.message : 'Alarm güncellenemedi.';
      setError(msg);
      onError?.(msg);
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (alertId: number) => {
    if (busyId !== null) return;
    setBusyId(alertId);
    setError(null);
    try {
      await apiClient.deleteAlert(alertId);
      setAlerts((prev) => {
        const next = prev.filter((a) => a.id !== alertId);
        syncCounts(next);
        return next;
      });
      onSuccess?.('Alarm silindi');
    } catch (err: unknown) {
      const msg = err instanceof ApiError ? err.message : 'Alarm silinemedi.';
      setError(msg);
      onError?.(msg);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div
      className="alerts-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="alerts-drawer-title"
      data-testid="alerts-drawer"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <aside className="alerts-drawer">
        <div className="asset-detail-handle" aria-hidden="true" />

        <header className="asset-detail-head">
          <div className="asset-detail-title-col">
            <div className="asset-detail-symbol-row">
              <h2 id="alerts-drawer-title" className="asset-detail-symbol">
                Alarmlar
              </h2>
              {triggeredAlerts.length > 0 && (
                <span className="pill pill-amber mono">{triggeredAlerts.length} Tetiklendi</span>
              )}
            </div>
            <div className="asset-detail-name">
              Hedef fiyat veya günlük teknik sinyal oluştuğunda anında bildirim
            </div>
          </div>

          <button
            type="button"
            className="asset-detail-close"
            onClick={onClose}
            aria-label="Kapat"
          >
            ✕
          </button>
        </header>

        <div className="alerts-body">
          <details className="new-alert" open={Boolean(initialSymbol) || alerts.length === 0}>
            <summary>Yeni alarm kur</summary>
            <form className="alerts-form" onSubmit={(e) => void handleSubmit(e)}>

              <div className="alerts-form-grid">
                <label className="alerts-field">
                  <span className="alerts-label">Sembol</span>
                  <input
                    id="alert-symbol-input"
                    type="text"
                    className="alerts-input mono"
                    value={symbol}
                    maxLength={20}
                    placeholder="Örn: THYAO.IS, NVDA"
                    autoCapitalize="characters"
                    autoComplete="off"
                    onChange={(e) => setSymbol(e.target.value.toUpperCase())}
                  />
                </label>

                <label className="alerts-field">
                  <span className="alerts-label">Koşul</span>
                  <select
                    id="alert-condition-select"
                    className="alerts-input"
                    value={condition}
                    onChange={(e) => setCondition(e.target.value as AlertCondition)}
                  >
                    {CONDITION_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              {needsPrice && (
                <label className="alerts-field">
                  <span className="alerts-label">Hedef Fiyat</span>
                  <input
                    id="alert-target-input"
                    type="text"
                    inputMode="decimal"
                    className="alerts-input mono"
                    value={targetValue}
                    placeholder="Örn: 350.00"
                    onChange={(e) => setTargetValue(e.target.value)}
                  />
                </label>
              )}

              <label className="alerts-field">
                <span className="alerts-label">Not (isteğe bağlı)</span>
                <input
                  id="alert-note-input"
                  type="text"
                  className="alerts-input"
                  value={note}
                  maxLength={120}
                  placeholder="Örn: Direnç kırılımı takip"
                  onChange={(e) => setNote(e.target.value)}
                />
              </label>

              <button
                type="submit"
                className="btn btn-auto alerts-submit-btn"
                disabled={submitting}
              >
                {submitting ? 'Kuruluyor...' : 'Alarm Kur'}
              </button>
            </form>
          </details>
          {error && <div className="alerts-error" role="alert">{error}</div>}

          {loading ? (
            <div className="alerts-state" data-testid="alerts-loading">
              Alarmlar kontrol ediliyor...
            </div>
          ) : (
            <>
              {triggeredAlerts.length > 0 && (
                <section className="alerts-section" aria-label="Tetiklenen Alarmlar">
                  <div className="alerts-section-head">
                    <h3 className="asset-detail-section-title">Tetiklenen Alarmlar</h3>
                    <span className="pill pill-amber mono">{triggeredAlerts.length}</span>
                  </div>
                  <ul className="alerts-list">
                    {triggeredAlerts.map((item) => (
                      <li
                        key={item.id}
                        className="alert-item is-triggered"
                        data-testid={`alert-item-${item.id}`}
                      >
                        <div className="alert-item-main">
                          <div className="alert-item-top">
                            <strong className="mono">{item.symbol}</strong>
                            <span className="pill pill-amber">
                              {getConditionLabel(item.condition)}
                            </span>
                          </div>
                          <div className="alert-item-meta mono">
                            {item.target_value !== null && (
                              <span>Hedef: {formatPriceValue(item.target_value)}</span>
                            )}
                            {item.triggered_price !== null && (
                              <span className="pos">
                                Tetiklenen: {formatPriceValue(item.triggered_price)}
                              </span>
                            )}
                            {item.triggered_at && <span>{formatAlertTime(item.triggered_at)}</span>}
                          </div>
                          {item.note && <p className="alert-item-note">{item.note}</p>}
                        </div>
                        <div className="alert-item-actions">
                          <button
                            type="button"
                            className="mini-btn mini-btn-buy"
                            disabled={busyId === item.id}
                            onClick={() => void handleAcknowledge(item.id)}
                          >
                            ✓ Okundu
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              <section className="alerts-section" aria-label="Aktif Alarmlar">
                <div className="alerts-section-head">
                  <h3 className="asset-detail-section-title">Aktif Alarmlar</h3>
                  <span className="pill pill-neutral mono">{activeAlerts.length}</span>
                </div>
                {activeAlerts.length === 0 ? (
                  <div className="alerts-state">
                    Henüz aktif alarm yok. Yukarıdan hedef fiyat veya teknik sinyal alarmı kurabilirsiniz.
                  </div>
                ) : (
                  <ul className="alerts-list">
                    {activeAlerts.map((item) => (
                      <li
                        key={item.id}
                        className="alert-item"
                        data-testid={`alert-item-${item.id}`}
                      >
                        <div className="alert-item-main">
                          <div className="alert-item-top">
                            <strong className="mono">{item.symbol}</strong>
                            <span className="pill pill-neutral">
                              {getConditionLabel(item.condition)}
                            </span>
                          </div>
                          <div className="alert-item-meta mono">
                            {item.target_value !== null && (
                              <span>Hedef: {formatPriceValue(item.target_value)}</span>
                            )}
                            {item.created_at && <span>{formatAlertTime(item.created_at)}</span>}
                          </div>
                          {item.note && <p className="alert-item-note">{item.note}</p>}
                        </div>
                        <div className="alert-item-actions">
                          <button
                            type="button"
                            className="mini-btn mini-btn-sell"
                            disabled={busyId === item.id}
                            onClick={() => void handleDelete(item.id)}
                          >
                            Sil
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </>
          )}
        </div>
      </aside>
    </div>
  );
};

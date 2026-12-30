import React, { useEffect, useRef, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { TechnicalSummaryResponse } from '../types/api';
import { formatTry, formatUsd } from '../utils/format';
import { CashPresets } from './CashPresets';

function getOrderTechClass(signal?: string | null): string {
  switch ((signal ?? '').toUpperCase()) {
    case 'STRONG_BUY':
      return 'tech-sig-strong-buy';
    case 'BUY':
      return 'tech-sig-buy';
    case 'STRONG_SELL':
      return 'tech-sig-strong-sell';
    case 'SELL':
      return 'tech-sig-sell';
    default:
      return 'tech-sig-neutral';
  }
}

export interface SpotOrderTarget {
  symbol: string;
  displayName: string;
  currency: 'USD' | 'TRY';
  priceLocal: number;
  priceUsd: number;
  fxRate: number;
  marketOpen: boolean;
  stale: boolean;
  heldQuantity: number;
  initialAction: 'BUY' | 'SELL';
}

export function validSpotPrice(value: number | null | undefined): value is number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0;
}

interface SpotOrderModalProps {
  target: SpotOrderTarget | null;
  cashUsd: number;
  spotFeePct: number;
  onClose: () => void;
  onSuccess: (message: string) => void;
  onError: (message: string) => void;
}

export const SpotOrderModal: React.FC<SpotOrderModalProps> = ({
  target,
  cashUsd,
  spotFeePct,
  onClose,
  onSuccess,
  onError,
}) => {
  const [action, setAction] = useState<'BUY' | 'SELL'>('BUY');
  const [mode, setMode] = useState<'usd' | 'qty'>('usd');
  const [inputVal, setInputVal] = useState<string>('100');
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [techSummary, setTechSummary] = useState<TechnicalSummaryResponse | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!target?.symbol) {
      setTechSummary(null);
      return;
    }
    let cancelled = false;
    setTechSummary(null);
    apiClient
      .getTechnicalSummary(target.symbol, '1d')
      .then((res) => {
        if (!cancelled && res && !res.insufficient_data && res.overall?.label_tr) {
          setTechSummary(res);
        }
      })
      .catch(() => {
        // Non-blocking: teknik özet yüklenemezse gizli kalır
      });
    return () => {
      cancelled = true;
    };
  }, [target?.symbol]);

  useEffect(() => {
    if (!target) return;
    setAction(target.initialAction);
    setMode(target.initialAction === 'SELL' ? 'qty' : 'usd');
    setInputVal(
      target.initialAction === 'SELL' && target.heldQuantity > 0
        ? String(target.heldQuantity)
        : '100',
    );
    setFormError(null);
    window.setTimeout(() => inputRef.current?.focus(), 0);
  }, [target]);

  useEffect(() => {
    if (!target) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [target, onClose]);

  if (!target) return null;

  const { priceUsd, priceLocal, fxRate } = target;
  if (!validSpotPrice(priceUsd) || !validSpotPrice(priceLocal) ||
      (target.currency === 'TRY' && !validSpotPrice(fxRate))) {
    return (
      <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Fiyat alınamadı">
        <div className="modal-card market-order">
          <p role="alert">Geçerli fiyat alınamadı. Sanal işlem yapılamıyor.</p>
          <button type="button" className="btn" autoFocus onClick={onClose}>Kapat</button>
        </div>
      </div>
    );
  }

  const numericVal = Number(inputVal);
  const validNum = Number.isFinite(numericVal) && numericVal > 0;

  const estUsd = validNum ? (mode === 'usd' ? numericVal : numericVal * priceUsd) : 0;
  const estFeeUsd = estUsd * (spotFeePct / 100);
  const estQty = validNum
    ? mode === 'qty'
      ? numericVal
      : Math.max(0, (estUsd - estFeeUsd) / priceUsd)
    : 0;
  const estLocal = target.currency === 'TRY' ? estUsd * fxRate : estUsd;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validNum) {
      setFormError('Geçerli bir pozitif tutar veya adet girin.');
      return;
    }
    if (action === 'BUY' && (mode === 'usd' ? numericVal : estUsd + estFeeUsd) > cashUsd + 1e-9) {
      setFormError(`Yetersiz nakit: mevcut ${formatUsd(cashUsd)}`);
      return;
    }
    if (action === 'SELL' && mode === 'qty' && numericVal > target.heldQuantity + 1e-8) {
      setFormError(`Eldeki adetten fazla satılamaz (mevcut: ${target.heldQuantity.toFixed(4)})`);
      return;
    }

    setSubmitting(true);
    setFormError(null);
    try {
      const res = await apiClient.placeSpotOrder({
        symbol: target.symbol,
        action,
        amount_usd: mode === 'usd' ? numericVal : null,
        quantity: mode === 'qty' ? numericVal : null,
      });
      const verb = action === 'BUY' ? 'ALINDI' : 'SATILDI';
      onSuccess(
        `${target.symbol} ${res.quantity.toFixed(4)} adet ${verb} (${formatUsd(res.gross_usd)}, komisyon ${formatUsd(res.fee_usd)})`,
      );
      onClose();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Spot emri yürütülemedi';
      setFormError(msg);
      onError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="spot-order-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-card market-order">
        <div className="modal-header">
          <div>
            <h2 id="spot-order-title" className="panel-title">
              Sanal işlem · {target.symbol}
            </h2>
            <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 2 }}>
              {target.displayName} •{' '}
              <span className="mono">
                {target.currency === 'TRY'
                  ? `${formatTry(target.priceLocal)} (${formatUsd(target.priceUsd)})`
                  : formatUsd(target.priceUsd)}
              </span>
            </div>
            {techSummary && !techSummary.insufficient_data && techSummary.overall?.label_tr && (
              <div style={{ marginTop: 6 }}>
                <span
                  className={`tech-mini-badge ${getOrderTechClass(techSummary.overall.signal)}`}
                  data-testid="spot-order-tech-badge"
                >
                  Teknik (1G): {techSummary.overall.label_tr}
                </span>
              </div>
            )}
          </div>
          <button type="button" className="btn" onClick={onClose} aria-label="Kapat">
            ✕
          </button>
        </div>

        {(!target.marketOpen || target.stale) && (
          <div
            className="pill pill-amber"
            style={{ width: '100%', justifyContent: 'flex-start', borderRadius: 8, padding: '8px 10px', marginBottom: 12 }}
          >
            {target.stale ? 'Fiyat gecikmeli' : 'Piyasa kapalı'} — Sanal emir son bilinen fiyattan uygulanır.
          </div>
        )}

        <div
          className={`trade-actions${target.heldQuantity > 0 ? ' trade-actions-triple' : ''}`}
          style={{ marginBottom: 12 }}
        >
          <button
            type="button"
            className={`btn ${action === 'BUY' ? 'btn-auto' : ''}`}
            aria-pressed={action === 'BUY'}
            onClick={() => {
              if (action !== 'BUY' || mode !== 'usd') setInputVal('');
              setAction('BUY');
              setMode('usd');
              setFormError(null);
            }}
          >
            Al
          </button>
          <button
            type="button"
            className={`btn ${action === 'SELL' ? 'btn-danger' : ''}`}
            aria-pressed={action === 'SELL'}
            disabled={target.heldQuantity <= 0}
            onClick={() => {
              setAction('SELL');
              setMode('qty');
              setFormError(null);
              if (target.heldQuantity > 0) {
                setInputVal(String(target.heldQuantity));
              }
            }}
          >
            Sat
          </button>
          {target.heldQuantity > 0 && (
            <button
              type="button"
              className="btn btn-danger"
              onClick={() => {
                setAction('SELL');
                setMode('qty');
                setInputVal(String(target.heldQuantity));
                setFormError(null);
              }}
            >
              Tümünü Sat
            </button>
          )}
        </div>

        <form onSubmit={handleSubmit}>
          <div className="filter-chips" style={{ marginBottom: 10 }}>
            <button
              type="button"
              className={`chip ${mode === 'usd' ? 'active' : ''}`}
              onClick={() => {
                if (mode !== 'usd') setInputVal('');
                setMode('usd');
                setFormError(null);
              }}
            >
              USD Tutar
            </button>
            <button
              type="button"
              className={`chip ${mode === 'qty' ? 'active' : ''}`}
              onClick={() => {
                if (mode !== 'qty') setInputVal('');
                setMode('qty');
                setFormError(null);
              }}
            >
              Adet / Gram
            </button>
          </div>

          <div className="field" style={{ marginBottom: 12 }}>
            <label htmlFor="spotOrderInput">
              {mode === 'usd' ? 'Tutar (USD)' : 'Miktar (Adet / Gram / Ons)'}
            </label>
            <input
              ref={inputRef}
              id="spotOrderInput"
              type="number"
              step={mode === 'usd' && action === 'BUY' ? '0.0001' : 'any'}
              min="0"
              value={inputVal}
              onChange={(e) => {
                setInputVal(e.target.value);
                setFormError(null);
              }}
            />
            {formError && <div className="field-error">{formError}</div>}
          </div>

          {action === 'BUY' && (
            <CashPresets cashUsd={cashUsd} disabled={submitting} onSelect={value => {
              setMode('usd');
              setInputVal(value);
              setFormError(null);
            }} />
          )}

          <div
            className="fv-box mono"
            style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: 12, marginBottom: 14 }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-secondary)' }}>Tahmini Miktar:</span>
              <strong>{estQty.toFixed(8)}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-secondary)' }}>USD Karşılığı:</span>
              <strong>{formatUsd(estUsd)}</strong>
            </div>
            {target.currency === 'TRY' && (
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: 'var(--text-secondary)' }}>Yerel (TRY) Karşılığı:</span>
                <strong>{formatTry(estLocal)}</strong>
              </div>
            )}
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-secondary)' }}>Komisyon (%{spotFeePct.toFixed(2)}):</span>
              <strong>{formatUsd(estFeeUsd)}</strong>
            </div>
            {action === 'SELL' && (
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: 'var(--text-secondary)' }}>Eldeki Pozisyon:</span>
                <strong>{target.heldQuantity} adet</strong>
              </div>
            )}
          </div>

          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <button type="button" className="btn" onClick={onClose}>
              Vazgeç
            </button>
            <button
              type="submit"
              className={`btn ${action === 'BUY' ? 'btn-auto' : 'btn-danger'}`}
              disabled={submitting || (action === 'BUY' && !(cashUsd > 0))}
            >
              {submitting
                ? 'İşleniyor...'
                : action === 'BUY'
                  ? `Sanal alım (${target.symbol})`
                  : `Sanal satış (${target.symbol})`}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

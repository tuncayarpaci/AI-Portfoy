import React, { useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { MarketTick, PortfolioSettings } from '../types/api';
import { formatDurationSec, formatUsd } from '../utils/format';
import { CoinOptionCard } from './CoinOptionCard';

const COINS = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'XRPUSDT'] as const;
const QUICK_STAKES = [10, 25, 50, 100];

interface CryptoQuantTabProps {
  tick: MarketTick | null;
  cashUsd: number;
  settings: PortfolioSettings | null;
  onOrderSuccess: (message: string) => void;
  onOrderError: (message: string) => void;
}

export const CryptoQuantTab: React.FC<CryptoQuantTabProps> = ({
  tick,
  cashUsd,
  settings,
  onOrderSuccess,
  onOrderError,
}) => {
  const [stakeUsd, setStakeUsd] = useState<number>(25);
  const [useKelly, setUseKelly] = useState<boolean>(false);
  const [orderingKey, setOrderingKey] = useState<string | null>(null);

  const tauSec = tick?.window?.tau_sec ?? 0;

  const handleOrder = async (symbol: string, side: 'UP' | 'DOWN') => {
    const key = `${symbol}:${side}`;
    setOrderingKey(key);
    try {
      const res = await apiClient.placeOptionOrder({
        symbol,
        side,
        stake_usd: useKelly ? null : stakeUsd,
        use_kelly: useKelly,
      });
      const short = symbol.replace('USDT', '');
      onOrderSuccess(
        `${short} 15m ${side} @${res.entry_price.toFixed(3)} (${formatUsd(res.stake_usd)}) açıldı`,
      );
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Opsiyon emri iletilemedi';
      onOrderError(msg);
    } finally {
      setOrderingKey(null);
    }
  };

  return (
    <section role="tabpanel" id="panel-crypto" aria-label="Kripto 15 Dakikalık Dijital Opsiyonlar">
      <div className="quant-controls-bar">
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span className="kpi-label">İşlem Tutarı:</span>
          {QUICK_STAKES.map((amt) => (
            <button
              key={amt}
              type="button"
              className={`chip mono ${!useKelly && stakeUsd === amt ? 'active' : ''}`}
              aria-pressed={!useKelly && stakeUsd === amt}
              onClick={() => {
                setUseKelly(false);
                setStakeUsd(amt);
              }}
            >
              ${amt}
            </button>
          ))}
          <input
            type="number"
            min={1}
            step={5}
            aria-label="Özel İşlem Tutarı USD"
            value={stakeUsd}
            onChange={(e) => {
              const v = Number(e.target.value);
              if (Number.isFinite(v) && v > 0) {
                setUseKelly(false);
                setStakeUsd(v);
              }
            }}
            style={{
              width: 84,
              minHeight: 34,
              padding: '0 8px',
              borderRadius: 8,
              border: '1px solid var(--border)',
              background: 'var(--bg-canvas)',
              color: 'var(--text-primary)',
              fontFamily: 'var(--font-mono)',
              fontSize: 13,
            }}
          />
          <button
            type="button"
            className={`chip ${useKelly ? 'active' : ''}`}
            aria-pressed={useKelly}
            onClick={() => setUseKelly((prev) => !prev)}
          >
            Quarter-Kelly ({(settings?.kelly_fraction ?? 0.25).toFixed(2)}x)
          </button>
        </div>

        <div className="tab-meta mono">
          <span className="pill pill-neutral">
            TP +{settings?.tp_pct ?? 35}% / SL −{settings?.sl_pct ?? 40}%
          </span>
          <span className="pill pill-indigo">
            15dk Pencere Kalan τ: {formatDurationSec(tauSec)}
          </span>
        </div>
      </div>

      <div className="quant-grid">
        {COINS.map((sym) => {
          const sideOrdering =
            orderingKey === `${sym}:UP`
              ? 'UP'
              : orderingKey === `${sym}:DOWN`
                ? 'DOWN'
                : null;
          return (
            <CoinOptionCard
              key={sym}
              symbol={sym}
              data={tick?.options?.[sym]}
              tauSec={tauSec}
              stakeUsd={stakeUsd}
              useKelly={useKelly}
              cashUsd={cashUsd}
              orderingSide={sideOrdering}
              onOrder={handleOrder}
            />
          );
        })}
      </div>
    </section>
  );
};

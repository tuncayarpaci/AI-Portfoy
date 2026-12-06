import React from 'react';
import type { OptionCoinSnapshot } from '../types/api';
import {
  formatBps,
  formatCompactUsd,
  formatCryptoPrice,
  formatDurationSec,
  formatPct,
  formatUsd,
} from '../utils/format';
import { SvgSparkline } from './SvgSparkline';

interface CoinOptionCardProps {
  symbol: string;
  data: OptionCoinSnapshot | undefined;
  tauSec: number;
  stakeUsd: number;
  useKelly: boolean;
  cashUsd: number;
  orderingSide: 'UP' | 'DOWN' | null;
  onOrder: (symbol: string, side: 'UP' | 'DOWN') => void;
}

export const CoinOptionCard: React.FC<CoinOptionCardProps> = ({
  symbol,
  data,
  tauSec,
  stakeUsd,
  useKelly,
  cashUsd,
  orderingSide,
  onOrder,
}) => {
  const shortName = symbol.replace('USDT', '');

  if (!data) {
    return (
      <article className="q-card" aria-label={`${shortName} verisi yükleniyor`}>
        <div className="q-head">
          <div className="q-asset-wrap">
            <div className="coin-badge">{shortName}</div>
            <div>
              <div className="skeleton" style={{ height: 20, width: 110, marginBottom: 6 }} />
              <div className="skeleton" style={{ height: 14, width: 170 }} />
            </div>
          </div>
          <span className="pill pill-neutral">BEKLENİYOR</span>
        </div>
        <div className="skeleton" style={{ height: 74, width: '100%' }} />
        <div className="skeleton" style={{ height: 46, width: '100%' }} />
        <div className="skeleton" style={{ height: 44, width: '100%' }} />
      </article>
    );
  }

  const signalDir = data.signal.direction;
  const cardSignalClass =
    signalDir === 'UP' ? 'signal-up' : signalDir === 'DOWN' ? 'signal-dn' : '';

  const upPct = Math.min(100, Math.max(0, data.model_p_up * 100));
  const dnPct = Math.min(100, Math.max(0, data.model_p_dn * 100));
  const bsPct = Math.min(100, Math.max(0, data.bs_p_up * 100));

  const effectiveStake = useKelly ? Math.max(data.signal.kelly_stake_usd, 0) : stakeUsd;
  const insufficientFunds = !useKelly && cashUsd < stakeUsd;

  const badgeStyle =
    signalDir === 'UP'
      ? { borderColor: 'var(--emerald-border)', color: 'var(--emerald-bright)' }
      : signalDir === 'DOWN'
        ? { borderColor: 'var(--rose-border)', color: 'var(--rose-bright)' }
        : undefined;

  return (
    <article className={`q-card ${cardSignalClass}`} data-testid={`coin-card-${shortName}`}>
      <div className="q-head">
        <div className="q-asset-wrap">
          <div className="coin-badge" style={badgeStyle}>
            {shortName}
          </div>
          <div>
            <div className="q-price-row">
              <span className="q-price">{formatCryptoPrice(data.price)}</span>
              <span className={`q-bps ${data.diff_bps >= 0 ? 'pos' : 'neg'}`}>
                ({formatBps(data.diff_bps, { signed: true, decimals: 1 })})
              </span>
            </div>
            <div className="q-strike mono">
              15m Strike (K): {formatCryptoPrice(data.strike)} • τ: {formatDurationSec(tauSec)}
            </div>
          </div>
        </div>
        <div className="q-badges">
          {signalDir === 'UP' ? (
            <span className="pill pill-live mono">
              ▲ UP +{Math.round(data.signal.net_edge_bps)} BPS
            </span>
          ) : signalDir === 'DOWN' ? (
            <span className="pill pill-rose mono">
              ▼ DN +{Math.round(data.signal.net_edge_bps)} BPS
            </span>
          ) : (
            <span className="pill pill-neutral">SİNYAL YOK</span>
          )}
          {!data.signal.shield_ok && data.signal.shield_reason ? (
            <span className="source-tag" title={data.signal.shield_reason}>
              ⚠ KALKAN: {data.signal.shield_reason}
            </span>
          ) : (
            <span className="source-tag">CANLI BİNANCE + CLOB</span>
          )}
        </div>
      </div>

      <div className="fv-box">
        <div className="fv-row">
          <span>
            Model Adil Değer:{' '}
            <strong className="pos mono">UP {upPct.toFixed(1)}%</strong> /{' '}
            <strong className="neg mono">DN {dnPct.toFixed(1)}%</strong>
          </span>
          <span className="mono" style={{ color: 'var(--text-secondary)' }}>
            BS Dijital: {bsPct.toFixed(1)}%
          </span>
        </div>
        <div className="fv-bar" aria-hidden="true">
          <div className="fv-bar-fill" style={{ width: `${upPct.toFixed(1)}%` }} />
        </div>
        <div className="clob-row mono">
          <span>
            UP Ask: <strong>{data.clob.up_ask.toFixed(3)}</strong> (Bid: {data.clob.up_bid.toFixed(3)})
          </span>
          <span>
            DN Ask: <strong>{data.clob.dn_ask.toFixed(3)}</strong> (Bid: {data.clob.dn_bid.toFixed(3)})
          </span>
        </div>
      </div>

      <div className="micro-grid">
        <div className="micro-cell">
          <div className="micro-lbl">1DK CVD ($)</div>
          <div className={`micro-val ${data.micro.cvd_1m_usd >= 0 ? 'pos' : 'neg'}`}>
            {formatCompactUsd(data.micro.cvd_1m_usd)}
          </div>
        </div>
        <div className="micro-cell">
          <div className="micro-lbl">Emir Dengesi</div>
          <div className={`micro-val ${data.micro.obi >= 0 ? 'pos' : 'neg'}`}>
            {formatPct(data.micro.obi * 100, { signed: true, decimals: 0 })}
          </div>
        </div>
        <div className="micro-cell">
          <div className="micro-lbl">15SN Mom.</div>
          <div className={`micro-val ${data.micro.mom_15s_bps >= 0 ? 'pos' : 'neg'}`}>
            {formatBps(data.micro.mom_15s_bps, { signed: true, decimals: 1, suffix: 'bp' })}
          </div>
        </div>
        <div className="micro-cell">
          <div className="micro-lbl">Volatilite</div>
          <div className="micro-val">{data.micro.vol_1s_bps.toFixed(2)}bp</div>
        </div>
      </div>

      <div className="spark-wrap">
        <SvgSparkline
          points={data.sparkline}
          strike={data.strike}
          positive={data.price >= data.strike}
        />
      </div>

      <div className="trade-actions">
        <button
          type="button"
          className="btn-up"
          disabled={orderingSide !== null || insufficientFunds}
          aria-disabled={insufficientFunds}
          title={
            insufficientFunds
              ? `Yetersiz nakit (${formatUsd(cashUsd)} < ${formatUsd(stakeUsd)})`
              : `Tutar: ${useKelly ? `Kelly (${formatUsd(effectiveStake)})` : formatUsd(stakeUsd)}`
          }
          onClick={() => onOrder(symbol, 'UP')}
        >
          <span>{orderingSide === 'UP' ? 'İLETİLİYOR...' : '▲ PAPER AL: UP'}</span>
          <span>(@{data.clob.up_ask.toFixed(3)})</span>
        </button>
        <button
          type="button"
          className="btn-dn"
          disabled={orderingSide !== null || insufficientFunds}
          aria-disabled={insufficientFunds}
          title={
            insufficientFunds
              ? `Yetersiz nakit (${formatUsd(cashUsd)} < ${formatUsd(stakeUsd)})`
              : `Tutar: ${useKelly ? `Kelly (${formatUsd(effectiveStake)})` : formatUsd(stakeUsd)}`
          }
          onClick={() => onOrder(symbol, 'DOWN')}
        >
          <span>{orderingSide === 'DOWN' ? 'İLETİLİYOR...' : '▼ PAPER AL: DOWN'}</span>
          <span>(@{data.clob.dn_ask.toFixed(3)})</span>
        </button>
      </div>
    </article>
  );
};

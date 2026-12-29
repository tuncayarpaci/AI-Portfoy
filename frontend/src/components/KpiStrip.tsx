import React from 'react';
import type { PortfolioSummary } from '../types/api';
import { formatPct, formatTry, formatUsd } from '../utils/format';

interface KpiStripProps {
  summary: PortfolioSummary | null;
  liveUsdTry?: number | null;
  loading?: boolean;
}

export const KpiStrip: React.FC<KpiStripProps> = ({ summary, liveUsdTry, loading }) => {
  if (loading && !summary) {
    return (
      <section className="kpi-grid" aria-label="Portföy Özet Metrikleri">
        {[0, 1, 2].map((idx) => (
          <article key={idx} className="kpi-card" style={{ minHeight: 112 }}>
            <div className="skeleton" style={{ height: 14, width: '55%' }} />
            <div className="skeleton" style={{ height: 28, width: '75%' }} />
            <div className="skeleton" style={{ height: 14, width: '90%' }} />
          </article>
        ))}
      </section>
    );
  }

  const equityUsd = summary?.equity_usd ?? 1000;
  const usdTry = liveUsdTry && liveUsdTry > 0 ? liveUsdTry : summary?.usd_try_rate ?? 0;
  const equityTry = summary?.equity_try ?? (usdTry > 0 ? equityUsd * usdTry : 0);
  const cashUsd = summary?.cash_usd ?? 1000;
  const realizedUsd = summary?.realized_pnl_usd ?? 0;
  const unrealizedUsd = summary?.unrealized_pnl_usd ?? 0;
  const returnPct = summary?.total_return_pct ?? 0;
  const winRate = summary?.win_rate ?? { pct: 0, wins: 0, losses: 0, total_closed: 0, open_count: 0 };

  const realizedClass = realizedUsd > 0 ? 'pos' : realizedUsd < 0 ? 'neg' : '';
  const unrealizedClass = unrealizedUsd > 0 ? 'pos' : unrealizedUsd < 0 ? 'neg' : '';

  return (
    <section className="kpi-grid" aria-label="Portföy Özet Metrikleri">
      <article className="kpi-card">
        <div className="kpi-head">
          <span className="kpi-label">Toplam Portföy (Equity)</span>
          <span className="pill pill-live">DRY-RUN</span>
        </div>
        <div className="kpi-value">{formatUsd(equityUsd)}</div>
        <div className="kpi-sub">
          <span className="mono">Nakit: {formatUsd(cashUsd)}</span>
          <span className="mono">
            {equityTry > 0 ? `≈ ${formatTry(equityTry, { decimals: 0 })}` : `Açık: ${winRate.open_count}`}
          </span>
        </div>
      </article>

      <article className="kpi-card">
        <div className="kpi-head">
          <span className="kpi-label">Net Realize Kâr / Zarar</span>
          <span className={`pill ${returnPct >= 0 ? 'pill-indigo' : 'pill-rose'} mono`}>
            {formatPct(returnPct, { signed: true })}
          </span>
        </div>
        <div className={`kpi-value ${realizedClass}`}>
          {formatUsd(realizedUsd, { signed: true })}
        </div>
        <div className="kpi-sub">
          <span className="mono">
            Açık (Unrealized):{' '}
            <strong className={unrealizedClass}>
              {formatUsd(unrealizedUsd, { signed: true })}
            </strong>
          </span>
        </div>
      </article>

      <article className="kpi-card">
        <div className="kpi-head">
          <span className="kpi-label">Kazanma Oranı (Win Rate)</span>
          <span className="pill pill-indigo mono">{winRate.total_closed} İŞLEM</span>
        </div>
        <div className="kpi-value">{formatPct(winRate.pct, { decimals: 1 })}</div>
        <div className="kpi-sub">
          <span className="mono">
            Kazanç: {winRate.wins}W / Kayıp: {winRate.losses}L (Açık: {winRate.open_count})
          </span>
        </div>
      </article>
    </section>
  );
};

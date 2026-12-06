import React from 'react';
import type { EquityPoint, EquityRange, PortfolioId, PositionItem, TradeItem } from '../types/api';
import { formatPct, formatUsd } from '../utils/format';
import { EquityCurveChart } from './EquityCurveChart';
import { PositionsHistoryTable } from './PositionsHistoryTable';

interface BottomDockProps {
  portfolioFilter: PortfolioId;
  onChangePortfolioFilter: (portfolioId: PortfolioId) => void;
  openPositions: PositionItem[];
  closedPositions: PositionItem[];
  trades: TradeItem[];
  equityPoints: EquityPoint[];
  equityRange: EquityRange;
  initialBalanceUsd: number;
  currentEquityUsd: number;
  onChangeRange: (range: EquityRange) => void;
  onActionSuccess: (message: string) => void;
  onActionError: (message: string) => void;
}

const RANGES: Array<{ key: EquityRange; label: string }> = [
  { key: '1d', label: '1G' },
  { key: '7d', label: '7G' },
  { key: '30d', label: '30G' },
  { key: 'all', label: 'Tümü' },
];

export const BottomDock: React.FC<BottomDockProps> = ({
  portfolioFilter,
  onChangePortfolioFilter,
  openPositions,
  closedPositions,
  trades,
  equityPoints,
  equityRange,
  initialBalanceUsd,
  currentEquityUsd,
  onChangeRange,
  onActionSuccess,
  onActionError,
}) => {
  const firstVal = equityPoints.length > 0 ? equityPoints[0].value : initialBalanceUsd;
  const lastVal = equityPoints.length > 0 ? equityPoints[equityPoints.length - 1].value : currentEquityUsd;
  const diffPct = firstVal > 0 ? ((lastVal - firstVal) / firstVal) * 100 : 0;

  return (
    <section className="bottom-grid" aria-label="Pozisyonlar ve Canlı Portföy Eğrisi">
      <PositionsHistoryTable
        portfolioFilter={portfolioFilter}
        onChangePortfolioFilter={onChangePortfolioFilter}
        openPositions={openPositions}
        closedPositions={closedPositions}
        trades={trades}
        onActionSuccess={onActionSuccess}
        onActionError={onActionError}
      />

      <div className="panel-card" style={{ marginBottom: 0 }}>
        <div className="panel-header">
          <h2 className="panel-title">📈 Canlı Portföy Eğrisi</h2>
          <div className="filter-chips" role="group" aria-label="Zaman aralığı">
            {RANGES.map((r) => (
              <button
                key={r.key}
                type="button"
                className={`chip mono ${equityRange === r.key ? 'active' : ''}`}
                aria-pressed={equityRange === r.key}
                onClick={() => onChangeRange(r.key)}
              >
                {r.label}
              </button>
            ))}
          </div>
        </div>

        <EquityCurveChart
          points={equityPoints}
          height={240}
          ariaLabel={`Portföy büyüme eğrisi: ${formatUsd(firstVal)} başlangıçtan ${formatUsd(lastVal)} seviyeye`}
        />

        <div className="kpi-sub mono" style={{ marginTop: 10 }}>
          <span>Başlangıç: {formatUsd(firstVal)}</span>
          <span className={diffPct >= 0 ? 'pos' : 'neg'}>
            {formatUsd(lastVal)} ({formatPct(diffPct, { signed: true })})
          </span>
        </div>
      </div>
    </section>
  );
};

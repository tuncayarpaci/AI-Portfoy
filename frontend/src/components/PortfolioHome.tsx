import { useState } from 'react';
import type { PortfolioSummary, PositionItem, TabId } from '../types/api';
import { DailyReport, useDailyPerformance } from './DailyReport';
import { PositionMap } from './PositionMap';
import { formatPct, formatUsd } from '../utils/format';
import { PortfolioChart } from './PortfolioChart';
import { TefasHoldingsBreakdown } from './TefasHoldingsBreakdown';

interface PortfolioHomeProps {
  summary: PortfolioSummary | null;
  loading: boolean;
  refreshKey: number;
  positions: PositionItem[];
  usdTryRate?: number | null;
  onRetry: () => void;
  onTrade: (symbol?: string, options?: { initialAction: 'BUY' | 'SELL' }) => void;
  onSelectTab: (tab: TabId) => void;
  onInspectPosition?: (pos: PositionItem) => void;
}

const allocationColors: Record<string, string> = {
  cash: '#7e94af',
  options: '#f472b6',
  crypto_spot: '#2dd4bf',
  gold: '#fbbf24',
  commodities: '#fb923c',
  funds: '#c084fc',
  stocks_us: '#38bdf8',
  stocks_bist: '#fb7185',
  stocks_world: '#818cf8',
  interest: '#a3e635',
};

export function PortfolioHome({
  summary,
  loading,
  refreshKey,
  positions,
  usdTryRate,
  onRetry,
  onTrade,
  onSelectTab,
  onInspectPosition,
}: PortfolioHomeProps) {
  const [mapOpen, setMapOpen] = useState(false);
  const daily = useDailyPerformance(refreshKey);
  if (!summary) {
    return (
      <div className="home-panel" role="status">
        {loading ? 'Portföyün yükleniyor…' : (
          <>
            <p>Portföy verileri alınamadı.</p>
            <button className="btn" type="button" onClick={onRetry}>Tekrar dene</button>
          </>
        )}
      </div>
    );
  }

  const assets = summary.allocation
    .filter(item => item.value_usd > 0)
    .sort((a, b) => b.value_usd - a.value_usd);
  const sellable = positions.find(position =>
    position.status === 'OPEN' && position.quantity > 0 &&
    position.asset_type !== 'OPTION' && position.asset_type !== 'INTEREST',
  );

  return (
    <div className="portfolio-home">
      <section className="home-panel home-overview" aria-label="Portföyüm">
        <div className="home-balance">
          <div>
            <h2>Toplam varlığım · USD</h2>
            <strong>{formatUsd(summary.equity_usd)}</strong>
          </div>
        </div>

        <dl className="home-metrics">
          <div>
            <dt>Toplam getiri</dt>
            <dd data-sign={Math.sign(summary.total_return_usd)}>
              {formatUsd(summary.total_return_usd, { signed: true })}{' '}
              <span>({formatPct(summary.total_return_pct, { signed: true })})</span>
            </dd>
          </div>
          <div>
            <dt>Kullanılabilir nakit</dt>
            <dd>{formatUsd(summary.cash_usd)}</dd>
          </div>
        </dl>

        <DailyReport {...daily} positions={positions} />
        <PortfolioChart refreshKey={refreshKey} />
        <div className="home-actions">
          <button type="button" onClick={() => onTrade()} disabled={summary.cash_usd <= 0}>
            <span aria-hidden="true">↙</span> Al
          </button>
          <button type="button" disabled={!sellable}
            title={sellable ? undefined : 'Satılabilir varlığın yok'}
            onClick={() => onTrade(sellable?.symbol, { initialAction: 'SELL' })}>
            <span aria-hidden="true">↗</span> Sat
          </button>
        </div>
      </section>

      <section className="home-panel home-assets">
        <div className="asset-view-switch">
          <h2>Varlıklarım</h2>
          <div role="group" aria-label="Varlık görünümü">
            <button type="button" aria-pressed={!mapOpen} onClick={() => setMapOpen(false)}>Liste</button>
            <button type="button" aria-pressed={mapOpen} onClick={() => setMapOpen(true)}>Isı haritası</button>
          </div>
        </div>
        {mapOpen ? <PositionMap positions={positions} daily={daily.data} /> : <>
        <div className="home-distribution" aria-hidden="true">
          {assets.map(item => (
            <span key={item.key} style={{ flexGrow: item.pct, background: allocationColors[item.key] }} />
          ))}
        </div>
        <ul>
          {assets.map(item => (
            <li key={item.key}>
              <i style={{ background: allocationColors[item.key] }} aria-hidden="true" />
              <span>{item.label}</span>
              <strong>{formatUsd(item.value_usd)}</strong>
              <span aria-label="Portföy payı">{formatPct(item.pct, { decimals: 1 })}</span>
            </li>
          ))}
        </ul>
        </>}
        {!mapOpen && !assets.some(item => item.key !== 'cash') && (
          <div className="home-empty">
            <p>Henüz yatırımın yok.</p>
            <button type="button" onClick={() => onSelectTab('spot')}>Piyasaları keşfet →</button>
          </div>
        )}
        <button type="button" className="home-compare" onClick={() => onSelectTab('arena')}>
          Yapay zekâ ile karşılaştır <span aria-hidden="true">→</span>
        </button>
      </section>

      <TefasHoldingsBreakdown
        positions={positions}
        usdTryRate={usdTryRate ?? summary.usd_try_rate ?? null}
        onInspectFund={(pos) => onInspectPosition?.(pos)}
      />
    </div>
  );
}

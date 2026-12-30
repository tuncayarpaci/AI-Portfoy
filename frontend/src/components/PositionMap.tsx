import { useState } from 'react';
import type { DailyPerformance, PositionItem } from '../types/api';
import { formatUsd, formatPct } from '../utils/format';

interface PositionMapProps {
  positions: PositionItem[];
  daily: DailyPerformance | null;
}

export function PositionMap({ positions, daily }: PositionMapProps) {
  const [selected, setSelected] = useState<string>();
  const values = new Map<string, number>();
  const unknown = new Set<string>();
  for (const position of positions) {
    if (position.status !== 'OPEN') continue;
    const value = position.market_value_usd;
    if (value === undefined || !Number.isFinite(value) || value < 0) {
      unknown.add(position.symbol);
    } else {
      values.set(position.symbol, (values.get(position.symbol) ?? 0) + value);
    }
  }
  const payouts = new Map(daily?.contributions.map(item => [item.symbol, item.pnl_usd]));
  const entries = [...values].filter(([symbol]) => !unknown.has(symbol)).sort((a, b) => b[1] - a[1]);
  const total = entries.reduce((sum, [, value]) => sum + value, 0);
  const chosen = entries.find(([symbol]) => symbol === selected);
  const rows = [];
  for (let i = 0; i < entries.length; i += 2) {
    const pair = entries.slice(i, i + 2);
    const weight = pair.reduce((sum, [, value]) => sum + value, 0);
    rows.push(
      <div className="heat-row" key={pair[0][0]} style={{
        minHeight: 66 + (total > 0 ? 132 * weight / total : 0),
        width: pair.length === 1 && entries.length > 1 ? 'calc(50% - 2.5px)' : '100%',
      }}>
        {pair.map(([symbol, value]) => {
          const dailyPnl = payouts.get(symbol) ?? 0;
          return (
            <button key={symbol} type="button" style={{ flexGrow: value }}
              data-sign={daily && Math.sign(dailyPnl)} aria-pressed={selected === symbol}
              onClick={() => setSelected(selected === symbol ? undefined : symbol)}>
              <strong>{symbol}</strong>
              <span>{daily ? formatUsd(dailyPnl, { signed: true }) : '—'}</span>
            </button>
          );
        })}
      </div>,
    );
  }
  if (!rows.length && !unknown.size) return <p className="heat-note">Henüz açık pozisyonun yok.</p>;
  return (
    <div>
      <p className="heat-note">Kutu boyutu yaklaşık pozisyon değerini, renk ve tutar günlük katkıyı gösterir.</p>
      <div className="position-heat">{rows}</div>
      {chosen && <p className="heat-focus" role="status">
        <strong>{chosen[0]}</strong> · {formatUsd(chosen[1])}
        {total > 0 && !unknown.size && ' · Açık pozisyonların ' + formatPct(100 * chosen[1] / total)}
      </p>}
      {!!unknown.size && <p className="heat-note">{[...unknown].join(', ')} için değer alınamadı.</p>}
      {!daily && <p className="heat-note">Günlük katkılar henüz alınamadı.</p>}
    </div>
  );
}

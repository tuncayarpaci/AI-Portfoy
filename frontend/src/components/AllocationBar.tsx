import React from 'react';
import type { AllocationItem, TabId } from '../types/api';
import { formatUsd } from '../utils/format';

interface AllocationBarProps {
  allocation: AllocationItem[];
  onJumpTab: (tab: TabId) => void;
}

interface GroupedSegment {
  id: 'cash' | 'options' | 'crypto_spot' | 'gold' | 'stocks' | 'funds' | 'interest';
  label: string;
  color: string;
  pct: number;
  valueUsd: number;
  targetTab: TabId;
}

export const AllocationBar: React.FC<AllocationBarProps> = ({ allocation, onJumpTab }) => {
  const byKey = new Map<string, AllocationItem>();
  for (const item of allocation) {
    byKey.set(item.key, item);
  }

  const cash = byKey.get('cash');
  const options = byKey.get('options');
  const cryptoSpot = byKey.get('crypto_spot');
  const gold = byKey.get('gold');
  const commodities = byKey.get('commodities');
  const stocksUs = byKey.get('stocks_us');
  const stocksBist = byKey.get('stocks_bist');
  const stocksWorld = byKey.get('stocks_world');
  const funds = byKey.get('funds') ?? byKey.get('tefas_funds');
  const interest = byKey.get('interest');

  const goldCommoditiesPct = (gold?.pct ?? 0) + (commodities?.pct ?? 0);
  const goldCommoditiesVal = (gold?.value_usd ?? 0) + (commodities?.value_usd ?? 0);
  const stocksPct = (stocksUs?.pct ?? 0) + (stocksBist?.pct ?? 0) + (stocksWorld?.pct ?? 0);
  const stocksVal =
    (stocksUs?.value_usd ?? 0) + (stocksBist?.value_usd ?? 0) + (stocksWorld?.value_usd ?? 0);

  const segments: GroupedSegment[] = [
    {
      id: 'cash',
      label: 'Nakit',
      color: '#64748b',
      pct: cash?.pct ?? (allocation.length === 0 ? 100 : 0),
      valueUsd: cash?.value_usd ?? 0,
      targetTab: 'crypto',
    },
    {
      id: 'options',
      label: 'Kripto Opsiyon',
      color: '#10b981',
      pct: options?.pct ?? 0,
      valueUsd: options?.value_usd ?? 0,
      targetTab: 'crypto',
    },
    {
      id: 'crypto_spot',
      label: 'Kripto Spot',
      color: '#22d3ee',
      pct: cryptoSpot?.pct ?? 0,
      valueUsd: cryptoSpot?.value_usd ?? 0,
      targetTab: 'spot',
    },
    {
      id: 'gold',
      label: 'Altın & Emtia',
      color: '#f59e0b',
      pct: goldCommoditiesPct,
      valueUsd: goldCommoditiesVal,
      targetTab: 'spot',
    },
    {
      id: 'stocks',
      label: 'Hisseler',
      color: '#38bdf8',
      pct: stocksPct,
      valueUsd: stocksVal,
      targetTab: 'spot',
    },
    {
      id: 'funds',
      label: 'TEFAS Fonları',
      color: '#14b8a6',
      pct: funds?.pct ?? 0,
      valueUsd: funds?.value_usd ?? 0,
      targetTab: 'spot',
    },
    {
      id: 'interest',
      label: 'Faiz Kasası',
      color: '#818cf8',
      pct: interest?.pct ?? 0,
      valueUsd: interest?.value_usd ?? 0,
      targetTab: 'vault',
    },
  ];

  const ariaSummary = segments.map((s) => `${s.label} yüzde ${s.pct.toFixed(1)}`).join(', ');

  return (
    <section className="alloc-strip" aria-label="Çoklu Varlık Dağılımı">
      <span className="alloc-title">Varlık Dağılımı</span>
      <div className="alloc-bar" role="img" aria-label={ariaSummary}>
        {segments
          .filter((s) => s.pct > 0)
          .map((seg) => (
            <div
              key={seg.id}
              className={`alloc-seg ${seg.id}`}
              style={{ width: `${Math.max(seg.pct, 0.5)}%` }}
              title={`${seg.label}: ${formatUsd(seg.valueUsd)} (${seg.pct.toFixed(1)}%)`}
            />
          ))}
      </div>
      <div className="alloc-legend">
        {segments.map((seg) => (
          <button
            key={seg.id}
            type="button"
            className="legend-item"
            onClick={() => onJumpTab(seg.targetTab)}
            title={`${seg.label}: ${formatUsd(seg.valueUsd)}`}
          >
            <span className="dot" style={{ background: seg.color }} aria-hidden="true" />
            <span>{seg.label}</span>
            <strong className="mono">{seg.pct.toFixed(1)}%</strong>
          </button>
        ))}
      </div>
    </section>
  );
};

import React, { useEffect, useMemo, useState } from 'react';
import { apiClient } from '../api/client';
import type { AssetFundamentalsResponse, PositionItem, TefasAllocationItem } from '../types/api';
import { formatPct, formatTry } from '../utils/format';

export interface TefasHoldingsBreakdownProps {
  positions: PositionItem[];
  usdTryRate: number | null;
  onInspectFund: (pos: PositionItem) => void;
}

const TEFAS_BAR_COLORS = [
  '#10b981',
  '#38bdf8',
  '#f59e0b',
  '#8b5cf6',
  '#14b8a6',
  '#f43f5e',
  '#64748b',
];

function getPositionValueTry(pos: PositionItem, usdTryRate: number | null): number {
  const unitPrice =
    typeof pos.mark_price === 'number' && Number.isFinite(pos.mark_price) && pos.mark_price > 0
      ? pos.mark_price
      : typeof pos.entry_price === 'number' && Number.isFinite(pos.entry_price) && pos.entry_price > 0
        ? pos.entry_price
        : 0;

  if (pos.currency !== 'USD' && unitPrice > 0) {
    return unitPrice * pos.quantity;
  }

  const fx =
    typeof usdTryRate === 'number' && Number.isFinite(usdTryRate) && usdTryRate > 0
      ? usdTryRate
      : 0;

  if (
    typeof pos.market_value_usd === 'number' &&
    Number.isFinite(pos.market_value_usd) &&
    pos.market_value_usd > 0 &&
    fx > 0
  ) {
    return pos.market_value_usd * fx;
  }

  if (unitPrice > 0 && fx > 0) {
    return unitPrice * pos.quantity * fx;
  }

  return unitPrice * pos.quantity;
}

function formatUserTry(val: number): string {
  const decimals = val > 0 && val < 100 ? 2 : 0;
  return formatTry(val, { decimals });
}

export const TefasHoldingsBreakdown: React.FC<TefasHoldingsBreakdownProps> = ({
  positions,
  usdTryRate,
  onInspectFund,
}) => {
  const tefasPositions = useMemo(
    () =>
      positions.filter(
        (p) => p.status === 'OPEN' && p.quantity > 0 && p.asset_type === 'TEFAS_FUND',
      ),
    [positions],
  );

  const symbolsKey = useMemo(() => {
    if (tefasPositions.length === 0) return '';
    return Array.from(new Set(tefasPositions.map((p) => p.symbol.toUpperCase())))
      .sort()
      .join(',');
  }, [tefasPositions]);

  const [fundamentalsBySymbol, setFundamentalsBySymbol] = useState<
    Record<string, AssetFundamentalsResponse>
  >({});
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!symbolsKey) {
      setFundamentalsBySymbol({});
      setLoading(false);
      return;
    }

    const uniqueSymbols = symbolsKey.split(',').filter(Boolean);
    let cancelled = false;
    setLoading(true);

    Promise.allSettled(
      uniqueSymbols.map(async (sym) => {
        const res = await apiClient.getAssetFundamentals(sym);
        return [sym, res] as const;
      }),
    ).then((results) => {
      if (cancelled) return;
      const nextMap: Record<string, AssetFundamentalsResponse> = {};
      for (const res of results) {
        if (res.status === 'fulfilled') {
          nextMap[res.value[0]] = res.value[1];
        }
      }
      setFundamentalsBySymbol(nextMap);
      setLoading(false);
    });

    return () => {
      cancelled = true;
    };
  }, [symbolsKey]);

  const { totalTefasTry, combinedInstruments, fundRows } = useMemo(() => {
    let totalTry = 0;
    let unallocatedTry = 0;
    const byInstrument = new Map<string, number>();

    const rows = tefasPositions.map((pos) => {
      const valueTry = getPositionValueTry(pos, usdTryRate);
      totalTry += valueTry;

      const fundData = fundamentalsBySymbol[pos.symbol.toUpperCase()];
      const rawAlloc: TefasAllocationItem[] = Array.isArray(fundData?.allocation)
        ? fundData.allocation
        : [];

      const cleanAlloc = rawAlloc
        .map((item) => ({
          label: (item.label ?? '').trim(),
          pct: Number.isFinite(item.pct) ? Math.max(0, Math.min(100, item.pct)) : 0,
        }))
        .filter((item) => item.label.length > 0 && item.pct > 0)
        .sort((a, b) => b.pct - a.pct);

      if (cleanAlloc.length === 0 && valueTry > 0) {
        unallocatedTry += valueTry;
      } else {
        for (const item of cleanAlloc) {
          const itemTry = (valueTry * item.pct) / 100;
          byInstrument.set(item.label, (byInstrument.get(item.label) ?? 0) + itemTry);
        }
      }

      return {
        pos,
        valueTry,
        topAllocations: cleanAlloc.slice(0, 3),
      };
    });

    if (!loading && byInstrument.size > 0 && unallocatedTry > 0) {
      byInstrument.set(
        'Dağılım Detayı Yok',
        (byInstrument.get('Dağılım Detayı Yok') ?? 0) + unallocatedTry,
      );
    }

    rows.sort((a, b) => b.valueTry - a.valueTry);

    const allInstruments = Array.from(byInstrument.entries())
      .map(([label, amountTry]) => ({
        label,
        amountTry,
        pct: totalTry > 0 ? (amountTry / totalTry) * 100 : 0,
      }))
      .filter((it) => it.amountTry > 0)
      .sort((a, b) => b.amountTry - a.amountTry);

    let combined = allInstruments;
    if (allInstruments.length > 7) {
      const head = allInstruments.slice(0, 6);
      const tail = allInstruments.slice(6);
      const otherTry = tail.reduce((acc, cur) => acc + cur.amountTry, 0);
      combined = [
        ...head,
        {
          label: 'Diğer Araçlar',
          amountTry: otherTry,
          pct: totalTry > 0 ? (otherTry / totalTry) * 100 : 0,
        },
      ];
    }

    return {
      totalTefasTry: totalTry,
      combinedInstruments: combined,
      fundRows: rows,
    };
  }, [tefasPositions, usdTryRate, fundamentalsBySymbol, loading]);

  if (tefasPositions.length === 0) {
    return null;
  }

  return (
    <section
      className="home-panel tefas-holdings-panel"
      aria-label="TEFAS Fonlarımın İçeriği"
      data-testid="portfolio-tefas-breakdown"
    >
      <div className="tefas-holdings-header">
        <div>
          <h2>TEFAS Fonlarımın İçeriği</h2>
          <p className="tefas-holdings-sub">
            Portföyündeki TEFAS fonlarının alt yatırım araçlarına birleşik dağılımı
          </p>
        </div>
        <div className="tefas-holdings-total">
          <strong className="mono">{formatUserTry(totalTefasTry)}</strong>
          <span className="pill pill-teal mono">{tefasPositions.length} fon</span>
        </div>
      </div>

      <div className="tefas-holdings-grid">
        <div className="tefas-combined-block">
          <h3 className="tefas-sub-heading">Birleşik Yatırım Aracı Dağılımı</h3>
          {loading && combinedInstruments.length === 0 ? (
            <div className="tefas-holdings-note" role="status">
              Fon içerikleri yükleniyor…
            </div>
          ) : combinedInstruments.length === 0 ? (
            <div className="tefas-holdings-note">
              Fon dağılım detayı henüz alınamadı.
            </div>
          ) : (
            <>
              <div
                className="tefas-stacked-bar"
                data-testid="portfolio-tefas-stacked-bar"
                role="img"
                aria-label="Portföy TEFAS yatırım araçları dağılım çubuğu"
              >
                {combinedInstruments.map((seg, idx) => {
                  const color = TEFAS_BAR_COLORS[idx % TEFAS_BAR_COLORS.length];
                  return (
                    <div
                      key={`p-stack-${seg.label}`}
                      className="tefas-stacked-seg"
                      style={{ flexGrow: seg.pct, width: `${seg.pct}%`, background: color }}
                      title={`${seg.label}: ${formatUserTry(seg.amountTry)} (${formatPct(seg.pct, { decimals: 1 })})`}
                    />
                  );
                })}
              </div>

              <ul className="tefas-combined-list">
                {combinedInstruments.map((seg, idx) => {
                  const color = TEFAS_BAR_COLORS[idx % TEFAS_BAR_COLORS.length];
                  return (
                    <li key={seg.label} className="tefas-combined-item">
                      <span className="tefas-alloc-label-wrap">
                        <span
                          className="tefas-alloc-dot"
                          style={{ background: color }}
                          aria-hidden="true"
                        />
                        <span className="tefas-combined-label">{seg.label}</span>
                      </span>
                      <strong className="mono">{formatUserTry(seg.amountTry)}</strong>
                      <span className="tefas-combined-pct mono">
                        {formatPct(seg.pct, { decimals: 1 })}
                      </span>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </div>

        <div className="tefas-funds-block">
          <h3 className="tefas-sub-heading">Fon Bazlı Özet</h3>
          <ul className="tefas-fund-rows">
            {fundRows.map(({ pos, valueTry, topAllocations }) => (
              <li
                key={`${pos.symbol}-${pos.id}`}
                className="tefas-fund-row-card"
                data-testid={`portfolio-tefas-fund-${pos.symbol}`}
              >
                <div className="tefas-fund-row-top">
                  <div className="tefas-fund-row-id">
                    <strong className="mono">{pos.symbol}</strong>
                    <span className="tefas-fund-qty mono">
                      {pos.quantity.toLocaleString('tr-TR', { maximumFractionDigits: 4 })} pay
                    </span>
                  </div>
                  <div className="tefas-fund-row-right">
                    <strong className="mono">{formatUserTry(valueTry)}</strong>
                    <button
                      type="button"
                      className="mini-btn mini-btn-detail tefas-inspect-btn"
                      onClick={() => onInspectFund(pos)}
                      aria-label={`${pos.symbol} İçerik & Detay`}
                    >
                      İçerik &amp; Detay
                    </button>
                  </div>
                </div>
                <div className="tefas-fund-top3">
                  {topAllocations.length > 0
                    ? topAllocations
                        .map((a) => `${a.label} %${a.pct.toFixed(1)}`)
                        .join(' · ')
                    : loading
                      ? 'İçerik yükleniyor…'
                      : 'Dağılım detayı için tıklayın'}
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
};

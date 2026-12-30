import React, { useCallback, useEffect, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { DiscoverCategory, DiscoverItem, DiscoverStrategyCard } from '../types/api';
import { formatPct, formatTry, formatUsd } from '../utils/format';

export interface DiscoverPanelProps {
  defaultOpen?: boolean;
  embedded?: boolean;
  onAddedSymbol?: (symbol: string, displayName: string) => void;
  onError?: (message: string) => void;
  onOpenDetail?: (item: DiscoverItem) => void;
  onOpenTefasScreener?: () => void;
}

const DISCOVER_TABS: Array<{ id: DiscoverCategory; label: string }> = [
  { id: 'tefas_top', label: 'TEFAS En İyi' },
  { id: 'bist_value', label: 'BIST Düşük F/K' },
  { id: 'momentum', label: 'Momentum' },
  { id: 'near_52w_low', label: '52H Fırsat' },
  { id: 'all', label: 'Tümü' },
];

function getRiskBadgeClass(riskLevel: string): string {
  const norm = riskLevel.trim().toLowerCase();
  if (norm === 'düşük' || norm === 'dusuk') return 'pill-live';
  if (norm === 'yüksek' || norm === 'yuksek') return 'pill-rose';
  return 'pill-amber';
}

function formatMetricPct(val: number | null | undefined, signed = true): string {
  if (typeof val !== 'number' || !Number.isFinite(val)) return '—';
  return formatPct(val, { signed, decimals: 1 });
}

function formatRatio(val: number | null | undefined): string {
  if (typeof val !== 'number' || !Number.isFinite(val)) return '—';
  return val.toFixed(2);
}

export const DiscoverPanel: React.FC<DiscoverPanelProps> = ({
  defaultOpen = false,
  embedded = false,
  onAddedSymbol,
  onError,
  onOpenDetail,
  onOpenTefasScreener,
}) => {
  const [open, setOpen] = useState(defaultOpen || embedded);
  const [category, setCategory] = useState<DiscoverCategory>('tefas_top');
  const [items, setItems] = useState<DiscoverItem[]>([]);
  const [strategies, setStrategies] = useState<DiscoverStrategyCard[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [addingSymbol, setAddingSymbol] = useState<string | null>(null);
  const [retryToken, setRetryToken] = useState(0);

  const loadDiscover = useCallback(() => {
    setRetryToken((t) => t + 1);
  }, []);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setLoading(true);
    setError(null);

    apiClient
      .getDiscoverList(category)
      .then((res) => {
        if (!cancelled) {
          setItems(Array.isArray(res.items) ? res.items : []);
          if (Array.isArray(res.strategies)) {
            setStrategies(res.strategies);
          }
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          const msg =
            err instanceof ApiError
              ? err.message
              : 'Keşfet listesi yüklenemedi. Lütfen tekrar deneyin.';
          setError(msg);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [open, category, retryToken]);

  const handleAdd = async (item: DiscoverItem) => {
    if (item.in_watchlist || addingSymbol) return;
    setAddingSymbol(item.symbol);
    try {
      const added = await apiClient.addWatchlistSymbol(item.symbol, item.market_hint);
      setItems((prev) =>
        prev.map((it) => (it.symbol === item.symbol ? { ...it, in_watchlist: true } : it)),
      );
      onAddedSymbol?.(added.symbol, added.display_name);
    } catch (err: unknown) {
      const msg = err instanceof ApiError ? err.message : `${item.symbol} izleme listesine eklenemedi`;
      onError?.(msg);
    } finally {
      setAddingSymbol(null);
    }
  };

  return (
    <section className="discover-panel" aria-label="Keşfet (TEFAS ve BIST)">
      {!embedded && <div className="discover-header">
        <button
          type="button"
          className="discover-toggle"
          aria-expanded={open}
          onClick={() => setOpen((prev) => !prev)}
        >
          <span className="discover-toggle-left">
            <span className="discover-title">Keşfet (TEFAS &amp; BIST)</span>
            <span className="discover-sub">Öne çıkan fonlar ve düşük F/K hisseler</span>
          </span>
          <span className="discover-toggle-cta">{open ? 'Gizle ▲' : 'Keşfet ▼'}</span>
        </button>
      </div>}

      {open && (
        <div className="discover-body">
          {strategies.length > 0 && (
            <div
              className="strategy-cards-grid"
              role="group"
              aria-label="Hazır Strateji Kartları"
              data-testid="strategy-cards-grid"
            >
              {strategies.map((st) => {
                const isActive = category === st.id;
                return (
                  <button
                    key={st.id}
                    type="button"
                    className={`strategy-card ${isActive ? 'active' : ''}`}
                    aria-pressed={isActive}
                    data-testid={`strategy-card-${st.id}`}
                    onClick={() => setCategory(st.id)}
                  >
                    <div className="strategy-card-head">
                      <strong className="strategy-card-title">{st.title_tr}</strong>
                      <span className={`pill ${getRiskBadgeClass(st.risk_level)}`}>
                        {st.risk_level}
                      </span>
                    </div>
                    <span className="strategy-card-sub">{st.subtitle_tr}</span>
                    <div className="strategy-card-foot mono">
                      <span className="strategy-card-count">{st.count} varlık</span>
                      <span className="strategy-card-cta">
                        {isActive ? 'Seçili ✓' : 'Filtrele →'}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          <div className="discover-tabs" role="tablist" aria-label="Keşif kategorileri">
            {DISCOVER_TABS.map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={category === tab.id}
                className={`chip ${category === tab.id ? 'active' : ''}`}
                onClick={() => setCategory(tab.id)}
              >
                {tab.label}
              </button>
            ))}
            {onOpenTefasScreener && (
              <button
                type="button"
                className="chip tefas-shortcut-chip"
                onClick={onOpenTefasScreener}
              >
                Tüm TEFAS Fonlarını Tara →
              </button>
            )}
          </div>

          {loading && (
            <div className="discover-state" data-testid="discover-loading">
              Keşfet verileri yükleniyor...
            </div>
          )}

          {!loading && error && (
            <div className="discover-error" role="alert">
              <span>{error}</span>
              <button type="button" className="btn" onClick={loadDiscover}>
                Tekrar Dene
              </button>
            </div>
          )}

          {!loading && !error && items.length === 0 && (
            <div className="discover-state">Bu kategoride gösterilecek varlık bulunamadı.</div>
          )}

          {!loading && !error && items.length > 0 && (
            <div className="discover-grid">
              {items.map((item) => {
                const isTefas = item.market.toUpperCase() === 'TEFAS';
                const isAdding = addingSymbol === item.symbol;
                const priceDecimals = isTefas && (item.price_local ?? 0) < 10 ? 4 : 2;
                const formattedPrice =
                  typeof item.price_local === 'number' && item.price_local > 0
                    ? item.currency === 'TRY'
                      ? formatTry(item.price_local, { decimals: priceDecimals })
                      : formatUsd(item.price_local, { decimals: priceDecimals })
                    : null;

                return (
                  <article key={item.symbol} className="discover-card" data-testid={`discover-card-${item.symbol}`}>
                    <div className="discover-card-top">
                      <div className="discover-symbol-group">
                        <strong className="discover-symbol mono">{item.symbol}</strong>
                        <span className={`pill ${isTefas ? 'pill-teal' : 'pill-amber'}`}>
                          {isTefas ? 'TEFAS' : 'BIST'}
                        </span>
                        {item.is_participation === true && (
                          <span
                            className="pill pill-participation"
                            title={
                              Array.isArray(item.participation_indices) &&
                              item.participation_indices.length > 0
                                ? `Katılım Endeksi Uygun (${item.participation_indices.join(', ')})`
                                : isTefas
                                  ? 'Katılım (Faizsiz) Fon'
                                  : 'Katılım Endeksi Uygun'
                            }
                            data-testid={`discover-participation-badge-${item.symbol}`}
                          >
                            Katılım
                          </span>
                        )}
                      </div>
                      {formattedPrice && (
                        <div className="discover-price-col mono">
                          <span>{formattedPrice}</span>
                          {typeof item.change_pct === 'number' && Number.isFinite(item.change_pct) && (
                            <span className={item.change_pct >= 0 ? 'pos' : 'neg'}>
                              {formatPct(item.change_pct, { signed: true })}
                            </span>
                          )}
                        </div>
                      )}
                    </div>

                    <div className="discover-name" title={item.display_name}>
                      {item.display_name}
                    </div>

                    {isTefas ? (
                      <div className="discover-metrics discover-metrics-3">
                        {(
                          [
                            { label: '1A', val: item.return_1m_pct },
                            { label: '3A', val: item.return_3m_pct },
                            { label: '1Y', val: item.return_1y_pct },
                          ] as const
                        ).map((m) => {
                          const tone =
                            typeof m.val === 'number' && Number.isFinite(m.val)
                              ? m.val >= 0
                                ? 'pos'
                                : 'neg'
                              : '';
                          return (
                            <div key={m.label} className="discover-metric-cell">
                              <span className="discover-metric-label">{m.label}</span>
                              <strong className={`discover-metric-val mono ${tone}`}>
                                {formatMetricPct(m.val, true)}
                              </strong>
                            </div>
                          );
                        })}
                      </div>
                    ) : (
                      <div className="discover-metrics discover-metrics-2">
                        <div className="discover-metric-cell">
                          <span className="discover-metric-label">F/K</span>
                          <strong className="discover-metric-val mono">
                            {formatRatio(item.pe_ratio)}
                          </strong>
                        </div>
                        <div className="discover-metric-cell">
                          <span className="discover-metric-label">ROE %</span>
                          <strong
                            className={`discover-metric-val mono ${
                              typeof item.roe_pct === 'number'
                                ? item.roe_pct > 0
                                  ? 'pos'
                                  : item.roe_pct < 0
                                    ? 'neg'
                                    : ''
                                : ''
                            }`}
                          >
                            {formatMetricPct(item.roe_pct, false)}
                          </strong>
                        </div>
                      </div>
                    )}

                    {item.reason_tr && <p className="discover-reason">{item.reason_tr}</p>}

                    <div className="discover-actions">
                      {onOpenDetail && (
                        <button
                          type="button"
                          className="mini-btn mini-btn-detail"
                          title={`${item.symbol} temel analiz detayı`}
                          aria-label={`${item.symbol} temel analiz detayı`}
                          onClick={() => onOpenDetail(item)}
                        >
                          ℹ
                        </button>
                      )}
                      {item.in_watchlist ? (
                        <span
                          className="discover-in-list"
                          aria-label={`${item.symbol} izleme listesinde`}
                        >
                          ✓ Listede
                        </span>
                      ) : (
                        <button
                          type="button"
                          className="mini-btn mini-btn-buy discover-add-btn"
                          disabled={Boolean(addingSymbol)}
                          onClick={() => void handleAdd(item)}
                        >
                          {isAdding ? 'Ekleniyor...' : '+ Ekle'}
                        </button>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      )}
    </section>
  );
};

import React, { useCallback, useEffect, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { AssetFundamentalsResponse } from '../types/api';
import { formatPct, formatTry, formatUsd } from '../utils/format';
import { SvgSparkline } from './SvgSparkline';

export interface AssetDetailContext {
  symbol: string;
  displayName?: string;
  assetType?: string;
  currency?: 'USD' | 'TRY';
  priceLocal?: number;
  priceUsd?: number;
  changePct?: number;
  sparkline?: number[];
}

export interface AssetDetailDrawerProps {
  asset: AssetDetailContext | null;
  onClose: () => void;
  onOpenTrade?: (symbol: string) => void;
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

function isSafeHttpsUrl(raw?: string | null): raw is string {
  if (!raw || typeof raw !== 'string') return false;
  const trimmed = raw.trim();
  if (!trimmed.toLowerCase().startsWith('https://')) return false;
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

function getAssetClassMeta(assetClass?: string | null, symbol?: string): { label: string; cls: string } {
  const cls = (assetClass ?? '').toUpperCase();
  if (cls === 'BIST_STOCK' || (symbol ?? '').toUpperCase().endsWith('.IS')) {
    return { label: 'BIST Hisse', cls: 'pill-amber' };
  }
  if (cls === 'TEFAS_FUND') {
    return { label: 'TEFAS Fon', cls: 'pill-teal' };
  }
  if (cls === 'US_STOCK') {
    return { label: 'ABD Hisse', cls: 'pill-sky' };
  }
  if (cls === 'WORLD_STOCK') {
    return { label: 'Dünya Hisse', cls: 'pill-indigo' };
  }
  if (cls === 'CRYPTO_SPOT' || cls === 'OPTION') {
    return { label: 'Kripto', cls: 'pill-live' };
  }
  if (cls === 'GOLD') {
    return { label: 'Altın', cls: 'pill-amber' };
  }
  if (cls === 'COMMODITY') {
    return { label: 'Emtia', cls: 'pill-amber' };
  }
  return { label: cls || 'Varlık', cls: 'pill-neutral' };
}

function formatRatio(val: number | null | undefined, suffix = ''): string {
  if (typeof val !== 'number' || !Number.isFinite(val)) return '—';
  return `${val.toFixed(2)}${suffix}`;
}

function formatMarketCap(capTry?: number | null, capUsd?: number | null): string {
  if (typeof capTry === 'number' && Number.isFinite(capTry) && capTry > 0) {
    if (capTry >= 1_000_000_000_000) return `₺${(capTry / 1_000_000_000_000).toFixed(2)} Tn`;
    if (capTry >= 1_000_000_000) return `₺${(capTry / 1_000_000_000).toFixed(1)} Mr`;
    if (capTry >= 1_000_000) return `₺${(capTry / 1_000_000).toFixed(1)} Mn`;
    return formatTry(capTry, { decimals: 0 });
  }
  if (typeof capUsd === 'number' && Number.isFinite(capUsd) && capUsd > 0) {
    if (capUsd >= 1_000_000_000_000) return `$${(capUsd / 1_000_000_000_000).toFixed(2)}T`;
    if (capUsd >= 1_000_000_000) return `$${(capUsd / 1_000_000_000).toFixed(1)}B`;
    if (capUsd >= 1_000_000) return `$${(capUsd / 1_000_000).toFixed(1)}M`;
    return formatUsd(capUsd, { decimals: 0 });
  }
  return '—';
}

function formatUpdatedAt(iso?: string | null): string {
  if (!iso) return '';
  return iso.replace('T', ' ').slice(0, 16);
}

export const AssetDetailDrawer: React.FC<AssetDetailDrawerProps> = ({
  asset,
  onClose,
  onOpenTrade,
}) => {
  const [data, setData] = useState<AssetFundamentalsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryToken, setRetryToken] = useState(0);

  const symbol = asset?.symbol ?? '';

  const fetchDetails = useCallback(() => {
    setRetryToken((t) => t + 1);
  }, []);

  useEffect(() => {
    if (!symbol) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    setData(null);

    apiClient
      .getAssetFundamentals(symbol)
      .then((res) => {
        if (!cancelled) {
          setData(res);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          const msg =
            err instanceof ApiError
              ? err.message
              : 'Temel analiz verileri yüklenemedi. Lütfen tekrar deneyin.';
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
  }, [symbol, retryToken]);

  useEffect(() => {
    if (!asset) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [asset, onClose]);

  if (!asset) return null;

  const effectiveClass = (data?.asset_class ?? asset.assetType ?? '').toUpperCase();
  const isBist = effectiveClass === 'BIST_STOCK' || symbol.toUpperCase().endsWith('.IS');
  const isEquity = isBist || effectiveClass === 'US_STOCK' || effectiveClass === 'WORLD_STOCK';
  const isTefas = effectiveClass === 'TEFAS_FUND';

  const hasEquityData =
    data !== null &&
    (data.pe_ratio !== null ||
      data.pb_ratio !== null ||
      data.roe_pct !== null ||
      data.market_cap_try !== null ||
      data.market_cap_usd !== null ||
      (Array.isArray(data.kap_disclosures) && data.kap_disclosures.length > 0));

  const hasTefasData =
    data !== null &&
    (data.return_1m_pct !== null ||
      data.return_3m_pct !== null ||
      data.return_1y_pct !== null ||
      (Array.isArray(data.allocation) && data.allocation.length > 0));

  const showTefasView = !loading && !error && data !== null && (isTefas || (!isEquity && hasTefasData));
  const showEquityView = !loading && !error && data !== null && !showTefasView && (isEquity || hasEquityData);
  const showUnsupportedView = !loading && !error && data !== null && !showTefasView && !showEquityView;

  const badgeMeta = getAssetClassMeta(effectiveClass, symbol);
  const hasPrice =
    (typeof asset.priceLocal === 'number' && asset.priceLocal > 0) ||
    (typeof asset.priceUsd === 'number' && asset.priceUsd > 0);
  const priceDecimals = isTefas && (asset.priceLocal ?? 0) < 10 ? 4 : 2;
  const formattedPrice =
    asset.currency === 'TRY' && typeof asset.priceLocal === 'number' && asset.priceLocal > 0
      ? formatTry(asset.priceLocal, { decimals: priceDecimals })
      : typeof asset.priceUsd === 'number' && asset.priceUsd > 0
        ? formatUsd(asset.priceUsd, { decimals: priceDecimals })
        : typeof asset.priceLocal === 'number' && asset.priceLocal > 0
          ? formatUsd(asset.priceLocal, { decimals: priceDecimals })
          : null;

  const kapItems = Array.isArray(data?.kap_disclosures) ? data.kap_disclosures : [];
  const tefasAlloc = Array.isArray(data?.allocation) ? data.allocation : [];

  return (
    <div
      className="asset-detail-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="asset-detail-title"
      data-testid="asset-detail-drawer"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <aside className="asset-detail-drawer">
        <div className="asset-detail-handle" aria-hidden="true" />

        {/* Üst Başlık */}
        <header className="asset-detail-head">
          <div className="asset-detail-title-col">
            <div className="asset-detail-symbol-row">
              <h2 id="asset-detail-title" className="asset-detail-symbol mono">
                {asset.symbol}
              </h2>
              <span className={`pill ${badgeMeta.cls}`}>{badgeMeta.label}</span>
              {data?.stale && (
                <span className="pill pill-amber" data-testid="stale-badge">
                  Önbellek verisi
                </span>
              )}
            </div>
            {asset.displayName && (
              <div className="asset-detail-name">{asset.displayName}</div>
            )}
            {hasPrice && (
              <div className="asset-detail-price-row">
                {formattedPrice && <strong className="asset-detail-price mono">{formattedPrice}</strong>}
                {typeof asset.changePct === 'number' && Number.isFinite(asset.changePct) && (
                  <span className={`mono asset-detail-change ${asset.changePct >= 0 ? 'pos' : 'neg'}`}>
                    {formatPct(asset.changePct, { signed: true })}
                  </span>
                )}
                {Array.isArray(asset.sparkline) && asset.sparkline.length >= 2 && (
                  <span className="asset-detail-spark">
                    <SvgSparkline
                      points={asset.sparkline}
                      width={72}
                      height={20}
                      positive={(asset.changePct ?? 0) >= 0}
                      strokeWidth={1.8}
                    />
                  </span>
                )}
              </div>
            )}
          </div>

          <button
            type="button"
            className="asset-detail-close"
            onClick={onClose}
            aria-label="Kapat"
          >
            ✕
          </button>
        </header>

        {/* Gövde */}
        <div className="asset-detail-body" aria-busy={loading}>
          {loading && (
            <div className="asset-detail-skeleton" data-testid="asset-detail-loading">
              <div className="fundamental-grid">
                <div className="skeleton-box" />
                <div className="skeleton-box" />
                <div className="skeleton-box" />
                <div className="skeleton-box" />
              </div>
              <div className="skeleton-line" />
              <div className="skeleton-line short" />
            </div>
          )}

          {!loading && error && (
            <div className="asset-detail-error" role="alert">
              <p>{error}</p>
              <button
                type="button"
                className="btn asset-detail-retry-btn"
                onClick={fetchDetails}
              >
                Tekrar Dene
              </button>
            </div>
          )}

          {showEquityView && data && (
            <>
              <section className="asset-detail-section" aria-label="Temel Rasyolar">
                <h3 className="asset-detail-section-title">Temel Rasyolar</h3>
                <div className="fundamental-grid">
                  <div className="fundamental-cell">
                    <span className="fundamental-label">F/K</span>
                    <strong className="fundamental-value mono">{formatRatio(data.pe_ratio)}</strong>
                  </div>
                  <div className="fundamental-cell">
                    <span className="fundamental-label">PD/DD</span>
                    <strong className="fundamental-value mono">{formatRatio(data.pb_ratio)}</strong>
                  </div>
                  <div className="fundamental-cell">
                    <span className="fundamental-label">ROE %</span>
                    <strong
                      className={`fundamental-value mono ${
                        typeof data.roe_pct === 'number'
                          ? data.roe_pct > 0
                            ? 'pos'
                            : data.roe_pct < 0
                              ? 'neg'
                              : ''
                          : ''
                      }`}
                    >
                      {typeof data.roe_pct === 'number' && Number.isFinite(data.roe_pct)
                        ? formatPct(data.roe_pct, { decimals: 1 })
                        : '—'}
                    </strong>
                  </div>
                  <div className="fundamental-cell">
                    <span className="fundamental-label">Piyasa Değeri</span>
                    <strong className="fundamental-value mono">
                      {formatMarketCap(data.market_cap_try, data.market_cap_usd)}
                    </strong>
                  </div>
                </div>
              </section>

              {(isBist || kapItems.length > 0) && (
                <section className="asset-detail-section" aria-label="Son KAP Bildirimleri">
                  <div className="asset-detail-section-head">
                    <h3 className="asset-detail-section-title">Son KAP Bildirimleri</h3>
                    <span className="pill pill-neutral mono">{kapItems.length}</span>
                  </div>
                  {kapItems.length === 0 ? (
                    <div className="asset-detail-empty-note">
                      Bu hisse için güncel KAP bildirimi bulunamadı.
                    </div>
                  ) : (
                    <ul className="kap-list">
                      {kapItems.map((item, idx) => {
                        const safeHref = isSafeHttpsUrl(item.url) ? item.url : null;
                        return (
                          <li key={`${item.published_at ?? 'kap'}-${idx}`} className="kap-item">
                            <span className="kap-date mono">
                              {item.published_at ? item.published_at.slice(0, 16) : '—'}
                            </span>
                            {safeHref ? (
                              <a
                                href={safeHref}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="kap-link"
                              >
                                <span>{item.title}</span>
                                <span className="kap-ext-icon" aria-hidden="true">
                                  ↗
                                </span>
                              </a>
                            ) : (
                              <span className="kap-text">{item.title}</span>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </section>
              )}
            </>
          )}

          {showTefasView && data && (
            <>
              <section className="asset-detail-section" aria-label="TEFAS Dönem Getirileri">
                <h3 className="asset-detail-section-title">Dönem Getirileri</h3>
                <div className="tefas-returns-grid">
                  {(
                    [
                      { label: '1A', val: data.return_1m_pct },
                      { label: '3A', val: data.return_3m_pct },
                      { label: '1Y', val: data.return_1y_pct },
                    ] as const
                  ).map((period) => {
                    const hasVal = typeof period.val === 'number' && Number.isFinite(period.val);
                    const tone = hasVal ? ((period.val as number) >= 0 ? 'pos' : 'neg') : '';
                    return (
                      <div key={period.label} className="fundamental-cell tefas-return-cell">
                        <span className="fundamental-label">{period.label} Getiri</span>
                        <strong className={`fundamental-value mono ${tone}`}>
                          {hasVal ? formatPct(period.val as number, { signed: true }) : '—'}
                        </strong>
                      </div>
                    );
                  })}
                </div>
              </section>

              <section className="asset-detail-section" aria-label="Portföy Dağılımı">
                <h3 className="asset-detail-section-title">Portföy Dağılımı</h3>
                {tefasAlloc.length === 0 ? (
                  <div className="asset-detail-empty-note">
                    Portföy dağılım verisi henüz mevcut değil.
                  </div>
                ) : (
                  <ul className="tefas-alloc-list">
                    {tefasAlloc.map((item, idx) => {
                      const pct = Number.isFinite(item.pct) ? Math.max(0, Math.min(100, item.pct)) : 0;
                      const color = TEFAS_BAR_COLORS[idx % TEFAS_BAR_COLORS.length];
                      return (
                        <li key={`${item.label}-${idx}`} className="tefas-alloc-item">
                          <div className="tefas-alloc-row">
                            <span className="tefas-alloc-label">{item.label}</span>
                            <strong className="tefas-alloc-pct mono">
                              {formatPct(pct, { decimals: 1 })}
                            </strong>
                          </div>
                          <div className="tefas-alloc-bar" aria-hidden="true">
                            <div
                              className="tefas-alloc-fill"
                              style={{ width: `${Math.max(pct, 1)}%`, background: color }}
                            />
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </section>
            </>
          )}

          {showUnsupportedView && (
            <div className="asset-detail-unsupported" data-testid="asset-detail-unsupported">
              <p className="asset-detail-unsupported-title">
                Bu varlık sınıfı için temel bilanço/KAP verisi uygulanmaz.
              </p>
              <p className="asset-detail-unsupported-sub">
                Fiyat ve canlı piyasa akışı üzerinden doğrudan alım-satım işlemi gerçekleştirebilirsiniz.
              </p>
            </div>
          )}

          {!loading && !error && data && (data.source || data.updated_at) && (
            <div className="asset-detail-meta mono">
              {data.source && <span>Kaynak: {data.source}</span>}
              {data.updated_at && <span>Güncelleme: {formatUpdatedAt(data.updated_at)}</span>}
            </div>
          )}
        </div>

        {/* Alt Aksiyon Çubuğu */}
        {onOpenTrade && (
          <footer className="asset-detail-footer">
            <button
              type="button"
              className="asset-detail-cta"
              onClick={() => onOpenTrade(asset.symbol)}
            >
              Bu Varlıkla Al / Sat Yap
            </button>
          </footer>
        )}
      </aside>
    </div>
  );
};

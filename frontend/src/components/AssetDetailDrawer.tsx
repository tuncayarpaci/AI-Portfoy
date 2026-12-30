import React, { useCallback, useEffect, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type {
  AssetFundamentalsResponse,
  TechnicalSignal,
  TechnicalSummaryResponse,
  TechnicalTimeframe,
  TefasAllocationItem,
  TefasFundType,
} from '../types/api';
import { formatPct, formatTry, formatUsd } from '../utils/format';
import { AssetPriceChart } from './AssetPriceChart';

export interface AssetDetailContext {
  symbol: string;
  priceUnavailable?: boolean;
  quoteSource?: string;
  formula?: string;
  displayName?: string;
  assetType?: string;
  currency?: 'USD' | 'TRY';
  priceLocal?: number;
  priceUsd?: number;
  changePct?: number;
  sparkline?: number[];
  fundType?: TefasFundType | string;
  tradable?: boolean;
  isParticipation?: boolean;
  participationIndices?: string[];
  initialAllocation?: TefasAllocationItem[];
  initialAllocationDate?: string | null;
  initialAumTry?: number | null;
  initialInvestorCount?: number | null;
  initialRiskLevel?: number | null;
  initialCategory?: string | null;
}

export interface AssetDetailDrawerProps {
  asset: AssetDetailContext | null;
  heldQuantity?: number;
  onClose: () => void;
  onOpenTrade?: (symbol: string) => void;
  onSellAll?: (symbol: string) => void;
  onCreateAlert?: (symbol: string) => void;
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

const TECH_TIMEFRAMES: Array<{ key: TechnicalTimeframe; label: string }> = [
  { key: '15m', label: '15dk' },
  { key: '1h', label: '1S' },
  { key: '1d', label: '1G' },
  { key: '1w', label: '1H' },
];

function getTechnicalSignalMeta(signal?: TechnicalSignal | string | null): {
  label: string;
  cls: string;
  dotColor: string;
} {
  switch ((signal ?? '').toUpperCase()) {
    case 'STRONG_BUY':
      return { label: 'Güçlü Al', cls: 'tech-sig-strong-buy', dotColor: '#10b981' };
    case 'BUY':
      return { label: 'Al', cls: 'tech-sig-buy', dotColor: '#34d399' };
    case 'STRONG_SELL':
      return { label: 'Güçlü Sat', cls: 'tech-sig-strong-sell', dotColor: '#ef4444' };
    case 'SELL':
      return { label: 'Sat', cls: 'tech-sig-sell', dotColor: '#f87171' };
    default:
      return { label: 'Nötr', cls: 'tech-sig-neutral', dotColor: '#94a3b8' };
  }
}

function getIndicatorSignalMeta(signal?: string | null): { label: string; cls: string } {
  switch ((signal ?? '').toUpperCase()) {
    case 'BUY':
      return { label: 'Al', cls: 'pos' };
    case 'SELL':
      return { label: 'Sat', cls: 'neg' };
    case 'OVERBOUGHT':
      return { label: 'Aşırı Alım', cls: 'warn' };
    case 'OVERSOLD':
      return { label: 'Aşırı Satım', cls: 'warn' };
    default:
      return { label: 'Nötr', cls: '' };
  }
}

function getAnalystConsensusMeta(consensus?: string | null): { label: string; cls: string } {
  const norm = (consensus ?? '').trim().toUpperCase().replace(/\s+/g, '_');
  if (norm === 'STRONG_BUY' || norm === 'STRONGBUY') {
    return { label: 'Güçlü Al', cls: 'tech-sig-strong-buy' };
  }
  if (norm === 'BUY' || norm === 'OUTPERFORM' || norm === 'AL') {
    return { label: 'Al', cls: 'tech-sig-buy' };
  }
  if (norm === 'STRONG_SELL' || norm === 'STRONGSELL') {
    return { label: 'Güçlü Sat', cls: 'tech-sig-strong-sell' };
  }
  if (norm === 'SELL' || norm === 'UNDERPERFORM' || norm === 'SAT') {
    return { label: 'Sat', cls: 'tech-sig-sell' };
  }
  return { label: 'Tut', cls: 'tech-sig-neutral' };
}

function formatPriceByCurrency(val: number, currency?: 'USD' | 'TRY', decimals = 2): string {
  return currency === 'TRY' ? formatTry(val, { decimals }) : formatUsd(val, { decimals });
}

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

function formatCompactTry(val: number): string {
  if (val >= 1_000_000_000_000) return `₺${(val / 1_000_000_000_000).toFixed(2)} Tn`;
  if (val >= 1_000_000_000) return `₺${(val / 1_000_000_000).toFixed(1)} Mr`;
  if (val >= 1_000_000) return `₺${(val / 1_000_000).toFixed(1)} Mn`;
  return formatTry(val, { decimals: 0 });
}

function formatMarketCap(capTry?: number | null, capUsd?: number | null): string {
  if (typeof capTry === 'number' && Number.isFinite(capTry) && capTry > 0) {
    return formatCompactTry(capTry);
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
  heldQuantity,
  onClose,
  onOpenTrade,
  onSellAll,
  onCreateAlert,
}) => {
  const [data, setData] = useState<AssetFundamentalsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryToken, setRetryToken] = useState(0);
  const [timeframe, setTimeframe] = useState<TechnicalTimeframe>('1d');
  const [techData, setTechData] = useState<TechnicalSummaryResponse | null>(null);
  const [techLoading, setTechLoading] = useState(false);

  const symbol = asset?.symbol ?? '';

  const fetchDetails = useCallback(() => {
    setRetryToken((t) => t + 1);
  }, []);

  useEffect(() => {
    setTimeframe('1d');
  }, [symbol]);

  useEffect(() => {
    if (!symbol) {
      setTechData(null);
      setTechLoading(false);
      return;
    }

    let cancelled = false;
    setTechLoading(true);

    apiClient
      .getTechnicalSummary(symbol, timeframe)
      .then((res) => {
        if (!cancelled) {
          setTechData(res);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setTechData(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setTechLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [symbol, timeframe, retryToken]);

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
  const effectiveFundType = (asset.fundType ?? data?.fund_type ?? '').toUpperCase();
  const isEmkFund = effectiveFundType === 'EMK';
  const isTradeDisabled = asset.priceUnavailable || asset.tradable === false || isEmkFund;
  const isParticipation = data?.is_participation ?? asset.isParticipation ?? false;
  const participationIndices =
    Array.isArray(data?.participation_indices) && data.participation_indices.length > 0
      ? data.participation_indices
      : Array.isArray(asset.participationIndices) && asset.participationIndices.length > 0
        ? asset.participationIndices
        : [];
  const participationBadgeLabel =
    participationIndices.length > 0
      ? `Katılım Uygun (${participationIndices.join(' / ')})`
      : 'Katılım Uygun';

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
      (typeof data.aum_try === 'number' && data.aum_try > 0) ||
      (Array.isArray(data.allocation) && data.allocation.length > 0));

  const hasInitialTefasAlloc =
    Array.isArray(asset.initialAllocation) && asset.initialAllocation.length > 0;
  const hasInitialTefasMeta =
    hasInitialTefasAlloc ||
    (typeof asset.initialAumTry === 'number' &&
      Number.isFinite(asset.initialAumTry) &&
      asset.initialAumTry > 0) ||
    (typeof asset.initialInvestorCount === 'number' &&
      Number.isFinite(asset.initialInvestorCount) &&
      asset.initialInvestorCount > 0) ||
    (typeof asset.initialRiskLevel === 'number' &&
      Number.isFinite(asset.initialRiskLevel) &&
      asset.initialRiskLevel >= 1) ||
    (typeof asset.initialCategory === 'string' && asset.initialCategory.trim().length > 0);

  const showTefasView =
    (isTefas && hasInitialTefasMeta) ||
    (!loading && !error && data !== null && (isTefas || (!isEquity && hasTefasData)));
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
  const rawTefasAlloc =
    Array.isArray(data?.allocation) && data.allocation.length > 0
      ? data.allocation
      : Array.isArray(asset.initialAllocation)
        ? asset.initialAllocation
        : [];
  const tefasAlloc = [...rawTefasAlloc]
    .filter((item) => typeof item.pct === 'number' && Number.isFinite(item.pct) && item.pct > 0)
    .sort((a, b) => b.pct - a.pct);

  const currentPriceForRange =
    asset.currency === 'TRY'
      ? (asset.priceLocal ?? asset.priceUsd ?? null)
      : (asset.priceLocal ?? asset.priceUsd ?? null);

  const hasDayRange =
    typeof data?.day_low === 'number' &&
    typeof data?.day_high === 'number' &&
    Number.isFinite(data.day_low) &&
    Number.isFinite(data.day_high) &&
    data.day_high > data.day_low;

  const hasWeek52Range =
    typeof data?.week_52_low === 'number' &&
    typeof data?.week_52_high === 'number' &&
    Number.isFinite(data.week_52_low) &&
    Number.isFinite(data.week_52_high) &&
    data.week_52_high > data.week_52_low;

  const hasAnalystCard =
    !loading &&
    !error &&
    data !== null &&
    ((typeof data.target_mean_price === 'number' && Number.isFinite(data.target_mean_price)) ||
      Boolean(data.analyst_consensus));

  const renderRangeBar = (label: string, low: number, high: number, testId: string) => {
    const pct =
      typeof currentPriceForRange === 'number' && Number.isFinite(currentPriceForRange)
        ? Math.max(0, Math.min(100, ((currentPriceForRange - low) / (high - low)) * 100))
        : null;
    return (
      <div className="range-bar-item" data-testid={testId}>
        <div className="range-bar-head">
          <span className="range-bar-label">{label}</span>
          {pct !== null && (
            <span className="range-bar-pct mono">%{pct.toFixed(0)}</span>
          )}
        </div>
        <div className="range-bar-track" aria-hidden="true">
          {pct !== null && (
            <>
              <div className="range-bar-fill" style={{ width: `${pct}%` }} />
              <div className="range-bar-marker" style={{ left: `${pct}%` }} />
            </>
          )}
        </div>
        <div className="range-bar-bounds mono">
          <span>{formatPriceByCurrency(low, asset.currency, priceDecimals)}</span>
          <span>{formatPriceByCurrency(high, asset.currency, priceDecimals)}</span>
        </div>
      </div>
    );
  };

  const overallSigMeta = getTechnicalSignalMeta(techData?.overall?.signal);
  const maSigMeta = getTechnicalSignalMeta(techData?.moving_averages?.summary?.signal);
  const analystMeta = getAnalystConsensusMeta(data?.analyst_consensus);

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
              {effectiveFundType && (effectiveFundType === 'YAT' || effectiveFundType === 'EMK' || effectiveFundType === 'BYF') && (
                <span
                  className={`pill ${
                    effectiveFundType === 'EMK'
                      ? 'pill-amber'
                      : effectiveFundType === 'BYF'
                        ? 'pill-sky'
                        : 'pill-teal'
                  }`}
                >
                  {effectiveFundType}
                </span>
              )}
              {isParticipation === true && (
                <span
                  className="pill pill-participation"
                  title={
                    participationIndices.length > 0
                      ? `BIST Katılım Endeksi Uygun: ${participationIndices.join(', ')}`
                      : 'Katılım (Faizsiz) Finans İlkelerine Uygun'
                  }
                  data-testid="drawer-participation-badge"
                >
                  {participationBadgeLabel}
                </span>
              )}
              {data?.stale && (
                <span className="pill pill-amber" data-testid="stale-badge">
                  Önbellek verisi
                </span>
              )}
            </div>
            {asset.displayName && (
              <div className="asset-detail-name">{asset.displayName}</div>
            )}
            {hasPrice && !asset.priceUnavailable && (
              <div className="asset-detail-price-row">
                {formattedPrice && <strong className="asset-detail-price mono">{formattedPrice}</strong>}
                {typeof asset.changePct === 'number' && Number.isFinite(asset.changePct) && (
                  <span className={`mono asset-detail-change ${asset.changePct >= 0 ? 'pos' : 'neg'}`}>
                    {formatPct(asset.changePct, { signed: true })}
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
        <div className="asset-detail-body" aria-busy={loading && !showTefasView}>
          {asset.quoteSource && (
            <div className="market-source">
              <span>{asset.quoteSource}</span>
              {asset.formula && <span>{asset.formula}</span>}
              {asset.currency === 'TRY' && !!asset.priceUsd && <span>{formatUsd(asset.priceUsd)}</span>}
              {!!heldQuantity && <span>Portföyde {heldQuantity.toLocaleString('tr-TR', { maximumFractionDigits: 8 })}</span>}
            </div>
          )}

          {!isTefas && !showTefasView && (
            <AssetPriceChart
              symbol={asset.symbol}
              currency={asset.currency}
              decimals={priceDecimals}
            />
          )}

          {loading && !showTefasView && (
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

          {!loading && error && !showTefasView && (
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

          {showTefasView && (() => {
            const effectiveAumTry =
              typeof data?.aum_try === 'number' && Number.isFinite(data.aum_try) && data.aum_try > 0
                ? data.aum_try
                : typeof asset.initialAumTry === 'number' &&
                    Number.isFinite(asset.initialAumTry) &&
                    asset.initialAumTry > 0
                  ? asset.initialAumTry
                  : null;
            const effectiveInvestorCount =
              typeof data?.investor_count === 'number' &&
              Number.isFinite(data.investor_count) &&
              data.investor_count > 0
                ? data.investor_count
                : typeof asset.initialInvestorCount === 'number' &&
                    Number.isFinite(asset.initialInvestorCount) &&
                    asset.initialInvestorCount > 0
                  ? asset.initialInvestorCount
                  : null;
            const effectiveRiskLevel =
              typeof data?.risk_level === 'number' &&
              Number.isFinite(data.risk_level) &&
              data.risk_level >= 1
                ? data.risk_level
                : typeof asset.initialRiskLevel === 'number' &&
                    Number.isFinite(asset.initialRiskLevel) &&
                    asset.initialRiskLevel >= 1
                  ? asset.initialRiskLevel
                  : null;
            const effectiveCategory =
              typeof data?.category === 'string' && data.category.trim().length > 0
                ? data.category
                : typeof asset.initialCategory === 'string' &&
                    asset.initialCategory.trim().length > 0
                  ? asset.initialCategory
                  : null;
            const effectiveAllocDate = data?.allocation_date ?? asset.initialAllocationDate ?? null;

            const hasAum = effectiveAumTry !== null;
            const hasInvestors = effectiveInvestorCount !== null;
            const hasRisk = effectiveRiskLevel !== null;
            const hasCategory = effectiveCategory !== null;
            const hasTefasOverview = hasAum || hasInvestors || hasRisk || hasCategory;

            const userHoldingTry =
              typeof heldQuantity === 'number' &&
              Number.isFinite(heldQuantity) &&
              heldQuantity > 0 &&
              typeof asset.priceLocal === 'number' &&
              Number.isFinite(asset.priceLocal) &&
              asset.priceLocal > 0
                ? heldQuantity * asset.priceLocal
                : 0;

            const tefasReturnPeriods: Array<{ label: string; val: number | null | undefined }> =
              data !== null
                ? [
                    { label: '1A', val: data.return_1m_pct },
                    { label: '3A', val: data.return_3m_pct },
                    ...(typeof data.return_6m_pct === 'number' && Number.isFinite(data.return_6m_pct)
                      ? [{ label: '6A', val: data.return_6m_pct }]
                      : []),
                    ...(typeof data.return_ytd_pct === 'number' && Number.isFinite(data.return_ytd_pct)
                      ? [{ label: 'YBB', val: data.return_ytd_pct }]
                      : []),
                    { label: '1Y', val: data.return_1y_pct },
                    ...(typeof data.return_3y_pct === 'number' && Number.isFinite(data.return_3y_pct)
                      ? [{ label: '3Y', val: data.return_3y_pct }]
                      : []),
                  ]
                : [];

            return (
              <>
                <section className="asset-detail-section" aria-label="Portföy Dağılımı">
                  <div className="asset-detail-section-head">
                    <h3 className="asset-detail-section-title">Fon İçeriği (Portföy Dağılımı)</h3>
                    <div className="tefas-alloc-badges">
                      {effectiveAllocDate && (
                        <span className="pill pill-neutral mono">{effectiveAllocDate}</span>
                      )}
                      {tefasAlloc.length > 0 && (
                        <span className="pill pill-teal mono">{tefasAlloc.length} kalem</span>
                      )}
                    </div>
                  </div>

                  {userHoldingTry > 0 && (
                    <div className="tefas-user-holding-note" data-testid="tefas-user-holding-note">
                      Senin bu fondaki yatırımın:{' '}
                      <strong className="mono">{formatTry(userHoldingTry, { decimals: 2 })}</strong>{' '}
                      <span className="mono">
                        ({(heldQuantity as number).toLocaleString('tr-TR', { maximumFractionDigits: 4 })} pay)
                      </span>
                    </div>
                  )}

                  {tefasAlloc.length === 0 ? (
                    <div className="asset-detail-empty-note">
                      {loading
                        ? 'Fon içeriği yükleniyor…'
                        : 'Portföy dağılım verisi henüz mevcut değil.'}
                    </div>
                  ) : (
                    <>
                      <div
                        className="tefas-stacked-bar"
                        data-testid="tefas-stacked-bar"
                        role="img"
                        aria-label="Fon yatırım araçları dağılım çubuğu"
                      >
                        {tefasAlloc.map((item, idx) => {
                          const pct = Number.isFinite(item.pct)
                            ? Math.max(0, Math.min(100, item.pct))
                            : 0;
                          if (pct <= 0) return null;
                          const color = TEFAS_BAR_COLORS[idx % TEFAS_BAR_COLORS.length];
                          return (
                            <div
                              key={`stack-${item.label}-${idx}`}
                              className="tefas-stacked-seg"
                              style={{ flexGrow: pct, width: `${pct}%`, background: color }}
                              title={`${item.label}: ${formatPct(pct, { decimals: 1 })}`}
                            />
                          );
                        })}
                      </div>

                      <ul className="tefas-alloc-list">
                        {tefasAlloc.map((item, idx) => {
                          const pct = Number.isFinite(item.pct)
                            ? Math.max(0, Math.min(100, item.pct))
                            : 0;
                          const color = TEFAS_BAR_COLORS[idx % TEFAS_BAR_COLORS.length];
                          const fundInstrumentTry = hasAum
                            ? ((effectiveAumTry as number) * pct) / 100
                            : null;
                          const userInstrumentTry =
                            userHoldingTry > 0 ? (userHoldingTry * pct) / 100 : null;

                          return (
                            <li key={`${item.label}-${idx}`} className="tefas-alloc-item">
                              <div className="tefas-alloc-row">
                                <span className="tefas-alloc-label-wrap">
                                  <span
                                    className="tefas-alloc-dot"
                                    style={{ background: color }}
                                    aria-hidden="true"
                                  />
                                  <span className="tefas-alloc-label">{item.label}</span>
                                </span>
                                <span className="tefas-alloc-values">
                                  {fundInstrumentTry !== null && (
                                    <strong
                                      className="tefas-alloc-amount mono"
                                      title={formatTry(fundInstrumentTry, { decimals: 0 })}
                                    >
                                      {formatCompactTry(fundInstrumentTry)}
                                    </strong>
                                  )}
                                  <strong className="tefas-alloc-pct mono">
                                    {formatPct(pct, { decimals: 1 })}
                                  </strong>
                                </span>
                              </div>
                              <div className="tefas-alloc-bar" aria-hidden="true">
                                <div
                                  className="tefas-alloc-fill"
                                  style={{ width: `${Math.max(pct, 1)}%`, background: color }}
                                />
                              </div>
                              {userInstrumentTry !== null && (
                                <div className="tefas-alloc-user-share mono">
                                  Senin payın: {formatTry(userInstrumentTry, { decimals: 2 })}
                                </div>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    </>
                  )}
                </section>

                {hasTefasOverview && (
                  <section className="asset-detail-section" aria-label="Fon Özeti">
                    <h3 className="asset-detail-section-title">Fon Özeti</h3>
                    <div
                      className="fundamental-grid tefas-overview-grid"
                      data-testid="tefas-fund-overview"
                    >
                      {hasAum && (
                        <div className="fundamental-cell">
                          <span className="fundamental-label">Fon Büyüklüğü</span>
                          <strong
                            className="fundamental-value mono"
                            title={formatTry(effectiveAumTry as number, { decimals: 0 })}
                          >
                            {formatCompactTry(effectiveAumTry as number)}
                          </strong>
                        </div>
                      )}
                      {hasInvestors && (
                        <div className="fundamental-cell">
                          <span className="fundamental-label">Yatırımcı Sayısı</span>
                          <strong className="fundamental-value mono">
                            {`${Math.round(effectiveInvestorCount as number).toLocaleString('tr-TR')} kişi`}
                          </strong>
                        </div>
                      )}
                      {hasRisk && (
                        <div className="fundamental-cell">
                          <span className="fundamental-label">Risk Düzeyi</span>
                          <strong className="fundamental-value mono">{`${effectiveRiskLevel} / 7`}</strong>
                        </div>
                      )}
                      {hasCategory && (
                        <div className="fundamental-cell">
                          <span className="fundamental-label">Şemsiye Türü</span>
                          <strong
                            className="fundamental-value tefas-overview-cat"
                            title={effectiveCategory ?? undefined}
                          >
                            {effectiveCategory}
                          </strong>
                        </div>
                      )}
                    </div>
                  </section>
                )}

                {tefasReturnPeriods.length > 0 && (
                  <section className="asset-detail-section" aria-label="TEFAS Dönem Getirileri">
                    <h3 className="asset-detail-section-title">Dönem Getirileri</h3>
                    <div className="tefas-returns-grid">
                      {tefasReturnPeriods.map((period) => {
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
                )}
              </>
            );
          })()}

          {(isTefas || showTefasView) && (
            <AssetPriceChart
              symbol={asset.symbol}
              currency={asset.currency}
              decimals={priceDecimals}
            />
          )}

          {!loading && !error && (hasDayRange || hasWeek52Range) && data && (
            <section className="asset-detail-section" aria-label="Fiyat Aralıkları">
              <h3 className="asset-detail-section-title">Fiyat Aralıkları</h3>
              <div className="range-bar-card">
                {hasDayRange &&
                  renderRangeBar('Gün İçi Aralık', data.day_low as number, data.day_high as number, 'day-range-bar')}
                {hasWeek52Range &&
                  renderRangeBar(
                    '52 Haftalık Aralık',
                    data.week_52_low as number,
                    data.week_52_high as number,
                    'week52-range-bar',
                  )}
              </div>
            </section>
          )}

          {hasAnalystCard && data && (
            <section className="asset-detail-section" aria-label="Analist Hedef Fiyatı">
              <h3 className="asset-detail-section-title">Analist Hedefi &amp; Konsensüs</h3>
              <div className="analyst-card" data-testid="analyst-card">
                <div className="analyst-target-col">
                  <span className="fundamental-label">Ortalama Hedef</span>
                  <div className="analyst-price-row">
                    <strong className="analyst-target-price mono">
                      {typeof data.target_mean_price === 'number' && Number.isFinite(data.target_mean_price)
                        ? formatPriceByCurrency(data.target_mean_price, asset.currency, priceDecimals)
                        : '—'}
                    </strong>
                    {typeof data.target_upside_pct === 'number' && Number.isFinite(data.target_upside_pct) && (
                      <span
                        className={`analyst-upside mono ${
                          data.target_upside_pct >= 0 ? 'pos' : 'neg'
                        }`}
                      >
                        {formatPct(data.target_upside_pct, { signed: true, decimals: 1 })}
                      </span>
                    )}
                  </div>
                </div>
                <div className="analyst-consensus-col">
                  {data.analyst_consensus && (
                    <span className={`tech-signal-badge ${analystMeta.cls}`}>
                      {analystMeta.label}
                    </span>
                  )}
                  {typeof data.analyst_count === 'number' && data.analyst_count > 0 && (
                    <span className="analyst-count mono">{data.analyst_count} analist</span>
                  )}
                </div>
              </div>
            </section>
          )}

          {!isTefas && !showTefasView && (
          <section className="asset-detail-section" aria-label="Teknik Analiz Özeti">
            <div className="asset-detail-section-head">
              <h3 className="asset-detail-section-title">Teknik Analiz Özeti</h3>
              {techData?.stale && (
                <span className="pill pill-amber">Önbellek</span>
              )}
            </div>
            <div className="tech-summary-card" data-testid="tech-summary-card">
              <div className="tech-tf-tabs" role="tablist" aria-label="Teknik analiz zaman dilimi">
                {TECH_TIMEFRAMES.map((tf) => {
                  const badgeSig = techData?.timeframe_badges?.[tf.key];
                  const badgeMetaTf = badgeSig ? getTechnicalSignalMeta(badgeSig) : null;
                  const active = timeframe === tf.key;
                  return (
                    <button
                      key={tf.key}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      className={`tech-tf-btn mono ${active ? 'active' : ''}`}
                      onClick={() => setTimeframe(tf.key)}
                    >
                      <span>{tf.label}</span>
                      {badgeMetaTf && (
                        <span
                          className="tech-tf-dot"
                          style={{ background: badgeMetaTf.dotColor }}
                          title={`${tf.label}: ${badgeMetaTf.label}`}
                          aria-hidden="true"
                        />
                      )}
                    </button>
                  );
                })}
              </div>

              {techLoading ? (
                <div className="tech-loading-note" data-testid="tech-summary-loading">
                  Teknik göstergeler hesaplanıyor...
                </div>
              ) : isTefas || !techData || techData.insufficient_data ? (
                <div className="asset-detail-empty-note" data-testid="tech-summary-empty">
                  Bu varlık veya zaman dilimi için yeterli teknik analiz verisi mevcut değil.
                </div>
              ) : (
                <>
                  <div className="tech-overall-row">
                    <div>
                      <span className="fundamental-label">Genel Karar ({TECH_TIMEFRAMES.find((t) => t.key === timeframe)?.label})</span>
                      <div className="tech-vote-counts mono">
                        <span className="pos">Al: {techData.overall.buy}</span>
                        <span>·</span>
                        <span>Nötr: {techData.overall.neutral}</span>
                        <span>·</span>
                        <span className="neg">Sat: {techData.overall.sell}</span>
                      </div>
                    </div>
                    <span
                      className={`tech-signal-badge ${overallSigMeta.cls}`}
                      data-testid="tech-overall-badge"
                    >
                      {techData.overall.label_tr || overallSigMeta.label}
                    </span>
                  </div>

                  <div className="tech-sub-block">
                    <div className="tech-sub-head">
                      <span className="tech-sub-title">Hareketli Ortalamalar</span>
                      <span className={`tech-mini-badge ${maSigMeta.cls}`}>
                        {maSigMeta.label}
                      </span>
                    </div>
                    <div className="tech-ma-summary mono">
                      <span className="pos">Al: {techData.moving_averages.summary.buy}</span>
                      <span className="tech-sep">/</span>
                      <span className="neg">Sat: {techData.moving_averages.summary.sell}</span>
                      {techData.moving_averages.summary.neutral > 0 && (
                        <>
                          <span className="tech-sep">/</span>
                          <span>Nötr: {techData.moving_averages.summary.neutral}</span>
                        </>
                      )}
                    </div>
                  </div>

                  {techData.indicators.items.length > 0 && (
                    <div className="tech-sub-block">
                      <div className="tech-sub-head">
                        <span className="tech-sub-title">İndikatörler</span>
                      </div>
                      <ul className="tech-ind-list">
                        {techData.indicators.items.map((ind) => {
                          const indMeta = getIndicatorSignalMeta(ind.signal);
                          return (
                            <li key={ind.name} className="tech-ind-row">
                              <span className="tech-ind-name mono">{ind.name}</span>
                              <span className="tech-ind-val mono">
                                {Number.isFinite(ind.value) ? ind.value.toFixed(2) : '—'}
                              </span>
                              <span className={`tech-ind-sig ${indMeta.cls}`}>{indMeta.label}</span>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  )}

                  {techData.pivots && (
                    <div className="tech-sub-block">
                      <div className="tech-sub-head">
                        <span className="tech-sub-title">Classic Pivotlar</span>
                      </div>
                      <div className="tech-pivot-grid mono" data-testid="tech-pivot-grid">
                        <div className="tech-pivot-cell">
                          <span className="tech-pivot-lbl">S2</span>
                          <strong>{techData.pivots.s2.toFixed(2)}</strong>
                        </div>
                        <div className="tech-pivot-cell">
                          <span className="tech-pivot-lbl">S1</span>
                          <strong>{techData.pivots.s1.toFixed(2)}</strong>
                        </div>
                        <div className="tech-pivot-cell is-pivot">
                          <span className="tech-pivot-lbl">Pivot</span>
                          <strong>{techData.pivots.pivot.toFixed(2)}</strong>
                        </div>
                        <div className="tech-pivot-cell">
                          <span className="tech-pivot-lbl">R1</span>
                          <strong>{techData.pivots.r1.toFixed(2)}</strong>
                        </div>
                        <div className="tech-pivot-cell">
                          <span className="tech-pivot-lbl">R2</span>
                          <strong>{techData.pivots.r2.toFixed(2)}</strong>
                        </div>
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          </section>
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
        {(onOpenTrade || (!isTradeDisabled && (heldQuantity ?? 0) > 0 && onSellAll) || onCreateAlert) && (
          <footer className="asset-detail-footer">
            {onOpenTrade && (
              asset.priceUnavailable && !isEmkFund ? (
                <p role="status">Geçerli fiyat alınamadı. Sanal işlem yapılamıyor.</p>
              ) : isTradeDisabled ? (
                <div className="asset-detail-readonly-wrap" data-testid="drawer-emk-readonly">
                  <button
                    type="button"
                    className="asset-detail-cta is-disabled"
                    disabled
                    aria-disabled="true"
                    title={
                      isEmkFund
                        ? 'Emeklilik fonları (EMK) yalnızca inceleme amaçlıdır; sanal al/sat yapılamaz.'
                        : 'Bu fon şu an sanal al/sat için uygun değil.'
                    }
                  >
                    {isEmkFund ? 'Sadece İnceleme (EMK)' : 'Al / Sat Devre Dışı'}
                  </button>
                  <span className="pill pill-amber asset-detail-readonly-badge">
                    BES • Yalnızca İnceleme
                  </span>
                </div>
              ) : (
                <button
                  type="button"
                  className="asset-detail-cta"
                  onClick={() => onOpenTrade(asset.symbol)}
                >
                  Bu Varlıkla Al / Sat Yap
                </button>
              )
            )}
            {!isTradeDisabled && (heldQuantity ?? 0) > 0 && onSellAll && (
              <button
                type="button"
                className="btn btn-danger asset-detail-sell-all-btn"
                onClick={() => onSellAll(asset.symbol)}
                data-testid="asset-detail-sell-all-btn"
              >
                Tümünü Sat
              </button>
            )}
            {onCreateAlert && (
              <button
                type="button"
                className="btn asset-detail-alert-btn"
                onClick={() => onCreateAlert(asset.symbol)}
                aria-label={`${asset.symbol} için alarm kur`}
              >
                Alarm kur
              </button>
            )}
          </footer>
        )}
      </aside>
    </div>
  );
};

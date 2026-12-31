import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type {
  TefasFundTypeFilter,
  TefasScreenerItem,
  TefasScreenerResponse,
  TefasScreenerSortBy,
  TefasSortDir,
} from '../types/api';
import { formatPct, formatTry } from '../utils/format';

export interface TefasScreenerViewProps {
  usdTry: number;
  isAdmin?: boolean;
  refreshKey?: number;
  onOpenDetail: (item: TefasScreenerItem) => void;
  onOpenTrade: (item: TefasScreenerItem, initialAction?: 'BUY' | 'SELL') => void;
  onWatchlistAdded: (symbol: string, displayName: string) => void;
  onNotifySuccess?: (message: string) => void;
  onNotifyError?: (message: string) => void;
}

type RiskPreset = 'ALL' | 'LOW' | 'MID' | 'HIGH';

const RISK_RANGES: Record<RiskPreset, { min?: number; max?: number; label: string }> = {
  ALL: { label: 'Tüm Riskler (1–7)' },
  LOW: { min: 1, max: 2, label: 'Düşük Risk (1–2)' },
  MID: { min: 3, max: 5, label: 'Orta Risk (3–5)' },
  HIGH: { min: 6, max: 7, label: 'Yüksek Risk (6–7)' },
};

const PERIOD_SORT_LABELS: Partial<Record<TefasScreenerSortBy, string>> = {
  return_1m: '1A',
  return_3m: '3A',
  return_6m: '6A',
  return_ytd: 'YBB',
  return_1y: '1Y',
  return_3y: '3Y',
  return_5y: '5Y',
  daily_change: 'Günlük',
};

function formatFundPrice(price: number | null): string {
  if (typeof price !== 'number' || !Number.isFinite(price) || price <= 0) return '—';
  const decimals = price < 10 ? 4 : 2;
  return formatTry(price, { decimals });
}

function formatReturnCell(val: number | null): { text: string; cls: string } {
  if (typeof val !== 'number' || !Number.isFinite(val)) {
    return { text: '—', cls: 'muted' };
  }
  return {
    text: formatPct(val, { signed: true, decimals: 2 }),
    cls: val >= 0 ? 'pos' : 'neg',
  };
}

function formatAumTry(val: number | null): string {
  if (typeof val !== 'number' || !Number.isFinite(val) || val <= 0) return '—';
  if (val >= 1_000_000_000) return `₺${(val / 1_000_000_000).toFixed(1)} Mr`;
  if (val >= 1_000_000) return `₺${(val / 1_000_000).toFixed(1)} Mn`;
  if (val >= 1_000) return `₺${(val / 1_000).toFixed(0)} B`;
  return `₺${val.toFixed(0)}`;
}

function formatInvestors(val: number | null): string {
  if (typeof val !== 'number' || !Number.isFinite(val) || val <= 0) return '';
  if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(1)}M kişi`;
  if (val >= 1_000) return `${(val / 1_000).toFixed(1)}B kişi`;
  return `${val} kişi`;
}

function formatUpdatedAt(iso?: string | null): string {
  if (!iso) return 'Henüz güncellenmedi';
  return iso.replace('T', ' ').slice(0, 16);
}

function getTypePillClass(fundType: string): string {
  const ft = fundType.toUpperCase();
  if (ft === 'BYF') return 'pill-sky';
  if (ft === 'EMK') return 'pill-amber';
  return 'pill-teal';
}

function getHeroReturn(
  item: TefasScreenerItem,
  sortBy: TefasScreenerSortBy,
): { label: string; value: number | null } {
  switch (sortBy) {
    case 'return_1m':
      return { label: '1A', value: item.return_1m_pct };
    case 'return_3m':
      return { label: '3A', value: item.return_3m_pct };
    case 'return_6m':
      return { label: '6A', value: item.return_6m_pct };
    case 'return_ytd':
      return { label: 'YBB', value: item.return_ytd_pct };
    case 'return_3y':
      return { label: '3Y', value: item.return_3y_pct };
    case 'return_5y':
      return { label: '5Y', value: item.return_5y_pct };
    case 'daily_change':
      return { label: 'Günlük', value: item.daily_change_pct };
    default:
      return { label: '1Y', value: item.return_1y_pct };
  }
}

const RiskMeter: React.FC<{ level: number | null }> = ({ level }) => {
  if (typeof level !== 'number' || !Number.isFinite(level) || level < 1) {
    return <span className="muted mono">—</span>;
  }
  const clamped = Math.max(1, Math.min(7, Math.round(level)));
  const toneClass = clamped <= 2 ? 'on-low' : clamped <= 5 ? 'on-mid' : 'on-high';
  return (
    <div className="tefas-risk-meter" title={`Risk Düzeyi ${clamped}/7`}>
      <div className="tefas-risk-bars" aria-hidden="true">
        {Array.from({ length: 7 }).map((_, idx) => (
          <span key={idx} className={idx < clamped ? toneClass : ''} />
        ))}
      </div>
      <span className="mono">{clamped}</span>
    </div>
  );
};

export const TefasScreenerView: React.FC<TefasScreenerViewProps> = ({
  isAdmin = false,
  refreshKey = 0,
  onOpenDetail,
  onOpenTrade,
  onWatchlistAdded,
  onNotifySuccess,
  onNotifyError,
}) => {
  const [searchInput, setSearchInput] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [fundType, setFundType] = useState<TefasFundTypeFilter>('YAT');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [riskPreset, setRiskPreset] = useState<RiskPreset>('ALL');
  const [includeNonTefas, setIncludeNonTefas] = useState(false);
  const [sortBy, setSortBy] = useState<TefasScreenerSortBy>('return_1y');
  const [sortDir, setSortDir] = useState<TefasSortDir>('desc');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);

  const [data, setData] = useState<TefasScreenerResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryToken, setRetryToken] = useState(0);
  const [refreshingCatalog, setRefreshingCatalog] = useState(false);
  const [addingSymbol, setAddingSymbol] = useState<string | null>(null);

  const isFirstDebounceRef = useRef(true);

  useEffect(() => {
    if (isFirstDebounceRef.current) {
      isFirstDebounceRef.current = false;
      return;
    }
    const timer = window.setTimeout(() => {
      setDebouncedQuery(searchInput.trim());
      setPage(1);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    const riskRange = RISK_RANGES[riskPreset];

    apiClient
      .getTefasScreener({
        q: debouncedQuery || undefined,
        fund_type: fundType,
        category: selectedCategory || undefined,
        include_non_tefas: includeNonTefas,
        min_risk: riskRange.min,
        max_risk: riskRange.max,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: pageSize,
      })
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
              : 'TEFAS fon kataloğu yüklenemedi. Lütfen tekrar deneyin.';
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
  }, [
    debouncedQuery,
    fundType,
    selectedCategory,
    riskPreset,
    includeNonTefas,
    sortBy,
    sortDir,
    page,
    pageSize,
    retryToken,
    refreshKey,
  ]);

  const handleSort = useCallback(
    (col: TefasScreenerSortBy) => {
      setPage(1);
      if (sortBy === col) {
        setSortDir((prev) => (prev === 'desc' ? 'asc' : 'desc'));
      } else {
        setSortBy(col);
        setSortDir(col === 'symbol' ? 'asc' : 'desc');
      }
    },
    [sortBy],
  );

  const handleResetFilters = useCallback(() => {
    setSearchInput('');
    setDebouncedQuery('');
    setFundType('YAT');
    setSelectedCategory('');
    setRiskPreset('ALL');
    setIncludeNonTefas(false);
    setSortBy('return_1y');
    setSortDir('desc');
    setPage(1);
  }, []);

  const handleToggleLeaderCategory = useCallback(
    (category: string) => {
      setPage(1);
      setSelectedCategory((prev) => {
        const next = prev === category ? '' : category;
        if (next && (fundType === 'EMK' || fundType === 'BYF')) {
          setFundType('YAT');
        }
        return next;
      });
    },
    [fundType],
  );

  const handleWatchlistAdd = useCallback(
    async (item: TefasScreenerItem) => {
      if (item.in_watchlist || addingSymbol) return;
      setAddingSymbol(item.symbol);
      try {
        const added = await apiClient.addWatchlistSymbol(item.symbol, 'TEFAS', item.title);
        setData((prev) =>
          prev
            ? {
                ...prev,
                items: prev.items.map((it) =>
                  it.symbol === item.symbol ? { ...it, in_watchlist: true } : it,
                ),
              }
            : prev,
        );
        onWatchlistAdded(added.symbol, added.display_name || item.title);
      } catch (err: unknown) {
        const msg =
          err instanceof ApiError
            ? err.message
            : `${item.symbol} izleme listesine eklenemedi`;
        onNotifyError?.(msg);
      } finally {
        setAddingSymbol(null);
      }
    },
    [addingSymbol, onWatchlistAdded, onNotifyError],
  );

  const handleRefreshCatalog = useCallback(async () => {
    if (refreshingCatalog) return;
    setRefreshingCatalog(true);
    try {
      const res = await apiClient.refreshTefasCatalog();
      onNotifySuccess?.(
        res.status === 'already_refreshing'
          ? 'TEFAS kataloğu arka planda zaten yenileniyor.'
          : `TEFAS kataloğu yenilendi (${res.count} fon).`,
      );
      setRetryToken((t) => t + 1);
    } catch (err: unknown) {
      const msg =
        err instanceof ApiError ? err.message : 'TEFAS kataloğu yenilenemedi.';
      onNotifyError?.(msg);
    } finally {
      setRefreshingCatalog(false);
    }
  }, [refreshingCatalog, onNotifySuccess, onNotifyError]);

  const countsByType = useMemo(() => {
    const raw = data?.counts_by_type ?? data?.type_counts ?? {};
    const yat = raw.YAT ?? 0;
    const emk = raw.EMK ?? 0;
    const byf = raw.BYF ?? 0;
    const all = typeof raw.ALL === 'number' ? raw.ALL : yat + emk + byf;
    const katilim = typeof raw.KATILIM === 'number' ? raw.KATILIM : undefined;
    return { YAT: yat, EMK: emk, BYF: byf, ALL: all, KATILIM: katilim };
  }, [data]);

  const items = data?.items ?? [];
  const totalCount = data?.total_count ?? data?.total ?? 0;
  const totalPages = Math.max(1, data?.total_pages ?? 1);
  const categories = data?.categories ?? [];
  const leaders = data?.category_leaders ?? [];
  const nonTefasCount = data?.meta?.non_tefas_count ?? 0;
  const isStale = Boolean(data?.stale || data?.meta?.is_stale);
  const isBackendRefreshing = Boolean(data?.refreshing || data?.meta?.refreshing);
  const updatedAt = data?.updated_at ?? data?.meta?.updated_at ?? null;

  const activeFilterChips = useMemo(() => {
    const parts: string[] = [];
    if (debouncedQuery) parts.push(`Arama: "${debouncedQuery}"`);
    if (selectedCategory) parts.push(`Tür: ${selectedCategory}`);
    if (riskPreset !== 'ALL') parts.push(`Risk: ${RISK_RANGES[riskPreset].label}`);
    if (includeNonTefas) parts.push('TEFAS Dışı Dahil');
    if (fundType !== 'YAT') {
      const typeLabel =
        fundType === 'ALL' ? 'Tümü' : fundType === 'KATILIM' ? 'Katılım' : fundType;
      parts.push(`Tip: ${typeLabel}`);
    }
    return parts;
  }, [debouncedQuery, selectedCategory, riskPreset, includeNonTefas, fundType]);

  const startIndex = totalCount === 0 ? 0 : (page - 1) * pageSize + 1;
  const endIndex = Math.min(totalCount, page * pageSize);

  const renderSortIndicator = (col: TefasScreenerSortBy) => {
    if (sortBy !== col) return <span className="tefas-sort-ind" aria-hidden="true" />;
    return (
      <span className="tefas-sort-ind" aria-hidden="true">
        {sortDir === 'desc' ? '▼' : '▲'}
      </span>
    );
  };

  const getAriaSort = (col: TefasScreenerSortBy): 'ascending' | 'descending' | 'none' => {
    if (sortBy !== col) return 'none';
    return sortDir === 'desc' ? 'descending' : 'ascending';
  };

  return (
    <div className="tefas-screener-root" data-testid="tefas-screener-view">
      {/* Üst Meta ve Admin Yenileme Şeridi */}
      <div className="tefas-meta-bar">
        <div className="tefas-meta-left">
          <span className="pill pill-teal mono">
            TEFAS • {formatUpdatedAt(updatedAt)}
          </span>
          <span className="tefas-meta-summary mono" data-testid="tefas-total-count">
            {totalCount.toLocaleString('tr-TR')} fon listeleniyor
          </span>
          {isBackendRefreshing && (
            <span className="pill pill-sky">Arka planda yenileniyor...</span>
          )}
        </div>
        <div className="tefas-meta-right">
          {isAdmin && (
            <button
              type="button"
              className="btn tefas-refresh-btn"
              disabled={refreshingCatalog}
              onClick={() => void handleRefreshCatalog()}
            >
              {refreshingCatalog ? 'Yenileniyor...' : '↻ Kataloğu Yenile'}
            </button>
          )}
        </div>
      </div>

      {/* Seçenek B: 4 Kategori Lideri Kartı */}
      {leaders.length > 0 && (
        <details className="market-leaders">
          <summary>Kategorilerin öne çıkan fonları</summary>
        <section className="tefas-cat-strip" aria-label="Öne çıkan fon kategorileri">
          {leaders.slice(0, 4).map((leader) => {
            const isSelected = selectedCategory === leader.category;
            const retVal =
              typeof leader.return_1y_pct === 'number'
                ? leader.return_1y_pct
                : leader.return_1m_pct;
            const retLabel = typeof leader.return_1y_pct === 'number' ? '1Y' : '1A';
            const retFormatted = formatReturnCell(retVal);
            return (
              <button
                key={leader.category}
                type="button"
                className="tefas-cat-card"
                aria-pressed={isSelected}
                data-testid={`tefas-leader-card-${leader.symbol}`}
                onClick={() => handleToggleLeaderCategory(leader.category)}
              >
                <div className="tefas-cat-card-top">
                  <span className="tefas-cat-card-title">{leader.short_label}</span>
                  <span className="tefas-cat-card-cnt mono">
                    {leader.risk_level ? `Risk ${leader.risk_level}/7` : retLabel}
                  </span>
                </div>
                <div className="tefas-cat-card-leader">
                  <span className="tefas-cat-leader-code" title={leader.title}>
                    Lider: <strong>{leader.symbol}</strong>
                  </span>
                  <span className={`tefas-cat-leader-ret mono ${retFormatted.cls}`}>
                    {retFormatted.text}
                  </span>
                </div>
              </button>
            );
          })}
        </section>
        </details>
      )}

      <div className="panel-card tefas-screener-panel">
        {/* Gecikmeli (Stale) Uyarı Bandı */}
        {isStale && !error && (
          <div className="tefas-status-banner" role="status" data-testid="tefas-stale-banner">
            <span>
              Güncelleme gecikti. Son kayıt (
              {formatUpdatedAt(updatedAt)}) gösteriliyor.
            </span>
            {isAdmin && (
              <button
                type="button"
                className="btn tefas-banner-btn"
                disabled={refreshingCatalog}
                onClick={() => void handleRefreshCatalog()}
              >
                {refreshingCatalog ? 'Yenileniyor...' : 'Tekrar Dene'}
              </button>
            )}
          </div>
        )}

        {/* Filtre Üst Satırı: Arama + Şemsiye Türü + Risk + TEFAS Dışı Toggle */}
        <div className="tefas-filter-top" role="search" aria-label="TEFAS fon filtreleri">
          <div className="tefas-search-box">
            <span className="tefas-search-icon" aria-hidden="true">
              <svg width="18" height="18" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
            </span>
            <input
              type="search"
              placeholder="Fon kodu, adı veya kurucu ara"
              aria-label="TEFAS fon ara"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
          </div>

          <div className="tefas-right-controls">
            <select
              className="tefas-select"
              aria-label="Şemsiye fon türü"
              value={selectedCategory}
              onChange={(e) => {
                setSelectedCategory(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Tüm Şemsiye Türleri</option>
              {categories.map((cat) => (
                <option key={cat.name} value={cat.name}>
                  {cat.name} ({cat.count})
                </option>
              ))}
            </select>

            <select
              className="tefas-select"
              aria-label="Risk düzeyi filtresi"
              value={riskPreset}
              onChange={(e) => {
                setRiskPreset(e.target.value as RiskPreset);
                setPage(1);
              }}
            >
              <option value="ALL">{RISK_RANGES.ALL.label}</option>
              <option value="LOW">{RISK_RANGES.LOW.label}</option>
              <option value="MID">{RISK_RANGES.MID.label}</option>
              <option value="HIGH">{RISK_RANGES.HIGH.label}</option>
            </select>

            <label
              className={`tefas-toggle-label ${includeNonTefas ? 'checked' : ''}`}
              title="TEFAS'ta işlem görmeyen özel/serbest fonları da listeye ekle"
            >
              <input
                type="checkbox"
                checked={includeNonTefas}
                onChange={(e) => {
                  setIncludeNonTefas(e.target.checked);
                  setPage(1);
                }}
              />
              <span>
                TEFAS Dışı Fonları Göster
                {nonTefasCount > 0 ? ` (+${nonTefasCount.toLocaleString('tr-TR')})` : ''}
              </span>
            </label>
          </div>
        </div>

        {/* Filtre İkinci Satırı: Fon Tipi Çipleri */}
        <div className="tefas-filter-row-2">
          <div className="filter-chips" role="group" aria-label="Fon tipi filtresi">
            {(
              [
                { id: 'ALL', label: `Tümü (${countsByType.ALL.toLocaleString('tr-TR')})` },
                { id: 'YAT', label: `YAT (${countsByType.YAT.toLocaleString('tr-TR')})` },
                { id: 'EMK', label: `EMK (${countsByType.EMK.toLocaleString('tr-TR')})` },
                { id: 'BYF', label: `BYF (${countsByType.BYF.toLocaleString('tr-TR')})` },
                {
                  id: 'KATILIM',
                  label:
                    typeof countsByType.KATILIM === 'number'
                      ? `Katılım (${countsByType.KATILIM.toLocaleString('tr-TR')})`
                      : 'Katılım',
                },
              ] as const
            ).map((chip) => (
              <button
                key={chip.id}
                type="button"
                className={`chip ${chip.id === 'KATILIM' ? 'chip-participation' : ''} ${fundType === chip.id ? 'active' : ''}`}
                aria-pressed={fundType === chip.id}
                title={chip.id === 'KATILIM' ? 'Katılım (faizsiz) fonları' : undefined}
                onClick={() => {
                  setFundType(chip.id);
                  setSelectedCategory('');
                  setPage(1);
                }}
              >
                {chip.label}
              </button>
            ))}
          </div>

          <div className="tefas-emk-hint">
            EMK fonları <strong>salt inceleme</strong> modundadır (BES kapsamı)
          </div>
        </div>

        {/* Aktif Filtre Özeti */}
        {activeFilterChips.length > 0 && (
          <div className="tefas-active-filters" data-testid="tefas-active-filters">
            <span>Aktif filtreler: {activeFilterChips.join(' · ')}</span>
            <button type="button" className="btn tefas-clear-btn" onClick={handleResetFilters}>
              Filtreleri Temizle
            </button>
          </div>
        )}

        {/* Hata Durumu */}
        {!loading && error && (
          <div className="tefas-error-state" role="alert" data-testid="tefas-error-state">
            <p>{error}</p>
            <button
              type="button"
              className="btn"
              onClick={() => setRetryToken((t) => t + 1)}
            >
              Tekrar Dene
            </button>
          </div>
        )}

        {/* Yükleniyor İskeleti */}
        {loading && (
          <div className="tefas-skeleton-wrap" data-testid="tefas-loading-skeleton">
            {Array.from({ length: 6 }).map((_, idx) => (
              <div key={idx} className="tefas-skel-row">
                <div className="tefas-skel-bar" style={{ width: '28%' }} />
                <div className="tefas-skel-bar" style={{ width: '12%' }} />
                <div className="tefas-skel-bar" style={{ width: '10%' }} />
                <div className="tefas-skel-bar" style={{ width: '10%' }} />
                <div className="tefas-skel-bar" style={{ width: '10%' }} />
                <div className="tefas-skel-bar" style={{ width: '16%' }} />
              </div>
            ))}
          </div>
        )}

        {/* Boş Sonuç Durumu */}
        {!loading && !error && items.length === 0 && (
          <div className="tefas-empty-state" data-testid="tefas-empty-state">
            <h3>Eşleşen fon bulunamadı</h3>
            <p>
              Filtreleri gevşetin veya &ldquo;TEFAS Dışı Fonları Göster&rdquo; seçeneğini açarak
              tekrar deneyin.
            </p>
            <button type="button" className="btn btn-auto" onClick={handleResetFilters}>
              Filtreleri Sıfırla
            </button>
          </div>
        )}

        {/* Masaüstü Akıllı Tablo (Sticky İlk Sütun) */}
        {!loading && !error && items.length > 0 && (
          <>
            <div className="tefas-desktop-table-wrap" tabIndex={0} aria-label="TEFAS fon tarama tablosu">
              <table className="tefas-smart-table">
                <thead>
                  <tr>
                    <th
                      className={`tefas-col-sticky tefas-sortable ${sortBy === 'symbol' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('symbol')}
                      onClick={() => handleSort('symbol')}
                    >
                      Fon {renderSortIndicator('symbol')}
                    </th>
                    <th
                      className={`num tefas-sortable ${sortBy === 'price' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('price')}
                      onClick={() => handleSort('price')}
                    >
                      Fiyat (₺) {renderSortIndicator('price')}
                    </th>
                    <th
                      className={`num tefas-sortable ${sortBy === 'daily_change' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('daily_change')}
                      onClick={() => handleSort('daily_change')}
                    >
                      Günlük {renderSortIndicator('daily_change')}
                    </th>
                    <th
                      className={`num tefas-sortable ${sortBy === 'return_1m' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('return_1m')}
                      onClick={() => handleSort('return_1m')}
                    >
                      1A {renderSortIndicator('return_1m')}
                    </th>
                    <th
                      className={`num tefas-sortable ${sortBy === 'return_3m' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('return_3m')}
                      onClick={() => handleSort('return_3m')}
                    >
                      3A {renderSortIndicator('return_3m')}
                    </th>
                    <th
                      className={`num tefas-sortable tefas-col-6m ${sortBy === 'return_6m' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('return_6m')}
                      onClick={() => handleSort('return_6m')}
                    >
                      6A {renderSortIndicator('return_6m')}
                    </th>
                    <th
                      className={`num tefas-sortable ${sortBy === 'return_ytd' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('return_ytd')}
                      onClick={() => handleSort('return_ytd')}
                    >
                      YBB {renderSortIndicator('return_ytd')}
                    </th>
                    <th
                      className={`num tefas-sortable ${sortBy === 'return_1y' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('return_1y')}
                      onClick={() => handleSort('return_1y')}
                    >
                      1Y {renderSortIndicator('return_1y')}
                    </th>
                    <th
                      className={`num tefas-sortable tefas-col-3y ${sortBy === 'return_3y' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('return_3y')}
                      onClick={() => handleSort('return_3y')}
                    >
                      3Y {renderSortIndicator('return_3y')}
                    </th>
                    <th
                      className={`num tefas-sortable tefas-col-5y ${sortBy === 'return_5y' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('return_5y')}
                      onClick={() => handleSort('return_5y')}
                    >
                      5Y {renderSortIndicator('return_5y')}
                    </th>
                    <th
                      className={`tefas-sortable ${sortBy === 'risk' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('risk')}
                      onClick={() => handleSort('risk')}
                    >
                      Risk {renderSortIndicator('risk')}
                    </th>
                    <th
                      className={`num tefas-sortable ${sortBy === 'aum' ? 'sorted' : ''}`}
                      aria-sort={getAriaSort('aum')}
                      onClick={() => handleSort('aum')}
                    >
                      Büyüklük {renderSortIndicator('aum')}
                    </th>
                    <th className="num">İşlem</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => {
                    const daily = formatReturnCell(item.daily_change_pct);
                    const r1m = formatReturnCell(item.return_1m_pct);
                    const r3m = formatReturnCell(item.return_3m_pct);
                    const r6m = formatReturnCell(item.return_6m_pct);
                    const rytd = formatReturnCell(item.return_ytd_pct);
                    const r1y = formatReturnCell(item.return_1y_pct);
                    const r3y = formatReturnCell(item.return_3y_pct);
                    const r5y = formatReturnCell(item.return_5y_pct);
                    const isEmk = item.fund_type.toUpperCase() === 'EMK';
                    const canTrade = !isEmk && item.tradable;
                    const isAdding = addingSymbol === item.symbol;
                    const invStr = formatInvestors(item.investor_count);

                    return (
                      <tr key={item.symbol} data-testid={`tefas-row-${item.symbol}`}>
                        <td className="tefas-col-sticky">
                          <div className="tefas-fund-cell">
                            <div className="tefas-fund-head">
                              <button
                                type="button"
                                className="tefas-fund-code-btn mono"
                                onClick={() => onOpenDetail(item)}
                                title={`${item.symbol} detayını aç`}
                              >
                                {item.symbol}
                              </button>
                              <span className={`pill ${getTypePillClass(item.fund_type)}`}>
                                {item.fund_type}
                              </span>
                              {item.is_participation === true && (
                                <span
                                  className="pill pill-participation"
                                  title="Katılım (Faizsiz) Fon"
                                  data-testid={`tefas-participation-badge-${item.symbol}`}
                                >
                                  Katılım
                                </span>
                              )}
                              {!item.tefas_traded && (
                                <span className="pill pill-neutral">TEFAS Dışı</span>
                              )}
                              {item.held_quantity > 0 && (
                                <span
                                  className="pill pill-live mono"
                                  title={`Portföyünüzde ${item.held_quantity.toFixed(4)} adet`}
                                >
                                  Portföyde
                                </span>
                              )}
                            </div>
                            <div className="tefas-fund-name" title={item.title}>
                              {item.title}
                            </div>
                            {item.category && (
                              <div className="tefas-fund-cat" title={item.category}>
                                {item.category}
                              </div>
                            )}
                          </div>
                        </td>
                        <td className="num mono">{formatFundPrice(item.price_try)}</td>
                        <td className={`num mono ${daily.cls}`}>{daily.text}</td>
                        <td className={`num mono ${r1m.cls}`}>{r1m.text}</td>
                        <td className={`num mono ${r3m.cls}`}>{r3m.text}</td>
                        <td className={`num mono tefas-col-6m ${r6m.cls}`}>{r6m.text}</td>
                        <td className={`num mono ${rytd.cls}`}>{rytd.text}</td>
                        <td className={`num mono tefas-col-1y ${r1y.cls}`}>{r1y.text}</td>
                        <td className={`num mono tefas-col-3y ${r3y.cls}`}>{r3y.text}</td>
                        <td className={`num mono tefas-col-5y ${r5y.cls}`}>{r5y.text}</td>
                        <td>
                          <RiskMeter level={item.risk_level} />
                        </td>
                        <td className="num">
                          <div className="tefas-aum-cell mono">
                            <span>{formatAumTry(item.aum_try)}</span>
                            {invStr && <span className="tefas-inv-sub">{invStr}</span>}
                          </div>
                        </td>
                        <td className="num">
                          <div className="tefas-act-row">
                            <button
                              type="button"
                              className="mini-btn mini-btn-detail"
                              title={`${item.symbol} detay ve portföy dağılımı`}
                              aria-label={`${item.symbol} detay`}
                              onClick={() => onOpenDetail(item)}
                            >
                              ℹ İçerik
                            </button>
                            {item.in_watchlist ? (
                              <span
                                className="mini-btn tefas-btn-watched"
                                aria-label={`${item.symbol} izleme listesinde`}
                              >
                                ✓ Listede
                              </span>
                            ) : (
                              <button
                                type="button"
                                className="mini-btn tefas-btn-watch"
                                disabled={Boolean(addingSymbol)}
                                aria-label={`${item.symbol} izleme listesine ekle`}
                                onClick={() => void handleWatchlistAdd(item)}
                              >
                                {isAdding ? '...' : '+ Ekle'}
                              </button>
                            )}
                            {canTrade ? (
                              <button
                                type="button"
                                className="mini-btn mini-btn-buy"
                                aria-label={`${item.symbol} sanal al sat`}
                                onClick={() => onOpenTrade(item, 'BUY')}
                              >
                                Al/Sat
                              </button>
                            ) : (
                              <button
                                type="button"
                                className="mini-btn tefas-btn-readonly"
                                disabled
                                aria-disabled="true"
                                title={
                                  isEmk
                                    ? 'Emeklilik fonları (EMK) yalnızca inceleme amaçlıdır'
                                    : 'Güncel fiyat bulunmadığı için işlem yapılamaz'
                                }
                              >
                                Sadece İnceleme
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Mobil 2 Sütunlu Kompakt Kart Görünümü (Seçenek B) */}
            <div className="tefas-mobile-cards-wrap" data-testid="tefas-mobile-cards">
              <div className="tefas-mob-sort-bar">
                <span className="tefas-mob-sort-lbl">Sırala:</span>
                <select
                  className="tefas-select"
                  aria-label="Mobil sıralama"
                  value={sortBy}
                  onChange={(e) => {
                    setSortBy(e.target.value as TefasScreenerSortBy);
                    setSortDir('desc');
                    setPage(1);
                  }}
                >
                  <option value="return_1y">1 Yıllık Getiri</option>
                  <option value="return_ytd">YBB Getiri</option>
                  <option value="return_6m">6 Aylık Getiri</option>
                  <option value="return_3m">3 Aylık Getiri</option>
                  <option value="return_1m">1 Aylık Getiri</option>
                  <option value="daily_change">Günlük Değişim</option>
                  <option value="aum">Fon Büyüklüğü</option>
                  <option value="price">Fiyat (₺)</option>
                </select>
              </div>

              <div className="tefas-mob-cards-grid">
                {items.map((item) => {
                  const hero = getHeroReturn(item, sortBy);
                  const heroFmt = formatReturnCell(hero.value);
                  const r1m = formatReturnCell(item.return_1m_pct);
                  const r3m = formatReturnCell(item.return_3m_pct);
                  const r1y = formatReturnCell(item.return_1y_pct);
                  const daily = formatReturnCell(item.daily_change_pct);
                  const isEmk = item.fund_type.toUpperCase() === 'EMK';
                  const canTrade = !isEmk && item.tradable;
                  const isAdding = addingSymbol === item.symbol;
                  const periodTag = PERIOD_SORT_LABELS[sortBy] ?? hero.label;

                  return (
                    <article key={item.symbol} className="tefas-fund-card">
                      <div className="tefas-fc-head">
                        <button
                          type="button"
                          className="tefas-fund-code-btn mono"
                          onClick={() => onOpenDetail(item)}
                        >
                          {item.symbol}
                        </button>
                        <div style={{ display: 'flex', gap: 4, alignItems: 'center', flexWrap: 'wrap' }}>
                          <span className={`pill ${getTypePillClass(item.fund_type)}`}>
                            {item.fund_type}
                          </span>
                          {item.is_participation === true && (
                            <span
                              className="pill pill-participation"
                              title="Katılım (Faizsiz) Fon"
                            >
                              Katılım
                            </span>
                          )}
                          {typeof item.risk_level === 'number' && (
                            <span className="pill pill-neutral mono">R{item.risk_level}</span>
                          )}
                        </div>
                      </div>

                      <div className="tefas-fc-name" title={item.title}>
                        {item.title}
                      </div>

                      <div className="tefas-fc-hero-ret">
                        <span className="muted" style={{ fontSize: 11 }}>
                          {periodTag} Getiri
                        </span>
                        <strong className={`mono ${heroFmt.cls}`} style={{ fontSize: 14 }}>
                          {heroFmt.text}
                        </strong>
                      </div>

                      <div className="tefas-fc-mini-rets mono">
                        <div className="tefas-fc-mini-cell">
                          <div className="muted">1A</div>
                          <div className={r1m.cls}>{r1m.text}</div>
                        </div>
                        <div className="tefas-fc-mini-cell">
                          <div className="muted">3A</div>
                          <div className={r3m.cls}>{r3m.text}</div>
                        </div>
                        <div className="tefas-fc-mini-cell">
                          <div className="muted">1Y</div>
                          <div className={r1y.cls}>{r1y.text}</div>
                        </div>
                      </div>

                      <div className="tefas-fc-price-row mono">
                        <span>{formatFundPrice(item.price_try)}</span>
                        <span className={daily.cls}>{daily.text}</span>
                      </div>

                      <div className="tefas-fc-actions">
                        <button
                          type="button"
                          className="mini-btn mini-btn-detail"
                          aria-label={`${item.symbol} detay (mobil)`}
                          onClick={() => onOpenDetail(item)}
                        >
                          ℹ
                        </button>
                        {item.in_watchlist ? (
                          <span className="mini-btn tefas-btn-watched">✓</span>
                        ) : (
                          <button
                            type="button"
                            className="mini-btn tefas-btn-watch"
                            disabled={Boolean(addingSymbol)}
                            aria-label={`${item.symbol} izle (mobil)`}
                            onClick={() => void handleWatchlistAdd(item)}
                          >
                            {isAdding ? '…' : '+'}
                          </button>
                        )}
                        {canTrade ? (
                          <button
                            type="button"
                            className="mini-btn mini-btn-buy tefas-btn-grow"
                            onClick={() => onOpenTrade(item, 'BUY')}
                          >
                            Al/Sat
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="mini-btn tefas-btn-readonly tefas-btn-grow"
                            disabled
                            aria-disabled="true"
                          >
                            İnceleme
                          </button>
                        )}
                      </div>
                    </article>
                  );
                })}
              </div>
            </div>

            {/* Sayfalama Çubuğu */}
            <div className="tefas-pager" data-testid="tefas-pager">
              <span className="mono">
                Gösterilen: {startIndex}–{endIndex} / {totalCount.toLocaleString('tr-TR')} fon (Sayfa{' '}
                {page} / {totalPages})
              </span>
              <div className="tefas-pager-controls">
                <select
                  className="tefas-select tefas-pagesize-select"
                  aria-label="Sayfa başına fon"
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setPage(1);
                  }}
                >
                  <option value={25}>25 / sayfa</option>
                  <option value={50}>50 / sayfa</option>
                  <option value={100}>100 / sayfa</option>
                </select>
                <button
                  type="button"
                  className="tefas-page-btn"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  ‹ Önceki
                </button>
                <button
                  type="button"
                  className="tefas-page-btn"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                >
                  Sonraki ›
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
};

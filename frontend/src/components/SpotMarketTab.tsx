import React, { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type {
  MarketHint,
  MarketTick,
  PositionItem,
  SpotStockItem,
  SpotWatchlistResponse,
  TefasAllocationItem,
  TefasScreenerItem,
} from '../types/api';
import { formatPct, formatTry, formatUsd } from '../utils/format';
import { AssetDetailDrawer, type AssetDetailContext } from './AssetDetailDrawer';
import './markets.css';
import { AssetComparison } from './AssetComparison';
import { DiscoverPanel } from './DiscoverPanel';
import { SpotOrderModal, validSpotPrice, type SpotOrderTarget } from './SpotOrderModal';

import { TefasScreenerView } from './TefasScreenerView';

const TEFAS_BAR_COLORS = [
  '#10b981',
  '#38bdf8',
  '#f59e0b',
  '#8b5cf6',
  '#14b8a6',
  '#f43f5e',
  '#64748b',
];

interface LazyFundDetail {
  allocation: TefasAllocationItem[];
  allocation_date?: string | null;
  aum_try?: number | null;
  investor_count?: number | null;
  risk_level?: number | null;
  category?: string | null;
  loading?: boolean;
  attempted?: boolean;
}

function formatCompactTry(val: number, billionDecimals = 1): string {
  if (!Number.isFinite(val) || val <= 0) return '₺0';
  if (val >= 1_000_000_000_000) return `₺${(val / 1_000_000_000_000).toFixed(2)} Tn`;
  if (val >= 1_000_000_000) return `₺${(val / 1_000_000_000).toFixed(billionDecimals)} Mr`;
  if (val >= 1_000_000) return `₺${(val / 1_000_000).toFixed(1)} Mn`;
  return `₺${Math.round(val).toLocaleString('tr-TR')}`;
}

interface SpotMarketTabProps {
  tick: MarketTick | null;
  openPositions: PositionItem[];
  cashUsd: number;
  spotFeePct: number;
  isAdmin?: boolean;
  onTradeSuccess: (message: string) => void;
  onTradeError: (message: string) => void;
  onCreateAlert?: (symbol: string) => void;
}

type MarketFilter =
  | 'all'
  | 'BIST_STOCK'
  | 'TEFAS_FUND'
  | 'US_STOCK'
  | 'WORLD_STOCK'
  | 'CRYPTO_SPOT'
  | 'GOLD_COMMODITY';

const SYMBOL_PLACEHOLDERS: Record<MarketHint, string> = {
  BIST: 'Örn: EREGL, TOASO, VESTL',
  TEFAS: 'Örn: AFT, MAC, GMR, IPJ',
  US: 'Örn: AMD, META, VOO',
  AUTO: 'Örn: EREGL.IS, AFT, GOOGL',
};

function resolveStockCategory(st: SpotStockItem): Exclude<MarketFilter, 'all'> {
  const assetType = (st.asset_type ?? '').toUpperCase();
  const market = (st.market ?? '').toUpperCase();
  if (assetType === 'TEFAS_FUND' || market === 'TEFAS') return 'TEFAS_FUND';
  if (assetType === 'BIST_STOCK' || market === 'BIST') return 'BIST_STOCK';
  if (assetType === 'WORLD_STOCK' || market === 'WORLD') return 'WORLD_STOCK';
  if (assetType === 'CRYPTO_SPOT' || market === 'CRYPTO_SPOT' || market === 'CRYPTO') {
    return 'CRYPTO_SPOT';
  }
  if (
    assetType === 'GOLD' ||
    assetType === 'COMMODITY' ||
    market === 'GOLD' ||
    market === 'COMMODITY'
  ) {
    return 'GOLD_COMMODITY';
  }
  return 'US_STOCK';
}

const categories: Record<MarketFilter, string> = {
  all: 'Tümü', GOLD_COMMODITY: 'Altın ve emtia', BIST_STOCK: 'BIST',
  US_STOCK: 'ABD', WORLD_STOCK: 'Dünya', CRYPTO_SPOT: 'Kripto', TEFAS_FUND: 'TEFAS Fonları',
};

function searchKey(value: string) {
  return value.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ı/g, 'i');
}

export const SpotMarketTab: React.FC<SpotMarketTabProps> = ({
  tick,
  openPositions,
  cashUsd,
  spotFeePct,
  isAdmin = true,
  onTradeSuccess,
  onTradeError,
  onCreateAlert,
}) => {
  const [activeSubTab, setActiveSubTab] = useState<'watchlist' | 'tefas_screener' | 'discover'>('watchlist');
  const [screenerRefreshKey, setScreenerRefreshKey] = useState(0);
  const [watchlist, setWatchlist] = useState<SpotWatchlistResponse | null>(null);
  const [search, setSearch] = useState('');
  const [manage, setManage] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [marketFilter, setMarketFilter] = useState<MarketFilter>('all');
  const [participationOnly, setParticipationOnly] = useState(false);
  const [newSymbol, setNewSymbol] = useState('');
  const [marketHint, setMarketHint] = useState<MarketHint>('BIST');
  const [adding, setAdding] = useState(false);
  const [orderTarget, setOrderTarget] = useState<SpotOrderTarget | null>(null);
  const [detailAsset, setDetailAsset] = useState<AssetDetailContext | null>(null);
  const [expandedFunds, setExpandedFunds] = useState<Record<string, boolean>>({});
  const [lazyFundDetails, setLazyFundDetails] = useState<Record<string, LazyFundDetail>>({});
  const mountedRef = useRef(true);
  const inFlightFundsRef = useRef<Set<string>>(new Set());
  const autoPrefetchedRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const fetchFundDetail = useCallback(async (symbol: string) => {
    if (!symbol || inFlightFundsRef.current.has(symbol)) return;
    inFlightFundsRef.current.add(symbol);
    setLazyFundDetails((prev) => ({
      ...prev,
      [symbol]: {
        ...(prev[symbol] ?? { allocation: [] }),
        loading: true,
        attempted: true,
      },
    }));
    try {
      const res = await apiClient.getAssetFundamentals(symbol);
      if (!mountedRef.current) return;
      setLazyFundDetails((prev) => ({
        ...prev,
        [symbol]: {
          allocation: Array.isArray(res.allocation) ? res.allocation : [],
          allocation_date: res.allocation_date ?? null,
          aum_try: res.aum_try ?? null,
          investor_count: res.investor_count ?? null,
          risk_level: res.risk_level ?? null,
          category: res.category ?? null,
          loading: false,
          attempted: true,
        },
      }));
    } catch {
      if (!mountedRef.current) return;
      setLazyFundDetails((prev) => ({
        ...prev,
        [symbol]: {
          ...(prev[symbol] ?? { allocation: [] }),
          loading: false,
          attempted: true,
        },
      }));
    } finally {
      inFlightFundsRef.current.delete(symbol);
    }
  }, []);

  const toggleFundExpand = (symbol: string, hasAlloc: boolean) => {
    const willExpand = !expandedFunds[symbol];
    setExpandedFunds((prev) => ({ ...prev, [symbol]: willExpand }));
    if (willExpand && !hasAlloc) {
      void fetchFundDetail(symbol);
    }
  };

  const loadWatchlist = useCallback(async () => {
    try {
      const data = await apiClient.getSpotWatchlist();
      setWatchlist(data);
      setLoadError(false);
    } catch {
      setLoadError(true);
    }
  }, []);

  useEffect(() => {
    void loadWatchlist();
    const id = window.setInterval(() => {
      void loadWatchlist();
    }, 30000);
    return () => window.clearInterval(id);
  }, [loadWatchlist]);

  const usdTry = tick?.usd_try ?? watchlist?.usd_try_rate ?? 0;

  const gramPriceTry = tick?.gold?.gram_try ?? watchlist?.gold?.gram?.price_try ?? 0;
  const gramPriceUsd = tick?.gold?.gram_usd ?? watchlist?.gold?.gram?.price_usd ?? 0;
  const gramChange = tick?.gold?.change_24h_pct ?? watchlist?.gold?.gram?.change_24h_pct ?? 0;
  const gramSource = watchlist?.gold?.gram?.source ?? 'Binance 7/24: PAXG×USDTTRY';

  const onsPriceUsd = tick?.gold?.ons_usd ?? watchlist?.gold?.ons?.price_usd ?? 0;
  const onsChange = tick?.gold?.change_24h_pct ?? watchlist?.gold?.ons?.change_24h_pct ?? 0;
  const onsSource = watchlist?.gold?.ons?.source ?? 'Binance 7/24: PAXGUSDT';
  const onsYahooRef = watchlist?.gold?.ons?.ref_yahoo_usd ?? null;

  const getHeldQty = (symbol: string) => {
    const pos = openPositions.find((p) => p.symbol === symbol && p.status === 'OPEN');
    return pos?.quantity ?? 0;
  };

  const hasQuote = (st: SpotStockItem) => validSpotPrice(st.price_local) &&
    validSpotPrice(st.price_usd) && (st.currency === 'USD' || validSpotPrice(usdTry));

  const stocks: SpotStockItem[] = watchlist?.assets
    ? watchlist.assets.filter(
        (a) =>
          (a.asset_type ?? '').toUpperCase() !== 'GOLD' &&
          a.symbol !== 'XAUUSD' &&
          a.symbol !== 'XAUTRY_GR',
      )
    : [...(watchlist?.stocks ?? []), ...(watchlist?.crypto ?? [])];
  const gold: SpotStockItem[] = [
    { symbol: 'XAUTRY_GR', market: 'GOLD', asset_type: 'GOLD', display_name: 'Gram Altın',
      currency: 'TRY', price_local: gramPriceTry, price_usd: gramPriceUsd, change_pct: gramChange,
      market_open: true, stale: false, sparkline: [] },
    { symbol: 'XAUUSD', market: 'GOLD', asset_type: 'GOLD', display_name: 'Ons Altın',
      currency: 'USD', price_local: onsPriceUsd, price_usd: onsPriceUsd, change_pct: onsChange,
      market_open: true, stale: false, sparkline: [] },
  ];
  const allAssets = [...gold, ...stocks];
  const participationCount = stocks.filter((s) => s.is_participation).length;
  const showParticipationToggle = ['all', 'BIST_STOCK', 'TEFAS_FUND'].includes(marketFilter);
  const selectCategory = (category: MarketFilter) => {
    setMarketFilter(category);
    if (!['all', 'BIST_STOCK', 'TEFAS_FUND'].includes(category)) setParticipationOnly(false);
  };
  const query = searchKey(search);
  const filteredStocks = allAssets.filter((st) =>
    (marketFilter === 'all' || resolveStockCategory(st) === marketFilter) &&
    (!participationOnly || st.is_participation) &&
    (!query || searchKey(st.symbol + ' ' + st.display_name).includes(query)),
  );

  useEffect(() => {
    if (activeSubTab !== 'watchlist' || marketFilter !== 'TEFAS_FUND' || !watchlist) return;
    const tefasItems = stocks.filter((st) => resolveStockCategory(st) === 'TEFAS_FUND');
    const missing = tefasItems
      .filter(
        (st) =>
          (!Array.isArray(st.allocation) || st.allocation.length === 0) &&
          !autoPrefetchedRef.current.has(st.symbol),
      )
      .slice(0, 6);
    for (const item of missing) {
      autoPrefetchedRef.current.add(item.symbol);
      void fetchFundDetail(item.symbol);
    }
  }, [activeSubTab, marketFilter, watchlist, stocks, fetchFundDetail]);
  const openDetails = (st: SpotStockItem) => {
    const source = st.symbol === 'XAUTRY_GR' ? gramSource : st.symbol === 'XAUUSD' ? onsSource
      : st.market === 'TEFAS' ? 'TEFAS' : resolveStockCategory(st) === 'CRYPTO_SPOT' ? 'Binance'
      : typeof st.fetched_age_sec === 'number' ? 'Yahoo · ' + st.fetched_age_sec + ' sn önce' : 'Yahoo';
    setDetailAsset({
      symbol: st.symbol, displayName: st.display_name, assetType: st.asset_type ?? resolveStockCategory(st),
      currency: st.currency, priceLocal: st.price_local, priceUsd: st.price_usd, changePct: st.change_pct,
      sparkline: st.sparkline, isParticipation: st.is_participation, participationIndices: st.participation_indices,
      priceUnavailable: !hasQuote(st),
      quoteSource: source,
      formula: st.symbol === 'XAUTRY_GR' ? '(PAXGUSDT ÷ 31,1034768) × USDTTRY'
        : st.symbol === 'XAUUSD' && onsYahooRef ? 'Yahoo referansı ' + formatUsd(onsYahooRef) : undefined,
    });
  };

  const moversSource = filteredStocks.filter(
    (s) => s.price_local > 0 && typeof s.change_pct === 'number' && Number.isFinite(s.change_pct),
  );
  const topGainers = [...moversSource]
    .filter((s) => s.change_pct > 0)
    .sort((a, b) => b.change_pct - a.change_pct)
    .slice(0, 3);
  const topLosers = [...moversSource]
    .filter((s) => s.change_pct < 0)
    .sort((a, b) => a.change_pct - b.change_pct)
    .slice(0, 3);
  const hasMovers = topGainers.length > 0 || topLosers.length > 0;

  const handleAddSymbol = async (e: React.FormEvent) => {
    e.preventDefault();
    const clean = newSymbol.trim().toUpperCase();
    if (!clean) return;
    setAdding(true);
    try {
      const added = await apiClient.addWatchlistSymbol(clean, marketHint);
      setNewSymbol('');
      setSearch('');
      selectCategory('all');
      setParticipationOnly(false);
      setManage(false);
      onTradeSuccess(`${added.symbol} (${added.display_name}) izleme listesine eklendi`);
      await loadWatchlist();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Sembol eklenemedi';
      onTradeError(msg);
    } finally {
      setAdding(false);
    }
  };

  const handleRemoveSymbol = async (symbol: string) => {
    try {
      await apiClient.removeWatchlistSymbol(symbol);
      onTradeSuccess(`${symbol} izleme listesinden kaldırıldı`);
      await loadWatchlist();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Sembol kaldırılamadı';
      onTradeError(msg);
    }
  };

  const handleOpenTradeFromDrawer = (symbol: string, initialAction: 'BUY' | 'SELL' = 'BUY') => {
    const current = detailAsset?.symbol === symbol ? detailAsset : null;
    if (current?.tradable === false || current?.fundType?.toUpperCase() === 'EMK') return;
    const asset = allAssets.find(item => item.symbol === symbol);
    const currency = asset?.currency ?? current?.currency ?? 'TRY';
    const fxRate = currency === 'TRY' ? usdTry : 1;
    const priceLocal = asset ? asset.price_local : current?.priceLocal;
    const priceUsd = asset ? asset.price_usd : current?.priceUsd ??
      (validSpotPrice(priceLocal) && validSpotPrice(fxRate) ? priceLocal / fxRate : undefined);
    if (current?.priceUnavailable || !validSpotPrice(priceLocal) ||
        !validSpotPrice(priceUsd) || !validSpotPrice(fxRate)) {
      onTradeError('Geçerli fiyat alınamadı. Sanal işlem yapılamıyor.');
      return;
    }
    setDetailAsset(null);
    setOrderTarget({
      symbol, displayName: asset?.display_name ?? current?.displayName ?? symbol,
      currency, priceLocal, priceUsd, fxRate,
      marketOpen: asset?.market_open ?? true,
      stale: asset?.stale ?? false,
      heldQuantity: getHeldQty(symbol),
      initialAction,
    });
  };

  const handleOpenDetailFromScreener = (item: TefasScreenerItem) => {
    const priceLocal =
      typeof item.price_try === 'number' && item.price_try > 0 ? item.price_try : undefined;
    const priceUsd =
      priceLocal !== undefined && usdTry > 0 ? priceLocal / usdTry : undefined;
    setDetailAsset({
      symbol: item.symbol,
      displayName: item.title,
      assetType: 'TEFAS_FUND',
      currency: 'TRY',
      priceLocal,
      priceUsd,
      changePct: typeof item.daily_change_pct === 'number' ? item.daily_change_pct : undefined,
      priceUnavailable: !validSpotPrice(priceLocal) || !validSpotPrice(priceUsd),
      fundType: item.fund_type,
      tradable: item.tradable && item.fund_type.toUpperCase() !== 'EMK',
      isParticipation: item.is_participation,
    });
  };

  const handleOpenTradeFromScreener = (
    item: TefasScreenerItem,
    initialAction: 'BUY' | 'SELL' = 'BUY',
  ) => {
    if (item.fund_type.toUpperCase() === 'EMK' || !item.tradable) return;
    const priceLocal = typeof item.price_try === 'number' ? item.price_try : 0;
    if (!validSpotPrice(priceLocal) || !validSpotPrice(usdTry)) {
      onTradeError('Geçerli fiyat alınamadı. Sanal işlem yapılamıyor.');
      return;
    }
    const priceUsd = priceLocal / usdTry;
    setOrderTarget({
      symbol: item.symbol,
      displayName: item.title,
      currency: 'TRY',
      priceLocal,
      priceUsd,
      fxRate: usdTry,
      marketOpen: true,
      stale: false,
      heldQuantity: item.held_quantity > 0 ? item.held_quantity : getHeldQty(item.symbol),
      initialAction,
    });
  };

  return (
    <section role="tabpanel" id="panel-spot" aria-label="Çoklu Varlık Piyasaları">
      <div className="market-tabs" role="tablist" aria-label="Piyasalar">
        {([['watchlist', 'İzleme listem'], ['discover', 'Keşfet'], ['tefas_screener', 'TEFAS Fon Tarama']] as const)
          .map(([id, label]) => (
            <button type="button" role="tab" key={id} aria-selected={activeSubTab === id}
              onClick={() => setActiveSubTab(id)}>{label}</button>
          ))}
      </div>

      {activeSubTab === 'tefas_screener' ? (
        <TefasScreenerView
          usdTry={usdTry}
          isAdmin={isAdmin}
          refreshKey={screenerRefreshKey}
          onOpenDetail={handleOpenDetailFromScreener}
          onOpenTrade={handleOpenTradeFromScreener}
          onWatchlistAdded={(symbol, displayName) => {
            onTradeSuccess(`${symbol} (${displayName}) izleme listesine eklendi`);
            void loadWatchlist();
          }}
          onNotifySuccess={onTradeSuccess}
          onNotifyError={onTradeError}
        />
      ) : activeSubTab === 'discover' ? (
      <DiscoverPanel embedded
        onAddedSymbol={(symbol, displayName) => {
          onTradeSuccess(`${symbol} (${displayName}) izleme listesine eklendi`);
          void loadWatchlist();
        }}
        onError={onTradeError}
        onOpenTefasScreener={() => setActiveSubTab('tefas_screener')}
        onOpenDetail={(item) =>
          setDetailAsset({
            symbol: item.symbol,
            displayName: item.display_name,
            assetType: item.market.toUpperCase() === 'TEFAS' ? 'TEFAS_FUND' : 'BIST_STOCK',
            currency: item.currency === 'USD' ? 'USD' : 'TRY',
            priceUnavailable: !validSpotPrice(item.price_local) ||
              (item.currency !== 'USD' && !validSpotPrice(usdTry)),
            priceLocal: item.price_local ?? undefined,
            changePct: item.change_pct ?? undefined,
            isParticipation: item.is_participation,
            participationIndices: item.participation_indices,
          })
        }
      />
      ) : comparing ? (
        <AssetComparison assets={allAssets} onClose={() => setComparing(false)} />
      ) : (
        <div className="market-list">
          <div className="market-tools">
            <label className="market-search">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                <circle cx="10" cy="10" r="7" /><path d="m15 15 6 6" />
              </svg>
              <input type="search" value={search} onChange={e => setSearch(e.target.value)}
                aria-label="İzleme listemde ara" placeholder="Ad veya sembol ara" />
            </label>
            <div className="watchlist-actions">
              <button type="button" className="market-action" onClick={() => setComparing(true)}>Karşılaştır</button>
              <button type="button" className="market-action" aria-expanded={manage} onClick={() => setManage(!manage)}>
                {manage ? 'Bitti' : isAdmin ? 'Listeyi düzenle' : 'Varlık ekle'}
              </button>
            </div>
          </div>
          {manage && (
            <form onSubmit={handleAddSymbol} className="market-add">
              <select aria-label="Sembol türü" value={marketHint} onChange={e => setMarketHint(e.target.value as MarketHint)}>
                <option value="BIST">BIST hissesi</option>
                <option value="TEFAS">TEFAS fonu</option>
                <option value="US">ABD / Dünya ETF</option>
                <option value="AUTO">Otomatik</option>
              </select>
              <input type="text" placeholder={SYMBOL_PLACEHOLDERS[marketHint]} aria-label="Yeni sembol ekle"
                value={newSymbol} onChange={e => setNewSymbol(e.target.value)} />
              <button type="submit" className="market-action" disabled={adding || !newSymbol.trim()}>
                {adding ? 'Ekleniyor…' : '+ Sembol Ekle'}
              </button>
            </form>
          )}
          <div className="market-filters" role="group" aria-label="Piyasa filtresi">
            <select className="market-category-select" aria-label="Varlık türü" value={marketFilter}
              onChange={e => selectCategory(e.target.value as MarketFilter)}>
              {(Object.keys(categories) as MarketFilter[]).map(id => (
                <option key={id} value={id}>{id === 'all' ? 'Tüm varlıklar' : categories[id]}</option>
              ))}
            </select>
            {(Object.keys(categories) as MarketFilter[]).map(id => {
              const count = id === 'all' ? allAssets.length : allAssets.filter(st => resolveStockCategory(st) === id).length;
              return (
                <button type="button" className="market-category" key={id} aria-pressed={marketFilter === id}
                  aria-label={categories[id] + ' (' + count + ')'} onClick={() => selectCategory(id)}>
                  {categories[id]}
                </button>
              );
            })}
            {showParticipationToggle && (
              <button type="button" className="market-participation-filter" data-testid="spot-participation-toggle" aria-pressed={participationOnly}
                onClick={() => setParticipationOnly(!participationOnly)}>
                Sadece Katılım <span>({participationCount})</span>
              </button>
            )}
          </div>
          {loadError && (
            <div role="alert" className="market-status">
              {watchlist ? 'Liste güncellenemedi. Son fiyatlar gösteriliyor.' : 'Liste yüklenemedi.'}
              <button type="button" className="market-action" onClick={loadWatchlist}>Tekrar dene</button>
            </div>
          )}
          <table className="market-quotes" aria-label="İzleme listem">
            <thead><tr>
              <th>Varlık</th><th>Fiyat</th><th>Günlük değişim</th><th>İşlem</th>
            </tr></thead>
            <tbody>
              {!watchlist && !tick?.gold ? (
                !loadError && <tr><td colSpan={4} role="status">Liste yükleniyor…</td></tr>
              ) : !filteredStocks.length ? (
                <tr><td colSpan={4} className="market-status">
                  Eşleşen varlık bulunamadı.
                  <button type="button" className="market-action" onClick={() => {
                    setSearch(''); selectCategory('all'); setParticipationOnly(false);
                  }}>Filtreleri temizle</button>
                </td></tr>
              ) : filteredStocks.map(st => {
                const isGold = st.market === 'GOLD';
                const category = resolveStockCategory(st);
                const isTefas = category === 'TEFAS_FUND';
                const held = getHeldQty(st.symbol);
                const decimals = isTefas && st.price_local < 10 ? 4 : 2;
                const name = isGold ? st.display_name : st.symbol;
                const sub = isGold ? (st.symbol === 'XAUUSD' ? 'Ons · USD' : 'Gram · TRY') : st.display_name;
                const price = st.currency === 'TRY' ? formatTry : formatUsd;
                const canRemove = isAdmin && manage && !isGold;

                const lazyFund = isTefas ? lazyFundDetails[st.symbol] : undefined;
                const rawAlloc = isTefas
                  ? Array.isArray(st.allocation) && st.allocation.length > 0
                    ? st.allocation
                    : lazyFund?.allocation ?? []
                  : [];
                const alloc = isTefas
                  ? [...rawAlloc]
                      .filter(
                        (item) =>
                          typeof item.pct === 'number' &&
                          Number.isFinite(item.pct) &&
                          item.pct > 0,
                      )
                      .sort((a, b) => b.pct - a.pct)
                  : [];
                const aumTry = isTefas
                  ? typeof st.aum_try === 'number' && Number.isFinite(st.aum_try) && st.aum_try > 0
                    ? st.aum_try
                    : typeof lazyFund?.aum_try === 'number' &&
                        Number.isFinite(lazyFund.aum_try) &&
                        lazyFund.aum_try > 0
                      ? lazyFund.aum_try
                      : null
                  : null;
                const investorCount = isTefas
                  ? typeof st.investor_count === 'number' &&
                    Number.isFinite(st.investor_count) &&
                    st.investor_count > 0
                    ? st.investor_count
                    : typeof lazyFund?.investor_count === 'number' &&
                        Number.isFinite(lazyFund.investor_count) &&
                        lazyFund.investor_count > 0
                      ? lazyFund.investor_count
                      : null
                  : null;
                const riskLevel = isTefas
                  ? typeof st.risk_level === 'number' &&
                    Number.isFinite(st.risk_level) &&
                    st.risk_level >= 1
                    ? st.risk_level
                    : typeof lazyFund?.risk_level === 'number' &&
                        Number.isFinite(lazyFund.risk_level) &&
                        lazyFund.risk_level >= 1
                      ? lazyFund.risk_level
                      : null
                  : null;
                const allocDate = isTefas
                  ? st.allocation_date ?? lazyFund?.allocation_date ?? null
                  : null;
                const fundCategory = isTefas
                  ? st.category ?? lazyFund?.category ?? null
                  : null;
                const isExpanded = isTefas && Boolean(expandedFunds[st.symbol]);
                const isLoadingFund = isTefas && Boolean(lazyFund?.loading);

                return (
                  <React.Fragment key={st.symbol}>
                    <tr className={isExpanded ? 'is-tefas-expanded' : undefined}>
                      <td>
                        <button type="button" className="market-name" onClick={() => openDetails(st)}
                          aria-label={name + ' ayrıntıları'}>
                          <strong>{name}</strong>
                          <span title={sub}>{sub}</span>
                        </button>
                        {st.is_participation && (
                          <span className="market-participation" data-testid={'spot-participation-badge-' + st.symbol}
                            title={st.participation_indices?.length ? 'Katılım Endeksi Uygun (' + st.participation_indices.join(', ') + ')' : 'Katılım'}>
                            Katılım
                          </span>
                        )}
                        {isTefas && (
                          <div
                            className="spot-tefas-summary"
                            data-testid={`spot-tefas-summary-${st.symbol}`}
                          >
                            {alloc.length > 0 ? (
                              <>
                                <div className="spot-tefas-mini-bar" aria-hidden="true">
                                  {alloc.map((item, idx) => {
                                    const pct = Math.max(0, Math.min(100, item.pct));
                                    const color = TEFAS_BAR_COLORS[idx % TEFAS_BAR_COLORS.length];
                                    return (
                                      <span
                                        key={`${item.label}-${idx}`}
                                        style={{
                                          flexGrow: pct,
                                          width: `${pct}%`,
                                          background: color,
                                        }}
                                        title={`${item.label}: %${pct.toFixed(1)}`}
                                      />
                                    );
                                  })}
                                </div>
                                <div className="spot-tefas-chips">
                                  {alloc.slice(0, 3).map((item, idx) => {
                                    const pct = Math.max(0, Math.min(100, item.pct));
                                    const color = TEFAS_BAR_COLORS[idx % TEFAS_BAR_COLORS.length];
                                    const chipTry = aumTry ? (aumTry * pct) / 100 : null;
                                    return (
                                      <span key={`${item.label}-${idx}`} className="spot-tefas-chip">
                                        <i style={{ background: color }} aria-hidden="true" />
                                        <span>{item.label}</span>
                                        <strong>%{pct.toFixed(1)}</strong>
                                        {chipTry !== null && (
                                          <em>({formatCompactTry(chipTry, 1)})</em>
                                        )}
                                      </span>
                                    );
                                  })}
                                  {alloc.length > 3 && (
                                    <span className="spot-tefas-chip-more">
                                      +{alloc.length - 3} araç
                                    </span>
                                  )}
                                  {aumTry !== null && (
                                    <span
                                      className="spot-tefas-chip-aum"
                                      title={formatTry(aumTry, { decimals: 0 })}
                                    >
                                      Toplam: {formatCompactTry(aumTry, 1)}
                                    </span>
                                  )}
                                </div>
                                <button
                                  type="button"
                                  className="spot-tefas-toggle"
                                  data-testid={`spot-tefas-toggle-${st.symbol}`}
                                  aria-expanded={isExpanded}
                                  onClick={() => toggleFundExpand(st.symbol, true)}
                                >
                                  {isExpanded
                                    ? 'İçeriği gizle ▴'
                                    : `Tüm içerik (${alloc.length} araç) ▾`}
                                </button>
                              </>
                            ) : (
                              <button
                                type="button"
                                className="spot-tefas-toggle"
                                data-testid={`spot-tefas-toggle-${st.symbol}`}
                                aria-expanded={isExpanded}
                                onClick={() => toggleFundExpand(st.symbol, false)}
                              >
                                {isLoadingFund
                                  ? 'İçerik yükleniyor…'
                                  : isExpanded
                                    ? 'İçeriği gizle ▴'
                                    : 'Fon içeriğini göster ▾'}
                              </button>
                            )}
                          </div>
                        )}
                      </td>
                      <td className="market-price">
                        {st.price_local > 0 ? (
                          <>
                            {price(st.price_local, { decimals })}
                            {st.stale ? <small>Gecikmeli</small> : !st.market_open && !isTefas && <small>Piyasa kapalı</small>}
                          </>
                        ) : <small>Veri yok</small>}
                      </td>
                      <td className={'market-change ' + (st.change_pct < 0 ? 'neg' : st.change_pct > 0 ? 'pos' : '')}>
                        {st.price_local > 0 ? formatPct(st.change_pct, { signed: true }) : '—'}
                      </td>
                      <td>
                        {canRemove ? (
                          <button className="market-action remove" type="button" aria-label={name + ' izleme listesinden kaldır'}
                            onClick={() => void handleRemoveSymbol(st.symbol)}>Kaldır</button>
                        ) : (
                          <button className="market-action" type="button" aria-label={name + (held > 0 ? ' Al / Sat' : ' Al')}
                            disabled={!hasQuote(st)} onClick={() => handleOpenTradeFromDrawer(st.symbol)}>
                            {held > 0 ? 'Al / Sat' : 'Al'}
                          </button>
                        )}
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr
                        className="spot-tefas-detail-row"
                        data-testid={`spot-tefas-detail-${st.symbol}`}
                      >
                        <td colSpan={4}>
                          <div className="spot-tefas-detail-card">
                            <div className="spot-tefas-detail-head">
                              <div className="spot-tefas-detail-meta">
                                <strong>{st.symbol} Fon İçeriği</strong>
                                {fundCategory && (
                                  <span className="spot-tefas-meta-pill">{fundCategory}</span>
                                )}
                                {aumTry !== null && (
                                  <span
                                    className="spot-tefas-meta-pill"
                                    title={formatTry(aumTry, { decimals: 0 })}
                                  >
                                    Fon Büyüklüğü: {formatCompactTry(aumTry, 1)}
                                  </span>
                                )}
                                {investorCount !== null && (
                                  <span className="spot-tefas-meta-pill">
                                    Yatırımcı: {Math.round(investorCount).toLocaleString('tr-TR')} kişi
                                  </span>
                                )}
                                {riskLevel !== null && (
                                  <span className="spot-tefas-meta-pill">
                                    Risk: {riskLevel}/7
                                  </span>
                                )}
                                {allocDate && (
                                  <span className="spot-tefas-meta-pill">
                                    Dağılım Tarihi: {allocDate}
                                  </span>
                                )}
                              </div>
                              <button
                                type="button"
                                className="spot-tefas-drawer-link"
                                onClick={() => openDetails(st)}
                              >
                                Grafik & Tam Analiz →
                              </button>
                            </div>
                            {isLoadingFund && alloc.length === 0 ? (
                              <div className="spot-tefas-detail-empty" role="status">
                                Fon dağılımı yükleniyor…
                              </div>
                            ) : alloc.length === 0 ? (
                              <div className="spot-tefas-detail-empty">
                                Bu fon için güncel portföy dağılım verisi bulunamadı.
                              </div>
                            ) : (
                              <ul className="spot-tefas-alloc-grid">
                                {alloc.map((item, idx) => {
                                  const pct = Math.max(0, Math.min(100, item.pct));
                                  const color = TEFAS_BAR_COLORS[idx % TEFAS_BAR_COLORS.length];
                                  const instrumentTry = aumTry !== null ? (aumTry * pct) / 100 : null;
                                  const userShareTry =
                                    held > 0 && st.price_local > 0
                                      ? (held * st.price_local * pct) / 100
                                      : null;
                                  return (
                                    <li key={`${item.label}-${idx}`} className="spot-tefas-alloc-item">
                                      <div className="spot-tefas-alloc-top">
                                        <span className="spot-tefas-alloc-name">
                                          <i style={{ background: color }} aria-hidden="true" />
                                          <span>{item.label}</span>
                                        </span>
                                        <span className="spot-tefas-alloc-nums">
                                          {instrumentTry !== null && (
                                            <span
                                              className="spot-tefas-alloc-try"
                                              title={formatTry(instrumentTry, { decimals: 0 })}
                                            >
                                              {formatCompactTry(instrumentTry, 2)}
                                            </span>
                                          )}
                                          <strong className="spot-tefas-alloc-pct">
                                            {formatPct(pct, { decimals: 2 })}
                                          </strong>
                                        </span>
                                      </div>
                                      <div className="spot-tefas-alloc-track" aria-hidden="true">
                                        <span style={{ width: `${pct}%`, background: color }} />
                                      </div>
                                      {userShareTry !== null && (
                                        <div className="spot-tefas-alloc-user">
                                          Senin payın: {formatTry(userShareTry, { decimals: 2 })}
                                        </div>
                                      )}
                                    </li>
                                  );
                                })}
                              </ul>
                            )}
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
          {hasMovers && (
            <details className="market-movers">
              <summary>Günün yükselenleri ve düşenleri</summary>
              <div className="movers-strip" data-testid="movers-strip">
                {[topGainers, topLosers].map((group, i) => group.length > 0 && (
                  <div key={i} className="movers-group">
                    <span className="movers-heading">{i ? '▼ En Çok Düşenler' : '▲ En Çok Yükselenler'}</span>
                    <div className="movers-chips">
                      {group.map(st => (
                        <button type="button" key={st.symbol} className="mover-chip" onClick={() => openDetails(st)}>
                          {st.symbol} <span className={i ? 'neg' : 'pos'}>{formatPct(st.change_pct, { signed: true })}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </details>
          )}
        </div>
      )}

      <SpotOrderModal
        target={orderTarget}
        cashUsd={cashUsd}
        spotFeePct={spotFeePct}
        onClose={() => setOrderTarget(null)}
        onSuccess={(msg) => {
          onTradeSuccess(msg);
          void loadWatchlist();
          setScreenerRefreshKey((k) => k + 1);
        }}
        onError={onTradeError}
      />

      <AssetDetailDrawer
        asset={detailAsset}
        heldQuantity={detailAsset ? getHeldQty(detailAsset.symbol) : 0}
        onClose={() => setDetailAsset(null)}
        onOpenTrade={(symbol) => handleOpenTradeFromDrawer(symbol, 'BUY')}
        onSellAll={(symbol) => handleOpenTradeFromDrawer(symbol, 'SELL')}
        onCreateAlert={
          onCreateAlert
            ? (sym) => {
                setDetailAsset(null);
                onCreateAlert(sym);
              }
            : undefined
        }
      />
    </section>
  );
};

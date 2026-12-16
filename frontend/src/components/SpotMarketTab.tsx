import React, { useCallback, useEffect, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type {
  MarketHint,
  MarketTick,
  PositionItem,
  SpotStockItem,
  SpotWatchlistResponse,
  TefasScreenerItem,
} from '../types/api';
import { formatPct, formatTry, formatUsd } from '../utils/format';
import { AssetDetailDrawer, type AssetDetailContext } from './AssetDetailDrawer';
import { AssetTooltip } from './AssetTooltip';
import { DiscoverPanel } from './DiscoverPanel';
import { SpotOrderModal, type SpotOrderTarget } from './SpotOrderModal';
import { SvgSparkline } from './SvgSparkline';
import { TefasScreenerView } from './TefasScreenerView';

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

function getCategoryBadge(cat: Exclude<MarketFilter, 'all'>): { label: string; cls: string } {
  switch (cat) {
    case 'BIST_STOCK':
      return { label: 'BIST', cls: 'pill-amber' };
    case 'TEFAS_FUND':
      return { label: 'TEFAS • TRY', cls: 'pill-teal' };
    case 'WORLD_STOCK':
      return { label: 'Dünya', cls: 'pill-indigo' };
    case 'CRYPTO_SPOT':
      return { label: 'Kripto Spot', cls: 'pill-live' };
    case 'GOLD_COMMODITY':
      return { label: 'Emtia', cls: 'pill-amber' };
    default:
      return { label: 'ABD', cls: 'pill-sky' };
  }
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
  const [activeSubTab, setActiveSubTab] = useState<'watchlist' | 'tefas_screener'>('watchlist');
  const [screenerRefreshKey, setScreenerRefreshKey] = useState(0);
  const [watchlist, setWatchlist] = useState<SpotWatchlistResponse | null>(null);
  const [marketFilter, setMarketFilter] = useState<MarketFilter>('all');
  const [participationOnly, setParticipationOnly] = useState(false);
  const [newSymbol, setNewSymbol] = useState('');
  const [marketHint, setMarketHint] = useState<MarketHint>('BIST');
  const [adding, setAdding] = useState(false);
  const [orderTarget, setOrderTarget] = useState<SpotOrderTarget | null>(null);
  const [detailAsset, setDetailAsset] = useState<AssetDetailContext | null>(null);

  const loadWatchlist = useCallback(async () => {
    try {
      const data = await apiClient.getSpotWatchlist();
      setWatchlist(data);
    } catch {
      // Mevcut listeyi koru
    }
  }, []);

  useEffect(() => {
    void loadWatchlist();
    const id = window.setInterval(() => {
      void loadWatchlist();
    }, 30000);
    return () => window.clearInterval(id);
  }, [loadWatchlist]);

  const usdTry = tick?.usd_try ?? watchlist?.usd_try_rate ?? 35.6;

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

  const gramHeld = getHeldQty('XAUTRY_GR');
  const onsHeld = getHeldQty('XAUUSD');

  const stocks: SpotStockItem[] = watchlist?.assets
    ? watchlist.assets.filter(
        (a) =>
          (a.asset_type ?? '').toUpperCase() !== 'GOLD' &&
          a.symbol !== 'XAUUSD' &&
          a.symbol !== 'XAUTRY_GR',
      )
    : [...(watchlist?.stocks ?? []), ...(watchlist?.crypto ?? [])];
  const bistCount = stocks.filter((s) => resolveStockCategory(s) === 'BIST_STOCK').length;
  const tefasCount = stocks.filter((s) => resolveStockCategory(s) === 'TEFAS_FUND').length;
  const usCount = stocks.filter((s) => resolveStockCategory(s) === 'US_STOCK').length;
  const worldCount = stocks.filter((s) => resolveStockCategory(s) === 'WORLD_STOCK').length;
  const cryptoSpotCount = stocks.filter((s) => resolveStockCategory(s) === 'CRYPTO_SPOT').length;
  const commodityCount = stocks.filter((s) => resolveStockCategory(s) === 'GOLD_COMMODITY').length;
  const participationCount = stocks.filter((s) => s.is_participation === true).length;
  const marketFilteredStocks =
    marketFilter === 'all'
      ? stocks
      : stocks.filter((s) => resolveStockCategory(s) === marketFilter);
  const filteredStocks = participationOnly
    ? marketFilteredStocks.filter((s) => s.is_participation === true)
    : marketFilteredStocks;
  const showParticipationToggle =
    marketFilter === 'all' || marketFilter === 'BIST_STOCK' || marketFilter === 'TEFAS_FUND';
  const showGoldCards = marketFilter === 'all' || marketFilter === 'GOLD_COMMODITY';

  const moversSource = filteredStocks.filter(
    (s) => typeof s.change_pct === 'number' && Number.isFinite(s.change_pct),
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
    const currentDetail = detailAsset;
    setDetailAsset(null);
    if (
      currentDetail &&
      (currentDetail.tradable === false ||
        (currentDetail.fundType ?? '').toUpperCase() === 'EMK')
    ) {
      return;
    }
    if (symbol === 'XAUTRY_GR') {
      setOrderTarget({
        symbol: 'XAUTRY_GR',
        displayName: 'Gram Altın (HAS / TRY)',
        currency: 'TRY',
        priceLocal: gramPriceTry,
        priceUsd: gramPriceUsd,
        fxRate: usdTry,
        marketOpen: true,
        stale: false,
        heldQuantity: gramHeld,
        initialAction,
      });
      return;
    }
    if (symbol === 'XAUUSD') {
      setOrderTarget({
        symbol: 'XAUUSD',
        displayName: 'Ons Altın (XAU / USD)',
        currency: 'USD',
        priceLocal: onsPriceUsd,
        priceUsd: onsPriceUsd,
        fxRate: 1,
        marketOpen: true,
        stale: false,
        heldQuantity: onsHeld,
        initialAction,
      });
      return;
    }
    const found = stocks.find((s) => s.symbol === symbol);
    if (found) {
      setOrderTarget({
        symbol: found.symbol,
        displayName: found.display_name,
        currency: found.currency,
        priceLocal: found.price_local,
        priceUsd: found.price_usd,
        fxRate: usdTry,
        marketOpen: found.market_open,
        stale: found.stale,
        heldQuantity: getHeldQty(found.symbol),
        initialAction,
      });
      return;
    }
    if (currentDetail && currentDetail.symbol === symbol) {
      const currency: 'USD' | 'TRY' = currentDetail.currency === 'USD' ? 'USD' : 'TRY';
      const priceLocal =
        typeof currentDetail.priceLocal === 'number' && currentDetail.priceLocal > 0
          ? currentDetail.priceLocal
          : typeof currentDetail.priceUsd === 'number' && currentDetail.priceUsd > 0
            ? currency === 'TRY'
              ? currentDetail.priceUsd * usdTry
              : currentDetail.priceUsd
            : 0;
      const priceUsd =
        typeof currentDetail.priceUsd === 'number' && currentDetail.priceUsd > 0
          ? currentDetail.priceUsd
          : currency === 'TRY' && usdTry > 0
            ? priceLocal / usdTry
            : priceLocal;
      if (priceLocal <= 0 && priceUsd <= 0) return;
      setOrderTarget({
        symbol: currentDetail.symbol,
        displayName: currentDetail.displayName ?? currentDetail.symbol,
        currency,
        priceLocal,
        priceUsd,
        fxRate: currency === 'TRY' ? usdTry : 1,
        marketOpen: true,
        stale: false,
        heldQuantity: getHeldQty(currentDetail.symbol),
        initialAction,
      });
    }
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
    if (priceLocal <= 0) return;
    const priceUsd = usdTry > 0 ? priceLocal / usdTry : priceLocal;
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
      {/* Alt-Sekme Geçiş Çubuğu: İzleme Listem | TEFAS Fon Tarama */}
      <div className="spot-subtab-row">
        <div className="spot-subtabs" role="tablist" aria-label="Piyasalar alt görünümü">
          <button
            type="button"
            role="tab"
            className="spot-subtab-btn"
            aria-selected={activeSubTab === 'watchlist'}
            onClick={() => setActiveSubTab('watchlist')}
          >
            <span>⭐ İzleme Listem</span>
            <span className="spot-subtab-count mono">{stocks.length}</span>
          </button>
          <button
            type="button"
            role="tab"
            className="spot-subtab-btn"
            aria-selected={activeSubTab === 'tefas_screener'}
            onClick={() => setActiveSubTab('tefas_screener')}
          >
            <span>📊 TEFAS Fon Tarama</span>
          </button>
        </div>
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
      ) : (
        <>
          {showGoldCards && (
        <div className="spot-top-grid">
        {/* Gram Altın */}
        <article className="gold-card">
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6, flexWrap: 'wrap' }}>
              <span className="pill pill-amber">{gramSource}</span>
            </div>
            <div style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
              <AssetTooltip symbol="XAUTRY_GR" assetType="GOLD">
                <span>Gram Altın (XAUTRY_GR / TRY)</span>
              </AssetTooltip>
            </div>
            <div className="kpi-value" style={{ margin: '4px 0' }}>
              {formatTry(gramPriceTry)}{' '}
              <span className={`${gramChange >= 0 ? 'pos' : 'neg'} mono`} style={{ fontSize: 14 }}>
                {formatPct(gramChange, { signed: true })}
              </span>
            </div>
            <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
              USD: {formatUsd(gramPriceUsd)} • Portföyde: {gramHeld.toFixed(3)} gr
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button
              type="button"
              className="btn btn-auto"
              onClick={() =>
                setOrderTarget({
                  symbol: 'XAUTRY_GR',
                  displayName: 'Gram Altın (HAS / TRY)',
                  currency: 'TRY',
                  priceLocal: gramPriceTry,
                  priceUsd: gramPriceUsd,
                  fxRate: usdTry,
                  marketOpen: true,
                  stale: false,
                  heldQuantity: gramHeld,
                  initialAction: 'BUY',
                })
              }
            >
              PAPER AL
            </button>
            <button
              type="button"
              className="btn"
              disabled={gramHeld <= 0}
              onClick={() =>
                setOrderTarget({
                  symbol: 'XAUTRY_GR',
                  displayName: 'Gram Altın (HAS / TRY)',
                  currency: 'TRY',
                  priceLocal: gramPriceTry,
                  priceUsd: gramPriceUsd,
                  fxRate: usdTry,
                  marketOpen: true,
                  stale: false,
                  heldQuantity: gramHeld,
                  initialAction: 'SELL',
                })
              }
            >
              SAT
            </button>
          </div>
        </article>

        {/* Ons Altın */}
        <article className="gold-card" style={{ borderColor: 'var(--border)', background: 'var(--bg-surface)' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6, flexWrap: 'wrap' }}>
              <span className="pill pill-live">{onsSource}</span>
              {typeof onsYahooRef === 'number' && onsYahooRef > 0 && (
                <span className="pill pill-neutral mono">Yahoo GC=F: {formatUsd(onsYahooRef)}</span>
              )}
            </div>
            <div style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
              <AssetTooltip symbol="XAUUSD" assetType="GOLD">
                <span>Ons Altın (XAUUSD / USD)</span>
              </AssetTooltip>
            </div>
            <div className="kpi-value" style={{ margin: '4px 0' }}>
              {formatUsd(onsPriceUsd)}{' '}
              <span className={`${onsChange >= 0 ? 'pos' : 'neg'} mono`} style={{ fontSize: 14 }}>
                {formatPct(onsChange, { signed: true })}
              </span>
            </div>
            <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
              Formül: (PAXGUSDT / 31.1034768) × USDTTRY • Portföyde: {onsHeld.toFixed(4)} oz
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button
              type="button"
              className="btn btn-auto"
              onClick={() =>
                setOrderTarget({
                  symbol: 'XAUUSD',
                  displayName: 'Ons Altın (XAU / USD)',
                  currency: 'USD',
                  priceLocal: onsPriceUsd,
                  priceUsd: onsPriceUsd,
                  fxRate: 1,
                  marketOpen: true,
                  stale: false,
                  heldQuantity: onsHeld,
                  initialAction: 'BUY',
                })
              }
            >
              PAPER AL
            </button>
            <button
              type="button"
              className="btn"
              disabled={onsHeld <= 0}
              onClick={() =>
                setOrderTarget({
                  symbol: 'XAUUSD',
                  displayName: 'Ons Altın (XAU / USD)',
                  currency: 'USD',
                  priceLocal: onsPriceUsd,
                  priceUsd: onsPriceUsd,
                  fxRate: 1,
                  marketOpen: true,
                  stale: false,
                  heldQuantity: onsHeld,
                  initialAction: 'SELL',
                })
              }
            >
              SAT
            </button>
          </div>
        </article>
        </div>
      )}

      {/* Piyasa Hareketlileri — 0 ek API çağrısı, canlı listeden hesaplanır */}
      {hasMovers && (
        <div className="movers-strip" aria-label="Piyasa Hareketlileri" data-testid="movers-strip">
          {topGainers.length > 0 && (
            <div className="movers-group">
              <span className="movers-heading pos">▲ En Çok Yükselenler</span>
              <div className="movers-chips">
                {topGainers.map((st) => (
                  <button
                    key={`gainer-${st.symbol}`}
                    type="button"
                    className="mover-chip is-up mono"
                    onClick={() =>
                      setDetailAsset({
                        symbol: st.symbol,
                        displayName: st.display_name,
                        assetType: st.asset_type ?? resolveStockCategory(st),
                        currency: st.currency,
                        priceLocal: st.price_local,
                        priceUsd: st.price_usd,
                        changePct: st.change_pct,
                        sparkline: st.sparkline,
                        isParticipation: st.is_participation,
                        participationIndices: st.participation_indices,
                      })
                    }
                  >
                    {st.symbol}{' '}
                    <span className="mover-pct pos">
                      {formatPct(st.change_pct, { signed: true })}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
          {topLosers.length > 0 && (
            <div className="movers-group">
              <span className="movers-heading neg">▼ En Çok Düşenler</span>
              <div className="movers-chips">
                {topLosers.map((st) => (
                  <button
                    key={`loser-${st.symbol}`}
                    type="button"
                    className="mover-chip is-down mono"
                    onClick={() =>
                      setDetailAsset({
                        symbol: st.symbol,
                        displayName: st.display_name,
                        assetType: st.asset_type ?? resolveStockCategory(st),
                        currency: st.currency,
                        priceLocal: st.price_local,
                        priceUsd: st.price_usd,
                        changePct: st.change_pct,
                        sparkline: st.sparkline,
                        isParticipation: st.is_participation,
                        participationIndices: st.participation_indices,
                      })
                    }
                  >
                    {st.symbol}{' '}
                    <span className="mover-pct neg">
                      {formatPct(st.change_pct, { signed: true })}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Keşfet (TEFAS & BIST) — Varsayılan kapalı kompakt panel */}
      <DiscoverPanel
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
            priceLocal: item.price_local ?? undefined,
            changePct: item.change_pct ?? undefined,
            isParticipation: item.is_participation,
            participationIndices: item.participation_indices,
          })
        }
      />

      {/* Çoklu Varlık Piyasa İzleme Tablosu */}
      <div className="panel-card">
        <div className="panel-header">
          <h2 className="panel-title">Çoklu Varlık Piyasaları</h2>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <div className="filter-chips" role="group" aria-label="Piyasa filtresi">
              <button
                type="button"
                className={`chip ${marketFilter === 'all' ? 'active' : ''}`}
                aria-pressed={marketFilter === 'all'}
                onClick={() => setMarketFilter('all')}
              >
                Tümü ({stocks.length})
              </button>
              <button
                type="button"
                className={`chip ${marketFilter === 'BIST_STOCK' ? 'active' : ''}`}
                aria-pressed={marketFilter === 'BIST_STOCK'}
                onClick={() => setMarketFilter('BIST_STOCK')}
              >
                BIST ({bistCount})
              </button>
              <button
                type="button"
                className={`chip ${marketFilter === 'TEFAS_FUND' ? 'active' : ''}`}
                aria-pressed={marketFilter === 'TEFAS_FUND'}
                onClick={() => setMarketFilter('TEFAS_FUND')}
              >
                TEFAS Fonları ({tefasCount})
              </button>
              <button
                type="button"
                className={`chip ${marketFilter === 'US_STOCK' ? 'active' : ''}`}
                aria-pressed={marketFilter === 'US_STOCK'}
                onClick={() => {
                  setMarketFilter('US_STOCK');
                  setParticipationOnly(false);
                }}
              >
                ABD ({usCount})
              </button>
              <button
                type="button"
                className={`chip ${marketFilter === 'WORLD_STOCK' ? 'active' : ''}`}
                aria-pressed={marketFilter === 'WORLD_STOCK'}
                onClick={() => {
                  setMarketFilter('WORLD_STOCK');
                  setParticipationOnly(false);
                }}
              >
                Dünya Borsaları ({worldCount})
              </button>
              <button
                type="button"
                className={`chip ${marketFilter === 'CRYPTO_SPOT' ? 'active' : ''}`}
                aria-pressed={marketFilter === 'CRYPTO_SPOT'}
                onClick={() => {
                  setMarketFilter('CRYPTO_SPOT');
                  setParticipationOnly(false);
                }}
              >
                Kripto Spot ({cryptoSpotCount})
              </button>
              <button
                type="button"
                className={`chip ${marketFilter === 'GOLD_COMMODITY' ? 'active' : ''}`}
                aria-pressed={marketFilter === 'GOLD_COMMODITY'}
                onClick={() => {
                  setMarketFilter('GOLD_COMMODITY');
                  setParticipationOnly(false);
                }}
              >
                Altın &amp; Emtia ({commodityCount + 2})
              </button>
              {showParticipationToggle && (
                <button
                  type="button"
                  className={`chip chip-participation ${participationOnly ? 'active' : ''}`}
                  aria-pressed={participationOnly}
                  data-testid="spot-participation-toggle"
                  title="Yalnızca BIST Katılım Endeksi (XKTUM) hisseleri ve Katılım TEFAS fonlarını göster"
                  onClick={() => setParticipationOnly((prev) => !prev)}
                >
                  Sadece Katılım{participationCount > 0 ? ` (${participationCount})` : ''}
                </button>
              )}
              {marketFilter === 'TEFAS_FUND' && (
                <button
                  type="button"
                  className="chip tefas-shortcut-chip"
                  onClick={() => setActiveSubTab('tefas_screener')}
                >
                  Tüm TEFAS Fonlarını Tara →
                </button>
              )}
            </div>

            <form onSubmit={handleAddSymbol} style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              <select
                aria-label="Sembol türü"
                value={marketHint}
                onChange={(e) => setMarketHint(e.target.value as MarketHint)}
                style={{
                  minHeight: 34,
                  padding: '0 8px',
                  borderRadius: 8,
                  border: '1px solid var(--border)',
                  background: 'var(--bg-canvas)',
                  color: 'var(--text-primary)',
                  fontSize: 12,
                }}
              >
                <option value="BIST">BIST Hisse (.IS oto)</option>
                <option value="TEFAS">TEFAS Fonu (ör. AFT, MAC)</option>
                <option value="US">ABD / Dünya ETF</option>
                <option value="AUTO">Otomatik</option>
              </select>
              <input
                type="text"
                placeholder={SYMBOL_PLACEHOLDERS[marketHint]}
                aria-label="Yeni sembol ekle"
                value={newSymbol}
                onChange={(e) => setNewSymbol(e.target.value)}
                style={{
                  minHeight: 34,
                  width: 185,
                  padding: '0 10px',
                  borderRadius: 8,
                  border: '1px solid var(--border)',
                  background: 'var(--bg-canvas)',
                  color: 'var(--text-primary)',
                  fontFamily: 'var(--font-mono)',
                  fontSize: 12,
                }}
              />
              <button type="submit" className="btn" style={{ minHeight: 34, fontSize: 12 }} disabled={adding}>
                {adding ? 'Ekleniyor...' : '+ Sembol Ekle'}
              </button>
            </form>
          </div>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Sembol</th>
                <th>Piyasa</th>
                <th className="num">Son Fiyat</th>
                <th className="num">USD Karşılığı</th>
                <th className="num">Günlük %</th>
                <th>Trend</th>
                <th>Veri Tazeliği</th>
                <th className="num">İşlem</th>
              </tr>
            </thead>
            <tbody>
              {filteredStocks.length === 0 ? (
                <tr>
                  <td colSpan={8} style={{ textAlign: 'center', color: 'var(--text-secondary)', padding: 20 }}>
                    Gösterilecek hisse bulunamadı.
                  </td>
                </tr>
              ) : (
                filteredStocks.map((st) => {
                  const held = getHeldQty(st.symbol);
                  const category = resolveStockCategory(st);
                  const badge = getCategoryBadge(category);
                  const freshnessLabel = st.stale
                    ? 'Gecikmeli (Önbellek)'
                    : category === 'TEFAS_FUND'
                      ? 'TEFAS • Güncel'
                      : !st.market_open
                        ? 'Önbellek (Piyasa Kapalı)'
                        : category === 'CRYPTO_SPOT'
                          ? 'Binance • 7/24'
                          : typeof st.fetched_age_sec === 'number'
                            ? `Yahoo • ${st.fetched_age_sec}s önce`
                            : 'Yahoo • Güncel';
                  const localDecimals = category === 'TEFAS_FUND' && st.price_local < 10 ? 4 : 2;
                  const usdDecimals = category === 'TEFAS_FUND' && st.price_usd < 10 ? 4 : 2;
                  const participationTitle =
                    Array.isArray(st.participation_indices) && st.participation_indices.length > 0
                      ? `Katılım Endeksi Uygun (${st.participation_indices.join(', ')})`
                      : category === 'TEFAS_FUND'
                        ? 'Katılım (Faizsiz) Fon'
                        : 'Katılım Endeksi Uygun';
                  return (
                    <tr key={st.symbol}>
                      <td>
                        <AssetTooltip
                          symbol={st.symbol}
                          assetType={st.asset_type}
                          displayName={st.display_name}
                        >
                          <strong>{st.symbol}</strong>
                        </AssetTooltip>{' '}
                        <span style={{ color: 'var(--text-secondary)' }}>{st.display_name}</span>
                      </td>
                      <td>
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                          <span className={`pill ${badge.cls}`}>{badge.label}</span>
                          {st.is_participation === true && (
                            <span
                              className="pill pill-participation"
                              title={participationTitle}
                              data-testid={`spot-participation-badge-${st.symbol}`}
                            >
                              Katılım
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="num mono">
                        {st.currency === 'TRY'
                          ? formatTry(st.price_local, { decimals: localDecimals })
                          : formatUsd(st.price_local, { decimals: localDecimals })}
                      </td>
                      <td className="num mono">
                        {formatUsd(st.price_usd, { decimals: usdDecimals })}
                      </td>
                      <td className={`num mono ${st.change_pct >= 0 ? 'pos' : 'neg'}`}>
                        {formatPct(st.change_pct, { signed: true })}
                      </td>
                      <td>
                        <div style={{ width: 78, height: 22 }}>
                          <SvgSparkline
                            points={st.sparkline}
                            width={78}
                            height={22}
                            positive={st.change_pct >= 0}
                            strokeWidth={1.8}
                          />
                        </div>
                      </td>
                      <td>
                        <span
                          className={`pill ${st.stale || !st.market_open ? 'pill-amber' : 'pill-neutral'} mono`}
                        >
                          {freshnessLabel}
                        </span>
                      </td>
                      <td className="num">
                        <div style={{ display: 'inline-flex', gap: 6 }}>
                          <button
                            type="button"
                            className="mini-btn mini-btn-detail"
                            title={`${st.symbol} temel analiz ve detay`}
                            aria-label={`${st.symbol} temel analiz detayı`}
                            onClick={() =>
                              setDetailAsset({
                                symbol: st.symbol,
                                displayName: st.display_name,
                                assetType: st.asset_type ?? category,
                                currency: st.currency,
                                priceLocal: st.price_local,
                                priceUsd: st.price_usd,
                                changePct: st.change_pct,
                                sparkline: st.sparkline,
                                isParticipation: st.is_participation,
                                participationIndices: st.participation_indices,
                              })
                            }
                          >
                            ℹ
                          </button>
                          <button
                            type="button"
                            className="mini-btn mini-btn-buy"
                            onClick={() =>
                              setOrderTarget({
                                symbol: st.symbol,
                                displayName: st.display_name,
                                currency: st.currency,
                                priceLocal: st.price_local,
                                priceUsd: st.price_usd,
                                fxRate: usdTry,
                                marketOpen: st.market_open,
                                stale: st.stale,
                                heldQuantity: held,
                                initialAction: 'BUY',
                              })
                            }
                          >
                            AL
                          </button>
                          <button
                            type="button"
                            className="mini-btn mini-btn-sell"
                            disabled={held <= 0}
                            onClick={() =>
                              setOrderTarget({
                                symbol: st.symbol,
                                displayName: st.display_name,
                                currency: st.currency,
                                priceLocal: st.price_local,
                                priceUsd: st.price_usd,
                                fxRate: usdTry,
                                marketOpen: st.market_open,
                                stale: st.stale,
                                heldQuantity: held,
                                initialAction: 'SELL',
                              })
                            }
                          >
                            SAT
                          </button>
                          {isAdmin && (
                            <button
                              type="button"
                              className="mini-btn mini-btn-neutral"
                              title={`${st.symbol} kaldır`}
                              aria-label={`${st.symbol} izleme listesinden kaldır`}
                              onClick={() => void handleRemoveSymbol(st.symbol)}
                            >
                              ✕
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
        </>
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

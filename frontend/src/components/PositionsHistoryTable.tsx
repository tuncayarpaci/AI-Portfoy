import React, { useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { PortfolioId, PositionItem, TradeItem } from '../types/api';
import { formatDurationSec, formatTry, formatUsd } from '../utils/format';
import { AssetTooltip } from './AssetTooltip';

interface PositionsHistoryTableProps {
  portfolioFilter: PortfolioId;
  onChangePortfolioFilter: (portfolioId: PortfolioId) => void;
  openPositions: PositionItem[];
  closedPositions: PositionItem[];
  trades: TradeItem[];
  onActionSuccess: (message: string) => void;
  onActionError: (message: string) => void;
  onInspectPosition?: (pos: PositionItem) => void;
}

type ViewTab = 'open' | 'trades' | 'closed';
type AssetFilter =
  | 'all'
  | 'OPTION'
  | 'CRYPTO_SPOT'
  | 'GOLD'
  | 'COMMODITY'
  | 'US_STOCK'
  | 'BIST_STOCK'
  | 'TEFAS_FUND'
  | 'WORLD_STOCK';

const ASSET_LABELS: Record<string, string> = {
  OPTION: 'Kripto 15m',
  CRYPTO_SPOT: 'Kripto Spot',
  GOLD: 'Altın',
  COMMODITY: 'Emtia',
  US_STOCK: 'ABD Hisse',
  BIST_STOCK: 'BIST',
  TEFAS_FUND: 'TEFAS Fon',
  WORLD_STOCK: 'Dünya',
  INTEREST: 'Faiz',
};

export const PositionsHistoryTable: React.FC<PositionsHistoryTableProps> = ({
  portfolioFilter,
  onChangePortfolioFilter,
  openPositions,
  closedPositions,
  trades,
  onActionSuccess,
  onActionError,
  onInspectPosition,
}) => {
  const [view, setView] = useState<ViewTab>('open');
  const [assetFilter, setAssetFilter] = useState<AssetFilter>('all');
  const [busyId, setBusyId] = useState<number | null>(null);

  const filteredOpen =
    assetFilter === 'all'
      ? openPositions
      : openPositions.filter((p) => p.asset_type === assetFilter);

  const filteredClosed =
    assetFilter === 'all'
      ? closedPositions
      : closedPositions.filter((p) => p.asset_type === assetFilter);

  const filteredTrades =
    assetFilter === 'all' ? trades : trades.filter((t) => t.asset_type === assetFilter);

  const handleEarlyClose = async (pos: PositionItem) => {
    setBusyId(pos.id);
    try {
      const res = await apiClient.closeOptionPosition(pos.id);
      onActionSuccess(
        `${pos.symbol} ${pos.side} erken kapatıldı (PnL: ${formatUsd(res.realized_pnl_usd, { signed: true })})`,
      );
    } catch (err) {
      onActionError(err instanceof ApiError ? err.message : 'Pozisyon kapatılamadı');
    } finally {
      setBusyId(null);
    }
  };

  const handleQuickSellSpot = async (pos: PositionItem) => {
    setBusyId(pos.id);
    try {
      const res = await apiClient.placeSpotOrder({
        symbol: pos.symbol,
        action: 'SELL',
        quantity: pos.quantity,
        amount_usd: null,
      });
      onActionSuccess(
        `${pos.symbol} pozisyonu satıldı (PnL: ${formatUsd(res.realized_pnl_usd, { signed: true })})`,
      );
    } catch (err) {
      onActionError(err instanceof ApiError ? err.message : 'Spot satış başarısız');
    } finally {
      setBusyId(null);
    }
  };

  const formatEntryPrice = (price: number, currency: 'USD' | 'TRY', assetType: string) => {
    if (assetType === 'OPTION') return price.toFixed(3);
    return currency === 'TRY' ? formatTry(price) : formatUsd(price);
  };

  const renderPositionsRows = (list: PositionItem[], isOpen: boolean) => {
    if (list.length === 0) {
      const hasFilter = assetFilter !== 'all';
      return (
        <tr>
          <td colSpan={7} style={{ textAlign: 'center', color: 'var(--text-secondary)', padding: 20 }}>
            {hasFilter ? (
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
                <span>Seçili filtreye uyan işlem bulunamadı</span>
                <button type="button" className="chip" onClick={() => setAssetFilter('all')}>
                  Filtreleri Temizle
                </button>
              </div>
            ) : isOpen ? (
              'Henüz açık pozisyon yok. Kripto Quant veya Altın/Hisse sekmesinden ilk sanal işleminizi açabilirsiniz.'
            ) : (
              'Henüz kapanan pozisyon yok.'
            )}
          </td>
        </tr>
      );
    }

    return list.map((pos) => {
      const pnl = pos.pnl_usd ?? 0;
      const tauRemaining =
        pos.asset_type === 'OPTION' && pos.window_end_ms
          ? Math.max(0, Math.floor((pos.window_end_ms - Date.now()) / 1000))
          : null;

      return (
        <tr key={`${pos.asset_type}-${pos.id}`}>
          <td>
            <div className="pos-symbol-cell">
              <AssetTooltip symbol={pos.symbol} assetType={pos.asset_type}>
                <strong>{pos.symbol}</strong>
              </AssetTooltip>{' '}
              <span style={{ color: 'var(--text-secondary)', fontSize: 12 }}>
                ({ASSET_LABELS[pos.asset_type] ?? pos.asset_type})
              </span>
              {onInspectPosition &&
                pos.asset_type !== 'OPTION' &&
                pos.asset_type !== 'INTEREST' && (
                  <button
                    type="button"
                    className="mini-btn mini-btn-detail pos-inspect-btn"
                    aria-label={`${pos.symbol} içerik ve detay`}
                    title={`${pos.symbol} içerik ve detay`}
                    onClick={() => onInspectPosition(pos)}
                  >
                    {pos.asset_type === 'TEFAS_FUND' ? 'ℹ İçerik' : 'ℹ Detay'}
                  </button>
                )}
            </div>
          </td>
          <td>
            <span
              className={`pill ${
                pos.side === 'UP'
                  ? 'pill-live'
                  : pos.side === 'DOWN'
                    ? 'pill-rose'
                    : pos.asset_type === 'GOLD'
                      ? 'pill-amber'
                      : 'pill-sky'
              }`}
            >
              {pos.side === 'UP' ? '▲ UP' : pos.side === 'DOWN' ? '▼ DOWN' : 'LONG'}
            </span>
          </td>
          <td className="num mono">
            {formatEntryPrice(pos.entry_price, pos.currency, pos.asset_type)}
          </td>
          <td className="num mono">
            {typeof pos.mark_price === 'number'
              ? formatEntryPrice(pos.mark_price, pos.currency, pos.asset_type)
              : '—'}
          </td>
          <td className="num mono">{formatUsd(pos.market_value_usd ?? pos.cost_basis_usd)}</td>
          <td className={`num mono ${pnl > 0 ? 'pos' : pnl < 0 ? 'neg' : ''}`}>
            {formatUsd(pnl, { signed: true })}
          </td>
          <td className="num">
            {isOpen ? (
              <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                {tauRemaining !== null && (
                  <span className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                    {formatDurationSec(tauRemaining)}
                  </span>
                )}
                {portfolioFilter === 'AI' ? (
                  <span className="pill pill-ai">YZ Yönetimi</span>
                ) : pos.asset_type === 'OPTION' ? (
                  <button
                    type="button"
                    className="mini-btn mini-btn-sell"
                    disabled={busyId === pos.id}
                    onClick={() => void handleEarlyClose(pos)}
                  >
                    {busyId === pos.id ? '...' : 'Erken Kapat'}
                  </button>
                ) : (
                  <button
                    type="button"
                    className="mini-btn mini-btn-sell"
                    disabled={busyId === pos.id}
                    onClick={() => void handleQuickSellSpot(pos)}
                  >
                    {busyId === pos.id ? '...' : 'Sat'}
                  </button>
                )}
              </div>
            ) : (
              <span className="pill pill-neutral">{pos.close_reason ?? 'KAPANDI'}</span>
            )}
          </td>
        </tr>
      );
    });
  };

  return (
    <div className="panel-card" style={{ marginBottom: 0 }}>
      <div className="panel-header">
        <h2 className="panel-title">📋 Pozisyon Yönetimi &amp; İşlem Geçmişi</h2>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
          <button
            type="button"
            className={`chip ${view === 'open' ? 'active' : ''}`}
            aria-pressed={view === 'open'}
            onClick={() => setView('open')}
          >
            Açık Pozisyonlar ({openPositions.length})
          </button>
          <button
            type="button"
            className={`chip ${view === 'trades' ? 'active' : ''}`}
            aria-pressed={view === 'trades'}
            onClick={() => setView('trades')}
          >
            Tüm İşlem Geçmişi ({trades.length})
          </button>
          <button
            type="button"
            className={`chip ${view === 'closed' ? 'active' : ''}`}
            aria-pressed={view === 'closed'}
            onClick={() => setView('closed')}
          >
            Kapananlar ({closedPositions.length})
          </button>
          <a
            href={apiClient.getTradesCsvUrl(assetFilter, portfolioFilter)}
            download={`ai_portfoy_${portfolioFilter.toLowerCase()}_trades.csv`}
            className="btn"
            style={{ minHeight: 34, padding: '0 11px', fontSize: 12, textDecoration: 'none' }}
          >
            ⬇ CSV İndir
          </a>
        </div>
      </div>

      {/* Portföy & Varlık türü filtreleri */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 10,
          flexWrap: 'wrap',
          marginBottom: 10,
        }}
      >
        <div className="filter-chips" role="group" aria-label="Portföy filtresi">
          <button
            type="button"
            className={`chip ${portfolioFilter === 'USER' ? 'active' : ''}`}
            aria-pressed={portfolioFilter === 'USER'}
            onClick={() => onChangePortfolioFilter('USER')}
          >
            Senin Portföyün
          </button>
          <button
            type="button"
            className={`chip ${portfolioFilter === 'AI' ? 'active' : ''}`}
            aria-pressed={portfolioFilter === 'AI'}
            onClick={() => onChangePortfolioFilter('AI')}
          >
            Yapay Zekâ
          </button>
        </div>

        <div className="filter-chips" role="group" aria-label="Varlık türü filtresi">
          {(
            [
              ['all', 'Tümü'],
              ['BIST_STOCK', 'BIST'],
              ['TEFAS_FUND', 'TEFAS'],
              ['US_STOCK', 'ABD'],
              ['WORLD_STOCK', 'Dünya'],
              ['CRYPTO_SPOT', 'Kripto Spot'],
              ['GOLD', 'Altın'],
              ['COMMODITY', 'Emtia'],
              ['OPTION', 'Kripto 15m'],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`chip ${assetFilter === key ? 'active' : ''}`}
              aria-pressed={assetFilter === key}
              onClick={() => setAssetFilter(key)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="table-wrap">
        {view === 'trades' ? (
          <table>
            <thead>
              <tr>
                <th>Zaman</th>
                <th>Varlık</th>
                <th>İşlem</th>
                <th className="num">Fiyat</th>
                <th className="num">Tutar ($)</th>
                <th className="num">Komisyon</th>
                <th className="num">Realize PnL</th>
              </tr>
            </thead>
            <tbody>
              {filteredTrades.length === 0 ? (
                <tr>
                  <td colSpan={7} style={{ textAlign: 'center', color: 'var(--text-secondary)', padding: 20 }}>
                    {assetFilter !== 'all' ? (
                      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
                        <span>Seçili filtreye uyan işlem bulunamadı</span>
                        <button type="button" className="chip" onClick={() => setAssetFilter('all')}>
                          Filtreleri Temizle
                        </button>
                      </div>
                    ) : (
                      'Henüz gerçekleşmiş işlem kaydı yok.'
                    )}
                  </td>
                </tr>
              ) : (
                filteredTrades.map((tr) => (
                  <tr key={tr.id}>
                    <td className="mono">{tr.created_at.slice(5, 16).replace('T', ' ')}</td>
                    <td>
                      <AssetTooltip symbol={tr.symbol} assetType={tr.asset_type}>
                        <strong>{tr.symbol}</strong>
                      </AssetTooltip>
                    </td>
                    <td>
                      <span className="pill pill-neutral">
                        {tr.action} {tr.side}
                      </span>
                    </td>
                    <td className="num mono">
                      {formatEntryPrice(tr.price_local, tr.currency, tr.asset_type)}
                    </td>
                    <td className="num mono">{formatUsd(tr.gross_usd)}</td>
                    <td className="num mono">{formatUsd(tr.fee_usd)}</td>
                    <td
                      className={`num mono ${
                        tr.realized_pnl_usd > 0 ? 'pos' : tr.realized_pnl_usd < 0 ? 'neg' : ''
                      }`}
                    >
                      {formatUsd(tr.realized_pnl_usd, { signed: true })}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Varlık</th>
                <th>Sınıf / Yön</th>
                <th className="num">Giriş</th>
                <th className="num">Anlık</th>
                <th className="num">Tutar ($)</th>
                <th className="num">Anlık PnL</th>
                <th className="num">{view === 'open' ? 'Aksiyon' : 'Durum'}</th>
              </tr>
            </thead>
            <tbody>
              {view === 'open'
                ? renderPositionsRows(filteredOpen, true)
                : renderPositionsRows(filteredClosed, false)}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
};

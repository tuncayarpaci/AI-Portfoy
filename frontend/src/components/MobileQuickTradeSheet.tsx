import React, { useEffect, useMemo, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type {
  MarketTick,
  PositionItem,
  SpotWatchlistResponse,
  TechnicalSummaryResponse,
} from '../types/api';
import { formatTry, formatUsd } from '../utils/format';

export interface MobileQuickTradeSheetProps {
  open: boolean;
  initialSymbol?: string;
  initialAction?: 'BUY' | 'SELL';
  initialSellAll?: boolean;
  tick: MarketTick | null;
  openPositions: PositionItem[];
  cashUsd: number;
  spotFeePct: number;
  onClose: () => void;
  onSuccess: (message: string) => void;
  onError: (message: string) => void;
}

interface QuickAssetOption {
  symbol: string;
  displayName: string;
  currency: 'USD' | 'TRY';
  priceLocal: number;
  priceUsd: number;
}

export function parseDecimalInput(raw: string): number {
  const normalized = raw.trim().replace(/\s+/g, '').replace(',', '.');
  if (!normalized) return NaN;
  return Number(normalized);
}

function buildAssetOptions(
  watchlist: SpotWatchlistResponse | null,
  tick: MarketTick | null,
  openPositions: PositionItem[],
): QuickAssetOption[] {
  const map = new Map<string, QuickAssetOption>();

  const add = (item: QuickAssetOption) => {
    if (!item.symbol || map.has(item.symbol)) return;
    map.set(item.symbol, item);
  };

  if (tick?.options) {
    for (const [sym, snap] of Object.entries(tick.options)) {
      if (snap && snap.price > 0) {
        add({
          symbol: sym,
          displayName: sym.replace(/USDT$/, ' / USDT'),
          currency: 'USD',
          priceLocal: snap.price,
          priceUsd: snap.price,
        });
      }
    }
  }

  if (watchlist) {
    const merged = [
      ...(watchlist.crypto ?? []),
      ...(watchlist.assets ?? []),
      ...(watchlist.stocks ?? []),
    ];
    for (const item of merged) {
      if (item.price_usd > 0) {
        map.set(item.symbol, {
          symbol: item.symbol,
          displayName: item.display_name || item.symbol,
          currency: item.currency === 'TRY' ? 'TRY' : 'USD',
          priceLocal: item.price_local > 0 ? item.price_local : item.price_usd,
          priceUsd: item.price_usd,
        });
      }
    }
    if (watchlist.gold?.ons?.price_usd > 0) {
      add({
        symbol: watchlist.gold.ons.symbol || 'XAUUSD',
        displayName: 'Altın Ons (XAU)',
        currency: 'USD',
        priceLocal: watchlist.gold.ons.price_usd,
        priceUsd: watchlist.gold.ons.price_usd,
      });
    }
    if (watchlist.gold?.gram?.price_usd > 0) {
      add({
        symbol: watchlist.gold.gram.symbol || 'GRAM_TRY',
        displayName: 'Gram Altın (TRY)',
        currency: 'TRY',
        priceLocal: watchlist.gold.gram.price_try,
        priceUsd: watchlist.gold.gram.price_usd,
      });
    }
  } else if (tick?.gold) {
    if (tick.gold.ons_usd > 0) {
      add({
        symbol: 'XAUUSD',
        displayName: 'Altın Ons (XAU)',
        currency: 'USD',
        priceLocal: tick.gold.ons_usd,
        priceUsd: tick.gold.ons_usd,
      });
    }
    if (tick.gold.gram_usd > 0) {
      add({
        symbol: 'GRAM_TRY',
        displayName: 'Gram Altın (TRY)',
        currency: 'TRY',
        priceLocal: tick.gold.gram_try,
        priceUsd: tick.gold.gram_usd,
      });
    }
  }

  for (const pos of openPositions) {
    if (pos.asset_type === 'OPTION' || pos.asset_type === 'INTEREST') continue;
    const priceUsd =
      pos.quantity > 0 && pos.market_value_usd && pos.market_value_usd > 0
        ? pos.market_value_usd / pos.quantity
        : pos.mark_price ?? pos.entry_price;
    if (priceUsd > 0) {
      add({
        symbol: pos.symbol,
        displayName: pos.symbol,
        currency: pos.currency === 'TRY' ? 'TRY' : 'USD',
        priceLocal: pos.mark_price ?? pos.entry_price,
        priceUsd,
      });
    }
  }

  if (map.size === 0) {
    add({
      symbol: 'BTCUSDT',
      displayName: 'Bitcoin / USDT',
      currency: 'USD',
      priceLocal: 0,
      priceUsd: 0,
    });
  }

  const list = Array.from(map.values());
  list.sort((a, b) => {
    if (a.symbol === 'BTCUSDT') return -1;
    if (b.symbol === 'BTCUSDT') return 1;
    return a.symbol.localeCompare(b.symbol);
  });
  return list;
}

function getQuickTechClass(signal?: string | null): string {
  switch ((signal ?? '').toUpperCase()) {
    case 'STRONG_BUY':
      return 'tech-sig-strong-buy';
    case 'BUY':
      return 'tech-sig-buy';
    case 'STRONG_SELL':
      return 'tech-sig-strong-sell';
    case 'SELL':
      return 'tech-sig-sell';
    default:
      return 'tech-sig-neutral';
  }
}

export const MobileQuickTradeSheet: React.FC<MobileQuickTradeSheetProps> = ({
  open,
  initialSymbol = 'BTCUSDT',
  initialAction = 'BUY',
  initialSellAll = false,
  tick,
  openPositions,
  cashUsd,
  spotFeePct,
  onClose,
  onSuccess,
  onError,
}) => {
  const [watchlist, setWatchlist] = useState<SpotWatchlistResponse | null>(null);
  const [selectedSymbol, setSelectedSymbol] = useState<string>(initialSymbol);
  const [action, setAction] = useState<'BUY' | 'SELL'>(initialAction);
  const [amountInput, setAmountInput] = useState<string>('100');
  const [sellAll, setSellAll] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [techSummary, setTechSummary] = useState<TechnicalSummaryResponse | null>(null);

  const assetOptions = useMemo(
    () => buildAssetOptions(watchlist, tick, openPositions),
    [watchlist, tick, openPositions],
  );

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setSelectedSymbol(initialSymbol);
    setFormError(null);

    const nextAction: 'BUY' | 'SELL' = initialSellAll ? 'SELL' : initialAction;
    const heldPos = openPositions.find(
      (p) =>
        p.symbol === initialSymbol &&
        p.status === 'OPEN' &&
        p.asset_type !== 'OPTION' &&
        p.asset_type !== 'INTEREST',
    );
    const initialQty = heldPos?.quantity ?? 0;
    const matchingAsset = assetOptions.find((item) => item.symbol === initialSymbol);
    const unitPriceUsd =
      matchingAsset && matchingAsset.priceUsd > 0
        ? matchingAsset.priceUsd
        : initialQty > 0 && heldPos?.market_value_usd && heldPos.market_value_usd > 0
          ? heldPos.market_value_usd / initialQty
          : 0;
    const initialHeldUsd =
      unitPriceUsd > 0
        ? initialQty * unitPriceUsd
        : (heldPos?.market_value_usd ?? heldPos?.cost_basis_usd ?? 0);

    setAction(nextAction);
    if (initialSellAll && initialQty > 0 && initialHeldUsd >= 0.01) {
      setSellAll(true);
      setAmountInput(initialHeldUsd.toFixed(2));
    } else {
      setSellAll(false);
      setAmountInput('100');
    }

    apiClient
      .getSpotWatchlist()
      .then((res) => {
        if (!cancelled) {
          setWatchlist(res);
        }
      })
      .catch(() => {
        // Watchlist yüklenemezse tick/pozisyon verisiyle devam et
      });

    return () => {
      cancelled = true;
    };
  }, [open, initialSymbol, initialAction, initialSellAll]);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [open, onClose]);

  const selectedAsset = useMemo(() => {
    return (
      assetOptions.find((item) => item.symbol === selectedSymbol) ??
      assetOptions[0]
    );
  }, [assetOptions, selectedSymbol]);

  useEffect(() => {
    if (!open || !selectedAsset?.symbol) {
      setTechSummary(null);
      return;
    }
    let cancelled = false;
    setTechSummary(null);
    apiClient
      .getTechnicalSummary(selectedAsset.symbol, '1d')
      .then((res) => {
        if (!cancelled && res && !res.insufficient_data && res.overall?.label_tr) {
          setTechSummary(res);
        }
      })
      .catch(() => {
        // Non-blocking: teknik özet yüklenemezse gizli kalır
      });
    return () => {
      cancelled = true;
    };
  }, [open, selectedAsset?.symbol]);

  const heldQuantity = useMemo(() => {
    const pos = openPositions.find(
      (p) =>
        p.symbol === selectedAsset.symbol &&
        p.status === 'OPEN' &&
        p.asset_type !== 'OPTION' &&
        p.asset_type !== 'INTEREST',
    );
    return pos?.quantity ?? 0;
  }, [openPositions, selectedAsset.symbol]);

  if (!open) return null;

  const priceUsd = selectedAsset.priceUsd > 0 ? selectedAsset.priceUsd : 0;
  const heldUsd = priceUsd > 0 ? heldQuantity * priceUsd : 0;

  const parsedAmount = parseDecimalInput(amountInput);
  const validAmount = Number.isFinite(parsedAmount) && parsedAmount > 0;
  const estFeeUsd = validAmount ? parsedAmount * (spotFeePct / 100) : 0;
  const estQty =
    validAmount && priceUsd > 0
      ? action === 'BUY'
        ? Math.max(0, (parsedAmount - estFeeUsd) / priceUsd)
        : sellAll && heldQuantity > 0
          ? heldQuantity
          : parsedAmount / priceUsd
      : 0;

  const applyPreset = (preset: '50' | '100' | '250' | 'HALF' | 'ALL') => {
    setFormError(null);
    if (preset === '50' || preset === '100' || preset === '250') {
      setSellAll(false);
      setAmountInput(preset);
      return;
    }
    const baseUsd = action === 'BUY' ? cashUsd : heldUsd;
    if (preset === 'HALF') {
      setSellAll(false);
      setAmountInput(Math.max(0, baseUsd * 0.5).toFixed(2));
      return;
    }
    setSellAll(action === 'SELL' && heldQuantity > 0);
    setAmountInput(Math.max(0, baseUsd).toFixed(2));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validAmount) {
      setFormError('Geçerli bir pozitif USD tutarı girin.');
      return;
    }
    if (action === 'BUY' && parsedAmount > cashUsd + 1e-6) {
      setFormError(`Yetersiz nakit: mevcut ${formatUsd(cashUsd)}`);
      return;
    }
    if (action === 'SELL') {
      if (heldQuantity <= 0) {
        setFormError(`${selectedAsset.symbol} için satılacak açık pozisyon yok.`);
        return;
      }
      if (!sellAll && priceUsd > 0 && parsedAmount > heldUsd + 0.01) {
        setFormError(`Eldeki pozisyondan fazla satılamaz (≈ ${formatUsd(heldUsd)})`);
        return;
      }
    }

    setSubmitting(true);
    setFormError(null);
    try {
      const payload =
        action === 'SELL' && sellAll && heldQuantity > 0
          ? { symbol: selectedAsset.symbol, action, amount_usd: null, quantity: heldQuantity }
          : { symbol: selectedAsset.symbol, action, amount_usd: parsedAmount, quantity: null };

      const res = await apiClient.placeSpotOrder(payload);
      const verb = action === 'BUY' ? 'ALINDI' : 'SATILDI';
      onSuccess(
        `${selectedAsset.symbol} ${res.quantity.toFixed(4)} adet ${verb} (${formatUsd(res.gross_usd)}, komisyon ${formatUsd(res.fee_usd)})`,
      );
      onClose();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Hızlı emir yürütülemedi';
      setFormError(msg);
      onError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="mobile-sheet-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="quick-trade-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="mobile-sheet">
        <div className="mobile-sheet-handle" aria-hidden="true" />

        <div className="mobile-sheet-head">
          <div>
            <h2 id="quick-trade-title" className="mobile-sheet-title mono">
              Hızlı Al / Sat
            </h2>
            <div className="mobile-sheet-sub mono">
              Sanal işlem · {selectedAsset.symbol}
              {priceUsd > 0 && (
                <>
                  {' · '}
                  {selectedAsset.currency === 'TRY'
                    ? `${formatTry(selectedAsset.priceLocal)} (${formatUsd(priceUsd)})`
                    : formatUsd(priceUsd)}
                </>
              )}
            </div>
            {techSummary && !techSummary.insufficient_data && techSummary.overall?.label_tr && (
              <div style={{ marginTop: 6 }}>
                <span
                  className={`tech-mini-badge ${getQuickTechClass(techSummary.overall.signal)}`}
                  data-testid="quick-trade-tech-badge"
                >
                  Teknik (1G): {techSummary.overall.label_tr}
                </span>
              </div>
            )}
          </div>
          <button
            type="button"
            className="mobile-sheet-close"
            onClick={onClose}
            aria-label="Kapat"
          >
            ✕
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="mobile-sheet-field">
            <label htmlFor="quickTradeSymbol">Varlık</label>
            <select
              id="quickTradeSymbol"
              className="mobile-sheet-select mono"
              value={selectedAsset.symbol}
              onChange={(e) => {
                setSelectedSymbol(e.target.value);
                setSellAll(false);
                setFormError(null);
              }}
            >
              {assetOptions.map((opt) => (
                <option key={opt.symbol} value={opt.symbol}>
                  {opt.symbol} — {opt.displayName}
                  {opt.priceUsd > 0 ? ` (${formatUsd(opt.priceUsd)})` : ''}
                </option>
              ))}
            </select>
          </div>

          <div
            className={`mobile-seg-tabs${heldQuantity > 0 && heldUsd >= 0.01 ? ' has-sell-all' : ''}`}
            role="group"
            aria-label="İşlem Yönü"
          >
            <button
              type="button"
              className="mobile-seg-btn mobile-seg-buy"
              aria-pressed={action === 'BUY'}
              onClick={() => {
                setAction('BUY');
                setSellAll(false);
                setFormError(null);
              }}
            >
              AL
            </button>
            <button
              type="button"
              className="mobile-seg-btn mobile-seg-sell"
              aria-pressed={action === 'SELL'}
              onClick={() => {
                setAction('SELL');
                setSellAll(false);
                setFormError(null);
              }}
            >
              SAT
            </button>
            {heldQuantity > 0 && heldUsd >= 0.01 && (
              <button
                type="button"
                className="mobile-seg-btn mobile-seg-sell-all"
                aria-pressed={action === 'SELL' && sellAll}
                data-testid="quick-trade-sell-all-btn"
                onClick={() => {
                  setAction('SELL');
                  setSellAll(true);
                  setAmountInput(heldUsd.toFixed(2));
                  setFormError(null);
                }}
              >
                Tümünü Sat
              </button>
            )}
          </div>

          <div className="mobile-amount-box">
            <label htmlFor="quickTradeAmount" className="sr-only">
              Tutar (USD)
            </label>
            <input
              id="quickTradeAmount"
              className="mobile-amount-input mono"
              type="text"
              inputMode="decimal"
              autoComplete="off"
              placeholder="100"
              value={amountInput}
              onChange={(e) => {
                setSellAll(false);
                setAmountInput(e.target.value);
                setFormError(null);
              }}
            />
            <span className="mobile-amount-unit mono">USD</span>
          </div>

          <div className="mobile-preset-grid" role="group" aria-label="Hızlı Tutar Seçimi">
            <button type="button" className="mobile-preset-btn" onClick={() => applyPreset('50')}>
              $50
            </button>
            <button type="button" className="mobile-preset-btn" onClick={() => applyPreset('100')}>
              $100
            </button>
            <button type="button" className="mobile-preset-btn" onClick={() => applyPreset('250')}>
              $250
            </button>
            <button type="button" className="mobile-preset-btn" onClick={() => applyPreset('HALF')}>
              %50
            </button>
            <button type="button" className="mobile-preset-btn" onClick={() => applyPreset('ALL')}>
              Tümü
            </button>
          </div>

          {formError && (
            <div className="mobile-sheet-error" role="alert">
              {formError}
            </div>
          )}

          <div className="mobile-order-meta">
            <div className="mobile-meta-row">
              <span>{action === 'BUY' ? 'Kullanılabilir Nakit' : 'Mevcut Pozisyon'}</span>
              <strong className="mono">
                {action === 'BUY'
                  ? formatUsd(cashUsd)
                  : `${heldQuantity.toFixed(4)} adet (${formatUsd(heldUsd)})`}
              </strong>
            </div>
            <div className="mobile-meta-row">
              <span>Tahmini Miktar</span>
              <strong className="mono">{estQty.toFixed(6)}</strong>
            </div>
            <div className="mobile-meta-row">
              <span>Tahmini Komisyon (%{spotFeePct.toFixed(2)})</span>
              <strong className="mono">{formatUsd(estFeeUsd)}</strong>
            </div>
          </div>

          <button
            type="submit"
            className={`mobile-sheet-submit ${action === 'SELL' ? 'sell' : 'buy'}`}
            disabled={submitting}
          >
            {submitting
              ? 'İşleniyor...'
              : action === 'SELL' && sellAll && heldQuantity > 0
                ? `Tümünü Sat (${selectedAsset.symbol} • ${formatUsd(heldUsd)})`
                : validAmount
                  ? `${formatUsd(parsedAmount)} ile ${selectedAsset.symbol} ${action === 'BUY' ? 'Al' : 'Sat'}`
                  : `${selectedAsset.symbol} ${action === 'BUY' ? 'Al' : 'Sat'}`}
          </button>
        </form>
      </div>
    </div>
  );
};

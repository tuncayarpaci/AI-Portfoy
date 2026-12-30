import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { MobileQuickTradeSheet } from '../components/MobileQuickTradeSheet';
import type { MarketTick, PositionItem } from '../types/api';

const MOCK_TICK: MarketTick = {
  type: 'market_tick',
  ts_ms: Date.now(),
  ws_latency_ms: 15,
  binance_connected: true,
  usd_try: 38.5,
  gold: { ons_usd: 2950, gram_try: 3650, gram_usd: 94.8, change_24h_pct: 0.4 },
  window: { start_ms: 0, end_ms: 900000, tau_sec: 300 },
  options: {
    BTCUSDT: {
      price: 100000,
      strike: 99800,
      diff_bps: 20,
      bs_p_up: 0.52,
      model_p_up: 0.54,
      model_p_dn: 0.46,
      clob: { up_bid: 0.51, up_ask: 0.53, dn_bid: 0.46, dn_ask: 0.48, spread: 0.02 },
      micro: { cvd_1m_usd: 1000, obi: 0.1, mom_15s_bps: 2, vol_1s_bps: 1, sigma_annual: 0.5 },
      signal: { direction: 'NONE', net_edge_bps: 0, kelly_stake_usd: 0, shield_ok: true, shield_reason: null },
      sparkline: [99900, 100000],
    },
  },
};

const MOCK_POSITIONS: PositionItem[] = [
  {
    id: 1,
    portfolio_id: 'USER',
    asset_type: 'CRYPTO_SPOT',
    symbol: 'BTCUSDT',
    side: 'LONG',
    currency: 'USD',
    quantity: 0.005,
    entry_price: 98000,
    mark_price: 100000,
    cost_basis_usd: 490,
    market_value_usd: 500,
    status: 'OPEN',
    opened_at: '2026-12-07T00:00:00Z',
  },
];

describe('MobileQuickTradeSheet', () => {
  beforeEach(() => {
    vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValue({
      usd_try_rate: 38.5,
      gold: {
        ons: { symbol: 'XAUUSD', price_usd: 2950, change_24h_pct: 0.4, source: 'test' },
        gram: { symbol: 'GRAM_TRY', price_try: 3650, price_usd: 94.8, change_24h_pct: 0.4, source: 'test' },
      },
      stocks: [],
      crypto: [
        {
          symbol: 'BTCUSDT',
          market: 'CRYPTO_SPOT',
          display_name: 'Bitcoin / USDT',
          currency: 'USD',
          price_local: 100000,
          price_usd: 100000,
          change_pct: 1.5,
          sparkline: [],
          market_open: true,
          stale: false,
        },
      ],
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('switches BUY/SELL tabs, applies quick preset chips, accepts comma decimals, and calls placeSpotOrder', async () => {
    const placeSpy = vi.spyOn(apiClient, 'placeSpotOrder').mockResolvedValue({
      trade_id: 42,
      position_id: 1,
      symbol: 'BTCUSDT',
      action: 'BUY',
      currency: 'USD',
      quantity: 0.001254,
      exec_price_local: 100000,
      fx_rate: 1,
      gross_usd: 125.5,
      fee_usd: 0.13,
      avg_entry_price_local: 100000,
      realized_pnl_usd: 0,
      cash_after_usd: 874.5,
      market_closed_warning: false,
    });
    const onClose = vi.fn();
    const onSuccess = vi.fn();
    const onError = vi.fn();

    render(
      <MobileQuickTradeSheet
        open={true}
        tick={MOCK_TICK}
        openPositions={MOCK_POSITIONS}
        cashUsd={1000}
        spotFeePct={0.1}
        onClose={onClose}
        onSuccess={onSuccess}
        onError={onError}
      />,
    );

    const buyBtn = screen.getByRole('button', { name: 'AL' });
    const sellBtn = screen.getByRole('button', { name: 'SAT' });
    expect(buyBtn).toHaveAttribute('aria-pressed', 'true');
    expect(sellBtn).toHaveAttribute('aria-pressed', 'false');

    fireEvent.click(sellBtn);
    expect(sellBtn).toHaveAttribute('aria-pressed', 'true');

    fireEvent.click(buyBtn);
    expect(buyBtn).toHaveAttribute('aria-pressed', 'true');

    const amountInput = screen.getByLabelText('Tutar (USD)') as HTMLInputElement;
    for (const [name, amount] of [['%25', '250.00'], ['%50', '500.00'], ['%75', '750.00'], ['Tümü', '1000.00']]) {
      fireEvent.click(screen.getByRole('button', { name }));
      expect(amountInput.value).toBe(amount);
    }
    expect(placeSpy).not.toHaveBeenCalled();
    fireEvent.click(sellBtn);
    expect(amountInput.value).toBe('');
    fireEvent.click(screen.getByRole('button', { name: '$250' }));
    expect(amountInput.value).toBe('250');
    fireEvent.click(buyBtn);
    expect(amountInput.value).toBe('');

    // Virgüllü tutar desteği
    fireEvent.change(amountInput, { target: { value: '125,50' } });

    const submitBtn = screen.getByRole('button', { name: /BTCUSDT Al/i });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(placeSpy).toHaveBeenCalledWith({
        symbol: 'BTCUSDT',
        action: 'BUY',
        amount_usd: 125.5,
        quantity: null,
      });
    });
    expect(onSuccess).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(onError).not.toHaveBeenCalled();
  });

  it('blocks order submission when cash is insufficient', async () => {
    const placeSpy = vi.spyOn(apiClient, 'placeSpotOrder');
    render(
      <MobileQuickTradeSheet
        open={true}
        tick={MOCK_TICK}
        openPositions={MOCK_POSITIONS}
        cashUsd={50}
        spotFeePct={0.1}
        onClose={vi.fn()}
        onSuccess={vi.fn()}
        onError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(apiClient.getSpotWatchlist).toHaveBeenCalled();
    });

    const amountInput = screen.getByLabelText('Tutar (USD)');
    fireEvent.change(amountInput, { target: { value: '100' } });
    fireEvent.click(screen.getByRole('button', { name: /BTCUSDT Al/i }));

    expect(screen.getByRole('alert')).toHaveTextContent(/Yetersiz nakit/i);
    expect(placeSpy).not.toHaveBeenCalled();
  });

  it('opens pre-filled for sellAll when initialAction="SELL" and initialSellAll={true}, submitting exact quantity', async () => {
    const placeSpy = vi.spyOn(apiClient, 'placeSpotOrder').mockResolvedValue({
      trade_id: 99,
      position_id: 1,
      symbol: 'BTCUSDT',
      action: 'SELL',
      currency: 'USD',
      quantity: 0.005,
      exec_price_local: 100000,
      fx_rate: 1,
      gross_usd: 500,
      fee_usd: 0.5,
      avg_entry_price_local: 98000,
      realized_pnl_usd: 10,
      cash_after_usd: 1499.5,
      market_closed_warning: false,
    });
    const onSuccess = vi.fn();
    const onClose = vi.fn();

    render(
      <MobileQuickTradeSheet
        open={true}
        initialSymbol="BTCUSDT"
        initialAction="SELL"
        initialSellAll={true}
        tick={MOCK_TICK}
        openPositions={MOCK_POSITIONS}
        cashUsd={1000}
        spotFeePct={0.1}
        onClose={onClose}
        onSuccess={onSuccess}
        onError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(apiClient.getSpotWatchlist).toHaveBeenCalled();
    });

    expect(screen.getByRole('button', { name: 'SAT' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId('quick-trade-sell-all-btn')).toHaveAttribute('aria-pressed', 'true');
    const amountInput = screen.getByLabelText('Tutar (USD)') as HTMLInputElement;
    expect(amountInput.value).toBe('500.00');

    const submitBtn = screen.getByRole('button', { name: /Tümünü Sat \(BTCUSDT • \$500\.00\)/i });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(placeSpy).toHaveBeenCalledWith({
        symbol: 'BTCUSDT',
        action: 'SELL',
        amount_usd: null,
        quantity: 0.005,
      });
    });
    expect(onSuccess).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('switches to SELL and sells full quantity when clicking inline "Tümünü Sat" button', async () => {
    const placeSpy = vi.spyOn(apiClient, 'placeSpotOrder').mockResolvedValue({
      trade_id: 100,
      position_id: 1,
      symbol: 'BTCUSDT',
      action: 'SELL',
      currency: 'USD',
      quantity: 0.005,
      exec_price_local: 100000,
      fx_rate: 1,
      gross_usd: 500,
      fee_usd: 0.5,
      avg_entry_price_local: 98000,
      realized_pnl_usd: 10,
      cash_after_usd: 1499.5,
      market_closed_warning: false,
    });

    render(
      <MobileQuickTradeSheet
        open={true}
        initialSymbol="BTCUSDT"
        tick={MOCK_TICK}
        openPositions={MOCK_POSITIONS}
        cashUsd={1000}
        spotFeePct={0.1}
        onClose={vi.fn()}
        onSuccess={vi.fn()}
        onError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(apiClient.getSpotWatchlist).toHaveBeenCalled();
    });

    fireEvent.click(screen.getByTestId('quick-trade-sell-all-btn'));
    expect(screen.getByRole('button', { name: 'SAT' })).toHaveAttribute('aria-pressed', 'true');
    expect((screen.getByLabelText('Tutar (USD)') as HTMLInputElement).value).toBe('500.00');

    fireEvent.click(screen.getByRole('button', { name: /Tümünü Sat \(BTCUSDT • \$500\.00\)/i }));

    await waitFor(() => {
      expect(placeSpy).toHaveBeenCalledWith({
        symbol: 'BTCUSDT',
        action: 'SELL',
        amount_usd: null,
        quantity: 0.005,
      });
    });
  });
});

import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { CryptoQuantTab } from '../components/CryptoQuantTab';
import type { MarketTick } from '../types/api';

const makeCoin = (price: number, strike: number, dir: 'UP' | 'DOWN' | 'NONE', edge: number) => ({
  price,
  strike,
  diff_bps: ((price - strike) / strike) * 10000,
  bs_p_up: 0.776,
  model_p_up: dir === 'DOWN' ? 0.165 : 0.816,
  model_p_dn: dir === 'DOWN' ? 0.835 : 0.184,
  clob: { up_bid: 0.76, up_ask: 0.78, dn_bid: 0.22, dn_ask: 0.24, spread: 0.02 },
  micro: { cvd_1m_usd: 7500, obi: 0.38, mom_15s_bps: 0.3, vol_1s_bps: 0.84, sigma_annual: 0.55 },
  signal: { direction: dir, net_edge_bps: edge, kelly_stake_usd: 30, shield_ok: true, shield_reason: null },
  sparkline: [strike, price],
});

const mockTick: MarketTick = {
  type: 'market_tick',
  ts_ms: Date.now(),
  ws_latency_ms: 14,
  binance_connected: true,
  usd_try: 35.6,
  gold: { ons_usd: 2942.5, gram_try: 3368.4, gram_usd: 94.6, change_24h_pct: 0.82 },
  window: { start_ms: Date.now() - 846000, end_ms: Date.now() + 54000, tau_sec: 54 },
  options: {
    BTCUSDT: makeCoin(82248, 82208, 'NONE', 0),
    ETHUSDT: makeCoin(2425, 2424.6, 'UP', 256),
    SOLUSDT: makeCoin(104.25, 104.11, 'NONE', 0),
    XRPUSDT: makeCoin(1.2999, 1.3011, 'DOWN', 184),
  },
};

describe('CryptoQuantTab', () => {
  it('renders 4 coin cards with signal classes and submits UP paper order', async () => {
    const spy = vi.spyOn(apiClient, 'placeOptionOrder').mockResolvedValueOnce({
      position_id: 1,
      symbol: 'ETHUSDT',
      side: 'UP',
      strike_price: 2424.6,
      entry_price: 0.78,
      quantity: 32.05,
      stake_usd: 25,
      window_end_ms: mockTick.window.end_ms,
      cash_after_usd: 975,
    });
    const onSuccess = vi.fn();
    const onError = vi.fn();

    render(
      <CryptoQuantTab
        tick={mockTick}
        cashUsd={1000}
        settings={null}
        onOrderSuccess={onSuccess}
        onOrderError={onError}
      />,
    );

    expect(screen.getByTestId('coin-card-BTC')).toBeInTheDocument();
    expect(screen.getByTestId('coin-card-ETH')).toHaveClass('signal-up');
    expect(screen.getByTestId('coin-card-XRP')).toHaveClass('signal-dn');
    expect(screen.getByText('▲ UP +256 BPS')).toBeInTheDocument();
    expect(screen.getByText('▼ DN +184 BPS')).toBeInTheDocument();

    const ethCard = screen.getByTestId('coin-card-ETH');
    expect(ethCard.querySelector('details')).not.toHaveAttribute('open');
    const input = screen.getByLabelText('Özel İşlem Tutarı USD');
    fireEvent.change(input, { target: { value: '' } });
    expect(ethCard.querySelector('.btn-up')).toBeDisabled();
    fireEvent.change(input, { target: { value: '25' } });
    const upBtn = ethCard.querySelector('.btn-up') as HTMLButtonElement;
    fireEvent.click(upBtn);

    await waitFor(() => {
      expect(spy).toHaveBeenCalledWith({
        symbol: 'ETHUSDT',
        side: 'UP',
        stake_usd: 25,
        use_kelly: false,
      });
      expect(onSuccess).toHaveBeenCalled();
    });
  });
});

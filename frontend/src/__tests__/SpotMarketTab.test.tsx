import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { SpotMarketTab } from '../components/SpotMarketTab';
import type { SpotWatchlistResponse } from '../types/api';

const mockWatchlist: SpotWatchlistResponse = {
  usd_try_rate: 35.6,
  gold: {
    ons: {
      symbol: 'XAU_ONS',
      price_usd: 2942.5,
      change_24h_pct: 0.82,
      source: 'Binance 7/24: PAXGUSDT',
      ref_yahoo_usd: 2934.2,
    },
    gram: {
      symbol: 'XAU_GRAM',
      price_try: 3368.4,
      price_usd: 94.6,
      change_24h_pct: 1.14,
      source: 'Binance 7/24: PAXG×USDTTRY',
    },
  },
  stocks: [
    {
      symbol: 'NVDA',
      market: 'US',
      display_name: 'NVIDIA Corp.',
      currency: 'USD',
      price_local: 138.45,
      price_usd: 138.45,
      change_pct: 3.42,
      sparkline: [134, 136, 138.45],
      market_open: true,
      stale: false,
      fetched_age_sec: 42,
    },
    {
      symbol: 'THYAO.IS',
      market: 'BIST',
      display_name: 'Türk Hava Yolları',
      currency: 'TRY',
      price_local: 318.5,
      price_usd: 8.95,
      change_pct: 2.18,
      sparkline: [312, 315, 318.5],
      market_open: false,
      stale: false,
      fetched_age_sec: 55,
    },
  ],
};

describe('SpotMarketTab', () => {
  it('displays gold source tags and filters US vs BIST stocks', async () => {
    vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValue(mockWatchlist);

    render(
      <SpotMarketTab
        tick={null}
        openPositions={[]}
        cashUsd={1000}
        spotFeePct={0.1}
        onTradeSuccess={vi.fn()}
        onTradeError={vi.fn()}
      />,
    );

    const table = screen.getByRole('table');
    await waitFor(() => {
      expect(within(table).getByText('NVDA')).toBeInTheDocument();
      expect(within(table).getByText('THYAO.IS')).toBeInTheDocument();
    });

    expect(screen.getByText('Binance 7/24: PAXG×USDTTRY')).toBeInTheDocument();
    expect(screen.getByText('Önbellek (Piyasa Kapalı)')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /BIST \(1\)/i }));
    expect(within(table).queryByText('NVDA')).not.toBeInTheDocument();
    expect(within(table).getByText('THYAO.IS')).toBeInTheDocument();
  });

  it('filters TEFAS funds with 4-decimal price and submits market_hint on add', async () => {
    const withTefas: SpotWatchlistResponse = {
      ...mockWatchlist,
      stocks: [
        ...mockWatchlist.stocks,
        {
          symbol: 'AFT',
          market: 'TEFAS',
          asset_type: 'TEFAS_FUND',
          display_name: 'Ak Portföy Yeni Teknolojiler',
          currency: 'TRY',
          price_local: 0.8427,
          price_usd: 0.0237,
          change_pct: 1.35,
          sparkline: [0.83, 0.84, 0.8427],
          market_open: true,
          stale: false,
        },
      ],
    };
    vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValue(withTefas);
    const addSpy = vi.spyOn(apiClient, 'addWatchlistSymbol').mockResolvedValue({
      symbol: 'MAC',
      market: 'TEFAS',
      currency: 'TRY',
      display_name: 'Marmara Capital Hisse Senedi Fonu',
      price_local: 0.5123,
    });

    render(
      <SpotMarketTab
        tick={null}
        openPositions={[]}
        cashUsd={1000}
        spotFeePct={0.1}
        onTradeSuccess={vi.fn()}
        onTradeError={vi.fn()}
      />,
    );

    const table = screen.getByRole('table');
    await waitFor(() => {
      expect(within(table).getByText('AFT')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /TEFAS Fonları \(1\)/i }));
    expect(within(table).getByText('AFT')).toBeInTheDocument();
    expect(within(table).getByText('TEFAS • TRY')).toBeInTheDocument();
    expect(within(table).getByText('₺0.8427')).toBeInTheDocument();
    expect(within(table).queryByText('NVDA')).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Sembol türü'), { target: { value: 'TEFAS' } });
    fireEvent.change(screen.getByLabelText('Yeni sembol ekle'), { target: { value: 'mac' } });
    fireEvent.click(screen.getByRole('button', { name: /\+ Sembol Ekle/i }));

    await waitFor(() => {
      expect(addSpy).toHaveBeenCalledWith('MAC', 'TEFAS');
    });
  });
});

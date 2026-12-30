import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { MobileQuickTradeSheet } from '../components/MobileQuickTradeSheet';
import { SpotMarketTab } from '../components/SpotMarketTab';
import { SpotOrderModal } from '../components/SpotOrderModal';
import type { SpotWatchlistResponse, TechnicalSummaryResponse } from '../types/api';

const mockWatchlist: SpotWatchlistResponse = {
  usd_try_rate: 35.5,
  gold: {
    ons: { symbol: 'XAUUSD', price_usd: 2650, change_24h_pct: 0.4, source: 'Binance' },
    gram: { symbol: 'XAUTRY_GR', price_try: 3025, price_usd: 85.2, change_24h_pct: 0.4, source: 'Binance' },
  },
  stocks: [
    {
      symbol: 'THYAO.IS',
      market: 'BIST',
      asset_type: 'BIST_STOCK',
      display_name: 'Türk Hava Yolları',
      currency: 'TRY',
      price_local: 318.5,
      price_usd: 8.97,
      change_pct: 4.85,
      sparkline: [305, 312, 318.5],
      market_open: true,
      stale: false,
    },
    {
      symbol: 'NVDA',
      market: 'US',
      asset_type: 'US_STOCK',
      display_name: 'NVIDIA Corp.',
      currency: 'USD',
      price_local: 142.5,
      price_usd: 142.5,
      change_pct: 3.2,
      sparkline: [138, 140, 142.5],
      market_open: true,
      stale: false,
    },
    {
      symbol: 'ASELS.IS',
      market: 'BIST',
      asset_type: 'BIST_STOCK',
      display_name: 'Aselsan',
      currency: 'TRY',
      price_local: 72.4,
      price_usd: 2.04,
      change_pct: 1.9,
      sparkline: [70, 71, 72.4],
      market_open: true,
      stale: false,
    },
    {
      symbol: 'TSLA',
      market: 'US',
      asset_type: 'US_STOCK',
      display_name: 'Tesla Inc.',
      currency: 'USD',
      price_local: 350.0,
      price_usd: 350.0,
      change_pct: -3.6,
      sparkline: [365, 358, 350],
      market_open: true,
      stale: false,
    },
    {
      symbol: 'GARAN.IS',
      market: 'BIST',
      asset_type: 'BIST_STOCK',
      display_name: 'Garanti BBVA',
      currency: 'TRY',
      price_local: 121.0,
      price_usd: 3.41,
      change_pct: -1.45,
      sparkline: [123, 122, 121],
      market_open: true,
      stale: false,
    },
  ],
};

const mockTechStrongBuy: TechnicalSummaryResponse = {
  symbol: 'NVDA',
  timeframe: '1d',
  overall: { signal: 'STRONG_BUY', label_tr: 'Güçlü Al', buy: 11, sell: 0, neutral: 1 },
  moving_averages: {
    items: [],
    summary: { signal: 'STRONG_BUY', buy: 8, sell: 0, neutral: 0 },
  },
  indicators: {
    items: [],
    summary: { signal: 'BUY', buy: 3, sell: 0, neutral: 1 },
  },
  pivots: null,
  updated_at: '2026-12-08T10:00:00Z',
  stale: false,
  insufficient_data: false,
};

describe('Paket 1 Features — Piyasa Hareketlileri & Emir Teknik Rozeti', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders Top Gainers & Top Losers strip in SpotMarketTab and opens AssetDetailDrawer on click', async () => {
    vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValue(mockWatchlist);
    vi.spyOn(apiClient, 'getDiscoverList').mockResolvedValue({
      category: 'all',
      count: 0,
      cached: false,
      updated_at: null,
      items: [],
    });
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue({
      symbol: 'THYAO.IS',
      asset_class: 'BIST_STOCK',
      pe_ratio: 6.4,
      pb_ratio: 1.2,
      roe_pct: 22.0,
      market_cap_try: 400_000_000_000,
      market_cap_usd: null,
      return_1m_pct: null,
      return_3m_pct: null,
      return_1y_pct: null,
      allocation: [],
      kap_disclosures: [],
      source: 'YAHOO',
      updated_at: '2026-12-08T10:00:00Z',
      stale: false,
    });
    vi.spyOn(apiClient, 'getTechnicalSummary').mockResolvedValue(mockTechStrongBuy);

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

    fireEvent.click(await screen.findByText('Günün yükselenleri ve düşenleri'));
    const movers = await screen.findByTestId('movers-strip');
    expect(within(movers).getByText('▲ En Çok Yükselenler')).toBeInTheDocument();
    expect(within(movers).getByText('▼ En Çok Düşenler')).toBeInTheDocument();
    expect(within(movers).getByText('+4.85%')).toBeInTheDocument();
    expect(within(movers).getByText(/3\.60%/)).toBeInTheDocument();

    fireEvent.click(within(movers).getByRole('button', { name: /THYAO\.IS/i }));

    await waitFor(() => {
      expect(screen.getByTestId('asset-detail-drawer')).toBeInTheDocument();
    });
  });

  it('shows non-blocking Teknik (1G) badge in SpotOrderModal and hides silently on error in MobileQuickTradeSheet', async () => {
    vi.spyOn(apiClient, 'getTechnicalSummary').mockResolvedValueOnce(mockTechStrongBuy);

    render(
      <SpotOrderModal
        target={{
          symbol: 'NVDA',
          displayName: 'NVIDIA Corp.',
          currency: 'USD',
          priceLocal: 142.5,
          priceUsd: 142.5,
          fxRate: 35.5,
          marketOpen: true,
          stale: false,
          heldQuantity: 0,
          initialAction: 'BUY',
        }}
        cashUsd={1000}
        spotFeePct={0.1}
        onClose={vi.fn()}
        onSuccess={vi.fn()}
        onError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('spot-order-tech-badge')).toHaveTextContent('Teknik (1G): Güçlü Al');
    });

    // Hata durumunda MobileQuickTradeSheet çökmemeli ve rozet gizli kalmalı
    vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValue(mockWatchlist);
    vi.spyOn(apiClient, 'getTechnicalSummary').mockRejectedValueOnce(new Error('Network error'));

    render(
      <MobileQuickTradeSheet
        open={true}
        initialSymbol="NVDA"
        tick={null}
        openPositions={[]}
        cashUsd={1000}
        spotFeePct={0.1}
        onClose={vi.fn()}
        onSuccess={vi.fn()}
        onError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText('Hızlı Al / Sat')).toBeInTheDocument();
    });
    expect(screen.queryByTestId('quick-trade-tech-badge')).not.toBeInTheDocument();
  });
});

import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { SpotOrderModal } from '../components/SpotOrderModal';
import { SpotMarketTab } from '../components/SpotMarketTab';
import type { SpotWatchlistResponse, TefasScreenerResponse } from '../types/api';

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
  it('dar ekran filtresiyle varlık türü seçer ve eksik fiyatı gecikmiş gibi göstermez', async () => {
    vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValue({
      ...mockWatchlist, stocks: [{ ...mockWatchlist.stocks[0], price_local: 0, stale: true }],
    });
    render(<SpotMarketTab tick={null} openPositions={[]} cashUsd={1000} spotFeePct={0.1}
      onTradeSuccess={vi.fn()} onTradeError={vi.fn()} />);
    await within(screen.getByRole('table')).findByText('NVDA');
    const category = screen.getByLabelText('Varlık türü');
    expect(within(category).getByText('Kripto')).toBeInTheDocument();
    expect(within(category).getByText('TEFAS Fonları')).toBeInTheDocument();
    fireEvent.change(category, { target: { value: 'US_STOCK' } });
    expect(screen.getByText('Veri yok')).toBeInTheDocument();
    expect(screen.queryByText('Gecikmeli')).not.toBeInTheDocument();
    expect(screen.queryByText('Gram Altın')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'NVDA Al' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'NVDA ayrıntıları' }));
    const drawer = screen.getByTestId('asset-detail-drawer');
    expect(within(drawer).getByText(/Geçerli fiyat alınamadı/)).toBeInTheDocument();
    expect(within(drawer).queryByRole('button', { name: /Al \/ Sat|Tümünü Sat/ })).not.toBeInTheDocument();
  });

  it.each([0, -1, Infinity, NaN])('geçersiz USD fiyatı %s için tahmin veya işlem sunmaz', priceUsd => {
    vi.spyOn(apiClient, 'getTechnicalSummary').mockRejectedValue(new Error('Veri yok'));
    render(<SpotOrderModal target={{
      symbol: 'NVDA', displayName: 'NVIDIA', currency: 'USD', priceLocal: 100,
      priceUsd, marketOpen: true, stale: false, heldQuantity: 1, initialAction: 'BUY', fxRate: 1,
    }} cashUsd={1000} spotFeePct={0.1} onClose={vi.fn()} onSuccess={vi.fn()} onError={vi.fn()} />);
    expect(screen.getByRole('alert')).toHaveTextContent('Geçerli fiyat alınamadı');
    expect(screen.queryByText(/Tahmini Miktar/)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Sanal alım/ })).not.toBeInTheDocument();
  });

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

    expect(screen.queryByText('Binance 7/24: PAXG×USDTTRY')).not.toBeInTheDocument();
    const search = screen.getByRole('searchbox');
    fireEvent.change(search, { target: { value: 'gram altin' } });
    expect(within(table).queryByText('NVDA')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Gram Altın ayrıntıları' }));
    expect(screen.getByText('Binance 7/24: PAXG×USDTTRY')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Kapat' }));
    fireEvent.change(search, { target: { value: '' } });
    expect(screen.getByText('Piyasa kapalı')).toBeInTheDocument();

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
    expect(within(table).getByText('Ak Portföy Yeni Teknolojiler')).toBeInTheDocument();
    expect(within(table).getByText('₺0.8427')).toBeInTheDocument();
    expect(within(table).queryByText('NVDA')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Listeyi düzenle' }));
    fireEvent.change(screen.getByLabelText('Sembol türü'), { target: { value: 'TEFAS' } });
    fireEvent.change(screen.getByLabelText('Yeni sembol ekle'), { target: { value: 'mac' } });
    fireEvent.click(screen.getByRole('button', { name: /\+ Sembol Ekle/i }));

    await waitFor(() => {
      expect(addSpy).toHaveBeenCalledWith('MAC', 'TEFAS');
    });
  });

  it('switches to TEFAS Fon Tarama sub-tab, opens drawer for non-watchlist YAT/EMK funds, and enforces EMK read-only', async () => {
    const screenerRes: TefasScreenerResponse = {
      items: [
        {
          symbol: 'TLY',
          fund_type: 'YAT',
          title: 'TERA PORTFÖY HİSSE FONU',
          category: 'Hisse Senedi Şemsiye Fonu',
          tefas_traded: true,
          risk_level: 7,
          price_try: 6.241,
          prev_price_try: 6.18,
          daily_change_pct: 0.99,
          price_date: '2026-12-10',
          aum_try: 4_120_000_000,
          investor_count: 28_900,
          return_1m_pct: 8.4,
          return_3m_pct: 21.6,
          return_6m_pct: 38.9,
          return_ytd_pct: 64.2,
          return_1y_pct: 94.75,
          return_3y_pct: null,
          return_5y_pct: null,
          in_watchlist: false,
          held_quantity: 0,
          tradable: true,
          updated_at: '2026-12-10T10:15:00Z',
        },
        {
          symbol: 'AHE',
          fund_type: 'EMK',
          title: 'ANADOLU HAYAT EMEKLİLİK ALTIN EYF',
          category: 'Kıymetli Madenler Şemsiye Fonu',
          tefas_traded: true,
          risk_level: 6,
          price_try: 0.542,
          prev_price_try: 0.539,
          daily_change_pct: 0.56,
          price_date: '2026-12-10',
          aum_try: 42_100_000_000,
          investor_count: 412_000,
          return_1m_pct: 3.38,
          return_3m_pct: 11.7,
          return_6m_pct: 24.3,
          return_ytd_pct: 48.6,
          return_1y_pct: 67.2,
          return_3y_pct: 336.4,
          return_5y_pct: 762.8,
          in_watchlist: false,
          held_quantity: 0,
          tradable: false,
          updated_at: '2026-12-10T10:15:00Z',
        },
      ],
      total: 2,
      total_count: 2,
      page: 1,
      page_size: 50,
      total_pages: 1,
      categories: [{ name: 'Hisse Senedi Şemsiye Fonu', count: 1 }],
      type_counts: { YAT: 1, EMK: 1, BYF: 0 },
      counts_by_type: { YAT: 1, EMK: 1, BYF: 0 },
      category_leaders: [],
      updated_at: '2026-12-10T10:15:00Z',
      stale: false,
      refreshing: false,
      meta: {
        updated_at: '2026-12-10T10:15:00Z',
        is_stale: false,
        refreshing: false,
        tefas_traded_count: 2,
        non_tefas_count: 0,
        total_catalog_count: 2,
      },
    };

    vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValue(mockWatchlist);
    vi.spyOn(apiClient, 'getTefasScreener').mockResolvedValue(screenerRes);
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue({
      symbol: 'TLY',
      asset_class: 'TEFAS_FUND',
      pe_ratio: null,
      pb_ratio: null,
      roe_pct: null,
      market_cap_try: null,
      market_cap_usd: null,
      return_1m_pct: 8.4,
      return_3m_pct: 21.6,
      return_1y_pct: 94.75,
      allocation: [{ label: 'Hisse Senedi', pct: 88.5 }],
      kap_disclosures: [],
      source: 'TEFAS',
      updated_at: '2026-12-10T10:15:00Z',
      stale: false,
    });
    vi.spyOn(apiClient, 'getTechnicalSummary').mockResolvedValue({
      symbol: 'TLY',
      timeframe: '1d',
      overall: { signal: 'NEUTRAL', label_tr: 'Nötr', buy: 0, sell: 0, neutral: 0 },
      moving_averages: {
        items: [],
        summary: { signal: 'NEUTRAL', buy: 0, sell: 0, neutral: 0 },
      },
      indicators: {
        items: [],
        summary: { signal: 'NEUTRAL', buy: 0, sell: 0, neutral: 0 },
      },
      pivots: null,
      updated_at: null,
      stale: false,
      insufficient_data: true,
    });
    vi.spyOn(apiClient, 'getAssetHistory').mockResolvedValue({
      symbol: 'TLY',
      range: '1m',
      currency: 'TRY',
      asset_class: 'TEFAS_FUND',
      source: 'TEFAS',
      points: [],
      change_abs: null,
      change_pct: null,
      period_high: null,
      period_low: null,
      last_price: null,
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

    // TEFAS Fon Tarama alt-sekmesine geç
    fireEvent.click(screen.getByRole('tab', { name: /TEFAS Fon Tarama/i }));

    await waitFor(() => {
      expect(screen.getByTestId('tefas-row-TLY')).toBeInTheDocument();
      expect(screen.getByTestId('tefas-row-AHE')).toBeInTheDocument();
    });

    // EMK fonu detay çekmecesinde al/sat devre dışı + BES rozeti görünür
    const emkRow = screen.getByTestId('tefas-row-AHE');
    fireEvent.click(within(emkRow).getByRole('button', { name: /AHE detay/i }));

    await waitFor(() => {
      expect(screen.getByTestId('asset-detail-drawer')).toBeInTheDocument();
      expect(screen.getByTestId('drawer-emk-readonly')).toBeInTheDocument();
      expect(screen.getByText(/BES • Yalnızca İnceleme/i)).toBeInTheDocument();
    });

    // Drawer'ı kapat
    fireEvent.click(screen.getByRole('button', { name: 'Kapat' }));

    // İzleme listesi dışı YAT fonu (TLY) detay çekmecesinden SpotOrderModal açılır
    const tlyRow = screen.getByTestId('tefas-row-TLY');
    fireEvent.click(within(tlyRow).getByRole('button', { name: /TLY detay/i }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Bu Varlıkla Al \/ Sat Yap/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Bu Varlıkla Al \/ Sat Yap/i }));

    await waitFor(() => {
      expect(screen.getByText(/Sanal işlem · TLY/i)).toBeInTheDocument();
    });
  });

  it('displays participation badge with indices on eligible BIST/TEFAS items and filters with Sadece Katılım toggle', async () => {
    const withParticipation: SpotWatchlistResponse = {
      ...mockWatchlist,
      stocks: [
        {
          symbol: 'BIMAS.IS',
          market: 'BIST',
          asset_type: 'BIST_STOCK',
          display_name: 'BİM Birleşik Mağazalar',
          currency: 'TRY',
          price_local: 542.0,
          price_usd: 15.22,
          change_pct: 1.85,
          sparkline: [530, 536, 542],
          market_open: true,
          stale: false,
          is_participation: true,
          participation_indices: ['XKTUM', 'XK030'],
        },
        {
          symbol: 'THYAO.IS',
          market: 'BIST',
          asset_type: 'BIST_STOCK',
          display_name: 'Türk Hava Yolları',
          currency: 'TRY',
          price_local: 318.5,
          price_usd: 8.95,
          change_pct: 2.18,
          sparkline: [312, 315, 318.5],
          market_open: true,
          stale: false,
          is_participation: false,
          participation_indices: [],
        },
        {
          symbol: 'KZL',
          market: 'TEFAS',
          asset_type: 'TEFAS_FUND',
          display_name: 'Kuveyt Türk Portföy Altın Katılım Fonu',
          currency: 'TRY',
          price_local: 14.89,
          price_usd: 0.418,
          change_pct: 0.64,
          sparkline: [14.7, 14.8, 14.89],
          market_open: true,
          stale: false,
          is_participation: true,
        },
      ],
    };
    vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValue(withParticipation);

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
      expect(within(table).getByText('BIMAS.IS')).toBeInTheDocument();
      expect(within(table).getByText('THYAO.IS')).toBeInTheDocument();
      expect(within(table).getByText('KZL')).toBeInTheDocument();
    });

    // Katılım uygun BIST hissesinde rozet ve endeks title görünür
    const bimasBadge = within(table).getByTestId('spot-participation-badge-BIMAS.IS');
    expect(bimasBadge).toHaveTextContent('Katılım');
    expect(bimasBadge).toHaveAttribute('title', 'Katılım Endeksi Uygun (XKTUM, XK030)');

    // Katılım TEFAS fonunda rozet görünür, katılım dışı THYAO'da görünmez
    expect(within(table).getByTestId('spot-participation-badge-KZL')).toHaveTextContent('Katılım');
    expect(within(table).queryByTestId('spot-participation-badge-THYAO.IS')).not.toBeInTheDocument();

    // "Sadece Katılım" toggle çipi yalnızca katılım uygun varlıkları süzer
    const toggleBtn = screen.getByTestId('spot-participation-toggle');
    expect(toggleBtn).toHaveTextContent('Sadece Katılım (2)');
    fireEvent.click(toggleBtn);

    expect(toggleBtn).toHaveAttribute('aria-pressed', 'true');
    expect(within(table).getByText('BIMAS.IS')).toBeInTheDocument();
    expect(within(table).getByText('KZL')).toBeInTheDocument();
    expect(within(table).queryByText('THYAO.IS')).not.toBeInTheDocument();

    // BIST filtresi + Sadece Katılım birlikte çalışır
    fireEvent.click(screen.getByRole('button', { name: /BIST \(2\)/i }));
    expect(within(table).getByText('BIMAS.IS')).toBeInTheDocument();
    expect(within(table).queryByText('KZL')).not.toBeInTheDocument();
    expect(within(table).queryByText('THYAO.IS')).not.toBeInTheDocument();

    // Toggle kapatılınca THYAO.IS geri gelir
    fireEvent.click(toggleBtn);
    expect(within(table).getByText('BIMAS.IS')).toBeInTheDocument();
    expect(within(table).getByText('THYAO.IS')).toBeInTheDocument();
  });
});

afterEach(() => {
  vi.restoreAllMocks();
});

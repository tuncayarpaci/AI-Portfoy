import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient, ApiError } from '../api/client';
import { AssetDetailDrawer } from '../components/AssetDetailDrawer';
import { TefasHoldingsBreakdown } from '../components/TefasHoldingsBreakdown';
import type {
  AssetFundamentalsResponse,
  AssetHistoryResponse,
  PositionItem,
  TechnicalSummaryResponse,
} from '../types/api';

const mockEmptyTechnical: TechnicalSummaryResponse = {
  symbol: 'THYAO.IS',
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
  timeframe_badges: { '15m': null, '1h': null, '1d': null, '1w': null },
  updated_at: null,
  stale: false,
  insufficient_data: true,
};

const mockStrongBuyTechnical1d: TechnicalSummaryResponse = {
  symbol: 'THYAO.IS',
  timeframe: '1d',
  overall: { signal: 'STRONG_BUY', label_tr: 'Güçlü Al', buy: 10, sell: 1, neutral: 1 },
  moving_averages: {
    items: [],
    summary: { signal: 'STRONG_BUY', buy: 8, sell: 0, neutral: 0 },
  },
  indicators: {
    items: [
      { name: 'RSI(14)', value: 62.4, signal: 'BUY' },
      { name: 'MACD(12,26)', value: 4.15, signal: 'BUY' },
      { name: 'STOCH(14,3)', value: 74.2, signal: 'NEUTRAL' },
    ],
    summary: { signal: 'BUY', buy: 2, sell: 1, neutral: 1 },
  },
  pivots: {
    s2: 302.1,
    s1: 310.4,
    pivot: 316.2,
    r1: 324.5,
    r2: 330.8,
  },
  timeframe_badges: { '15m': 'BUY', '1h': 'STRONG_BUY', '1d': 'STRONG_BUY', '1w': 'BUY' },
  updated_at: '2026-12-08T10:00:00Z',
  stale: false,
  insufficient_data: false,
};

const mockWeeklyTechnical1w: TechnicalSummaryResponse = {
  ...mockStrongBuyTechnical1d,
  timeframe: '1w',
  overall: { signal: 'BUY', label_tr: 'Al', buy: 7, sell: 3, neutral: 2 },
  pivots: {
    s2: 280.0,
    s1: 295.0,
    pivot: 312.0,
    r1: 332.0,
    r2: 350.0,
  },
};

const mockBistResponse: AssetFundamentalsResponse = {
  symbol: 'THYAO.IS',
  asset_class: 'BIST_STOCK',
  pe_ratio: 6.42,
  pb_ratio: 1.18,
  roe_pct: 24.5,
  market_cap_try: 438_500_000_000,
  market_cap_usd: null,
  return_1m_pct: null,
  return_3m_pct: null,
  return_1y_pct: null,
  allocation: [],
  kap_disclosures: [
    {
      title: 'Yeni uçak siparişi hakkında özel durum açıklaması',
      published_at: '2026-12-08T09:15:00Z',
      url: 'https://www.kap.org.tr/tr/Bildirim/123456',
    },
    {
      title: 'Güvensiz bağlantılı bildirim düz metin olmalı',
      published_at: '2026-12-07T14:00:00Z',
      url: 'javascript:alert(1)',
    },
  ],
  source: 'ISYATIRIM',
  updated_at: '2026-12-08T10:00:00Z',
  stale: true,
};

const mockTefasResponse: AssetFundamentalsResponse = {
  symbol: 'AFT',
  asset_class: 'TEFAS_FUND',
  pe_ratio: null,
  pb_ratio: null,
  roe_pct: null,
  market_cap_try: null,
  market_cap_usd: null,
  return_1m_pct: 6.45,
  return_3m_pct: 14.8,
  return_1y_pct: 52.3,
  allocation: [
    { label: 'Yabancı Hisse Senedi', pct: 78.4 },
    { label: 'Ters Repo', pct: 12.6 },
    { label: 'Mevduat (TL)', pct: 9.0 },
  ],
  kap_disclosures: [],
  source: 'TEFAS',
  updated_at: '2026-12-08T08:00:00Z',
  stale: false,
};

const mockCryptoResponse: AssetFundamentalsResponse = {
  symbol: 'BTCUSDT',
  asset_class: 'CRYPTO_SPOT',
  pe_ratio: null,
  pb_ratio: null,
  roe_pct: null,
  market_cap_try: null,
  market_cap_usd: null,
  return_1m_pct: null,
  return_3m_pct: null,
  return_1y_pct: null,
  allocation: [],
  kap_disclosures: [],
  source: null,
  updated_at: null,
  stale: false,
};

const mockHistory1m: AssetHistoryResponse = {
  symbol: 'THYAO.IS',
  range: '1m',
  currency: 'TRY',
  asset_class: 'BIST_STOCK',
  source: 'YAHOO',
  points: [
    { time: 1730419200, value: 300.0 },
    { time: 1731628800, value: 310.5 },
    { time: 1732924800, value: 318.5 },
  ],
  change_abs: 18.5,
  change_pct: 6.17,
  period_high: 322.0,
  period_low: 295.0,
  last_price: 318.5,
  note: null,
};

const mockHistory1y: AssetHistoryResponse = {
  ...mockHistory1m,
  range: '1y',
  points: [
    { time: 1701388800, value: 330.0 },
    { time: 1732924800, value: 318.5 },
  ],
  change_abs: -11.5,
  change_pct: -3.48,
  period_high: 345.0,
  period_low: 260.0,
  last_price: 318.5,
  note: 'Yahoo Finance günlük kapanış serisi',
};

describe('AssetDetailDrawer', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(apiClient, 'getTechnicalSummary').mockResolvedValue(mockEmptyTechnical);
    vi.spyOn(apiClient, 'getAssetHistory').mockResolvedValue(mockHistory1m);
  });

  it('renders BIST ratios, KAP disclosures with safe links, stale badge and triggers trade CTA', async () => {
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue(mockBistResponse);
    const onClose = vi.fn();
    const onOpenTrade = vi.fn();

    render(
      <AssetDetailDrawer
        asset={{
          symbol: 'THYAO.IS',
          displayName: 'Türk Hava Yolları',
          assetType: 'BIST_STOCK',
          currency: 'TRY',
          priceLocal: 318.5,
          priceUsd: 8.95,
          changePct: 2.18,
          sparkline: [310, 315, 318.5],
        }}
        onClose={onClose}
        onOpenTrade={onOpenTrade}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText('6.42')).toBeInTheDocument();
    });

    expect(screen.getByText('1.18')).toBeInTheDocument();
    expect(screen.getByText('24.5%')).toBeInTheDocument();
    expect(screen.getByText('₺438.5 Mr')).toBeInTheDocument();
    expect(screen.getByTestId('stale-badge')).toHaveTextContent('Önbellek verisi');

    // Güvenli https:// KAP linki target="_blank" ve rel="noopener noreferrer" taşımalı
    const kapLink = screen.getByRole('link', {
      name: /Yeni uçak siparişi hakkında özel durum açıklaması/i,
    });
    expect(kapLink).toHaveAttribute('href', 'https://www.kap.org.tr/tr/Bildirim/123456');
    expect(kapLink).toHaveAttribute('target', '_blank');
    expect(kapLink).toHaveAttribute('rel', 'noopener noreferrer');

    // javascript: URL link olarak render edilmemeli, düz metin olmalı
    expect(
      screen.queryByRole('link', { name: /Güvensiz bağlantılı bildirim/i }),
    ).not.toBeInTheDocument();
    expect(screen.getByText('Güvensiz bağlantılı bildirim düz metin olmalı')).toBeInTheDocument();

    // Alt CTA testi
    fireEvent.click(screen.getByRole('button', { name: 'Bu Varlıkla Al / Sat Yap' }));
    expect(onOpenTrade).toHaveBeenCalledWith('THYAO.IS');
  });

  it('renders TEFAS period returns (1A/3A/1Y) and portfolio allocation bars', async () => {
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue(mockTefasResponse);

    render(
      <AssetDetailDrawer
        asset={{
          symbol: 'AFT',
          displayName: 'Ak Portföy Yeni Teknolojiler',
          assetType: 'TEFAS_FUND',
          currency: 'TRY',
          priceLocal: 0.8427,
          priceUsd: 0.0237,
          changePct: 1.35,
        }}
        onClose={vi.fn()}
        onOpenTrade={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText('+6.45%')).toBeInTheDocument();
    });

    expect(screen.getByText('+14.80%')).toBeInTheDocument();
    expect(screen.getByText('+52.30%')).toBeInTheDocument();
    expect(screen.getByText('Yabancı Hisse Senedi')).toBeInTheDocument();
    expect(screen.getByText('78.4%')).toBeInTheDocument();
    expect(screen.getByText('Ters Repo')).toBeInTheDocument();
    expect(screen.getByText('12.6%')).toBeInTheDocument();
  });

  it('shows error alert with retry button and recovers when retried', async () => {
    const spy = vi
      .spyOn(apiClient, 'getAssetFundamentals')
      .mockRejectedValueOnce(new ApiError('Sunucu geçici olarak yanıt vermedi', 503))
      .mockResolvedValueOnce(mockBistResponse);

    render(
      <AssetDetailDrawer
        asset={{
          symbol: 'THYAO.IS',
          displayName: 'Türk Hava Yolları',
          assetType: 'BIST_STOCK',
        }}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Sunucu geçici olarak yanıt vermedi');
    });

    fireEvent.click(screen.getByRole('button', { name: 'Tekrar Dene' }));

    await waitFor(() => {
      expect(screen.getByText('6.42')).toBeInTheDocument();
    });
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it('renders graceful unsupported message for crypto assets and closes on Escape', async () => {
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue(mockCryptoResponse);
    const onClose = vi.fn();

    render(
      <AssetDetailDrawer
        asset={{
          symbol: 'BTCUSDT',
          displayName: 'Bitcoin / USDT',
          assetType: 'CRYPTO_SPOT',
          currency: 'USD',
          priceUsd: 98500,
          changePct: 1.9,
        }}
        onClose={onClose}
        onOpenTrade={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('asset-detail-unsupported')).toHaveTextContent(
        'Bu varlık sınıfı için temel bilanço/KAP verisi uygulanmaz.',
      );
    });

    expect(screen.getByText('$98,500.00')).toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('renders day/52W range bars, analyst target card, and switches technical summary 1G -> 1H', async () => {
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue({
      ...mockBistResponse,
      day_low: 312.0,
      day_high: 322.0,
      week_52_low: 240.0,
      week_52_high: 340.0,
      target_mean_price: 425.0,
      target_upside_pct: 33.4,
      analyst_consensus: 'STRONG_BUY',
      analyst_count: 14,
    });
    const techSpy = vi
      .spyOn(apiClient, 'getTechnicalSummary')
      .mockImplementation(async (_sym, tf) =>
        tf === '1w' ? mockWeeklyTechnical1w : mockStrongBuyTechnical1d,
      );

    render(
      <AssetDetailDrawer
        asset={{
          symbol: 'THYAO.IS',
          displayName: 'Türk Hava Yolları',
          assetType: 'BIST_STOCK',
          currency: 'TRY',
          priceLocal: 318.5,
          priceUsd: 8.95,
          changePct: 2.18,
        }}
        onClose={vi.fn()}
        onOpenTrade={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('week52-range-bar')).toBeInTheDocument();
    });

    // Gün içi & 52H aralık çubukları
    expect(screen.getByTestId('day-range-bar')).toHaveTextContent('₺312.00');
    expect(screen.getByTestId('week52-range-bar')).toHaveTextContent('₺240.00');
    expect(screen.getByTestId('week52-range-bar')).toHaveTextContent('₺340.00');

    // Analist hedef fiyatı ve konsensüs kartı
    const analystCard = screen.getByTestId('analyst-card');
    expect(analystCard).toHaveTextContent('₺425.00');
    expect(analystCard).toHaveTextContent('+33.4%');
    expect(analystCard).toHaveTextContent('Güçlü Al');
    expect(analystCard).toHaveTextContent('14 analist');

    // Teknik özet (1G): Güçlü Al, RSI, Pivotlar
    expect(screen.getByTestId('tech-overall-badge')).toHaveTextContent('Güçlü Al');
    expect(screen.getByText('RSI(14)')).toBeInTheDocument();
    expect(screen.getByText('62.40')).toBeInTheDocument();
    const pivots = screen.getByTestId('tech-pivot-grid');
    expect(pivots).toHaveTextContent('302.10');
    expect(pivots).toHaveTextContent('316.20');
    expect(pivots).toHaveTextContent('330.80');
    expect(techSpy).toHaveBeenCalledWith('THYAO.IS', '1d');

    // 1G -> 1H geçişi
    fireEvent.click(screen.getByRole('tab', { name: '1H' }));
    await waitFor(() => {
      expect(techSpy).toHaveBeenCalledWith('THYAO.IS', '1w');
      expect(screen.getByTestId('tech-overall-badge')).toHaveTextContent('Al');
    });
    expect(screen.getByTestId('tech-pivot-grid')).toHaveTextContent('312.00');
  });

  it('loads 1A price history chart by default and switches range to 1Y via getAssetHistory', async () => {
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue(mockBistResponse);
    const historySpy = vi
      .spyOn(apiClient, 'getAssetHistory')
      .mockImplementation(async (_sym, range = '1m') =>
        range === '1y' ? mockHistory1y : mockHistory1m,
      );

    render(
      <AssetDetailDrawer
        asset={{
          symbol: 'THYAO.IS',
          displayName: 'Türk Hava Yolları',
          assetType: 'BIST_STOCK',
          currency: 'TRY',
          priceLocal: 318.5,
          priceUsd: 8.95,
          changePct: 2.18,
        }}
        onClose={vi.fn()}
      />,
    );

    const chartSection = screen.getByTestId('asset-price-chart');
    await waitFor(() => {
      expect(historySpy).toHaveBeenCalledWith('THYAO.IS', '1m');
      expect(within(chartSection).getByTestId('asset-chart-return')).toHaveTextContent('+%6,17');
    });

    expect(within(chartSection).getByTestId('asset-chart-return')).toHaveClass('pos');
    expect(within(chartSection).getByTestId('asset-chart-summary')).toHaveTextContent('₺295.00');
    expect(within(chartSection).getByTestId('asset-chart-summary')).toHaveTextContent('₺322.00');

    // 1Y butonuna tıkla
    const rangeGroup = within(chartSection).getByRole('group', {
      name: 'Fiyat grafiği zaman aralığı',
    });
    fireEvent.click(within(rangeGroup).getByRole('button', { name: '1Y' }));

    await waitFor(() => {
      expect(historySpy).toHaveBeenCalledWith('THYAO.IS', '1y');
      expect(within(chartSection).getByTestId('asset-chart-return')).toHaveTextContent('-%3,48');
    });
    expect(within(chartSection).getByTestId('asset-chart-return')).toHaveClass('neg');
    expect(within(chartSection).getByTestId('asset-price-chart-note')).toHaveTextContent(
      'Yahoo Finance günlük kapanış serisi',
    );
  });

  it('formats EUR currency symbol in AssetPriceChart period low/high summary', async () => {
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue({
      ...mockCryptoResponse,
      symbol: 'ASML.AS',
      asset_class: 'WORLD_STOCK',
    });
    vi.spyOn(apiClient, 'getAssetHistory').mockResolvedValue({
      symbol: 'ASML.AS',
      range: '1m',
      currency: 'EUR',
      asset_class: 'WORLD_STOCK',
      source: 'YAHOO',
      points: [
        { time: 1730419200, value: 680.0 },
        { time: 1732924800, value: 715.5 },
      ],
      change_abs: 35.5,
      change_pct: 5.22,
      period_high: 720.0,
      period_low: 675.25,
      last_price: 715.5,
      note: null,
    });

    render(
      <AssetDetailDrawer
        asset={{
          symbol: 'ASML.AS',
          displayName: 'ASML Holding',
          assetType: 'WORLD_STOCK',
        }}
        onClose={vi.fn()}
      />,
    );

    const chartSection = screen.getByTestId('asset-price-chart');
    await waitFor(() => {
      expect(within(chartSection).getByTestId('asset-chart-summary')).toHaveTextContent('€675.25');
    });
    expect(within(chartSection).getByTestId('asset-chart-summary')).toHaveTextContent('€720.00');
  });

  it('shows "Tümünü Sat" button only when heldQuantity > 0 and invokes onSellAll with symbol', async () => {
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue(mockBistResponse);
    const onSellAll = vi.fn();

    const { rerender } = render(
      <AssetDetailDrawer
        asset={{ symbol: 'THYAO.IS', assetType: 'BIST_STOCK' }}
        heldQuantity={12.5}
        onClose={vi.fn()}
        onOpenTrade={vi.fn()}
        onSellAll={onSellAll}
      />,
    );

    const sellAllBtn = await screen.findByRole('button', { name: 'Tümünü Sat' });
    fireEvent.click(sellAllBtn);
    expect(onSellAll).toHaveBeenCalledTimes(1);
    expect(onSellAll).toHaveBeenCalledWith('THYAO.IS');

    rerender(
      <AssetDetailDrawer
        asset={{ symbol: 'THYAO.IS', assetType: 'BIST_STOCK' }}
        heldQuantity={0}
        onClose={vi.fn()}
        onOpenTrade={vi.fn()}
        onSellAll={onSellAll}
      />,
    );

    expect(screen.queryByRole('button', { name: 'Tümünü Sat' })).not.toBeInTheDocument();
  });

  it('renders TEFAS fund overview, stacked composition bar, AUM instrument amounts, and user holding share', async () => {
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue({
      ...mockTefasResponse,
      aum_try: 10_000_000_000, // 10.0 Mr TL
      investor_count: 128_450,
      risk_level: 6,
      category: 'Hisse Senedi Şemsiye Fonu',
      allocation_date: '2026-12-29',
      return_6m_pct: 28.15,
      return_ytd_pct: 44.2,
      return_3y_pct: 210.5,
    });

    render(
      <AssetDetailDrawer
        asset={{
          symbol: 'AFT',
          displayName: 'Ak Portföy Yeni Teknolojiler',
          assetType: 'TEFAS_FUND',
          currency: 'TRY',
          priceLocal: 2.0,
          priceUsd: 0.056,
          changePct: 1.35,
        }}
        heldQuantity={5000} // 5000 * 2.0 = 10,000 TL
        onClose={vi.fn()}
        onOpenTrade={vi.fn()}
      />,
    );

    const overview = await screen.findByTestId('tefas-fund-overview');
    expect(overview).toHaveTextContent('₺10.0 Mr');
    expect(overview).toHaveTextContent('128.450 kişi');
    expect(overview).toHaveTextContent('6 / 7');
    expect(overview).toHaveTextContent('Hisse Senedi Şemsiye Fonu');

    expect(screen.getByText('2026-12-29')).toBeInTheDocument();
    expect(screen.getByText('3 kalem')).toBeInTheDocument();
    expect(screen.getByTestId('tefas-stacked-bar')).toBeInTheDocument();

    // Kullanıcının toplam pozisyon notu: 5000 * 2.0 = ₺10,000.00
    const holdingNote = screen.getByTestId('tefas-user-holding-note');
    expect(holdingNote).toHaveTextContent('₺10,000.00');
    expect(holdingNote).toHaveTextContent('5.000 pay');

    // Fon içi TL tutarları (10 Mr * 78.4% = 7.8 Mr, 12.6% = 1.3 Mr, 9.0% = 900.0 Mn)
    expect(screen.getByText('₺7.8 Mr')).toBeInTheDocument();
    expect(screen.getByText('₺1.3 Mr')).toBeInTheDocument();
    expect(screen.getByText('₺900.0 Mn')).toBeInTheDocument();

    // Kullanıcının her yatırım aracındaki payı (10,000 * 78.4% = 7,840.00, 12.6% = 1,260.00, 9% = 900.00)
    expect(screen.getByText('Senin payın: ₺7,840.00')).toBeInTheDocument();
    expect(screen.getByText('Senin payın: ₺1,260.00')).toBeInTheDocument();
    expect(screen.getByText('Senin payın: ₺900.00')).toBeInTheDocument();

    // Ek dönem getirileri (6A, YBB, 3Y)
    expect(screen.getByText('+28.15%')).toBeInTheDocument();
    expect(screen.getByText('+44.20%')).toBeInTheDocument();
    expect(screen.getByText('+210.50%')).toBeInTheDocument();
  });
});

describe('TefasHoldingsBreakdown', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('returns null when user has no open TEFAS_FUND positions', () => {
    const spy = vi.spyOn(apiClient, 'getAssetFundamentals');
    const nonTefasPos: PositionItem = {
      id: 1,
      asset_type: 'BIST_STOCK',
      symbol: 'THYAO.IS',
      side: 'LONG',
      currency: 'TRY',
      quantity: 10,
      entry_price: 300,
      mark_price: 320,
      cost_basis_usd: 85,
      status: 'OPEN',
      opened_at: '2026-12-01T10:00:00Z',
    };

    const { container } = render(
      <TefasHoldingsBreakdown
        positions={[nonTefasPos]}
        usdTryRate={35.5}
        onInspectFund={vi.fn()}
      />,
    );

    expect(container).toBeEmptyDOMElement();
    expect(spy).not.toHaveBeenCalled();
  });

  it('aggregates combined instrument amounts across multiple TEFAS funds and triggers onInspectFund', async () => {
    const aftPos: PositionItem = {
      id: 10,
      asset_type: 'TEFAS_FUND',
      symbol: 'AFT',
      side: 'LONG',
      currency: 'TRY',
      quantity: 10_000,
      entry_price: 1.8,
      mark_price: 2.0, // 20,000 TL
      cost_basis_usd: 500,
      status: 'OPEN',
      opened_at: '2026-12-01T10:00:00Z',
    };
    const macPos: PositionItem = {
      id: 11,
      asset_type: 'TEFAS_FUND',
      symbol: 'MAC',
      side: 'LONG',
      currency: 'TRY',
      quantity: 2_000,
      entry_price: 4.5,
      mark_price: 5.0, // 10,000 TL
      cost_basis_usd: 260,
      status: 'OPEN',
      opened_at: '2026-12-02T10:00:00Z',
    };

    vi.spyOn(apiClient, 'getAssetFundamentals').mockImplementation(async (symbol: string) => {
      if (symbol === 'AFT') {
        return {
          ...mockTefasResponse,
          symbol: 'AFT',
          allocation: [
            { label: 'Yabancı Hisse Senedi', pct: 80 }, // 16,000 TL
            { label: 'Ters Repo', pct: 20 }, // 4,000 TL
          ],
        };
      }
      return {
        ...mockTefasResponse,
        symbol: 'MAC',
        allocation: [
          { label: 'Hisse Senedi', pct: 90 }, // 9,000 TL
          { label: 'Ters Repo', pct: 10 }, // 1,000 TL
        ],
      };
    });

    const onInspectFund = vi.fn();

    render(
      <TefasHoldingsBreakdown
        positions={[aftPos, macPos]}
        usdTryRate={35.5}
        onInspectFund={onInspectFund}
      />,
    );

    const panel = screen.getByTestId('portfolio-tefas-breakdown');
    expect(panel).toHaveTextContent('₺30,000');
    expect(panel).toHaveTextContent('2 fon');

    await waitFor(() => {
      expect(screen.getByTestId('portfolio-tefas-stacked-bar')).toBeInTheDocument();
    });

    // Birleşik dağılım:
    // Yabancı Hisse Senedi: 16,000 TL (53.3%)
    // Hisse Senedi: 9,000 TL (30.0%)
    // Ters Repo: 4,000 + 1,000 = 5,000 TL (16.7%)
    expect(within(panel).getByText('Yabancı Hisse Senedi')).toBeInTheDocument();
    expect(within(panel).getByText('₺16,000')).toBeInTheDocument();
    expect(within(panel).getByText('53.3%')).toBeInTheDocument();

    expect(within(panel).getByText('Hisse Senedi')).toBeInTheDocument();
    expect(within(panel).getByText('₺9,000')).toBeInTheDocument();
    expect(within(panel).getByText('30.0%')).toBeInTheDocument();

    expect(within(panel).getByText('Ters Repo')).toBeInTheDocument();
    expect(within(panel).getByText('₺5,000')).toBeInTheDocument();
    expect(within(panel).getByText('16.7%')).toBeInTheDocument();

    // Fon bazlı özet satırları ve İçerik & Detay aksiyonu
    const macRow = screen.getByTestId('portfolio-tefas-fund-MAC');
    expect(macRow).toHaveTextContent('Hisse Senedi %90.0 · Ters Repo %10.0');
    fireEvent.click(within(macRow).getByRole('button', { name: /MAC İçerik & Detay/i }));
    expect(onInspectFund).toHaveBeenCalledTimes(1);
    expect(onInspectFund).toHaveBeenCalledWith(macPos);
  });
});

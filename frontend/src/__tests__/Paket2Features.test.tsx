import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { AlertsDrawer } from '../components/AlertsDrawer';
import { AssetDetailDrawer } from '../components/AssetDetailDrawer';
import { DiscoverPanel } from '../components/DiscoverPanel';
import { EconomicCalendarCard } from '../components/EconomicCalendarCard';
import type {
  AlertsListResponse,
  DiscoverResponse,
  DiscoverStrategyCard,
  EconomicCalendarResponse,
  PriceAlertItem,
} from '../types/api';

const mockStrategies: DiscoverStrategyCard[] = [
  {
    id: 'tefas_top',
    title_tr: 'TEFAS Yıldızları',
    subtitle_tr: '1Y/3A getirisi önde gelen popüler TEFAS fonları',
    risk_level: 'Düşük',
    count: 8,
  },
  {
    id: 'bist_value',
    title_tr: 'BIST Değer Adayları',
    subtitle_tr: 'Düşük F/K ve yüksek özsermaye kârlılıklı BIST hisseleri',
    risk_level: 'Orta',
    count: 12,
  },
  {
    id: 'momentum',
    title_tr: 'Yüksek Momentum',
    subtitle_tr: 'Günlük ve 1A pozitif ivmesi güçlü yükselen varlıklar',
    risk_level: 'Yüksek',
    count: 5,
  },
  {
    id: 'near_52w_low',
    title_tr: '52 Hafta Dip Fırsatı',
    subtitle_tr: '52 haftalık fiyat aralığının alt %35 bandındaki varlıklar',
    risk_level: 'Orta',
    count: 4,
  },
];

const mockTefasDiscover: DiscoverResponse = {
  category: 'tefas_top',
  count: 1,
  cached: false,
  updated_at: '2026-12-08T10:00:00Z',
  strategies: mockStrategies,
  items: [
    {
      symbol: 'AFT',
      display_name: 'Ak Portföy Yeni Teknolojiler',
      market: 'TEFAS',
      market_hint: 'TEFAS',
      currency: 'TRY',
      price_local: 0.8427,
      change_pct: 1.35,
      pe_ratio: null,
      pb_ratio: null,
      roe_pct: null,
      return_1m_pct: 6.4,
      return_3m_pct: 14.8,
      return_1y_pct: 52.3,
      in_watchlist: false,
      reason_tr: 'Yıllık %52.3 getiri ile teknoloji fonlarında öne çıkıyor.',
    },
  ],
};

const mockMomentumDiscover: DiscoverResponse = {
  category: 'momentum',
  count: 1,
  cached: false,
  updated_at: '2026-12-08T10:05:00Z',
  strategies: mockStrategies,
  items: [
    {
      symbol: 'NVDA',
      display_name: 'NVIDIA Corp.',
      market: 'US',
      market_hint: 'US',
      currency: 'USD',
      price_local: 148.2,
      change_pct: 4.5,
      pe_ratio: 42.1,
      pb_ratio: 28.4,
      roe_pct: 85.0,
      return_1m_pct: 18.2,
      return_3m_pct: null,
      return_1y_pct: null,
      in_watchlist: false,
      reason_tr: 'Günlük +%4.50 yükseliş ve güçlü pozitif momentum.',
    },
  ],
};

const mockTriggeredAlert: PriceAlertItem = {
  id: 101,
  symbol: 'THYAO.IS',
  condition: 'PRICE_ABOVE',
  target_value: 310,
  status: 'TRIGGERED',
  triggered_at: '2026-12-08T12:00:00Z',
  triggered_price: 318.5,
  note: 'Direnç kırıldı',
  created_at: '2026-12-08T09:00:00Z',
};

const mockActiveAlert: PriceAlertItem = {
  id: 102,
  symbol: 'NVDA',
  condition: 'TECH_STRONG_BUY',
  target_value: null,
  status: 'ACTIVE',
  triggered_at: null,
  triggered_price: null,
  note: 'Günlük teknik onay',
  created_at: '2026-12-08T10:00:00Z',
};

const mockAlertsList: AlertsListResponse = {
  alerts: [mockTriggeredAlert, mockActiveAlert],
  active_count: 1,
  triggered_count: 1,
};

const mockCalendarAll: EconomicCalendarResponse = {
  scope: 'all',
  count: 2,
  updated_at: '2026-12-08T10:00:00Z',
  events: [
    {
      id: 'us-fomc-2026-12-16',
      date: '2026-12-16',
      time_tr: '21:00',
      country: 'US',
      currency: 'USD',
      title_tr: 'Fed FOMC Faiz Kararı',
      importance: 3,
      actual: null,
      forecast: '%4.25',
      previous: '%4.50',
      status: 'UPCOMING',
      impact_hint_tr: 'Fed faiz kararı Altın ve Bitcoin üzerinde yüksek oynaklık üretir.',
    },
    {
      id: 'tr-tufe-2026-12-03',
      date: '2026-12-03',
      time_tr: '10:00',
      country: 'TR',
      currency: 'TRY',
      title_tr: 'TÜİK Yıllık TÜFE (Enflasyon)',
      importance: 3,
      actual: '%47.09 Yıllık',
      forecast: null,
      previous: null,
      status: 'RELEASED',
      impact_hint_tr: 'Beklenti üzeri enflasyon BIST ve TL faiz beklentilerinde oynaklık yaratabilir.',
    },
  ],
};

const mockCalendarTr: EconomicCalendarResponse = {
  scope: 'TR',
  count: 1,
  updated_at: '2026-12-08T10:00:00Z',
  events: [mockCalendarAll.events[1]],
};

describe('Paket 2 Features — Strateji Kartları, Alarmlar & Ekonomik Takvim', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders 4 strategy cards in DiscoverPanel and fetches momentum category on click', async () => {
    const discoverSpy = vi
      .spyOn(apiClient, 'getDiscoverList')
      .mockImplementation(async (cat) =>
        cat === 'momentum' ? mockMomentumDiscover : mockTefasDiscover,
      );

    render(<DiscoverPanel defaultOpen />);

    const grid = await screen.findByTestId('strategy-cards-grid');
    expect(within(grid).getByText('TEFAS Yıldızları')).toBeInTheDocument();
    expect(within(grid).getByText('BIST Değer Adayları')).toBeInTheDocument();
    expect(within(grid).getByText('Yüksek Momentum')).toBeInTheDocument();
    expect(within(grid).getByText('52 Hafta Dip Fırsatı')).toBeInTheDocument();
    expect(within(grid).getByText('Yüksek')).toBeInTheDocument();
    expect(within(grid).getByText('5 varlık')).toBeInTheDocument();

    fireEvent.click(screen.getByTestId('strategy-card-momentum'));

    await waitFor(() => {
      expect(discoverSpy).toHaveBeenCalledWith('momentum');
    });

    expect(await screen.findByText('NVDA')).toBeInTheDocument();
  });

  it('creates price alert, acknowledges triggered alert and deletes active alert in AlertsDrawer', async () => {
    vi.spyOn(apiClient, 'getAlerts').mockResolvedValue(mockAlertsList);
    const createSpy = vi.spyOn(apiClient, 'createAlert').mockResolvedValue({
      id: 103,
      symbol: 'BTCUSDT',
      condition: 'PRICE_ABOVE',
      target_value: 105000,
      status: 'ACTIVE',
      triggered_at: null,
      triggered_price: null,
      note: 'Yeni zirve',
      created_at: '2026-12-08T13:00:00Z',
    });
    const ackSpy = vi.spyOn(apiClient, 'acknowledgeAlert').mockResolvedValue({
      ...mockTriggeredAlert,
      status: 'ACKNOWLEDGED',
    });
    const deleteSpy = vi.spyOn(apiClient, 'deleteAlert').mockResolvedValue({
      deleted: true,
      id: 102,
    });
    const onAlertsChanged = vi.fn();

    render(
      <AlertsDrawer
        open={true}
        initialSymbol="BTCUSDT"
        onClose={vi.fn()}
        onAlertsChanged={onAlertsChanged}
      />,
    );

    // Mevcut tetiklenen ve aktif alarmlar render edilmeli
    const triggeredRow = await screen.findByTestId('alert-item-101');
    expect(within(triggeredRow).getByText('THYAO.IS')).toBeInTheDocument();
    expect(screen.getByTestId('alert-item-102')).toBeInTheDocument();

    // Yeni fiyat alarmı oluştur
    const targetInput = screen.getByLabelText('Hedef Fiyat');
    const noteInput = screen.getByLabelText('Not (isteğe bağlı)');
    fireEvent.change(targetInput, { target: { value: '105000' } });
    fireEvent.change(noteInput, { target: { value: 'Yeni zirve' } });
    fireEvent.click(screen.getByRole('button', { name: 'Alarm Kur' }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith({
        symbol: 'BTCUSDT',
        condition: 'PRICE_ABOVE',
        target_value: 105000,
        note: 'Yeni zirve',
      });
    });

    // Tetiklenen alarmda ✓ Okundu
    fireEvent.click(within(triggeredRow).getByRole('button', { name: '✓ Okundu' }));
    await waitFor(() => {
      expect(ackSpy).toHaveBeenCalledWith(101);
    });

    // Aktif alarmda Sil
    const activeRow = screen.getByTestId('alert-item-102');
    fireEvent.click(within(activeRow).getByRole('button', { name: 'Sil' }));
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith(102);
    });
  });

  it('does not refetch alerts when parent rerenders with a new inline onAlertsChanged callback', async () => {
    const getAlertsSpy = vi.spyOn(apiClient, 'getAlerts').mockResolvedValue(mockAlertsList);

    const { rerender } = render(
      <AlertsDrawer
        open={true}
        initialSymbol="BTCUSDT"
        onClose={() => {}}
        onAlertsChanged={() => {}}
      />,
    );

    await screen.findByTestId('alert-item-101');
    expect(getAlertsSpy).toHaveBeenCalledTimes(1);

    rerender(
      <AlertsDrawer
        open={true}
        initialSymbol="BTCUSDT"
        onClose={() => {}}
        onAlertsChanged={() => {}}
      />,
    );
    rerender(
      <AlertsDrawer
        open={true}
        initialSymbol="BTCUSDT"
        onClose={() => {}}
        onAlertsChanged={() => {}}
      />,
    );

    expect(getAlertsSpy).toHaveBeenCalledTimes(1);
  });

  it('filters EconomicCalendarCard from Tümü to TR and renders TÜİK Yıllık TÜFE with Açıklanan value', async () => {
    const calSpy = vi
      .spyOn(apiClient, 'getEconomicCalendar')
      .mockImplementation(async (scope) =>
        scope === 'TR' ? mockCalendarTr : mockCalendarAll,
      );

    render(<EconomicCalendarCard />);

    await waitFor(() => {
      expect(calSpy).toHaveBeenCalledWith('all');
    });
    expect(await screen.findByText('Fed FOMC Faiz Kararı')).toBeInTheDocument();

    // TR filtresine geç
    fireEvent.click(screen.getByRole('button', { name: /TR/i }));

    await waitFor(() => {
      expect(calSpy).toHaveBeenCalledWith('TR');
    });

    expect(await screen.findByText('TÜİK Yıllık TÜFE (Enflasyon)')).toBeInTheDocument();
    expect(screen.getByText('Açıklanan')).toBeInTheDocument();
    expect(screen.getByText('%47.09 Yıllık')).toBeInTheDocument();
    expect(screen.queryByText('Fed FOMC Faiz Kararı')).not.toBeInTheDocument();
  });

  it('renders 🔔 Alarm button in AssetDetailDrawer and triggers onCreateAlert with symbol', async () => {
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
    vi.spyOn(apiClient, 'getTechnicalSummary').mockResolvedValue({
      symbol: 'THYAO.IS',
      timeframe: '1d',
      overall: { signal: 'BUY', label_tr: 'Al', buy: 7, sell: 2, neutral: 3 },
      moving_averages: {
        items: [],
        summary: { signal: 'BUY', buy: 5, sell: 1, neutral: 2 },
      },
      indicators: {
        items: [],
        summary: { signal: 'BUY', buy: 2, sell: 1, neutral: 1 },
      },
      pivots: null,
      updated_at: '2026-12-08T10:00:00Z',
      stale: false,
      insufficient_data: false,
    });
    const onCreateAlert = vi.fn();

    render(
      <AssetDetailDrawer
        asset={{ symbol: 'THYAO.IS', displayName: 'Türk Hava Yolları', currency: 'TRY', priceLocal: 318.5 }}
        onClose={vi.fn()}
        onOpenTrade={vi.fn()}
        onCreateAlert={onCreateAlert}
      />,
    );

    const alarmBtn = await screen.findByRole('button', { name: 'THYAO.IS için alarm kur' });
    fireEvent.click(alarmBtn);
    expect(onCreateAlert).toHaveBeenCalledWith('THYAO.IS');
  });
});

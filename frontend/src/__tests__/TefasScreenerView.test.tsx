import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { apiClient, ApiError } from '../api/client';
import { TefasScreenerView } from '../components/TefasScreenerView';
import type { TefasScreenerItem, TefasScreenerResponse } from '../types/api';

const sampleYat: TefasScreenerItem = {
  symbol: 'AFT',
  code: 'AFT',
  fund_type: 'YAT',
  title: 'AK PORTFÖY YENİ TEKNOLOJİLER YABANCI HİSSE SENEDİ FONU',
  category: 'Hisse Senedi Şemsiye Fonu',
  tefas_traded: true,
  risk_level: 7,
  price_try: 0.7842,
  prev_price_try: 0.7732,
  daily_change_pct: 1.42,
  price_date: '2026-12-10',
  aum_try: 14_820_000_000,
  investor_count: 112_400,
  return_1m_pct: 6.85,
  return_3m_pct: 14.2,
  return_6m_pct: 28.4,
  return_ytd_pct: 44.1,
  return_1y_pct: 62.35,
  return_3y_pct: 312.4,
  return_5y_pct: 894.2,
  in_watchlist: false,
  held_quantity: 0,
  tradable: true,
  updated_at: '2026-12-10T10:15:00Z',
};

const sampleByf: TefasScreenerItem = {
  symbol: 'GLDTR',
  code: 'GLDTR',
  fund_type: 'BYF',
  title: 'QNB PORTFÖY ALTIN BORSA YATIRIM FONU',
  category: 'Kıymetli Madenler Şemsiye Fonu',
  tefas_traded: true,
  risk_level: 6,
  price_try: 298.4,
  prev_price_try: 296.26,
  daily_change_pct: 0.72,
  price_date: '2026-12-10',
  aum_try: 22_400_000_000,
  investor_count: 185_000,
  return_1m_pct: 3.6,
  return_3m_pct: 12.15,
  return_6m_pct: 25.1,
  return_ytd_pct: 50.2,
  return_1y_pct: 69.8,
  return_3y_pct: 348.0,
  return_5y_pct: 795.1,
  in_watchlist: true,
  held_quantity: 15,
  tradable: true,
  updated_at: '2026-12-10T10:15:00Z',
};

const sampleEmk: TefasScreenerItem = {
  symbol: 'AHE',
  code: 'AHE',
  fund_type: 'EMK',
  title: 'ANADOLU HAYAT EMEKLİLİK ALTIN EMEKLİLİK YATIRIM FONU',
  category: 'Kıymetli Madenler Şemsiye Fonu',
  tefas_traded: true,
  risk_level: 6,
  price_try: 0.542,
  prev_price_try: 0.5387,
  daily_change_pct: 0.61,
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
};

const sampleResponse: TefasScreenerResponse = {
  items: [sampleYat, sampleByf, sampleEmk],
  total: 120,
  total_count: 120,
  page: 1,
  page_size: 50,
  total_pages: 3,
  categories: [
    { name: 'Hisse Senedi Şemsiye Fonu', count: 342 },
    { name: 'Kıymetli Madenler Şemsiye Fonu', count: 86 },
  ],
  type_counts: { YAT: 1078, EMK: 311, BYF: 38 },
  counts_by_type: { YAT: 1078, EMK: 311, BYF: 38 },
  category_leaders: [
    {
      short_label: 'Hisse Senedi',
      category: 'Hisse Senedi Şemsiye Fonu',
      symbol: 'TLY',
      title: 'TERA PORTFÖY BİRİNCİ HİSSE SENEDİ SERBEST FONU',
      fund_type: 'YAT',
      price_try: 6.241,
      daily_change_pct: -0.92,
      return_1m_pct: 8.4,
      return_1y_pct: 94.75,
      risk_level: 7,
    },
    {
      short_label: 'Kıymetli Madenler',
      category: 'Kıymetli Madenler Şemsiye Fonu',
      symbol: 'KZL',
      title: 'KUVEYT TÜRK PORTFÖY ALTIN KATILIM FONU',
      fund_type: 'YAT',
      price_try: 14.89,
      daily_change_pct: 0.64,
      return_1m_pct: 3.45,
      return_1y_pct: 68.4,
      risk_level: 6,
    },
  ],
  updated_at: '2026-12-10T10:15:00Z',
  stale: false,
  refreshing: false,
  meta: {
    updated_at: '2026-12-10T10:15:00Z',
    is_stale: false,
    refreshing: false,
    tefas_traded_count: 1427,
    non_tefas_count: 1053,
    total_catalog_count: 2480,
  },
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe('TefasScreenerView', () => {
  it('loads default YAT screener, renders leaders, and handles YAT/BYF vs EMK actions', async () => {
    const screenerSpy = vi
      .spyOn(apiClient, 'getTefasScreener')
      .mockResolvedValue(sampleResponse);
    const onOpenDetail = vi.fn();
    const onOpenTrade = vi.fn();
    const onWatchlistAdded = vi.fn();

    render(
      <TefasScreenerView
        usdTry={35.6}
        isAdmin={false}
        onOpenDetail={onOpenDetail}
        onOpenTrade={onOpenTrade}
        onWatchlistAdded={onWatchlistAdded}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('tefas-row-AFT')).toBeInTheDocument();
    });

    expect(screenerSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        fund_type: 'YAT',
        include_non_tefas: false,
        sort_by: 'return_1y',
        sort_dir: 'desc',
        page: 1,
        page_size: 50,
      }),
    );

    // Admin olmayan kullanıcıda yenile butonu görünmez
    expect(screen.queryByRole('button', { name: /Kataloğu Yenile/i })).not.toBeInTheDocument();

    // YAT satırında Al/Sat aktif
    const aftRow = screen.getByTestId('tefas-row-AFT');
    fireEvent.click(within(aftRow).getByRole('button', { name: /AFT sanal al sat/i }));
    expect(onOpenTrade).toHaveBeenCalledWith(sampleYat, 'BUY');

    // BYF satırında Al/Sat aktif ve Portföyde rozeti görünür
    const gldRow = screen.getByTestId('tefas-row-GLDTR');
    expect(within(gldRow).getByText('Portföyde')).toBeInTheDocument();
    fireEvent.click(within(gldRow).getByRole('button', { name: /GLDTR sanal al sat/i }));
    expect(onOpenTrade).toHaveBeenCalledWith(sampleByf, 'BUY');

    // EMK satırında Sadece İnceleme butonu devre dışı
    const emkRow = screen.getByTestId('tefas-row-AHE');
    const emkBtn = within(emkRow).getByRole('button', { name: /Sadece İnceleme/i });
    expect(emkBtn).toBeDisabled();
    fireEvent.click(emkBtn);
    expect(onOpenTrade).toHaveBeenCalledTimes(2);

    // Detay butonu
    fireEvent.click(within(aftRow).getByRole('button', { name: /AFT detay/i }));
    expect(onOpenDetail).toHaveBeenCalledWith(sampleYat);
  });

  it('supports debounced search, filters, non-TEFAS toggle, leader click, sorting, and pagination', async () => {
    const screenerSpy = vi
      .spyOn(apiClient, 'getTefasScreener')
      .mockResolvedValue(sampleResponse);

    render(
      <TefasScreenerView
        usdTry={35.6}
        isAdmin={true}
        onOpenDetail={vi.fn()}
        onOpenTrade={vi.fn()}
        onWatchlistAdded={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('tefas-row-AFT')).toBeInTheDocument();
    });

    // Kategori lideri tıklama -> kategori filtresi açılır, tekrar tıklayınca kapanır
    const leaderCard = screen.getByTestId('tefas-leader-card-TLY');
    fireEvent.click(leaderCard);
    await waitFor(() => {
      expect(screenerSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ category: 'Hisse Senedi Şemsiye Fonu', page: 1 }),
      );
    });
    fireEvent.click(leaderCard);
    await waitFor(() => {
      expect(screenerSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ category: undefined }),
      );
    });

    // TEFAS Dışı toggle
    fireEvent.click(screen.getByLabelText(/TEFAS Dışı Fonları Göster/i));
    await waitFor(() => {
      expect(screenerSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ include_non_tefas: true, page: 1 }),
      );
    });

    // Risk filtresi (Düşük 1-2)
    fireEvent.change(screen.getByLabelText('Risk düzeyi filtresi'), {
      target: { value: 'LOW' },
    });
    await waitFor(() => {
      expect(screenerSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ min_risk: 1, max_risk: 2, page: 1 }),
      );
    });

    // Fon tipi çipi: EMK
    fireEvent.click(screen.getByRole('button', { name: /EMK \(311\)/i }));
    await waitFor(() => {
      expect(screenerSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ fund_type: 'EMK', page: 1 }),
      );
    });

    // Sıralama: 1Y sütununa tıklayınca asc olur, 3A sütununa tıklayınca return_3m desc olur
    fireEvent.click(screen.getByRole('columnheader', { name: /1Y/i }));
    await waitFor(() => {
      expect(screenerSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ sort_by: 'return_1y', sort_dir: 'asc' }),
      );
    });
    fireEvent.click(screen.getByRole('columnheader', { name: /3A/i }));
    await waitFor(() => {
      expect(screenerSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ sort_by: 'return_3m', sort_dir: 'desc' }),
      );
    });

    // Sayfalama: Sonraki
    fireEvent.click(screen.getByRole('button', { name: /Sonraki/i }));
    await waitFor(() => {
      expect(screenerSpy).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 }));
    });

    // Arama 300ms debounce
    vi.useFakeTimers();
    fireEvent.change(screen.getByLabelText('TEFAS fon ara'), {
      target: { value: 'altin' },
    });
    await act(async () => {
      vi.advanceTimersByTime(320);
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(screenerSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ q: 'altin', page: 1 }),
      );
    });
  });

  it('adds fund to watchlist inline and triggers admin catalog refresh', async () => {
    vi.spyOn(apiClient, 'getTefasScreener').mockResolvedValue({
      ...sampleResponse,
      stale: true,
      meta: { ...sampleResponse.meta, is_stale: true },
    });
    const addSpy = vi.spyOn(apiClient, 'addWatchlistSymbol').mockResolvedValue({
      symbol: 'AFT',
      market: 'TEFAS',
      currency: 'TRY',
      display_name: sampleYat.title,
      price_local: 0.7842,
    });
    const refreshSpy = vi.spyOn(apiClient, 'refreshTefasCatalog').mockResolvedValue({
      status: 'refreshed',
      count: 1427,
      updated_at: '2026-12-10T10:30:00Z',
      is_stale: false,
    });
    const onWatchlistAdded = vi.fn();
    const onNotifySuccess = vi.fn();

    render(
      <TefasScreenerView
        usdTry={35.6}
        isAdmin={true}
        onOpenDetail={vi.fn()}
        onOpenTrade={vi.fn()}
        onWatchlistAdded={onWatchlistAdded}
        onNotifySuccess={onNotifySuccess}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('tefas-row-AFT')).toBeInTheDocument();
    });

    // Stale uyarı bandı görünür
    expect(screen.getByTestId('tefas-stale-banner')).toBeInTheDocument();

    // + Ekle tıkla -> ✓ Listede olur
    const aftRow = screen.getByTestId('tefas-row-AFT');
    fireEvent.click(within(aftRow).getByRole('button', { name: /AFT izleme listesine ekle/i }));

    await waitFor(() => {
      expect(addSpy).toHaveBeenCalledWith('AFT', 'TEFAS', sampleYat.title);
      expect(onWatchlistAdded).toHaveBeenCalledWith('AFT', sampleYat.title);
      expect(within(aftRow).getByText('✓ Listede')).toBeInTheDocument();
    });

    // Admin Kataloğu Yenile
    fireEvent.click(screen.getByRole('button', { name: /Kataloğu Yenile/i }));
    await waitFor(() => {
      expect(refreshSpy).toHaveBeenCalledTimes(1);
      expect(onNotifySuccess).toHaveBeenCalled();
    });
  });

  it('handles error state with retry and empty state with filter reset', async () => {
    const screenerSpy = vi
      .spyOn(apiClient, 'getTefasScreener')
      .mockRejectedValueOnce(new ApiError('Sunucu geçici olarak meşgul', 503))
      .mockResolvedValueOnce({
        ...sampleResponse,
        items: [],
        total: 0,
        total_count: 0,
        total_pages: 1,
      });

    render(
      <TefasScreenerView
        usdTry={35.6}
        isAdmin={false}
        onOpenDetail={vi.fn()}
        onOpenTrade={vi.fn()}
        onWatchlistAdded={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('tefas-error-state')).toBeInTheDocument();
      expect(screen.getByText('Sunucu geçici olarak meşgul')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Tekrar Dene/i }));

    await waitFor(() => {
      expect(screen.getByTestId('tefas-empty-state')).toBeInTheDocument();
    });
    expect(screenerSpy).toHaveBeenCalledTimes(2);
  });

  it('filters by KATILIM chip and displays participation badge on eligible funds', async () => {
    const sampleKatilim: TefasScreenerItem = {
      ...sampleYat,
      symbol: 'KZL',
      code: 'KZL',
      title: 'KUVEYT TÜRK PORTFÖY ALTIN KATILIM FONU',
      is_participation: true,
    };
    const responseWithKatilim: TefasScreenerResponse = {
      ...sampleResponse,
      items: [sampleKatilim, { ...sampleYat, is_participation: false }],
      type_counts: { ALL: 1427, YAT: 1078, EMK: 311, BYF: 38, KATILIM: 184 },
      counts_by_type: { ALL: 1427, YAT: 1078, EMK: 311, BYF: 38, KATILIM: 184 },
    };
    const screenerSpy = vi
      .spyOn(apiClient, 'getTefasScreener')
      .mockResolvedValue(responseWithKatilim);

    render(
      <TefasScreenerView
        usdTry={35.6}
        isAdmin={false}
        onOpenDetail={vi.fn()}
        onOpenTrade={vi.fn()}
        onWatchlistAdded={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('tefas-row-KZL')).toBeInTheDocument();
    });

    // Katılım fonunda rozet görünür, diğerinde görünmez
    expect(screen.getByTestId('tefas-participation-badge-KZL')).toHaveTextContent('Katılım');
    expect(screen.queryByTestId('tefas-participation-badge-AFT')).not.toBeInTheDocument();

    // Katılım çipine tıklayınca fund_type: 'KATILIM' gönderilir
    const katilimChip = screen.getByRole('button', { name: /Katılım \(184\)/i });
    fireEvent.click(katilimChip);

    await waitFor(() => {
      expect(screenerSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ fund_type: 'KATILIM', page: 1 }),
      );
    });
    expect(katilimChip).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId('tefas-active-filters')).toHaveTextContent('Tip: Katılım');
  });
});

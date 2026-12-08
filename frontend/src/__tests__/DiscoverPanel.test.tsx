import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { DiscoverPanel } from '../components/DiscoverPanel';
import type { DiscoverResponse } from '../types/api';

const mockTefasDiscover: DiscoverResponse = {
  category: 'tefas_top',
  count: 2,
  cached: false,
  updated_at: '2026-12-08T10:00:00Z',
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
    {
      symbol: 'MAC',
      display_name: 'Marmara Capital Hisse Senedi',
      market: 'TEFAS',
      market_hint: 'TEFAS',
      currency: 'TRY',
      price_local: 1.245,
      change_pct: 0.8,
      pe_ratio: null,
      pb_ratio: null,
      roe_pct: null,
      return_1m_pct: 4.1,
      return_3m_pct: 11.2,
      return_1y_pct: 44.5,
      in_watchlist: true,
      reason_tr: 'BIST hisse fonları arasında istikrarlı getiri.',
    },
  ],
};

const mockBistDiscover: DiscoverResponse = {
  category: 'bist_value',
  count: 1,
  cached: true,
  updated_at: '2026-12-08T10:00:00Z',
  items: [
    {
      symbol: 'THYAO.IS',
      display_name: 'Türk Hava Yolları',
      market: 'BIST',
      market_hint: 'BIST',
      currency: 'TRY',
      price_local: 318.5,
      change_pct: 2.15,
      pe_ratio: 6.42,
      pb_ratio: 1.18,
      roe_pct: 24.5,
      return_1m_pct: null,
      return_3m_pct: null,
      return_1y_pct: null,
      in_watchlist: false,
      reason_tr: 'Düşük F/K (6.42) ve güçlü özsermaye kârlılığı (%24.5).',
    },
  ],
};

describe('DiscoverPanel', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('switches categories (tefas_top -> bist_value) and renders market metrics', async () => {
    const discoverSpy = vi
      .spyOn(apiClient, 'getDiscoverList')
      .mockImplementation(async (cat) =>
        cat === 'bist_value' ? mockBistDiscover : mockTefasDiscover,
      );

    render(<DiscoverPanel />);

    // Varsayılan kapalı olmalı, henüz API çağrısı yapılmamalı
    expect(discoverSpy).not.toHaveBeenCalled();

    // Paneli aç
    fireEvent.click(screen.getByRole('button', { name: /Keşfet \(TEFAS & BIST\)/i }));

    await waitFor(() => {
      expect(discoverSpy).toHaveBeenCalledWith('tefas_top');
    });

    expect(await screen.findByText('AFT')).toBeInTheDocument();
    expect(screen.getByText('+52.3%')).toBeInTheDocument();
    expect(screen.getByText('✓ Listede')).toBeInTheDocument();

    // BIST Düşük F/K sekmesine geç
    fireEvent.click(screen.getByRole('tab', { name: 'BIST Düşük F/K' }));

    await waitFor(() => {
      expect(discoverSpy).toHaveBeenCalledWith('bist_value');
    });

    expect(await screen.findByText('THYAO.IS')).toBeInTheDocument();
    expect(screen.getByText('6.42')).toBeInTheDocument();
    expect(screen.getByText('24.5%')).toBeInTheDocument();
  });

  it('shows in_watchlist badge and calls addWatchlistSymbol on + Ekle click', async () => {
    vi.spyOn(apiClient, 'getDiscoverList').mockResolvedValue(mockTefasDiscover);
    const addSpy = vi.spyOn(apiClient, 'addWatchlistSymbol').mockResolvedValue({
      symbol: 'AFT',
      market: 'TEFAS',
      currency: 'TRY',
      display_name: 'Ak Portföy Yeni Teknolojiler',
      price_local: 0.8427,
    });
    const onAddedSymbol = vi.fn();
    const onOpenDetail = vi.fn();

    render(
      <DiscoverPanel
        defaultOpen
        onAddedSymbol={onAddedSymbol}
        onOpenDetail={onOpenDetail}
      />,
    );

    const addBtn = await screen.findByRole('button', { name: '+ Ekle' });
    expect(screen.getByText('✓ Listede')).toBeInTheDocument();

    // Detay ikonu testi
    fireEvent.click(screen.getByRole('button', { name: 'AFT temel analiz detayı' }));
    expect(onOpenDetail).toHaveBeenCalledWith(expect.objectContaining({ symbol: 'AFT' }));

    // + Ekle çağrısı
    fireEvent.click(addBtn);

    await waitFor(() => {
      expect(addSpy).toHaveBeenCalledWith('AFT', 'TEFAS');
    });
    expect(onAddedSymbol).toHaveBeenCalledWith('AFT', 'Ak Portföy Yeni Teknolojiler');

    // Eklendikten sonra kart artık "✓ Listede" olmalı
    await waitFor(() => {
      expect(screen.getAllByText('✓ Listede')).toHaveLength(2);
    });
  });
});

import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient, ApiError } from '../api/client';
import { AssetDetailDrawer } from '../components/AssetDetailDrawer';
import type { AssetFundamentalsResponse } from '../types/api';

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

describe('AssetDetailDrawer', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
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
});

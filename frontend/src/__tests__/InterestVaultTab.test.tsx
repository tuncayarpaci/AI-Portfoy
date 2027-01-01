import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { InterestVaultTab } from '../components/InterestVaultTab';
import type { InterestAccountsResponse } from '../types/api';

const mockVault: InterestAccountsResponse = {
  usd_try_rate: 35.6,
  accounts: [
    {
      currency: 'USD',
      principal_local: 200,
      accrued_interest_local: 4.2,
      total_local: 204.2,
      total_usd: 204.2,
      annual_rate_pct: 4.75,
      daily_yield_local: 0.03,
      last_accrual_date: '2026-12-06',
    },
    {
      currency: 'TRY',
      principal_local: 7120,
      accrued_interest_local: 182.4,
      total_local: 7302.4,
      total_usd: 205.12,
      annual_rate_pct: 46.5,
      daily_yield_local: 9.3,
      last_accrual_date: '2026-12-06',
    },
  ],
  recent_ledger: [
    {
      id: 1,
      currency: 'TRY',
      entry_type: 'DEPOSIT',
      amount_local: 3560,
      amount_usd: 100,
      fx_rate: 35.6,
      rate_pct: 46.5,
      accrual_date: '2026-12-04',
      is_simulated: false,
      note: 'Manuel yatırım',
      created_at: '2026-12-04T10:00:00Z',
    },
    {
      id: 2,
      currency: 'TRY',
      entry_type: 'WITHDRAW',
      amount_local: 1780,
      amount_usd: 50,
      fx_rate: 35.6,
      rate_pct: 46.5,
      accrual_date: '2026-12-05',
      is_simulated: false,
      note: null,
      created_at: '2026-12-05T11:00:00Z',
    },
    {
      id: 3,
      currency: 'TRY',
      entry_type: 'ACCRUAL',
      amount_local: 9.3,
      amount_usd: 0.26,
      fx_rate: 35.6,
      rate_pct: 46.5,
      accrual_date: '2026-12-06',
      is_simulated: true,
      note: null,
      created_at: '2026-12-06T00:00:00Z',
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe('InterestVaultTab', () => {
  it('renders exactly 2 symmetric cards (Dolar Günlük Faiz & TL Günlük Faiz) without PPF or 3rd transfer card', async () => {
    vi.spyOn(apiClient, 'getInterestAccounts').mockResolvedValue(mockVault);

    render(<InterestVaultTab cashUsd={500} onSuccess={vi.fn()} onError={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('$204.20')).toBeInTheDocument();
      expect(screen.getByText('₺7,302.40')).toBeInTheDocument();
    });

    expect(screen.getByText('Dolar Günlük Faiz')).toBeInTheDocument();
    expect(screen.getByText('TL Günlük Faiz')).toBeInTheDocument();
    expect(screen.getByTestId('vault-available-cash')).toHaveTextContent(
      'Kullanılabilir nakit: $500.00 ≈ ₺17,800.00',
    );

    // Eski PPF ifadesi ve 3. "Para aktar" kartı olmamalı
    expect(screen.queryByText(/PPF/i)).not.toBeInTheDocument();
    expect(screen.queryByText('Para aktar')).not.toBeInTheDocument();
    expect(screen.getAllByTestId(/^vault-card-/)).toHaveLength(2);
  });

  it('shows live TRY equivalent & 30-day yield preview, applies %50 preset, and calls depositInterest', async () => {
    vi.spyOn(apiClient, 'getInterestAccounts').mockResolvedValue(mockVault);
    const depositSpy = vi
      .spyOn(apiClient, 'depositInterest')
      .mockResolvedValue({ status: 'ok', cash_after_usd: 250 });
    const onSuccess = vi.fn();

    render(<InterestVaultTab cashUsd={500} onSuccess={onSuccess} onError={vi.fn()} />);

    const tryCard = await screen.findByTestId('vault-card-TRY');

    // Varsayılan $100 girişinde canlı TRY karşılığı (100 * 35.6 = ₺3,560.00) ve 30 günlük tahmini getiri
    const tryPreview = within(tryCard).getByTestId('vault-preview-TRY');
    expect(tryPreview).toHaveTextContent('≈ ₺3,560.00');
    expect(tryPreview).toHaveTextContent('30 günde tahmini +₺138.60 (+$3.89) getiri');

    // %50 hazır butonu kullanılabilir nakdin yarısını (250) doldurur
    fireEvent.click(within(tryCard).getByRole('button', { name: '%50' }));
    const tryInput = within(tryCard).getByLabelText('TRY tutar (USD)') as HTMLInputElement;
    expect(tryInput.value).toBe('250');

    // TL Kasasına Yatır tıklandığında depositInterest('TRY', 250) çağrılır
    fireEvent.click(within(tryCard).getByRole('button', { name: 'TL Kasasına Yatır' }));

    await waitFor(() => {
      expect(depositSpy).toHaveBeenCalledWith('TRY', 250);
      expect(onSuccess).toHaveBeenCalled();
    });
  });

  it('switches to Nakde Çek tab and calls withdrawInterest in USD units and withdrawAll', async () => {
    vi.spyOn(apiClient, 'getInterestAccounts').mockResolvedValue(mockVault);
    const withdrawSpy = vi
      .spyOn(apiClient, 'withdrawInterest')
      .mockResolvedValue({ status: 'ok', cash_after_usd: 600 });

    render(<InterestVaultTab cashUsd={500} onSuccess={vi.fn()} onError={vi.fn()} />);

    const tryCard = await screen.findByTestId('vault-card-TRY');

    // Nakde Çek sekmesine geç
    fireEvent.click(within(tryCard).getByRole('tab', { name: 'Nakde Çek' }));

    const tryInput = within(tryCard).getByLabelText('TRY tutar (USD)');
    fireEvent.change(tryInput, { target: { value: '100' } });

    expect(within(tryCard).getByTestId('vault-preview-TRY')).toHaveTextContent(
      'Kasadan yaklaşık ₺3,560.00 çekilir → Nakde +$100.00 geçer',
    );

    // Kısmi USD çekimi: withdrawInterest('TRY', null, false, 100)
    fireEvent.click(within(tryCard).getByRole('button', { name: 'Nakde Çek' }));

    await waitFor(() => {
      expect(withdrawSpy).toHaveBeenCalledWith('TRY', null, false, 100);
    });

    // Tümünü Çek: withdrawInterest('TRY', null, true, null)
    fireEvent.click(within(tryCard).getByRole('button', { name: 'Tümünü Çek' }));

    await waitFor(() => {
      expect(withdrawSpy).toHaveBeenCalledWith('TRY', null, true, null);
    });
  });

  it('renders localized Turkish ledger entries and triggers +1 day simulation from folded test box', async () => {
    vi.spyOn(apiClient, 'getInterestAccounts').mockResolvedValue(mockVault);
    const accrueSpy = vi.spyOn(apiClient, 'accrueInterest').mockResolvedValueOnce({
      days_accrued: 1,
      accrued_total_usd: 0.29,
      accounts: mockVault.accounts,
    });
    const onSuccess = vi.fn();

    render(<InterestVaultTab cashUsd={500} onSuccess={onSuccess} onError={vi.fn()} />);

    await screen.findByText('$204.20');

    // Kasa hareketleri tablosunda Türkçe işlem adları ve doğru işaretler
    fireEvent.click(screen.getByText(/Kasa hareketleri \(3\)/));
    const ledgerTable = screen.getByRole('table');
    expect(within(ledgerTable).getByText('Kasaya Yatırma')).toBeInTheDocument();
    expect(within(ledgerTable).getByText('Nakde Çekim')).toBeInTheDocument();
    expect(within(ledgerTable).getByText('Günlük Faiz Kazancı')).toBeInTheDocument();
    expect(within(ledgerTable).getByText('-₺1,780.00')).toBeInTheDocument();
    expect(within(ledgerTable).getByText('-$50.00')).toBeInTheDocument();
    expect(within(ledgerTable).getByText('+₺9.30')).toBeInTheDocument();
    expect(within(ledgerTable).getByText('Test (Simülasyon)')).toBeInTheDocument();

    // Kapalı Test simülasyonu ve faiz oranı ayarları kutusundan +1 Gün İlerlet
    fireEvent.click(screen.getByText('Test simülasyonu ve faiz oranı ayarları'));
    fireEvent.click(screen.getByRole('button', { name: /\+1 Gün İlerlet/i }));

    await waitFor(() => {
      expect(accrueSpy).toHaveBeenCalledWith(1);
      expect(onSuccess).toHaveBeenCalled();
    });
  });
});

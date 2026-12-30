import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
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
  recent_ledger: [],
};

describe('InterestVaultTab', () => {
  it('renders USD & TRY vaults and triggers +1 day accrue simulation', async () => {
    vi.spyOn(apiClient, 'getInterestAccounts').mockResolvedValue(mockVault);
    const accrueSpy = vi.spyOn(apiClient, 'accrueInterest').mockResolvedValueOnce({
      days_accrued: 1,
      accrued_total_usd: 0.29,
      accounts: mockVault.accounts,
    });
    const onSuccess = vi.fn();

    render(<InterestVaultTab cashUsd={500} onSuccess={onSuccess} onError={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('$204.20')).toBeInTheDocument();
      expect(screen.getByText('₺7,302.40')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('Faiz simülasyonu'));
    fireEvent.click(screen.getByRole('button', { name: /\+1 Gün İlerlet/i }));

    await waitFor(() => {
      expect(accrueSpy).toHaveBeenCalledWith(1);
      expect(onSuccess).toHaveBeenCalled();
    });
  });
});

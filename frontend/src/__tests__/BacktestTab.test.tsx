import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { BacktestTab } from '../components/BacktestTab';

it('gelişmiş ayarları kapattıktan sonra da seçilen değerlerle test yapar', async () => {
  vi.spyOn(apiClient, 'getBacktestRuns').mockResolvedValue([]);
  const endpoint = vi.spyOn(apiClient, 'runBacktest').mockRejectedValue(new Error('offline'));
  const onError = vi.fn();
  render(<BacktestTab onSuccess={vi.fn()} onError={onError} />);

  const settings = screen.getByText('Gelişmiş ayarlar');
  expect(settings.closest('details')).not.toHaveAttribute('open');
  fireEvent.click(settings);
  fireEvent.change(screen.getByLabelText('Kelly oranı'), { target: { value: '0.5' } });
  fireEvent.click(settings);
  fireEvent.change(screen.getByLabelText(/Süre/), { target: { value: '7' } });
  fireEvent.click(screen.getByRole('button', { name: 'Testi çalıştır' }));
  expect(endpoint).toHaveBeenCalledWith({
    symbol: 'BTCUSDT', days: 7, interval: '1m', initial_balance_usd: 1000,
    min_edge_bps: 250, kelly_fraction: 0.5,
  });
  await waitFor(() => expect(onError).toHaveBeenCalledWith('Test çalıştırılamadı'));
  expect(screen.getByRole('button', { name: 'Testi çalıştır' })).toBeEnabled();
});

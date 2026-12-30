import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { PortfolioChart } from '../components/PortfolioChart';

vi.mock('../components/EquityCurveChart', () => ({
  EquityCurveChart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}));

afterEach(() => { vi.restoreAllMocks(); });

it('dönem değişiminde ve işlem sonrasında kullanıcının grafiğini getirir', async () => {
  const curve = vi.spyOn(apiClient, 'getEquityCurve').mockImplementation(async (range = '7d') => ({
    range, points: [{ time: 1, value: 15 }, { time: 2, value: 20 }],
  }));
  const { rerender } = render(<PortfolioChart refreshKey={0} />);
  expect(await screen.findByRole('img')).toHaveAccessibleName(/15.00.*20.00/);
  expect(curve).toHaveBeenCalledWith('7d', 'USER');
  for (const [name, id] of [['1 gün', '1d'], ['30 gün', '30d'], ['Tümü', 'all']]) {
    const button = screen.getByRole('button', { name });
    fireEvent.click(button);
    expect(button).toHaveAttribute('aria-pressed', 'true');
    expect(curve).toHaveBeenLastCalledWith(id, 'USER');
    await screen.findByRole('img');
  }
  rerender(<PortfolioChart refreshKey={1} />);
  expect(curve).toHaveBeenCalledTimes(5);
  expect(curve).toHaveBeenLastCalledWith('all', 'USER');
  await screen.findByRole('img');
});

it('hata sonrasında yeniden dener, boş ve tek kayıtlı dönemleri ayırt eder', async () => {
  vi.spyOn(apiClient, 'getEquityCurve')
    .mockRejectedValueOnce(new Error())
    .mockResolvedValueOnce({ range: '7d', points: [] })
    .mockResolvedValueOnce({ range: '1d', points: [{ time: 1, value: 120 }] });
  render(<PortfolioChart refreshKey={0} />);
  fireEvent.click(await screen.findByRole('button', { name: 'Tekrar dene' }));
  expect(await screen.findByText('Bu dönemde kayıt yok.')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: '1 gün' }));
  expect(await screen.findByText('İlk değer $120.00')).toBeVisible();
  expect(screen.queryByRole('img')).toBeNull();
});

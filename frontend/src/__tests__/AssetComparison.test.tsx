import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { AssetComparison } from '../components/AssetComparison';
import { compareHistory } from '../utils/compareHistory';
import type { AssetHistoryResponse } from '../types/api';

function series(symbol: string, currency: string, prices: number[]): AssetHistoryResponse {
  return {
    symbol, range: '1m', currency, asset_class: 'STOCK', source: 'test',
    change_abs: null, change_pct: null, period_high: null, period_low: null, last_price: null,
    points: prices.map((value, i) => ({ time: (i + 2) * 86400, value })),
  };
}
const assets = [
  { symbol: 'ASELS.IS', display_name: 'Aselsan' },
  { symbol: 'AAPL', display_name: 'Apple' },
  { symbol: 'XAUTRY_GR', display_name: 'Gram Altın' },
  { symbol: 'XAUUSD', display_name: 'Ons Altın' },
];
afterEach(() => { vi.restoreAllMocks(); });

describe('Varlık karşılaştırma', () => {
  it('yalnızca ortak günlerde, gerçek günlük kurla, ilk gün sıfırdan başlar', () => {
    const tl = series('ASELS.IS', 'TRY', [0, 200, 300, 360, 420]);
    const usd = series('AAPL', 'USD', [99, 10, 0, 9, 12]);
    const fx = series('TRY=X', 'TRY', [15, 20, 25, 30, 0]);
    fx.points.forEach(p => { p.time -= 3600; });
    const lines = compareHistory([tl, usd], fx);
    expect(lines[0].points.map(p => p.time)).toEqual([3 * 86400, 5 * 86400]);
    expect(lines[0].points[0].value).toEqual(0);
    expect(lines[0].change).toBeCloseTo(20);
    expect(lines[1].change).toBeCloseTo(-10);
  });
  it('kur, ortak gün veya para birimi desteği yoksa sonuç uydurmaz', () => {
    const usd = series('AAPL', 'USD', [90, 100]);
    expect(() => compareHistory([usd, series('TL', 'TRY', [1, 2])])).toThrow(/USD\/TRY/);
    expect(() => compareHistory([usd, series('DE', 'EUR', [1, 2])])).toThrow(/EUR/);
    expect(() => compareHistory([usd, series('US', 'USD', [0, 1, 2])])).toThrow(/Ortak/);
  });
  it('arama, seçim, dönem değiştirme, en fazla üç varlık ve dönüş akışını destekler', async () => {
    const fetch = vi.spyOn(apiClient, 'getAssetHistory').mockImplementation(async symbol => {
      if (symbol === 'TRY=X') return series(symbol, 'TRY', [10, 20]);
      if (symbol === 'ASELS.IS') return series(symbol, 'TRY', [100, 300]);
      return series(symbol, 'USD', [100, 120]);
    });
    const close = vi.fn();
    render(<AssetComparison assets={assets} onClose={close} />);
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'aselsan' } });
    fireEvent.click(screen.getByRole('checkbox'));
    expect(fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('checkbox', { name: /AAPL/ }));
    expect(await screen.findByText('+50.00%')).toBeVisible();
    expect(screen.getByText('+20.00%')).toBeVisible();
    fireEvent.click(screen.getByText('3 ay'));
    expect(await screen.findByText('+50.00%')).toBeVisible();
    expect(fetch).toHaveBeenCalledWith('TRY=X', '3m');
    fireEvent.click(screen.getByRole('checkbox', { name: /Gram Altın/ }));
    expect(await screen.findByText(/geçmiş ons fiyatı/)).toBeVisible();
    expect(screen.getByRole('checkbox', { name: /Ons Altın/ })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: /AAPL seçimini kaldır/ }));
    expect(await screen.findByText('+50.00%')).toBeVisible();
    fireEvent.click(screen.getByText('Listeye dön'));
    expect(close).toHaveBeenCalled();
  });
});

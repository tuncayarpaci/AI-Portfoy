import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { SpotOrderModal, type SpotOrderTarget } from '../components/SpotOrderModal';

const target: SpotOrderTarget = {
  symbol: 'TI1', displayName: 'Test fonu', currency: 'TRY', priceLocal: 100, priceUsd: 2,
  fxRate: 50, marketOpen: true, stale: false, heldQuantity: 3, initialAction: 'BUY',
};

function order(cashUsd: number, item: SpotOrderTarget = target) {
  vi.spyOn(apiClient, 'getTechnicalSummary').mockRejectedValue(new Error());
  const place = vi.spyOn(apiClient, 'placeSpotOrder').mockImplementation(() => new Promise(() => {}));
  render(<SpotOrderModal target={item} cashUsd={cashUsd} spotFeePct={0.1}
    onClose={vi.fn()} onSuccess={vi.fn()} onError={vi.fn()} />);
  return place;
}

afterEach(() => vi.restoreAllMocks());

it('satışta sekiz ondalıklı ons miktarını yuvarlamadan gönderir', () => {
  const heldQuantity = 0.32118478;
  const place = order(0, { ...target, symbol: 'XAUUSD', initialAction: 'SELL', heldQuantity });
  expect(screen.getByRole('spinbutton')).toHaveValue(heldQuantity);
  fireEvent.click(screen.getByText('Al'));
  fireEvent.click(screen.getByText('Tümünü Sat'));
  expect(screen.getByRole('spinbutton')).toHaveValue(heldQuantity);
  fireEvent.click(screen.getByText('Sanal satış (XAUUSD)'));
  expect(place).toHaveBeenCalledWith({ symbol: 'XAUUSD', amount_usd: null, quantity: heldQuantity, action: 'SELL' });
});

it('adet modundan USD tutara geçer ve komisyon dahil tutarı yalnız onayla gönderir', () => {
  const place = order(2246.6599);
  fireEvent.click(screen.getByText('Adet / Gram'));
  for (const [name, amount] of [['%25', 561.6649], ['%50', 1123.3299], ['%75', 1684.9949], ['Tümü', 2246.6599]] as const) {
    fireEvent.click(screen.getByText(name));
    expect(screen.getByLabelText('Tutar (USD)')).toHaveValue(amount);
  }
  expect(place).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText('Sanal alım (TI1)'));
  expect(place).toHaveBeenCalledWith({ symbol: 'TI1', amount_usd: 2246.6599, quantity: null, action: 'BUY' });
});

it('nakit yokken alımı kapatır, tümünü sat adet ile çalışır', () => {
  const place = order(0);
  for (const name of ['%25', '%50', '%75', 'Tümü', 'Sanal alım (TI1)']) {
    expect(screen.getByText(name)).toBeDisabled();
  }
  fireEvent.click(screen.getByText('Tümünü Sat'));
  expect(screen.queryByText('Tümü')).not.toBeInTheDocument();
  expect(screen.getByRole('spinbutton')).toHaveValue(3);
  fireEvent.click(screen.getByText('Sanal satış (TI1)'));
  expect(place).toHaveBeenCalledWith({ symbol: 'TI1', amount_usd: null, quantity: 3, action: 'SELL' });
});

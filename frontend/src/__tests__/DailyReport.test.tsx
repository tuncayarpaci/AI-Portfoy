import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { apiClient, ApiError } from '../api/client';
import { PortfolioHome } from '../components/PortfolioHome';
import { DailyReport } from '../components/DailyReport';
import { PositionMap } from '../components/PositionMap';
import type {
  AIAskResponse, AssetFundamentalsResponse, DailyPerformance, PortfolioSummary, PositionItem, SpotWatchlistResponse,
} from '../types/api';

vi.mock('../components/PortfolioChart', () => ({ PortfolioChart: () => null }));
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const data: DailyPerformance = {
  since: '2026-12-30T06:02:00Z', pnl_usd: 13.2, other_usd: 0.2,
  contributions: [{ symbol: 'ABC.IS', pnl_usd: 17 }, { symbol: 'DEF.IS', pnl_usd: -4 }],
};

function holding(symbol: string, value: number) {
  return { symbol, asset_type: 'BIST_STOCK', status: 'OPEN', market_value_usd: value } as PositionItem;
}

const holdings = [holding('ABC.IS', 100), holding('DEF.IS', 25)];

function openReport() {
  render(<DailyReport data={data} positions={holdings} failure={null} reload={vi.fn()} />);
  fireEvent.click(screen.getByText('Bugünkü kâr / zarar'));
}

const summary = { allocation: [], total_return_pct: 1, total_return_usd: 12, equity_usd: 13, cash_usd: 1 } as unknown as PortfolioSummary;
const props = { summary, positions: holdings, loading: false, onRetry: vi.fn(), onSelectTab: vi.fn(), onTrade: vi.fn() };

it('fiyat beklerken açıklama gösterir, bir dakika sonra kendiliğinden günceller', async () => {
  vi.useFakeTimers();
  const message = 'Portföydeki hisselerin güncel fiyatı bekleniyor.';
  const load = vi.spyOn(apiClient, 'getDailyPerformance')
    .mockRejectedValueOnce(new ApiError(message, 503, 'MARKET_UNAVAILABLE'))
    .mockResolvedValueOnce(data);
  await act(async () => { render(<PortfolioHome {...props} refreshKey={0} />); });
  expect(screen.getByText('Fiyat bekleniyor')).toBeVisible();
  fireEvent.click(screen.getByText('Bugünkü kâr / zarar'));
  expect(screen.getByRole('status')).toHaveTextContent(message);
  expect(screen.getByRole('status')).toHaveTextContent('otomatik olarak tekrar denenecek');
  expect(screen.getByRole('button', { name: 'Tekrar dene' })).toBeEnabled();
  await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
  expect(load).toHaveBeenCalledTimes(2);
  expect(screen.getByText('+$13.20')).toBeVisible();
  expect(screen.queryByText('Fiyat bekleniyor')).toBeNull();
});

it('günlük katkıları ve ilk ölçümü gösterir, hatada yeniden dener, varsayılan listeyi korur', async () => {
  const load = vi.spyOn(apiClient, 'getDailyPerformance')
    .mockRejectedValueOnce(new ApiError('SQL_DEBUG', 500))
    .mockResolvedValue(data);
  const { rerender } = render(<PortfolioHome {...props} refreshKey={0} />);
  expect(screen.getByRole('button', { name: 'Liste' })).toHaveAttribute('aria-pressed', 'true');
  fireEvent.click(screen.getByText('Bugünkü kâr / zarar'));
  expect(await screen.findByRole('status')).toHaveTextContent('Günlük sonuç şu anda alınamıyor');
  expect(screen.queryByText(/SQL_DEBUG/)).toBeNull();
  fireEvent.click(await screen.findByText('Tekrar dene'));
  expect(await screen.findByText(/İlk ölçüm 09:02/)).toBeVisible();
  expect(screen.getByText('+$13.20')).toBeVisible();
  expect(screen.getByText('+$0.20')).toBeVisible();
  expect(screen.getByText('−$4.00')).toBeVisible();
  rerender(<PortfolioHome {...props} refreshKey={1} />);
  expect(load).toHaveBeenCalledTimes(3);
  fireEvent.click(screen.getByRole('button', { name: 'Isı haritası' }));
  fireEvent.click(screen.getByRole('button', { name: /ABC.IS/ }));
  expect(screen.getByRole('status')).toHaveTextContent('$100.00');
});

it('ısı haritasında beş varlığın satır yükseklikleri toplam ağırlıklarına göre azalır', () => {
  const positions = [...holdings, holding('CCC', 10), holding('DDD', 5), holding('EEE', 2)];
  const { container, rerender } = render(<PositionMap positions={positions} daily={data} />);
  const heights = [...container.querySelectorAll<HTMLElement>('.heat-row')].map(row => parseFloat(row.style.minHeight));
  expect(heights[0]).toBeGreaterThan(heights[1]);
  expect(heights[1]).toBeGreaterThan(heights[2]);
  expect(screen.getByRole('button', { name: /ABC.IS/ })).toHaveAttribute('data-sign', '1');
  expect(screen.getByRole('button', { name: /DEF.IS/ })).toHaveAttribute('data-sign', '-1');
  rerender(<PositionMap positions={positions} daily={null} />);
  expect(screen.getByRole('button', { name: /ABC.IS/ })).toHaveTextContent('—');
  rerender(<PositionMap positions={[]} daily={null} />);
  expect(screen.getByText(/açık pozisyonun yok/)).toBeVisible();
});

it('KAP verilerini talep üzerine alır, kayıtları tekilleştirir ve liste değiştirir', async () => {
  const kap = vi.spyOn(apiClient, 'getAssetFundamentals').mockImplementation(async (symbol) => {
    const item = { symbol, title: symbol + ' haberi', url: 'https://kap.org.tr/tr/Bildirim/' + symbol, published_at: null };
    return { kap_disclosures: [item, item] } as AssetFundamentalsResponse;
  });
  const list = vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValue({
    stocks: [{ symbol: 'GHI.IS', market: 'BIST' }],
  } as SpotWatchlistResponse);
  openReport();
  expect(kap).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: /KAP bildirimleri/ }));
  expect(await screen.findByRole('link', { name: /ABC.IS haberi/ })).toBeVisible();
  expect(screen.getAllByRole('link')).toHaveLength(2);
  expect(list).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'İzleme listem' }));
  expect(await screen.findByRole('link', { name: /GHI.IS haberi/ })).toBeVisible();
  expect(screen.getAllByRole('link')).toHaveLength(1);
});

it('günlük özete güncel ve fiyatı olan pozisyonların piyasa hareketlerini katar', async () => {
  const quote = { price_local: 100, stale: false };
  vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValue({ stocks: [
    { ...quote, symbol: 'ABC.IS', change_pct: 2.5 }, { ...quote, symbol: 'DEF.IS', change_pct: -1.2 },
    { ...quote, symbol: 'OTHER', change_pct: 40 },
  ] } as SpotWatchlistResponse);
  const ask = vi.spyOn(apiClient, 'askAssistant').mockResolvedValue({ answer_tr: 'Örnek metin', engine_mode: 'LLM' } as AIAskResponse);
  openReport();
  expect(ask).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'YZ ile günü özetle' }));
  expect(await screen.findByText('Örnek metin')).toBeVisible();
  const prompt = ask.mock.calls[0][0];
  expect(prompt).toContain('+$13.20');
  expect(prompt).toContain('ABC.IS +2.50%');
  expect(prompt).toContain('DEF.IS −1.20%');
  expect(prompt).not.toContain('OTHER');
});

it('eksik fiyatları, gecikmiş verileri ve hatalı isteği atlar, yerel özeti korur', async () => {
  vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValueOnce({ stocks: [
    { symbol: 'OLD', price_local: 100, change_pct: -30, stale: true },
    { symbol: 'EMPTY', price_local: 0, change_pct: 50, stale: false },
    { symbol: 'FRESH', price_local: 100, change_pct: 2, stale: false },
  ] } as SpotWatchlistResponse).mockRejectedValueOnce(Error());
  const ask = vi.spyOn(apiClient, 'askAssistant')
    .mockResolvedValueOnce({ answer_tr: 'Genel yanıt', engine_mode: 'BUILTIN_FALLBACK' } as AIAskResponse)
    .mockRejectedValueOnce(Error());
  openReport();
  fireEvent.click(screen.getByRole('button', { name: 'YZ ile günü özetle' }));
  expect(await screen.findByText(/Yerel özet/)).toBeVisible();
  expect(ask.mock.calls[0][0]).toContain('FRESH +2.00%');
  expect(ask.mock.calls[0][0]).not.toMatch(/OLD|EMPTY/);
  expect(screen.queryByText('Genel yanıt')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Özeti yenile' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Asistana ulaşılamadı');
  expect(screen.getByRole('status')).toHaveTextContent('+$13.20');
});

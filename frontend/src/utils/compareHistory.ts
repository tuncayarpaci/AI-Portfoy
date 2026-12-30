import type { AssetHistoryResponse } from '../types/api';

const DAY = 86400;

// Keep the last valid close per trading day. TEFAS dates and the TRY feed
// can begin before UTC midnight. Binance candles start on UTC boundaries.
function byDay(history: AssetHistoryResponse): Map<number, number> {
  const offset = history.currency === 'TRY' || history.symbol === 'TRY=X' || history.asset_class === 'GOLD'
    ? 3 * 3600 : 0;
  const days = new Map<number, number>();
  for (const { time, value } of [...history.points].sort((a, b) => a.time - b.time)) {
    if (Number.isFinite(time) && time > 0 && Number.isFinite(value) && value > 0) {
      days.set(Math.floor((time + offset) / DAY) * DAY, value);
    }
  }
  return days;
}

export function compareHistory(histories: AssetHistoryResponse[], fx?: AssetHistoryResponse) {
  const rates = fx && fx.symbol === 'TRY=X' ? byDay(fx) : new Map<number, number>();
  const series = histories.map(history => {
    const { symbol, currency } = history;
    if (currency !== 'TRY' && currency !== 'USD') {
      throw new Error(symbol + ' için ' + currency + ' para birimi henüz desteklenmiyor.');
    }
    const prices = byDay(history);
    if (prices.size < 2) throw new Error(symbol + ' için yeterli geçmiş fiyat yok.');
    if (currency === 'TRY') {
      for (const [day, price] of prices) {
        const rate = rates.get(day);
        if (rate) prices.set(day, price / rate);
        else prices.delete(day);
      }
      if (prices.size < 2) throw new Error('Bu dönem için yeterli USD/TRY kuru yok.');
    }
    return { symbol, prices };
  });

  const common = Array.from(series[0].prices.keys()).filter(day =>
    series.every(item => item.prices.has(day)));
  if (common.length < 2) throw new Error('Ortak fiyat tarihleri yetersiz. Başka bir dönem seç.');

  return series.map(({ symbol, prices }) => {
    const base = prices.get(common[0])!;
    const points = common.map(time => ({ time, value: (prices.get(time)! / base - 1) * 100 }));
    return { symbol, points, change: points[points.length - 1].value };
  });
}

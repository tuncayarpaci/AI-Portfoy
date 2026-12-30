import { render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { EquityCurveChart } from '../components/EquityCurveChart';
import { DuelEquityChart } from '../components/DuelEquityChart';
import { EquityPeriod } from '../components/EquityPeriod';

const chart = vi.hoisted(() => {
  const setData = vi.fn();
  const fitContent = vi.fn();
  const applyOptions = vi.fn();
  const create = vi.fn(() => ({
    addSeries: () => ({ setData, applyOptions: vi.fn() }),
    applyOptions,
    timeScale: () => ({ fitContent }),
    remove: vi.fn(),
  }));
  return { create, setData, applyOptions, fitContent };
});

vi.mock('lightweight-charts', async importOriginal => ({
  ...await importOriginal<typeof import('lightweight-charts')>(),
  createChart: chart.create,
}));

afterEach(() => {
  vi.restoreAllMocks();
  vi.clearAllMocks();
  vi.unstubAllGlobals();
});

const start = Date.parse('2026-11-30T21:00:00Z') / 1000;
const points = Array.from({ length: 30 * 24 * 60 }, (_, i) => ({ time: start + i * 60, value: i }));

it.each(['Portföyüm', 'Arena'])('%s 30 günlük dakika serisini dar ekranda da sığdırır', name => {
  let resize!: ResizeObserverCallback;
  vi.stubGlobal('ResizeObserver', class {
    constructor(cb: ResizeObserverCallback) { resize = cb; }
    observe() {}
    disconnect() {}
  });
  vi.stubGlobal('matchMedia', vi.fn());
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({} as CanvasRenderingContext2D);
  render(name === 'Portföyüm' ? <EquityCurveChart points={points} /> :
    <DuelEquityChart userPoints={points} aiPoints={[]} />);
  expect(chart.create).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({
    timeScale: expect.objectContaining({ fixLeftEdge: true, fixRightEdge: true, lockVisibleTimeRangeOnResize: true }),
  }));
  const data = chart.setData.mock.calls[0][0];
  expect(data).toHaveLength(43200);
  expect(data[0]).toEqual(points[0]);
  expect(data[43199]).toEqual(points[43199]);
  expect(chart.fitContent).toHaveBeenCalledTimes(1);
  resize([{ contentRect: { width: 260 } } as ResizeObserverEntry], {} as ResizeObserver);
  expect(chart.applyOptions).toHaveBeenCalledWith({ width: 260 });
  expect(chart.fitContent).toHaveBeenCalledTimes(2);
});

it('görünen tarihleri gerçek ölçümlerden İstanbul saatine göre hesaplar', () => {
  const { rerender } = render(<EquityPeriod series={[points]} />);
  expect(screen.getByText('1 Ara 2026 00:00')).toBeVisible();
  expect(screen.getByText('30 Ara 2026 23:59')).toBeVisible();
  rerender(<EquityPeriod series={[[points[43199]], [points[43139]]]} />);
  expect(screen.getByText('30 Ara 2026 22:59')).toBeVisible();
  expect(screen.queryByText('1 Ara 2026 00:00')).toBeNull();
});

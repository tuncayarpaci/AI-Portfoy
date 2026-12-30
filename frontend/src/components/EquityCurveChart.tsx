import React, { useEffect, useRef } from 'react';
import {
  AreaSeries,
  ColorType,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from 'lightweight-charts';
import type { EquityPoint } from '../types/api';
import { equityTimeOptions } from './EquityPeriod';

interface EquityCurveChartProps {
  points: EquityPoint[];
  height?: number;
  ariaLabel?: string;
}

export const EquityCurveChart: React.FC<EquityCurveChartProps> = ({
  points,
  height = 240,
  ariaLabel = 'Canlı Portföy Eğrisi (Equity Curve)',
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<'Area'> | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = createChart(el, {
      width: el.clientWidth || 400,
      height,
      layout: {
        background: { type: ColorType.Solid, color: '#0a1019' },
        textColor: '#a8b8ce',
        attributionLogo: true,
      },
      grid: {
        vertLines: { color: '#192436' },
        horzLines: { color: '#192436' },
      },
      rightPriceScale: {
        borderColor: '#223047',
      },
      ...equityTimeOptions,
    });

    const series = chart.addSeries(AreaSeries, {
      lineColor: '#34d399',
      topColor: 'rgba(16, 185, 129, 0.30)',
      bottomColor: 'rgba(16, 185, 129, 0.00)',
      lineWidth: 2,
    });

    chartRef.current = chart;
    seriesRef.current = series;

    const ro =
      typeof ResizeObserver !== 'undefined'
        ? new ResizeObserver((entries) => {
            const rect = entries[0]?.contentRect;
            if (rect && rect.width > 0) {
              chart.applyOptions({ width: Math.floor(rect.width) });
              chart.timeScale().fitContent();
            }
          })
        : null;

    ro?.observe(el);

    return () => {
      ro?.disconnect();
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, [height]);

  useEffect(() => {
    if (!seriesRef.current || !chartRef.current) return;

    // Tekrarlı veya sırasız zaman damgalarını temizle (lightweight-charts strict asc ister)
    const dedup = new Map<number, number>();
    for (const pt of points) {
      if (Number.isFinite(pt.time) && Number.isFinite(pt.value)) {
        dedup.set(Math.floor(pt.time), pt.value);
      }
    }
    const sorted = Array.from(dedup.entries())
      .sort((a, b) => a[0] - b[0])
      .map(([time, value]) => ({ time: time as UTCTimestamp, value }));

    seriesRef.current.setData(sorted);
    if (sorted.length > 0) {
      chartRef.current.timeScale().fitContent();
    }
  }, [points, height]);

  return (
    <div
      ref={containerRef}
      className="equity-chart-box"
      style={{ height }}
      role="img"
      aria-label={ariaLabel}
    />
  );
};

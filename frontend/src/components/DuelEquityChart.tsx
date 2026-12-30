import React, { useEffect, useRef } from 'react';
import {
  ColorType,
  createChart,
  LineSeries,
  LineStyle,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from 'lightweight-charts';
import type { EquityPoint } from '../types/api';
import { equityTimeOptions } from './EquityPeriod';

interface DuelEquityChartProps {
  userPoints: EquityPoint[];
  aiPoints: EquityPoint[];
  benchmarkPoints?: EquityPoint[];
  benchmarkLabel?: string | null;
  height?: number;
  ariaLabel?: string;
}

function normalizePoints(points: EquityPoint[]): Array<{ time: UTCTimestamp; value: number }> {
  const dedup = new Map<number, number>();
  for (const pt of points) {
    if (Number.isFinite(pt.time) && Number.isFinite(pt.value)) {
      dedup.set(Math.floor(pt.time), pt.value);
    }
  }
  return Array.from(dedup.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([time, value]) => ({ time: time as UTCTimestamp, value }));
}

export const DuelEquityChart: React.FC<DuelEquityChartProps> = ({
  userPoints,
  aiPoints,
  benchmarkPoints,
  benchmarkLabel,
  height = 260,
  ariaLabel = 'Sen vs Yapay Zekâ Karşılaştırmalı Portföy Eğrisi',
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const userSeriesRef = useRef<ISeriesApi<'Line'> | null>(null);
  const aiSeriesRef = useRef<ISeriesApi<'Line'> | null>(null);
  const benchmarkSeriesRef = useRef<ISeriesApi<'Line'> | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    if (typeof window.matchMedia !== 'function') return;

    let chart: IChartApi | null = null;
    try {
      const probeCanvas = document.createElement('canvas');
      if (!probeCanvas.getContext || !probeCanvas.getContext('2d')) return;

      chart = createChart(el, {
        width: el.clientWidth || 480,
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

      const userSeries = chart.addSeries(LineSeries, {
        color: '#10b981',
        lineWidth: 2,
        title: 'Sen',
      });

      const aiSeries = chart.addSeries(LineSeries, {
        color: '#8b5cf6',
        lineWidth: 2,
        title: 'Yapay Zekâ',
      });

      const benchmarkSeries = chart.addSeries(LineSeries, {
        color: '#f59e0b',
        lineWidth: 2,
        lineStyle: LineStyle.Dashed,
        title: '',
      });

      chartRef.current = chart;
      userSeriesRef.current = userSeries;
      aiSeriesRef.current = aiSeries;
      benchmarkSeriesRef.current = benchmarkSeries;
    } catch {
      // Canvas desteği olmayan test ortamlarında sessizce düş
      return;
    }

    const activeChart = chart;
    const ro =
      typeof ResizeObserver !== 'undefined'
        ? new ResizeObserver((entries) => {
            const rect = entries[0]?.contentRect;
            if (rect && rect.width > 0) {
              activeChart.applyOptions({ width: Math.floor(rect.width) });
              activeChart.timeScale().fitContent();
            }
          })
        : null;

    ro?.observe(el);

    return () => {
      ro?.disconnect();
      activeChart.remove();
      chartRef.current = null;
      userSeriesRef.current = null;
      aiSeriesRef.current = null;
      benchmarkSeriesRef.current = null;
    };
  }, [height]);

  useEffect(() => {
    if (!chartRef.current || !userSeriesRef.current || !aiSeriesRef.current) return;
    const normUser = normalizePoints(userPoints);
    const normAi = normalizePoints(aiPoints);
    const normBm = normalizePoints(benchmarkPoints ?? []);

    userSeriesRef.current.setData(normUser);
    aiSeriesRef.current.setData(normAi);
    if (benchmarkSeriesRef.current) {
      benchmarkSeriesRef.current.applyOptions({
        title: normBm.length > 0 ? (benchmarkLabel ?? 'Kıyas') : '',
      });
      benchmarkSeriesRef.current.setData(normBm);
    }

    if (normUser.length > 0 || normAi.length > 0 || normBm.length > 0) {
      chartRef.current.timeScale().fitContent();
    }
  }, [userPoints, aiPoints, benchmarkPoints, benchmarkLabel, height]);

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

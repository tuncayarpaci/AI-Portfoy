import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AreaSeries,
  ColorType,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type MouseEventParams,
  type Time,
  type UTCTimestamp,
} from 'lightweight-charts';
import { apiClient, ApiError } from '../api/client';
import type {
  AssetHistoryPoint,
  AssetHistoryRange,
  AssetHistoryResponse,
} from '../types/api';
import { formatTry, formatUsd } from '../utils/format';

export interface AssetPriceChartProps {
  symbol: string;
  currency?: 'USD' | 'TRY' | 'EUR' | 'GBP' | string;
  decimals?: number;
  height?: number;
}

const HISTORY_RANGES: Array<{ key: AssetHistoryRange; label: string }> = [
  { key: '1d', label: '1G' },
  { key: '1w', label: '1H' },
  { key: '1m', label: '1A' },
  { key: '3m', label: '3A' },
  { key: '6m', label: '6A' },
  { key: '1y', label: '1Y' },
  { key: '5y', label: '5Y' },
];

interface HoveredPoint {
  time: number;
  value: number;
}

function normalizeHistoryPoints(
  points: AssetHistoryPoint[],
): Array<{ time: UTCTimestamp; value: number }> {
  const dedup = new Map<number, number>();
  for (const pt of points) {
    const val = typeof pt.value === 'number' ? pt.value : pt.close;
    if (Number.isFinite(pt.time) && typeof val === 'number' && Number.isFinite(val)) {
      dedup.set(Math.floor(pt.time), val);
    }
  }
  return Array.from(dedup.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([time, value]) => ({ time: time as UTCTimestamp, value }));
}

function formatChartPrice(
  value: number,
  currency: string,
  decimals: number,
): string {
  const code = (currency || 'USD').trim().toUpperCase();
  if (code === 'TRY') return formatTry(value, { decimals });
  if (code === 'USD') return formatUsd(value, { decimals });
  const sign = value < 0 ? '-' : '';
  const absFormatted = Math.abs(value).toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  if (code === 'EUR') return `${sign}€${absFormatted}`;
  if (code === 'GBP') return `${sign}£${absFormatted}`;
  return `${sign}${absFormatted} ${code}`;
}

function formatTurkishSignedPct(value: number): string {
  const sign = value > 0 ? '+' : value < 0 ? '-' : '';
  const abs = Math.abs(value).toFixed(2).replace('.', ',');
  return `${sign}%${abs}`;
}

function formatHoverDate(unixSec: number, range: AssetHistoryRange): string {
  const d = new Date(unixSec * 1000);
  if (Number.isNaN(d.getTime())) return '';
  try {
    if (range === '1d' || range === '1w') {
      return new Intl.DateTimeFormat('tr-TR', {
        day: '2-digit',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
      }).format(d);
    }
    return new Intl.DateTimeFormat('tr-TR', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    }).format(d);
  } catch {
    return d.toISOString().slice(0, 10);
  }
}

function extractUnixTime(t: Time | undefined): number | null {
  if (typeof t === 'number' && Number.isFinite(t)) return t;
  if (t && typeof t === 'object' && 'year' in t && 'month' in t && 'day' in t) {
    return Math.floor(Date.UTC(t.year, t.month - 1, t.day) / 1000);
  }
  return null;
}

export const AssetPriceChart: React.FC<AssetPriceChartProps> = ({
  symbol,
  currency = 'USD',
  decimals = 2,
  height = 190,
}) => {
  const [range, setRange] = useState<AssetHistoryRange>('1m');
  const [data, setData] = useState<AssetHistoryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryToken, setRetryToken] = useState(0);
  const [hovered, setHovered] = useState<HoveredPoint | null>(null);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<'Area'> | null>(null);

  useEffect(() => {
    setRange('1m');
    setHovered(null);
  }, [symbol]);

  const handleRetry = useCallback(() => {
    setRetryToken((prev) => prev + 1);
  }, []);

  useEffect(() => {
    if (!symbol) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    setHovered(null);

    apiClient
      .getAssetHistory(symbol, range)
      .then((res) => {
        if (!cancelled) {
          setData(res);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          const msg =
            err instanceof ApiError
              ? err.message
              : 'Fiyat geçmişi yüklenemedi. Lütfen tekrar deneyin.';
          setError(msg);
          setData(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [symbol, range, retryToken]);

  const normalizedPoints = data?.points ? normalizeHistoryPoints(data.points) : [];
  const hasPoints = normalizedPoints.length > 0;
  const effectiveCurrency: string = data?.currency ?? currency;

  const isPositive = (() => {
    if (typeof data?.change_pct === 'number' && Number.isFinite(data.change_pct)) {
      return data.change_pct >= 0;
    }
    if (normalizedPoints.length >= 2) {
      return normalizedPoints[normalizedPoints.length - 1].value >= normalizedPoints[0].value;
    }
    return true;
  })();

  // Grafik kurulumu (canvas-safe pattern, jsdom'da sessizce düşer)
  useEffect(() => {
    const el = containerRef.current;
    if (!el || !hasPoints) return;
    if (typeof window.matchMedia !== 'function') return;

    let chart: IChartApi | null = null;
    try {
      const probeCanvas = document.createElement('canvas');
      if (!probeCanvas.getContext || !probeCanvas.getContext('2d')) return;

      chart = createChart(el, {
        width: el.clientWidth || 380,
        height,
        layout: {
          background: { type: ColorType.Solid, color: '#0a1019' },
          textColor: '#94a3b8',
          attributionLogo: false,
        },
        grid: {
          vertLines: { color: 'rgba(25, 36, 54, 0.7)' },
          horzLines: { color: 'rgba(25, 36, 54, 0.7)' },
        },
        rightPriceScale: {
          borderColor: '#223047',
        },
        timeScale: {
          borderColor: '#223047',
          timeVisible: range === '1d' || range === '1w',
          secondsVisible: false,
        },
        crosshair: {
          vertLine: { color: 'rgba(148, 163, 184, 0.45)', labelBackgroundColor: '#1e293b' },
          horzLine: { color: 'rgba(148, 163, 184, 0.35)', labelBackgroundColor: '#1e293b' },
        },
      });

      const lineColor = isPositive ? '#10b981' : '#ef4444';
      const topColor = isPositive ? 'rgba(16, 185, 129, 0.28)' : 'rgba(239, 68, 68, 0.28)';
      const bottomColor = isPositive ? 'rgba(16, 185, 129, 0.00)' : 'rgba(239, 68, 68, 0.00)';

      const series = chart.addSeries(AreaSeries, {
        lineColor,
        topColor,
        bottomColor,
        lineWidth: 2,
        priceLineVisible: false,
      });

      series.setData(normalizedPoints);
      chart.timeScale().fitContent();

      const handleCrosshairMove = (param: MouseEventParams<Time>) => {
        if (!param.point || !param.time) {
          setHovered(null);
          return;
        }
        const seriesVal = param.seriesData.get(series);
        if (!seriesVal || typeof seriesVal !== 'object' || !('value' in seriesVal)) {
          setHovered(null);
          return;
        }
        const numVal = Number((seriesVal as { value: number }).value);
        const unixSec = extractUnixTime(param.time);
        if (unixSec !== null && Number.isFinite(numVal)) {
          setHovered({ time: unixSec, value: numVal });
        } else {
          setHovered(null);
        }
      };

      chart.subscribeCrosshairMove(handleCrosshairMove);

      chartRef.current = chart;
      seriesRef.current = series;

      const activeChart = chart;
      const ro =
        typeof ResizeObserver !== 'undefined'
          ? new ResizeObserver((entries) => {
              const rect = entries[0]?.contentRect;
              if (rect && rect.width > 0) {
                activeChart.applyOptions({ width: Math.floor(rect.width) });
              }
            })
          : null;
      ro?.observe(el);

      return () => {
        activeChart.unsubscribeCrosshairMove(handleCrosshairMove);
        ro?.disconnect();
        activeChart.remove();
        chartRef.current = null;
        seriesRef.current = null;
      };
    } catch {
      return;
    }
  }, [hasPoints, data, range, isPositive, height]);

  const changePct =
    typeof data?.change_pct === 'number' && Number.isFinite(data.change_pct)
      ? data.change_pct
      : null;
  const periodLow =
    typeof data?.period_low === 'number' && Number.isFinite(data.period_low)
      ? data.period_low
      : null;
  const periodHigh =
    typeof data?.period_high === 'number' && Number.isFinite(data.period_high)
      ? data.period_high
      : null;

  return (
    <section
      className="asset-detail-section asset-price-chart-section"
      aria-label="Fiyat Grafiği"
      data-testid="asset-price-chart"
    >
      <div className="asset-chart-card">
        <div className="asset-chart-top">
          <div className="asset-chart-summary" data-testid="asset-chart-summary">
            {hovered ? (
              <div className="asset-chart-hover-readout" data-testid="asset-price-chart-hover">
                <strong className="mono asset-chart-hover-price">
                  {formatChartPrice(hovered.value, effectiveCurrency, decimals)}
                </strong>
                <span className="asset-chart-hover-date mono">
                  {formatHoverDate(hovered.time, range)}
                </span>
              </div>
            ) : (
              <div className="asset-chart-metrics">
                {changePct !== null && (
                  <span
                    className={`asset-chart-return mono ${changePct >= 0 ? 'pos' : 'neg'}`}
                    data-testid="asset-chart-return"
                  >
                    {formatTurkishSignedPct(changePct)}
                  </span>
                )}
                {periodLow !== null && periodHigh !== null && (
                  <div className="asset-chart-hl mono">
                    <span>
                      Düşük: <strong>{formatChartPrice(periodLow, effectiveCurrency, decimals)}</strong>
                    </span>
                    <span className="asset-chart-sep">·</span>
                    <span>
                      Yüksek: <strong>{formatChartPrice(periodHigh, effectiveCurrency, decimals)}</strong>
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>

          <div
            className="asset-chart-ranges"
            role="group"
            aria-label="Fiyat grafiği zaman aralığı"
          >
            {HISTORY_RANGES.map((item) => {
              const active = range === item.key;
              return (
                <button
                  key={item.key}
                  type="button"
                  aria-pressed={active}
                  className={`asset-chart-range-btn mono ${active ? 'active' : ''}`}
                  onClick={() => setRange(item.key)}
                >
                  {item.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="asset-chart-stage" style={{ minHeight: height }}>
          {loading ? (
            <div
              className="asset-chart-skeleton"
              style={{ height }}
              data-testid="asset-price-chart-loading"
              aria-label="Fiyat grafiği yükleniyor"
            />
          ) : error ? (
            <div className="asset-chart-error" data-testid="asset-price-chart-error">
              <p>{error}</p>
              <button
                type="button"
                className="btn asset-chart-retry-btn"
                onClick={handleRetry}
              >
                Tekrar Dene
              </button>
            </div>
          ) : !hasPoints ? (
            <div className="asset-chart-empty" data-testid="asset-price-chart-empty">
              <span>Bu dönem için fiyat geçmişi verisi bulunamadı.</span>
              {data?.note && <span className="asset-chart-note">{data.note}</span>}
            </div>
          ) : (
            <div
              ref={containerRef}
              className="asset-chart-canvas"
              style={{ height }}
              role="img"
              aria-label={`${symbol} ${range} fiyat grafiği`}
            />
          )}
        </div>

        {!loading && !error && hasPoints && data?.note && (
          <div className="asset-chart-footnote" data-testid="asset-price-chart-note">
            {data.note}
          </div>
        )}
      </div>
    </section>
  );
};

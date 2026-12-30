import { useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import type { EquityPoint, EquityRange } from '../types/api';
import { formatUsd } from '../utils/format';
import { EquityCurveChart } from './EquityCurveChart';
import { EquityPeriod } from './EquityPeriod';
import './PortfolioChart.css';

const periods = [
  ['1d', '1 gün'], ['7d', '7 gün'], ['30d', '30 gün'], ['all', 'Tümü'],
] as const;

export function PortfolioChart({ refreshKey }: { refreshKey: number }) {
  const [range, setRange] = useState<EquityRange>('7d');
  const [points, setPoints] = useState<EquityPoint[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const result = await apiClient.getEquityCurve(range, 'USER');
        if (!active) return;
        setPoints(result.points);
        setFailed(false);
      } catch {
        if (active) setFailed(true);
      }
    };
    void load();
    const timer = window.setInterval(load, 60_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [range, refreshKey, retry]);

  return (
    <section className="portfolio-chart" aria-label="Portföy geçmişi">
      <div className="portfolio-chart-heading">
        <h2>Portföy değeri · USD</h2>
        <div role="group" aria-label="Grafik dönemi">
          {periods.map(([id, label]) => (
            <button key={id} type="button" aria-pressed={range === id} onClick={() => {
              if (range === id) return;
              setPoints(null);
              setFailed(false);
              setRange(id);
            }}>{label}</button>
          ))}
        </div>
      </div>
      {failed ? (
        <div className="portfolio-chart-message" role="alert">
          Grafik yüklenemedi.
          <button type="button" onClick={() => {
            setPoints(null);
            setFailed(false);
            setRetry(n => n + 1);
          }}>Tekrar dene</button>
        </div>
      ) : points && points.length > 1 ? (
        <>
          <EquityCurveChart points={points} height={192}
            ariaLabel={`Portföy değeri, başlangıç ${formatUsd(points[0].value)}, son ${formatUsd(points[points.length - 1].value)}`} />
          <EquityPeriod series={[points]} />
        </>
      ) : (
        <div className="portfolio-chart-message" role="status">
          {!points ? 'Grafik yükleniyor…' : points.length === 0 ? 'Bu dönemde kayıt yok.' : (
            <>
              <strong>İlk değer {formatUsd(points[0].value)}</strong>
              Bir sonraki ölçümle grafik oluşacak.
            </>
          )}
        </div>
      )}
    </section>
  );
}

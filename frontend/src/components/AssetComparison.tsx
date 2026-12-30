import { useEffect, useRef, useState } from 'react';
import { ColorType, createChart, LineSeries, type UTCTimestamp } from 'lightweight-charts';
import { apiClient } from '../api/client';
import type { SpotStockItem } from '../types/api';
import { compareHistory } from '../utils/compareHistory';
import { formatPct } from '../utils/format';
import './assetComparison.css';

const periods = [['1m', '1 ay'], ['3m', '3 ay'], ['1y', '1 yıl']] as const;
type Range = typeof periods[number][0];
type Lines = ReturnType<typeof compareHistory>;
const colors = ['#34d399', '#93c5fd', '#fbbf24'];
const date = new Intl.DateTimeFormat('tr-TR', { dateStyle: 'medium', timeZone: 'UTC' });

function ReturnChart({ lines }: { lines: Lines }) {
  const canvas = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!canvas.current || typeof ResizeObserver === 'undefined') return;
    const chart = createChart(canvas.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: '#0f1622' }, textColor: '#a8b8ce' },
      grid: { vertLines: { visible: false }, horzLines: { color: '#223047' } },
      localization: { locale: 'tr-TR', priceFormatter: (value: number) => formatPct(value) },
      handleScroll: false,
      handleScale: false,
    });
    lines.forEach(({ points }, index) => {
      const line = chart.addSeries(LineSeries, {
        color: colors[index], lineWidth: 2, priceLineVisible: false, lastValueVisible: false,
      });
      line.setData(points.map(({ time, value }) => ({ time: time as UTCTimestamp, value })));
    });
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [lines]);
  return <div ref={canvas} role="img" aria-label="USD bazında fiyat değişimi" className="compare-plot" />;
}

function Results({ symbols }: { symbols: string[] }) {
  const [range, setRange] = useState<Range>('1m');
  const [retry, setRetry] = useState(0);
  const [lines, setLines] = useState<Lines>();
  const [error, setError] = useState('');
  useEffect(() => {
    setLines(undefined);
    setError('');
    if (symbols.length < 2) return;
    let active = true;
    async function load() {
      try {
        // Gram altın, ons fiyatından türetiliyor. USD getirisinde gram/ons
        // çarpanı sadeleşir, bugünkü kurla doldurulmuş gram verisi kullanılmaz.
        const sources = symbols.map(symbol => symbol === 'XAUTRY_GR' ? 'XAUUSD' : symbol);
        const data = await Promise.all(Array.from(new Set(sources), symbol => apiClient.getAssetHistory(symbol, range)));
        const histories = symbols.map((symbol, index) => {
          const source = sources[index];
          const item = data.find(history => history.symbol === source);
          if (!item) throw new Error(symbol + ' için veri alınamadı.');
          return { ...item, symbol };
        });
        if (!active) return;
        const fx = histories.some(item => item.currency === 'TRY')
          ? await apiClient.getAssetHistory('TRY=X', range)
          : undefined;
        if (active) setLines(compareHistory(histories, fx));
      } catch (err) {
        if (active) setError(err instanceof Error && !(err instanceof TypeError)
          ? err.message : 'Fiyatlar alınamadı.');
      }
    }
    void load();
    return () => { active = false; };
  }, [symbols, range, retry]);

  const timeline = lines?.[0].points;
  return (
    <div className="compare-results">
      <div className="compare-bar">
        <strong>USD bazında değişim</strong>
        <div role="group" aria-label="Karşılaştırma dönemi">
          {periods.map(([id, label]) => (
            <button type="button" key={id} aria-pressed={range === id}
              onClick={() => setRange(id)}>{label}</button>
          ))}
        </div>
      </div>
      {symbols.length < 2 ? (
        <p role="status">{symbols.length ? 'Bir varlık daha seç.' : 'Grafik için listeden iki veya üç varlık seç.'}</p>
      ) : error ? (
        <p role="alert">{error} <button type="button" className="market-action"
          onClick={() => setRetry(value => value + 1)}>Tekrar dene</button></p>
      ) : lines && timeline ? (
        <>
          <div className="compare-legend" aria-live="polite">
            {lines.map(({symbol, change}, index) => (
              <span key={symbol} style={{ color: colors[index] }}>
                {symbol} <strong>{formatPct(change, { signed: true })}</strong>
              </span>
            ))}
          </div>
          <ReturnChart lines={lines} />
          <p>{date.format(timeline[0].time * 1000)} – {date.format(timeline[timeline.length - 1].time * 1000)}
            {' · '}Ortak işlem günleri. İlk gün %0 kabul edilir.
            {lines.some(line => line.symbol === 'XAUTRY_GR') && ' Gram altın için geçmiş ons fiyatı kullanılır.'}
          </p>
        </>
      ) : <p role="status">Fiyatlar yükleniyor…</p>}
    </div>
  );
}

function searchKey(text: string) {
  return text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ı/g, 'i');
}

export function AssetComparison({ assets, onClose }: {
  assets: Pick<SpotStockItem, 'display_name' | 'symbol'>[];
  onClose: () => void;
}) {
  const [query, setQuery] = useState('');
  const [symbols, setSymbols] = useState<string[]>([]);
  const key = searchKey(query.trim());
  const matches = assets.filter(item => searchKey(item.symbol + ' ' + item.display_name).includes(key));
  const remove = (symbol: string) => setSymbols(current => current.filter(item => item !== symbol));

  return (
    <section className="asset-comparison market-list" aria-label="Varlık karşılaştırma">
      <div className="compare-bar">
        <h2>Varlıkları karşılaştır</h2>
        <button type="button" className="market-action" onClick={onClose}>Listeye dön</button>
      </div>
      <div className="compare-grid">
        <div className="compare-picker">
          <label className="market-search">
            <input type="search" aria-label="Karşılaştırılacak varlık ara" placeholder="Ad veya sembol ara"
              value={query} onChange={event => setQuery(event.target.value)} />
          </label>
          {symbols.length > 0 && (
            <div className="compare-picked">
              {symbols.map(symbol => (
                <button key={symbol} type="button" onClick={() => remove(symbol)}
                  aria-label={symbol + ' seçimini kaldır'}>{symbol} ×</button>
              ))}
            </div>
          )}
          <div className="compare-list" role="group" aria-label="En fazla üç varlık seç">
            {matches.map(({symbol, display_name}) => {
              const checked = symbols.includes(symbol);
              return (
                <label key={symbol}>
                  <input type="checkbox" checked={checked} disabled={!checked && symbols.length >= 3}
                    onChange={() => {
                      if (checked) remove(symbol);
                      else {
                        setSymbols(current => [...current, symbol]);
                        setQuery('');
                      }
                    }} />
                  <strong>{symbol}</strong>
                  <span title={display_name}>{display_name}</span>
                </label>
              );
            })}
            {!matches.length && <p role="status">İzleme listende eşleşen varlık yok.</p>}
          </div>
        </div>
        <Results symbols={symbols} />
      </div>
    </section>
  );
}

import { useEffect, useState } from 'react';
import type { DailyPerformance, PositionItem } from '../types/api';
import { apiClient, ApiError } from '../api/client';
import { formatPct, formatUsd } from '../utils/format';
import { AssistantMarkdown } from './AssistantMarkdown';
import { KapNews } from './KapNews';
import './daily.css';

const istanbul = new Intl.DateTimeFormat('tr-TR', {
  timeZone: 'Europe/Istanbul', hour: '2-digit', minute: '2-digit',
});
const signed = (n: number) => formatUsd(n, { signed: true });

export function useDailyPerformance(refreshKey: number) {
  const [data, setData] = useState<DailyPerformance | null>(null);
  const [failure, setFailure] = useState<{ market: boolean; message: string } | null>(null);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    let timer: number;
    async function load() {
      try {
        const daily = await apiClient.getDailyPerformance();
        if (!active) return;
        setData(daily);
        setFailure(null);
      } catch (error) {
        if (!active) return;
        setData(null);
        const market = error instanceof ApiError && error.status === 503 && error.code === 'MARKET_UNAVAILABLE';
        setFailure({
          market,
          message: market ? error.message : 'Günlük sonuç şu anda alınamıyor.',
        });
      }
      timer = window.setTimeout(load, 60_000);
    }
    void load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [refreshKey, retry]);
  return { data, failure, reload: () => { setFailure(null); setRetry(n => n + 1); } };
}

async function marketFacts(positions: PositionItem[]) {
  try {
    const list = await apiClient.getSpotWatchlist();
    const fresh = (list.assets ?? [...list.stocks, ...(list.crypto ?? [])]).filter(s =>
      !s.stale && Number.isFinite(s.price_local) && s.price_local > 0 &&
      Number.isFinite(s.change_pct) && s.change_pct !== 0);
    const held = new Set(positions.filter(p => p.status === 'OPEN').map(p => p.symbol));
    const owned = fresh.filter(s => held.has(s.symbol));
    const sorted = (owned.length ? owned : fresh).sort((a, b) => b.change_pct - a.change_pct);
    if (!sorted.length) return '';
    const top = sorted[0], bottom = sorted[sorted.length - 1];
    const movers = [];
    if (top.change_pct > 0) movers.push('en çok yükselen ' + top.symbol + ' ' + formatPct(top.change_pct, { signed: true }));
    if (bottom.change_pct < 0) movers.push('en çok düşen ' + bottom.symbol + ' ' + formatPct(bottom.change_pct));
    return (owned.length ? ' İzleme listendeki açık pozisyonlar arasında ' : ' İzleme listende ') +
      movers.join(', ') + '.';
  } catch {
    return '';
  }
}

function DailyBrief({ daily, positions }: { daily: DailyPerformance; positions: PositionItem[] }) {
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<{ text: string; source: string }>();
  const [failed, setFailed] = useState(false);

  async function create() {
    const at = istanbul.format(new Date());
    const ranked = daily.contributions.filter(item => item.pnl_usd !== 0)
      .sort((a, b) => Math.abs(b.pnl_usd) - Math.abs(a.pnl_usd));
    const leaders = ranked.slice(0, 5).map(item => item.symbol + ' ' + signed(item.pnl_usd));
    setBusy(true);
    setFailed(false);
    setAnswer(undefined);
    const facts = 'İstanbul saatiyle ' + istanbul.format(new Date(daily.since)) + ' itibarıyla ölçüm başladı. ' +
      'Günlük net sonuç ' + signed(daily.pnl_usd) + '. ' +
      (leaders.length ? 'En büyük katkılar ' + leaders.join(', ') + '. ' : 'Varlık bazında değişim yok. ') +
      (daily.other_usd ? 'Diğer etkiler ' + signed(daily.other_usd) + '.' : '') +
      await marketFacts(positions);
    try {
      const result = await apiClient.askAssistant(
        'Bugünün portföy özetini Türkçe, en fazla üç kısa cümlede yaz. Yalnızca aşağıdaki ölçümleri kullan. ' +
        'Sermaye değişimi hariçtir. Öneri, haber, tahmin veya neden uydurma. ' + facts,
      );
      setAnswer(result.engine_mode === 'LLM' && result.answer_tr?.trim()
        ? { source: 'Yapay zekâ · ' + at, text: result.answer_tr }
        : { source: 'Yerel özet · ' + at, text: facts });
    } catch {
      setFailed(true);
      setAnswer({ source: 'Yerel özet · ' + at, text: facts });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <button className="daily-action" type="button" disabled={busy} onClick={create}>
        {busy ? 'Özet hazırlanıyor…' : answer ? 'Özeti yenile' : 'YZ ile günü özetle'}
      </button>
      {failed && <p role="alert">Asistana ulaşılamadı. Özeti yenileyerek tekrar deneyebilirsin.</p>}
      {answer && <div role="status">
        <small>{answer.source}</small>
        <AssistantMarkdown content={answer.text} />
      </div>}
    </div>
  );
}

type ReportProps = ReturnType<typeof useDailyPerformance> & { positions: PositionItem[] };

export function DailyReport({ data, failure, reload, positions }: ReportProps) {
  const [news, setNews] = useState(false);
  const holdings = Array.from(new Set(positions
    .filter(p => p.asset_type === 'BIST_STOCK' && p.status === 'OPEN')
    .map(p => p.symbol))).sort().join(',');
  return (
    <details className="daily-report">
      <summary>
        <span>Bugünkü kâr / zarar</span>
        <strong data-sign={data && Math.sign(data.pnl_usd)}>
          {data ? signed(data.pnl_usd) : failure?.market ? 'Fiyat bekleniyor' : failure ? 'Veri yok' : '…'}
        </strong>
      </summary>
      {failure && <>
        <p role="status">{failure.message} Bir dakika içinde otomatik olarak tekrar denenecek.</p>
        <button type="button" className="daily-action" onClick={reload}>Tekrar dene</button>
      </>}
      {data && <>
        <p>İlk ölçüm {istanbul.format(new Date(data.since))} (İstanbul) · Eklenen sermaye hariç</p>
        <dl>
          {data.contributions.map(item => <div key={item.symbol}>
            <dt>{item.symbol}</dt>
            <dd data-sign={Math.sign(item.pnl_usd)}>{signed(item.pnl_usd)}</dd>
          </div>)}
          {data.other_usd !== 0 && <div>
            <dt>Diğer etkiler</dt>
            <dd data-sign={Math.sign(data.other_usd)}>{signed(data.other_usd)}</dd>
          </div>}
        </dl>
        <DailyBrief key={data.since} daily={data} positions={positions} />
      </>}
      <button type="button" className="daily-action" aria-expanded={news} onClick={() => setNews(!news)}>
        KAP bildirimleri {news ? '−' : '+'}
      </button>
      {news && <KapNews key={holdings} holdings={holdings} />}
    </details>
  );
}

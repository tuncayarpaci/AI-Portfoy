import { useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import type { KapDisclosureItem } from '../types/api';

type Disclosure = KapDisclosureItem & { symbol: string };
const ticker = (symbol: string) => symbol.toUpperCase().replace(/\.IS$/, '');

function kapLink(raw: string | null) {
  if (!raw) return null;
  try {
    const url = new URL(raw);
    return url.protocol === 'https:' && /(^|\.)kap\.org\.tr$/.test(url.hostname) ? url.href : null;
  } catch {
    return null;
  }
}

// KAP dates may be day-first or ISO.
function dateKey(item: Disclosure) {
  return (item.published_at || '').replace(/^(\d{2})[./](\d{2})[./](\d{4})/, '$3-$2-$1');
}

export function KapNews({ holdings }: { holdings: string }) {
  const [watch, setWatch] = useState(false);
  const [retry, setRetry] = useState(0);
  const [items, setItems] = useState<Disclosure[]>([]);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [limit, setLimit] = useState(5);

  useEffect(() => {
    let active = true;
    async function load() {
      setBusy(true);
      setFailed(false);
      setItems([]);
      setLimit(5);
      const records = new Map<string, Disclosure>();
      try {
        let queue = holdings.split(',').filter(Boolean);
        if (watch) {
          const list = await apiClient.getSpotWatchlist();
          queue = Array.from(new Set((list.assets ?? list.stocks)
            .filter(s => s.asset_type === 'BIST_STOCK' || s.market === 'BIST')
            .map(s => s.symbol)));
        }
        async function worker() {
          while (active && queue.length) {
            const symbol = queue.shift()!;
            try {
              const data = await apiClient.getAssetFundamentals(symbol);
              for (const item of data.kap_disclosures ?? []) {
                if (!item.title || (item.symbol && ticker(item.symbol) !== ticker(symbol))) continue;
                const url = kapLink(item.url);
                const key = url || [symbol, item.published_at, item.title].join('/');
                records.set(key, { ...item, symbol, url });
              }
            } catch {
              if (active) setFailed(true);
            }
          }
        }
        await Promise.all([worker(), worker()]);
        if (active) setItems([...records.values()].sort((a, b) => dateKey(b).localeCompare(dateKey(a))));
      } catch {
        if (active) setFailed(true);
      } finally {
        if (active) setBusy(false);
      }
    }
    void load();
    return () => { active = false; };
  }, [holdings, watch, retry]);

  return (
    <div className="kap-news">
      <div className="daily-switch" role="group" aria-label="KAP kaynağı">
        <button type="button" aria-pressed={!watch} onClick={() => setWatch(false)}>Portföyüm</button>
        <button type="button" aria-pressed={watch} onClick={() => setWatch(true)}>İzleme listem</button>
      </div>
      {busy ? <p role="status">Bildirimler yükleniyor…</p> :
        !items.length && !failed && <p>{!watch && !holdings.length
          ? 'Portföyünde BIST hissesi yok.' : 'Bu listede KAP bildirimi bulunamadı.'}</p>}
      {!busy && failed && <p role="alert">
        Bazı bildirimler alınamadı. <button type="button" className="daily-action"
          onClick={() => setRetry(n => n + 1)}>Tekrar dene</button>
      </p>}
      {items.slice(0, limit).map(item => (
        <article key={item.url || [item.symbol, item.published_at, item.title].join('/')}>
          <small>{item.symbol} · KAP · {item.published_at || 'Tarih belirtilmemiş'}</small>
          {item.url ? <a href={item.url} target="_blank" rel="noopener noreferrer">{item.title} ↗</a> : item.title}
        </article>
      ))}
      {items.length > limit && <button type="button" className="daily-action"
        onClick={() => setLimit(limit + 5)}>Daha fazla göster</button>}
    </div>
  );
}

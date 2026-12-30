import type { TabId } from '../types/api';

interface NavigationProps {
  activeTab: TabId;
  onSelectTab: (tab: TabId) => void;
}

const destinations = [
  { id: 'portfolio', label: 'Portföyüm', icon: 'M3 7h18v13H3z M3 7V5l14-3v5 M21 11h-6v5h6' },
  { id: 'spot', label: 'Piyasalar', icon: 'M3 19h18 M3 14l6-6 4 4 8-8 M15 4h6v6' },
  { id: 'arena', label: 'Arena', icon: 'M6 3h12v5a6 6 0 0 1-12 0z M6 5H2q0 7 5 7 M18 5h4q0 7-5 7 M12 14v6 M7 21h10' },
  { id: 'more', label: 'Diğer', icon: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z' },
] as const;

const tools = [
  { id: 'vault', name: 'Faiz kasası', description: 'Dolar ve Türk lirası birikimlerini yönet.' },
  { id: 'crypto', name: 'Kripto opsiyonları', description: '15 dakikalık sanal işlemleri takip et.' },
  { id: 'backtest', name: 'Strateji testi', description: 'Stratejini geçmiş verilerle değerlendir.' },
] as const;

export function MainNav({ activeTab, onSelectTab }: NavigationProps) {
  const current = tools.some(tool => tool.id === activeTab) ? 'more' : activeTab;
  return (
    <nav className="main-nav" aria-label="Ana menü">
      {destinations.map(({ id, label, icon }) => (
        <button
          key={id}
          type="button"
          aria-current={current === id ? 'page' : undefined}
          onClick={() => onSelectTab(id)}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d={icon} />
          </svg>
          {label}
        </button>
      ))}
    </nav>
  );
}

export function MoreTools({ onSelectTab, latencyMs }: Pick<NavigationProps, 'onSelectTab'> & { latencyMs: number | null }) {
  return (
    <section className="more-tools">
      <h2>Diğer araçlar</h2>
      {tools.map(({ id, name, description }) => (
        <button key={id} type="button" onClick={() => onSelectTab(id)}>
          <strong>{name}</strong>
          <span>{description}</span>
          <span aria-hidden="true">→</span>
        </button>
      ))}
      <details>
        <summary>Veri kaynakları</summary>
        <p>Binance 7/24 · Yahoo önbelleği · Veri gecikmesi {latencyMs === null ? '—' : latencyMs + ' ms'}</p>
      </details>
    </section>
  );
}

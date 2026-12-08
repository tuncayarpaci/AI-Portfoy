import React from 'react';
import type { TabId } from '../types/api';

export interface MobileBottomNavProps {
  activeTab: TabId;
  onSelectTab: (tab: TabId) => void;
  onOpenQuickTrade: () => void;
}

export const MobileBottomNav: React.FC<MobileBottomNavProps> = ({
  activeTab,
  onSelectTab,
  onOpenQuickTrade,
}) => {
  const isArena = activeTab === 'arena';
  const isPortfolio = activeTab === 'portfolio' || activeTab === 'crypto' || activeTab === 'backtest';
  const isMarkets = activeTab === 'spot';
  const isVault = activeTab === 'vault';

  return (
    <nav className="mobile-bottom-nav" aria-label="Mobil Alt Gezinme">
      <button
        type="button"
        className="mobile-nav-btn"
        aria-current={isArena ? 'page' : undefined}
        data-active={isArena ? 'true' : 'false'}
        onClick={() => onSelectTab('arena')}
      >
        <svg className="mobile-nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M14.5 17.5 3 6V3h3l11.5 11.5" />
          <path d="M13 19l6-6" />
          <path d="M16 16l4 4" />
          <path d="M19 21l2-2" />
          <path d="M9.5 17.5 21 6V3h-3L6.5 14.5" />
        </svg>
        <span>Arena</span>
      </button>

      <button
        type="button"
        className="mobile-nav-btn"
        aria-current={isPortfolio ? 'page' : undefined}
        data-active={isPortfolio ? 'true' : 'false'}
        onClick={() => onSelectTab('portfolio')}
      >
        <svg className="mobile-nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M21 12V7H5a2 2 0 0 1 0-4h14v4" />
          <path d="M3 5v14a2 2 0 0 0 2 2h16v-5" />
          <path d="M18 12a2 2 0 0 0 0 4h4v-4Z" />
        </svg>
        <span>Portföy</span>
      </button>

      <button
        type="button"
        className="mobile-nav-btn mobile-nav-trade-cta"
        aria-label="Hızlı Al / Sat"
        onClick={onOpenQuickTrade}
      >
        <svg className="mobile-nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M7 10l5-5 5 5" />
          <path d="M17 14l-5 5-5-5" />
        </svg>
        <span>Al / Sat</span>
      </button>

      <button
        type="button"
        className="mobile-nav-btn"
        aria-current={isMarkets ? 'page' : undefined}
        data-active={isMarkets ? 'true' : 'false'}
        onClick={() => onSelectTab('spot')}
      >
        <svg className="mobile-nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M3 3v18h18" />
          <path d="m19 9-5 5-4-4-3 3" />
        </svg>
        <span>Piyasalar</span>
      </button>

      <button
        type="button"
        className="mobile-nav-btn"
        aria-current={isVault ? 'page' : undefined}
        data-active={isVault ? 'true' : 'false'}
        onClick={() => onSelectTab('vault')}
      >
        <svg className="mobile-nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M3 21h18" />
          <path d="M3 10h18" />
          <path d="M5 6l7-3 7 3" />
          <path d="M6 10v11" />
          <path d="M10 10v11" />
          <path d="M14 10v11" />
          <path d="M18 10v11" />
        </svg>
        <span>Faiz</span>
      </button>
    </nav>
  );
};

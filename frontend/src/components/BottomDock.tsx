import React from 'react';
import type { PortfolioId, PositionItem, TradeItem } from '../types/api';
import { PositionsHistoryTable } from './PositionsHistoryTable';

interface BottomDockProps {
  portfolioFilter: PortfolioId;
  onChangePortfolioFilter: (portfolioId: PortfolioId) => void;
  openPositions: PositionItem[];
  closedPositions: PositionItem[];
  trades: TradeItem[];
  onActionSuccess: (message: string) => void;
  onActionError: (message: string) => void;
  onInspectPosition?: (pos: PositionItem) => void;
}

export const BottomDock: React.FC<BottomDockProps> = ({
  portfolioFilter,
  onChangePortfolioFilter,
  openPositions,
  closedPositions,
  trades,
  onActionSuccess,
  onActionError,
  onInspectPosition,
}) => {
  return (
    <section className="bottom-grid" aria-label="Pozisyonlar ve İşlem Geçmişi">
      <PositionsHistoryTable
        portfolioFilter={portfolioFilter}
        onChangePortfolioFilter={onChangePortfolioFilter}
        openPositions={openPositions}
        closedPositions={closedPositions}
        trades={trades}
        onActionSuccess={onActionSuccess}
        onActionError={onActionError}
        onInspectPosition={onInspectPosition}
      />
    </section>
  );
};

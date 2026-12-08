import { useCallback, useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import type {
  EquityPoint,
  EquityRange,
  PortfolioId,
  PortfolioSettings,
  PortfolioSummary,
  PositionItem,
  TradeItem,
} from '../types/api';

export interface UsePortfolioResult {
  summary: PortfolioSummary | null;
  settings: PortfolioSettings | null;
  userOpenPositions: PositionItem[];
  dockPortfolio: PortfolioId;
  setDockPortfolio: (portfolioId: PortfolioId) => void;
  openPositions: PositionItem[];
  closedPositions: PositionItem[];
  trades: TradeItem[];
  equityPoints: EquityPoint[];
  equityRange: EquityRange;
  setEquityRange: (range: EquityRange) => void;
  loading: boolean;
  refreshAll: () => Promise<void>;
  refreshEquityCurve: (range?: EquityRange) => Promise<void>;
}

export interface UsePortfolioOptions {
  enabled?: boolean;
  isAdmin?: boolean;
}

export function usePortfolio(options?: UsePortfolioOptions): UsePortfolioResult {
  const enabled = options?.enabled ?? true;
  const isAdmin = options?.isAdmin ?? true;
  const [summary, setSummary] = useState<PortfolioSummary | null>(null);
  const [settings, setSettings] = useState<PortfolioSettings | null>(null);
  const [userOpenPositions, setUserOpenPositions] = useState<PositionItem[]>([]);
  const [dockPortfolio, setDockPortfolio] = useState<PortfolioId>('USER');
  const [openPositions, setOpenPositions] = useState<PositionItem[]>([]);
  const [closedPositions, setClosedPositions] = useState<PositionItem[]>([]);
  const [trades, setTrades] = useState<TradeItem[]>([]);
  const [equityPoints, setEquityPoints] = useState<EquityPoint[]>([]);
  const [equityRange, setEquityRange] = useState<EquityRange>('7d');
  const [loading, setLoading] = useState(true);

  const refreshEquityCurve = useCallback(
    async (rangeOverride?: EquityRange) => {
      if (!enabled) return;
      const targetRange = rangeOverride ?? equityRange;
      try {
        const res = await apiClient.getEquityCurve(targetRange, dockPortfolio);
        setEquityPoints(res.points ?? []);
      } catch {
        // Mevcut grafiği koru
      }
    },
    [enabled, equityRange, dockPortfolio],
  );

  const refreshAll = useCallback(async () => {
    if (!enabled) return;
    const settingsPromise: Promise<PortfolioSettings | null> = isAdmin
      ? apiClient.getPortfolioSettings()
      : Promise.resolve(null);

    const results = await Promise.allSettled([
      apiClient.getPortfolioSummary(),
      settingsPromise,
      apiClient.getPositions('open', 'all', 'USER'),
      apiClient.getPositions('open', 'all', dockPortfolio),
      apiClient.getPositions('closed', 'all', dockPortfolio),
      apiClient.getTrades('all', 200, 0, dockPortfolio),
      apiClient.getEquityCurve(equityRange, dockPortfolio),
    ]);

    if (results[0].status === 'fulfilled') setSummary(results[0].value);
    if (results[1].status === 'fulfilled') setSettings(results[1].value);
    if (results[2].status === 'fulfilled') setUserOpenPositions(results[2].value);
    if (results[3].status === 'fulfilled') setOpenPositions(results[3].value);
    if (results[4].status === 'fulfilled') setClosedPositions(results[4].value);
    if (results[5].status === 'fulfilled') setTrades(results[5].value);
    if (results[6].status === 'fulfilled') setEquityPoints(results[6].value.points ?? []);

    setLoading(false);
  }, [enabled, isAdmin, equityRange, dockPortfolio]);

  useEffect(() => {
    if (!enabled) return;
    void refreshAll();
    const timer = window.setInterval(() => {
      void refreshAll();
    }, 10000);
    return () => window.clearInterval(timer);
  }, [enabled, refreshAll]);

  return {
    summary,
    settings,
    userOpenPositions,
    dockPortfolio,
    setDockPortfolio,
    openPositions,
    closedPositions,
    trades,
    equityPoints,
    equityRange,
    setEquityRange,
    loading,
    refreshAll,
    refreshEquityCurve,
  };
}

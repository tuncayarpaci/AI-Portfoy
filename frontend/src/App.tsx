import React, { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient, ApiError } from './api/client';
import { AlertsDrawer } from './components/AlertsDrawer';
import { AllocationBar } from './components/AllocationBar';
import { BacktestTab } from './components/BacktestTab';
import { BottomDock } from './components/BottomDock';
import { CryptoQuantTab } from './components/CryptoQuantTab';
import { DuelArenaTab } from './components/DuelArenaTab';
import { InterestVaultTab } from './components/InterestVaultTab';
import { KpiStrip } from './components/KpiStrip';
import { MobileBottomNav } from './components/MobileBottomNav';
import { MobileQuickTradeSheet } from './components/MobileQuickTradeSheet';
import { PortfolioAssistantDrawer } from './components/PortfolioAssistantDrawer';
import { SettingsModal, type SettingsModalTab } from './components/SettingsModal';
import { SpotMarketTab } from './components/SpotMarketTab';
import { Toast, type ToastMessage } from './components/Toast';
import { TopBar } from './components/TopBar';
import { useMarketStream } from './hooks/useMarketStream';
import { usePortfolio } from './hooks/usePortfolio';
import type { EquityRange, TabId } from './types/api';

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<TabId>('arena');
  const [quickTradeOpen, setQuickTradeOpen] = useState(false);
  const [quickTradeSymbol, setQuickTradeSymbol] = useState<string>('BTCUSDT');
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<SettingsModalTab>('llm');
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [alertsOpen, setAlertsOpen] = useState(false);
  const [alertInitialSymbol, setAlertInitialSymbol] = useState<string>('');
  const [triggeredAlertsCount, setTriggeredAlertsCount] = useState(0);
  const [autoTradeBusy, setAutoTradeBusy] = useState(false);
  const [aiRunBusy, setAiRunBusy] = useState(false);
  const [arenaRefreshKey, setArenaRefreshKey] = useState(0);
  const [toast, setToast] = useState<ToastMessage | null>(null);
  const toastTimerRef = useRef<number | null>(null);

  const { tick, status: streamStatus, latencyMs } = useMarketStream();
  const {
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
  } = usePortfolio();

  const showToast = useCallback((text: string, variant: 'success' | 'error' = 'success') => {
    setToast({ id: Date.now(), text, variant });
    if (toastTimerRef.current !== null) {
      window.clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = window.setTimeout(() => {
      setToast(null);
    }, 3000);
  }, []);

  useEffect(() => {
    return () => {
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
    };
  }, []);

  const handleSuccess = useCallback(
    (msg: string) => {
      showToast(msg, 'success');
      setArenaRefreshKey((k) => k + 1);
      void refreshAll();
    },
    [refreshAll, showToast],
  );

  const handleError = useCallback(
    (msg: string) => {
      showToast(msg, 'error');
    },
    [showToast],
  );

  const liveSummary = tick?.portfolio ?? summary;
  const autoTradeEnabled = liveSummary?.risk_shield?.auto_trade_enabled ?? false;
  const usdTryRate = tick?.usd_try ?? liveSummary?.usd_try_rate ?? null;
  const cashUsd = liveSummary?.cash_usd ?? 1000;
  const spotFeePct = settings?.spot_fee_pct ?? 0.1;

  const handleToggleAutoTrade = async () => {
    setAutoTradeBusy(true);
    try {
      const next = !autoTradeEnabled;
      await apiClient.setAutoTrade(next);
      handleSuccess(next ? 'Otomatik İşlem (Auto-Trade) etkinleştirildi' : 'Otomatik İşlem durduruldu');
    } catch (err) {
      handleError(err instanceof ApiError ? err.message : 'Auto-Trade durumu değiştirilemedi');
    } finally {
      setAutoTradeBusy(false);
    }
  };

  const handleRunAiTurn = useCallback(async () => {
    setAiRunBusy(true);
    try {
      const log = await apiClient.runAiTurn();
      handleSuccess(`YZ karar turu tamamlandı (${log.market_regime})`);
    } catch (err) {
      handleError(err instanceof ApiError ? err.message : 'YZ karar turu çalıştırılamadı');
    } finally {
      setAiRunBusy(false);
    }
  }, [handleError, handleSuccess]);

  const handleRangeChange = (nextRange: EquityRange) => {
    setEquityRange(nextRange);
    void refreshEquityCurve(nextRange);
  };

  const openSettingsModal = useCallback((tab: SettingsModalTab = 'llm') => {
    setSettingsTab(tab);
    setSettingsOpen(true);
  }, []);

  const handleOpenQuickTrade = useCallback((symbol = 'BTCUSDT') => {
    setQuickTradeSymbol(symbol);
    setQuickTradeOpen(true);
  }, []);

  const refreshTriggeredAlerts = useCallback(async () => {
    try {
      const res = await apiClient.getAlerts();
      setTriggeredAlertsCount(typeof res.triggered_count === 'number' ? res.triggered_count : 0);
    } catch {
      // Ağ hatasında mevcut rozet sayacını koru
    }
  }, []);

  useEffect(() => {
    void refreshTriggeredAlerts();
    const id = window.setInterval(() => {
      void refreshTriggeredAlerts();
    }, 60_000);
    return () => window.clearInterval(id);
  }, [refreshTriggeredAlerts]);

  const handleOpenAlerts = useCallback((symbol = '') => {
    setAlertInitialSymbol(symbol);
    setAlertsOpen(true);
  }, []);

  const handleCloseAlerts = useCallback(() => {
    setAlertsOpen(false);
    void refreshTriggeredAlerts();
  }, [refreshTriggeredAlerts]);

  const handleAlertsChanged = useCallback((triggered: number) => {
    setTriggeredAlertsCount(triggered);
  }, []);

  const handleAlertSuccess = useCallback(
    (msg: string) => {
      showToast(msg, 'success');
    },
    [showToast],
  );

  return (
    <div className="terminal-container" data-active-tab={activeTab}>
      <TopBar
        streamStatus={streamStatus}
        usdTryRate={usdTryRate}
        autoTradeEnabled={autoTradeEnabled}
        autoTradeBusy={autoTradeBusy}
        aiRunBusy={aiRunBusy}
        triggeredAlertsCount={triggeredAlertsCount}
        onRunAiTurn={() => void handleRunAiTurn()}
        onToggleAutoTrade={() => void handleToggleAutoTrade()}
        onOpenSettings={() => openSettingsModal('llm')}
        onOpenAssistant={() => setAssistantOpen(true)}
        onOpenAlerts={() => handleOpenAlerts('')}
      />

      <div className="portfolio-overview-strip">
        <KpiStrip summary={liveSummary} liveUsdTry={usdTryRate} loading={loading} />
        <AllocationBar allocation={liveSummary?.allocation ?? []} onJumpTab={setActiveTab} />
      </div>

      <nav className="tab-bar" aria-label="Uygulama Sekmeleri">
        <div className="tabs" role="tablist">
          <button
            type="button"
            className="tab-btn"
            role="tab"
            aria-selected={activeTab === 'arena'}
            aria-controls="panel-arena"
            onClick={() => setActiveTab('arena')}
          >
            ⚔ Sen vs YZ (Arena)
          </button>
          <button
            type="button"
            className="tab-btn"
            role="tab"
            aria-selected={activeTab === 'spot'}
            aria-controls="panel-spot"
            onClick={() => setActiveTab('spot')}
          >
            🌐 Piyasalar
          </button>
          <button
            type="button"
            className="tab-btn"
            role="tab"
            aria-selected={activeTab === 'vault'}
            aria-controls="panel-vault"
            onClick={() => setActiveTab('vault')}
          >
            🏦 Faiz Kasası <span className="tab-count">2</span>
          </button>
          <button
            type="button"
            className="tab-btn"
            role="tab"
            aria-selected={activeTab === 'crypto'}
            aria-controls="panel-crypto"
            onClick={() => setActiveTab('crypto')}
          >
            ⚡ Kripto 15dk Quant <span className="tab-count">4</span>
          </button>
          <button
            type="button"
            className="tab-btn"
            role="tab"
            aria-selected={activeTab === 'backtest'}
            aria-controls="panel-backtest"
            onClick={() => setActiveTab('backtest')}
          >
            🧪 Backtest
          </button>
        </div>

        <div className="tab-meta">
          <span className="pill pill-neutral mono">
            WS: {latencyMs !== null ? `${latencyMs}ms` : '—'}
          </span>
          <span className="pill pill-amber">Binance 7/24 + Yahoo Önbellek</span>
        </div>
      </nav>

      <main>
        {activeTab === 'arena' && (
          <DuelArenaTab
            refreshKey={arenaRefreshKey}
            aiRunBusy={aiRunBusy}
            onRunAiTurnExternal={handleRunAiTurn}
            onJumpMarkets={() => setActiveTab('spot')}
            onOpenQuickTrade={handleOpenQuickTrade}
            onOpenLlmSettings={() => openSettingsModal('llm')}
            onCreateAlert={handleOpenAlerts}
            onActionSuccess={handleSuccess}
            onActionError={handleError}
          />
        )}

        {activeTab === 'spot' && (
          <SpotMarketTab
            tick={tick}
            openPositions={userOpenPositions}
            cashUsd={cashUsd}
            spotFeePct={spotFeePct}
            onTradeSuccess={handleSuccess}
            onTradeError={handleError}
            onCreateAlert={handleOpenAlerts}
          />
        )}

        {activeTab === 'vault' && (
          <InterestVaultTab
            cashUsd={cashUsd}
            onSuccess={handleSuccess}
            onError={handleError}
          />
        )}

        {activeTab === 'crypto' && (
          <CryptoQuantTab
            tick={tick}
            cashUsd={cashUsd}
            settings={settings}
            onOrderSuccess={handleSuccess}
            onOrderError={handleError}
          />
        )}

        {activeTab === 'backtest' && (
          <BacktestTab onSuccess={handleSuccess} onError={handleError} />
        )}

        <div className="portfolio-dock-section">
          <BottomDock
            portfolioFilter={dockPortfolio}
            onChangePortfolioFilter={setDockPortfolio}
            openPositions={openPositions}
            closedPositions={closedPositions}
            trades={trades}
            equityPoints={equityPoints}
            equityRange={equityRange}
            initialBalanceUsd={liveSummary?.initial_balance_usd ?? 1000}
            currentEquityUsd={liveSummary?.equity_usd ?? 1000}
            onChangeRange={handleRangeChange}
            onActionSuccess={handleSuccess}
            onActionError={handleError}
          />

          <div className="mobile-extra-tabs" aria-label="Diğer Araçlar">
            <button
              type="button"
              className="btn"
              aria-pressed={activeTab === 'crypto'}
              onClick={() => setActiveTab('crypto')}
            >
              ⚡ 15dk Opsiyon
            </button>
            <button
              type="button"
              className="btn"
              aria-pressed={activeTab === 'backtest'}
              onClick={() => setActiveTab('backtest')}
            >
              🧪 Backtest
            </button>
          </div>
        </div>
      </main>

      <footer className="terminal-footer">
        Yalnızca sanal portföy simülasyonudur; gerçek para kullanılmaz, yatırım tavsiyesi değildir.
      </footer>

      <MobileBottomNav
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        onOpenQuickTrade={() => handleOpenQuickTrade('BTCUSDT')}
      />

      <MobileQuickTradeSheet
        open={quickTradeOpen}
        initialSymbol={quickTradeSymbol}
        tick={tick}
        openPositions={userOpenPositions}
        cashUsd={cashUsd}
        spotFeePct={spotFeePct}
        onClose={() => setQuickTradeOpen(false)}
        onSuccess={handleSuccess}
        onError={handleError}
      />

      <SettingsModal
        open={settingsOpen}
        initialTab={settingsTab}
        settings={settings}
        onClose={() => setSettingsOpen(false)}
        onSaved={handleSuccess}
        onResetDone={handleSuccess}
        onError={handleError}
      />

      <PortfolioAssistantDrawer
        open={assistantOpen}
        onClose={() => setAssistantOpen(false)}
      />

      <AlertsDrawer
        open={alertsOpen}
        initialSymbol={alertInitialSymbol}
        onClose={handleCloseAlerts}
        onAlertsChanged={handleAlertsChanged}
        onSuccess={handleAlertSuccess}
        onError={handleError}
      />

      <Toast toast={toast} />
    </div>
  );
};

export default App;

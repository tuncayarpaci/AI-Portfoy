import React, { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient, ApiError } from './api/client';
import { AdminUsersDrawer } from './components/AdminUsersDrawer';
import { AlertsDrawer } from './components/AlertsDrawer';
import { AllocationBar } from './components/AllocationBar';
import { AuthGateScreen } from './components/AuthGateScreen';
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
import type { AuthMeResponse, EquityRange, TabId } from './types/api';

export const App: React.FC = () => {
  const [authState, setAuthState] = useState<AuthMeResponse | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [authBusy, setAuthBusy] = useState(false);
  const [pendingUsersCount, setPendingUsersCount] = useState(0);
  const [adminUsersOpen, setAdminUsersOpen] = useState(false);

  const [activeTab, setActiveTab] = useState<TabId>('arena');
  const [quickTradeOpen, setQuickTradeOpen] = useState(false);
  const [quickTradeSymbol, setQuickTradeSymbol] = useState<string>('BTCUSDT');
  const [quickTradeAction, setQuickTradeAction] = useState<'BUY' | 'SELL'>('BUY');
  const [quickTradeSellAll, setQuickTradeSellAll] = useState(false);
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

  const loadAuthMe = useCallback(async (isInitial = false) => {
    if (isInitial) {
      setAuthLoading(true);
    } else {
      setAuthBusy(true);
    }
    setAuthError(null);
    try {
      const me = await apiClient.getAuthMe();
      setAuthState(me);
      setPendingUsersCount(typeof me.pending_count === 'number' ? me.pending_count : 0);
    } catch (err: unknown) {
      const msg = err instanceof ApiError ? err.message : 'Oturum durumu doğrulanamadı.';
      setAuthError(msg);
    } finally {
      setAuthLoading(false);
      setAuthBusy(false);
    }
  }, []);

  useEffect(() => {
    void loadAuthMe(true);
  }, [loadAuthMe]);

  const isTerminalReady =
    !authLoading &&
    authState !== null &&
    (!authState.auth_enabled ||
      (authState.authenticated && authState.user?.status === 'active'));

  const isAdmin = !authState?.auth_enabled || Boolean(authState?.user?.is_admin);

  const { tick, status: streamStatus, latencyMs } = useMarketStream({ enabled: isTerminalReady });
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
  } = usePortfolio({ enabled: isTerminalReady, isAdmin });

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
  const spotFeePct = settings?.spot_fee_pct ?? liveSummary?.spot_fee_pct ?? 0.1;

  const handleLogout = useCallback(async () => {
    setAuthBusy(true);
    try {
      await apiClient.logout();
      setSettingsOpen(false);
      setAdminUsersOpen(false);
      setAssistantOpen(false);
      setAlertsOpen(false);
      await loadAuthMe(false);
    } catch (err) {
      handleError(err instanceof ApiError ? err.message : 'Çıkış yapılamadı');
    } finally {
      setAuthBusy(false);
    }
  }, [handleError, loadAuthMe]);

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

  const handleOpenQuickTrade = useCallback(
    (symbol = 'BTCUSDT', options?: { initialAction?: 'BUY' | 'SELL'; sellAll?: boolean }) => {
      setQuickTradeSymbol(symbol);
      setQuickTradeAction(options?.initialAction ?? 'BUY');
      setQuickTradeSellAll(Boolean(options?.sellAll));
      setQuickTradeOpen(true);
    },
    [],
  );

  const refreshTriggeredAlerts = useCallback(async () => {
    try {
      const res = await apiClient.getAlerts();
      setTriggeredAlertsCount(typeof res.triggered_count === 'number' ? res.triggered_count : 0);
    } catch {
      // Ağ hatasında mevcut rozet sayacını koru
    }
  }, []);

  useEffect(() => {
    if (!isTerminalReady) return;
    void refreshTriggeredAlerts();
    const id = window.setInterval(() => {
      void refreshTriggeredAlerts();
    }, 60_000);
    return () => window.clearInterval(id);
  }, [isTerminalReady, refreshTriggeredAlerts]);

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

  if (authLoading) {
    return (
      <div className="auth-gate-page" data-testid="auth-gate-loading">
        <div className="auth-gate-card">
          <div className="auth-gate-brand">
            <div className="auth-gate-logo mono" aria-hidden="true">
              QP
            </div>
            <div>
              <h1 className="auth-gate-title">AI-PortFöy</h1>
              <p className="auth-gate-subtitle">Oturum kontrol ediliyor...</p>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (authError && !authState) {
    return (
      <div className="auth-gate-page" data-testid="auth-gate-error">
        <div className="auth-gate-card">
          <div className="auth-gate-brand">
            <div className="auth-gate-logo mono" aria-hidden="true">
              QP
            </div>
            <div>
              <h1 className="auth-gate-title">AI-PortFöy</h1>
              <p className="auth-gate-subtitle">Bağlantı Hatası</p>
            </div>
          </div>
          <div className="auth-gate-body">
            <p className="auth-gate-desc">{authError}</p>
            <div className="auth-gate-actions">
              <button
                type="button"
                className="btn btn-auto auth-gate-action-btn"
                onClick={() => void loadAuthMe(true)}
              >
                Tekrar Dene
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (authState?.auth_enabled && (!authState.authenticated || authState.user?.status !== 'active')) {
    const mode = !authState.authenticated
      ? 'login'
      : authState.user?.status === 'pending'
        ? 'pending'
        : 'rejected';

    return (
      <>
        <AuthGateScreen
          mode={mode}
          user={authState.user}
          googleConfigured={authState.google_configured}
          busy={authBusy}
          onRefresh={() => void loadAuthMe(false)}
          onLogout={() => void handleLogout()}
        />
        <Toast toast={toast} />
      </>
    );
  }

  return (
    <div className="terminal-container" data-active-tab={activeTab}>
      <TopBar
        streamStatus={streamStatus}
        usdTryRate={usdTryRate}
        autoTradeEnabled={autoTradeEnabled}
        autoTradeBusy={autoTradeBusy}
        aiRunBusy={aiRunBusy}
        triggeredAlertsCount={triggeredAlertsCount}
        isAdmin={isAdmin}
        authEnabled={Boolean(authState?.auth_enabled)}
        user={authState?.user ?? null}
        pendingUsersCount={pendingUsersCount}
        onRunAiTurn={() => void handleRunAiTurn()}
        onToggleAutoTrade={() => void handleToggleAutoTrade()}
        onOpenSettings={() => openSettingsModal('llm')}
        onOpenAdminUsers={() => setAdminUsersOpen(true)}
        onLogout={() => void handleLogout()}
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
            isAdmin={isAdmin}
            onRunAiTurnExternal={handleRunAiTurn}
            onJumpMarkets={() => setActiveTab('spot')}
            onOpenQuickTrade={handleOpenQuickTrade}
            onOpenLlmSettings={isAdmin ? () => openSettingsModal('llm') : undefined}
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
            isAdmin={isAdmin}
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
        initialAction={quickTradeAction}
        initialSellAll={quickTradeSellAll}
        tick={tick}
        openPositions={userOpenPositions}
        cashUsd={cashUsd}
        spotFeePct={spotFeePct}
        onClose={() => setQuickTradeOpen(false)}
        onSuccess={handleSuccess}
        onError={handleError}
      />

      {isAdmin && (
        <SettingsModal
          open={settingsOpen}
          initialTab={settingsTab}
          settings={settings}
          onClose={() => setSettingsOpen(false)}
          onSaved={handleSuccess}
          onResetDone={handleSuccess}
          onError={handleError}
        />
      )}

      {isAdmin && (
        <AdminUsersDrawer
          open={adminUsersOpen}
          onClose={() => setAdminUsersOpen(false)}
          onPendingCountChanged={setPendingUsersCount}
          onSuccess={handleAlertSuccess}
          onError={handleError}
        />
      )}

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

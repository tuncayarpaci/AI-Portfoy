import React, { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient, ApiError } from './api/client';
import { AdminUsersDrawer } from './components/AdminUsersDrawer';
import { AlertsDrawer } from './components/AlertsDrawer';
import { AllocationBar } from './components/AllocationBar';
import { AssetDetailDrawer, type AssetDetailContext } from './components/AssetDetailDrawer';
import { AuthGateScreen } from './components/AuthGateScreen';
import { BacktestTab } from './components/BacktestTab';
import { BottomDock } from './components/BottomDock';
import { CryptoQuantTab } from './components/CryptoQuantTab';
import { DuelArenaTab } from './components/DuelArenaTab';
import { InterestVaultTab } from './components/InterestVaultTab';
import { MainNav, MoreTools } from './components/MainNav';
import { PortfolioHome } from './components/PortfolioHome';
import { MobileQuickTradeSheet } from './components/MobileQuickTradeSheet';
import { PortfolioAssistantDrawer } from './components/PortfolioAssistantDrawer';
import { SettingsModal, type SettingsModalTab } from './components/SettingsModal';
import { SpotMarketTab } from './components/SpotMarketTab';
import { Toast, type ToastMessage } from './components/Toast';
import { TopBar } from './components/TopBar';
import { useMarketStream } from './hooks/useMarketStream';
import { usePortfolio } from './hooks/usePortfolio';
import type { AuthMeResponse, PositionItem, TabId } from './types/api';

export const App: React.FC = () => {
  const [authState, setAuthState] = useState<AuthMeResponse | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [authBusy, setAuthBusy] = useState(false);
  const [pendingUsersCount, setPendingUsersCount] = useState(0);
  const [adminUsersOpen, setAdminUsersOpen] = useState(false);

  const [activeTab, setActiveTab] = useState<TabId>('portfolio');
  const [portfolioDetailAsset, setPortfolioDetailAsset] = useState<AssetDetailContext | null>(null);
  useEffect(() => {
    document.documentElement.scrollTop = 0;
    setPortfolioDetailAsset(null);
  }, [activeTab]);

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
    aiSummary,
    settings,
    userOpenPositions,
    dockPortfolio,
    setDockPortfolio,
    openPositions,
    closedPositions,
    trades,
    loading,
    refreshAll,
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
  const liveAiSummary = tick?.ai_portfolio ?? aiSummary;
  const autoTradeEnabled = liveSummary?.risk_shield?.auto_trade_enabled ?? false;
  const usdTryRate = tick?.usd_try ?? liveSummary?.usd_try_rate ?? null;
  const cashUsd = liveSummary?.cash_usd ?? 1000;
  const spotCashUsd = liveSummary?.spot_cash_usd ?? liveSummary?.cash_usd ?? 0;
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

  const handleInspectPosition = useCallback(
    (pos: PositionItem) => {
      const priceLocal =
        typeof pos.mark_price === 'number' && Number.isFinite(pos.mark_price) && pos.mark_price > 0
          ? pos.mark_price
          : pos.entry_price;
      const fx =
        typeof usdTryRate === 'number' && Number.isFinite(usdTryRate) && usdTryRate > 0
          ? usdTryRate
          : null;
      const priceUsd =
        pos.currency === 'USD'
          ? priceLocal
          : fx && priceLocal > 0
            ? priceLocal / fx
            : undefined;

      setPortfolioDetailAsset({
        symbol: pos.symbol,
        assetType: pos.asset_type,
        currency: pos.currency,
        priceLocal: priceLocal > 0 ? priceLocal : undefined,
        priceUsd: priceUsd && priceUsd > 0 ? priceUsd : undefined,
        sparkline: Array.isArray(pos.sparkline) ? pos.sparkline : undefined,
      });
    },
    [usdTryRate],
  );

  const portfolioDetailHeldQty = portfolioDetailAsset
    ? userOpenPositions
        .filter(
          (p) =>
            p.status === 'OPEN' &&
            p.quantity > 0 &&
            p.symbol === portfolioDetailAsset.symbol &&
            p.asset_type !== 'OPTION' &&
            p.asset_type !== 'INTEREST',
        )
        .reduce((acc, p) => acc + p.quantity, 0)
    : 0;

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
      >
        <MainNav activeTab={activeTab} onSelectTab={setActiveTab} />
      </TopBar>

      <main>
        {activeTab === 'portfolio' && (
          <PortfolioHome
            summary={liveSummary}
            loading={loading}
            refreshKey={arenaRefreshKey}
            onRetry={refreshAll}
            positions={userOpenPositions}
            usdTryRate={usdTryRate}
            onTrade={handleOpenQuickTrade}
            onSelectTab={setActiveTab}
            onInspectPosition={handleInspectPosition}
          />
        )}

        {activeTab === 'more' && <MoreTools onSelectTab={setActiveTab} latencyMs={latencyMs} />}

        {activeTab === 'arena' && (
          <DuelArenaTab
            refreshKey={arenaRefreshKey}
            isAdmin={isAdmin}
            onJumpMarkets={() => setActiveTab('spot')}
            onOpenQuickTrade={handleOpenQuickTrade}
            onOpenLlmSettings={isAdmin ? () => openSettingsModal('llm') : undefined}
            onCreateAlert={handleOpenAlerts}
            onActionSuccess={handleSuccess}
            onActionError={handleError}
          />
        )}

        {activeTab === 'arena' && (
          <details className="tool-fold">
            <summary>Dağılımları karşılaştır</summary>
            <AllocationBar
              allocation={liveSummary?.allocation ?? []}
              aiAllocation={liveAiSummary?.allocation ?? []}
              onJumpTab={setActiveTab}
            />
          </details>
        )}

        {activeTab === 'spot' && (
          <SpotMarketTab
            tick={tick}
            openPositions={userOpenPositions}
            cashUsd={spotCashUsd}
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

        {activeTab === 'portfolio' && (
          <details className="history-details">
            <summary>Pozisyonlar ve işlem geçmişi</summary>
            <BottomDock
              portfolioFilter={dockPortfolio}
              onChangePortfolioFilter={setDockPortfolio}
              openPositions={openPositions}
              closedPositions={closedPositions}
              trades={trades}
              onActionSuccess={handleSuccess}
              onActionError={handleError}
              onInspectPosition={handleInspectPosition}
            />
          </details>
        )}
      </main>

      <footer className="terminal-footer">
        İşlemler sanaldır. Gerçek para kullanılmaz. Yatırım tavsiyesi değildir.
      </footer>

      <MobileQuickTradeSheet
        open={quickTradeOpen}
        initialSymbol={quickTradeSymbol}
        initialAction={quickTradeAction}
        initialSellAll={quickTradeSellAll}
        tick={tick}
        openPositions={userOpenPositions}
        cashUsd={spotCashUsd}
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

      {activeTab === 'portfolio' && (
        <AssetDetailDrawer
          asset={portfolioDetailAsset}
          heldQuantity={portfolioDetailHeldQty}
          onClose={() => setPortfolioDetailAsset(null)}
          onOpenTrade={(sym) => {
            setPortfolioDetailAsset(null);
            handleOpenQuickTrade(sym, { initialAction: 'BUY' });
          }}
          onSellAll={(sym) => {
            setPortfolioDetailAsset(null);
            handleOpenQuickTrade(sym, { initialAction: 'SELL', sellAll: true });
          }}
          onCreateAlert={(sym) => {
            setPortfolioDetailAsset(null);
            handleOpenAlerts(sym);
          }}
        />
      )}

      <Toast toast={toast} />
    </div>
  );
};

export default App;

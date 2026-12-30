import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../components/EquityCurveChart', () => ({
  EquityCurveChart: () => <div data-testid="mock-equity-chart" />,
}));
vi.mock('../components/DuelEquityChart', () => ({
  DuelEquityChart: () => <div data-testid="mock-duel-chart" />,
}));

import { App } from '../App';
import { apiClient } from '../api/client';
import { SpotMarketTab } from '../components/SpotMarketTab';
import type {
  AdminUsersResponse,
  AuthMeResponse,
  DuelEquityCurveResponse,
  DuelOverviewResponse,
  PortfolioSummary,
  SpotWatchlistResponse,
} from '../types/api';

const mockSummary: PortfolioSummary = {
  equity_usd: 1050,
  equity_try: 37800,
  cash_usd: 500,
  initial_balance_usd: 1000,
  total_return_usd: 50,
  total_return_pct: 5,
  realized_pnl_usd: 10,
  unrealized_pnl_usd: 40,
  usd_try_rate: 36,
  spot_fee_pct: 0.15,
  win_rate: { pct: 60, wins: 3, losses: 2, total_closed: 5, open_count: 1 },
  allocation: [{ key: 'cash', label: 'Nakit', value_usd: 500, pct: 47.6 }],
  risk_shield: {
    auto_trade_enabled: false,
    open_positions: 1,
    max_open_positions: 3,
    window_risk_used_usd: 0,
    max_window_risk_usd: 100,
    kelly_fraction: 0.25,
  },
};

const mockDuelOverview: DuelOverviewResponse = {
  user: {
    portfolio_id: 'USER',
    equity_usd: 1050,
    cash_usd: 500,
    initial_balance_usd: 1000,
    total_return_usd: 50,
    total_return_pct: 5,
    open_positions_count: 1,
  },
  ai: {
    portfolio_id: 'AI',
    equity_usd: 1020,
    cash_usd: 600,
    initial_balance_usd: 1000,
    total_return_usd: 20,
    total_return_pct: 2,
    open_positions_count: 1,
  },
  leader: 'USER',
  spread_usd: 30,
  spread_pct: 2.94,
  ai_config: {
    enabled: false,
    risk_profile: 'BALANCED',
    interval_minutes: 60,
    engine_mode: 'QUANT_BUILTIN',
  },
};

const mockDuelCurve: DuelEquityCurveResponse = {
  range: '7d',
  user: [{ time: 1733400000, value: 1000 }],
  ai: [{ time: 1733400000, value: 1000 }],
};

const mockWatchlist: SpotWatchlistResponse = {
  usd_try_rate: 36,
  gold: {
    ons: { symbol: 'XAUUSD', price_usd: 2650, change_24h_pct: 0.5, source: 'Binance' },
    gram: {
      symbol: 'XAUTRY_GR',
      price_try: 3050,
      price_usd: 85,
      change_24h_pct: 0.5,
      source: 'Binance',
    },
  },
  stocks: [
    {
      symbol: 'THYAO.IS',
      market: 'BIST',
      asset_type: 'BIST_STOCK',
      display_name: 'Türk Hava Yolları',
      currency: 'TRY',
      price_local: 300,
      price_usd: 8.33,
      change_pct: 1.5,
      sparkline: [295, 298, 300],
      market_open: true,
      stale: false,
    },
  ],
};

function setupCommonApiMocks() {
  vi.spyOn(apiClient, 'getPortfolioSummary').mockResolvedValue(mockSummary);
  vi.spyOn(apiClient, 'getPortfolioSettings').mockResolvedValue({
    initial_balance_usd: 1000,
    max_open_positions: 3,
    max_window_risk_usd: 100,
    min_edge_bps: 30,
    max_spread_pct: 0.05,
    tp_pct: 20,
    sl_pct: 15,
    spot_fee_pct: 0.1,
    kelly_fraction: 0.25,
    default_trade_usd: 50,
  });
  vi.spyOn(apiClient, 'getPositions').mockResolvedValue([]);
  vi.spyOn(apiClient, 'getTrades').mockResolvedValue([]);
  vi.spyOn(apiClient, 'getEquityCurve').mockResolvedValue({ range: '7d', points: [] });
  vi.spyOn(apiClient, 'getAlerts').mockResolvedValue({
    alerts: [],
    active_count: 0,
    triggered_count: 0,
  });
  vi.spyOn(apiClient, 'getMarketSnapshot').mockResolvedValue({
    type: 'market_tick',
    ts_ms: Date.now(),
    ws_latency_ms: 12,
    binance_connected: true,
    usd_try: 36,
    gold: { ons_usd: 2650, gram_try: 3050, gram_usd: 85, change_24h_pct: 0.5 },
    window: { start_ms: Date.now() - 1000, end_ms: Date.now() + 60000, tau_sec: 60 },
    options: {},
  });
  vi.spyOn(apiClient, 'getDuelOverview').mockResolvedValue(mockDuelOverview);
  vi.spyOn(apiClient, 'getDuelEquityCurve').mockResolvedValue(mockDuelCurve);
  vi.spyOn(apiClient, 'getAiDecisions').mockResolvedValue([]);
  vi.spyOn(apiClient, 'getInterestAccounts').mockResolvedValue({
    usd_try_rate: 36,
    accounts: [],
    recent_ledger: [],
  });
  vi.spyOn(apiClient, 'getEconomicCalendar').mockResolvedValue({
    scope: 'all',
    count: 0,
    updated_at: null,
    events: [],
  });
  vi.spyOn(apiClient, 'getSpotWatchlist').mockResolvedValue(mockWatchlist);
  vi.spyOn(apiClient, 'getDiscoverList').mockResolvedValue({
    category: 'all',
    count: 0,
    cached: true,
    updated_at: null,
    items: [],
  });
  vi.spyOn(apiClient, 'logout').mockResolvedValue({ ok: true });
}

describe('AuthGateScreen, RBAC ve Yönetici Onay Paneli', () => {
  const wsSpy = vi.fn();
  const originalWebSocket = globalThis.WebSocket;

  beforeEach(() => {
    vi.restoreAllMocks();
    wsSpy.mockReset();
    window.localStorage.clear();
    class FakeWebSocket {
      onopen: (() => void) | null = null;
      onclose: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onmessage: ((e: MessageEvent) => void) | null = null;
      constructor(url: string) {
        wsSpy(url);
      }
      close() {
        // noop
      }
    }
    vi.stubGlobal('WebSocket', FakeWebSocket as unknown as typeof WebSocket);
    setupCommonApiMocks();
  });

  afterEach(() => {
    vi.stubGlobal('WebSocket', originalWebSocket);
  });

  it('auth_enabled=true ve authenticated=false iken AppCook giriş ekranını gösterir, tema değiştirir ve portföy/WS çağrısı yapmaz', async () => {
    const authRes: AuthMeResponse = {
      auth_enabled: true,
      authenticated: false,
      google_configured: true,
      user: null,
      pending_count: 0,
    };
    vi.spyOn(apiClient, 'getAuthMe').mockResolvedValue(authRes);

    render(<App />);

    const loginBtn = await screen.findByTestId('google-login-btn');
    expect(loginBtn).toHaveTextContent('Google ile devam et');
    expect(loginBtn).toHaveAttribute('href', '/auth/google/login');
    expect(screen.getByText(/Yeni hesaplar yönetici onayından sonra açılır/i)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Sanal portföyüne giriş yap' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /AppCook/i })).toHaveAttribute(
      'href',
      'https://appcook.store',
    );

    const gateRoot = screen.getByTestId('auth-gate-login');
    expect(gateRoot).toHaveAttribute('data-tema', 'koyu');
    const themeToggle = screen.getByTestId('auth-theme-toggle');
    fireEvent.click(themeToggle);
    expect(gateRoot).toHaveAttribute('data-tema', 'acik');
    expect(window.localStorage.getItem('ai-portfoy-auth-theme')).toBe('acik');

    expect(apiClient.getPortfolioSummary).not.toHaveBeenCalled();
    expect(apiClient.getPortfolioSettings).not.toHaveBeenCalled();
    expect(apiClient.getAlerts).not.toHaveBeenCalled();
    expect(wsSpy).not.toHaveBeenCalled();
  });

  it('status=pending iken Yönetici Onayı Bekleniyor ekranını gösterir ve portföy/WS çağrısı yapmaz', async () => {
    const authRes: AuthMeResponse = {
      auth_enabled: true,
      authenticated: true,
      google_configured: true,
      user: {
        id: 2,
        email: 'ali@example.com',
        name: 'Ali Yılmaz',
        avatar_url: null,
        role: 'user',
        status: 'pending',
        is_admin: false,
      },
      pending_count: 0,
    };
    vi.spyOn(apiClient, 'getAuthMe').mockResolvedValue(authRes);

    render(<App />);

    expect(await screen.findByText('Yönetici Onayı Bekleniyor')).toBeInTheDocument();
    expect(screen.getByText('Ali Yılmaz')).toBeInTheDocument();
    expect(screen.getByText('ali@example.com')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Durumu Yenile' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Çıkış Yap' })).toBeInTheDocument();

    expect(apiClient.getPortfolioSummary).not.toHaveBeenCalled();
    expect(wsSpy).not.toHaveBeenCalled();
  });

  it('status=rejected iken Başvuru Onaylanmadı ekranını gösterir', async () => {
    vi.spyOn(apiClient, 'getAuthMe').mockResolvedValue({
      auth_enabled: true,
      authenticated: true,
      google_configured: true,
      user: {
        id: 3,
        email: 'ret@example.com',
        name: 'Reddedilen Kullanıcı',
        avatar_url: null,
        role: 'user',
        status: 'rejected',
        is_admin: false,
      },
      pending_count: 0,
    });

    render(<App />);

    expect(await screen.findByText('Başvuru Onaylanmadı')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Çıkış Yap' })).toBeInTheDocument();
    expect(apiClient.getPortfolioSummary).not.toHaveBeenCalled();
  });

  it('normal kullanıcıda (role=user, status=active) Ayarlar/Yönetim/Otomatik İşlem ve YZ ayarları gizlidir, /api/portfolio/settings çağrılmaz', async () => {
    vi.spyOn(apiClient, 'getAuthMe').mockResolvedValue({
      auth_enabled: true,
      authenticated: true,
      google_configured: true,
      user: {
        id: 2,
        email: 'user@example.com',
        name: 'Normal Kullanıcı',
        avatar_url: null,
        role: 'user',
        status: 'active',
        is_admin: false,
      },
      pending_count: 0,
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByTestId('topbar-user-pill')).toBeInTheDocument();
    });

    const account = screen.getByRole('button', { name: 'Hesap menüsü' });
    expect(account).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(account);
    expect(account).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('Normal Kullanıcı')).toBeInTheDocument();
    expect(screen.getByTestId('topbar-logout-btn')).toBeInTheDocument();

    // TopBar'da yönetici butonları DOM'da YOK
    expect(screen.queryByRole('button', { name: 'Ayarlar' })).not.toBeInTheDocument();
    expect(screen.queryByTestId('topbar-admin-btn')).not.toBeInTheDocument();
    expect(screen.queryByText(/Otomatik İşlem/i)).not.toBeInTheDocument();

    // /api/portfolio/settings çağrılmamalı
    expect(apiClient.getPortfolioSettings).not.toHaveBeenCalled();

    expect(screen.getByRole('button', { name: 'Portföyüm' })).toHaveAttribute('aria-current', 'page');
    fireEvent.keyDown(account, { key: 'Escape' });
    expect(account).toHaveFocus();
    expect(screen.queryByText('YZ Turu Çalıştır')).not.toBeInTheDocument();
    expect(await screen.findByText('$1,050.00')).toBeInTheDocument();
    expect(screen.getByText('+$50.00')).toHaveTextContent('+5.00%');
    expect(screen.getByRole('button', { name: 'Al' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Sat' })).toBeDisabled();
    expect(apiClient.getDuelOverview).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Yapay zekâ ile karşılaştır' }));
    expect(await screen.findByTestId('mock-duel-chart')).toBeInTheDocument();

    // DuelArenaTab içinde yöneticiye özel API/Model butonu ve kaldırılan sağ kolon YOK
    expect(screen.queryByRole('button', { name: /API ve Model Ayarları/i })).not.toBeInTheDocument();
    expect(screen.queryByText('Yapay Zekâ Kontrol Paneli')).not.toBeInTheDocument();
    expect(screen.queryByText('YZ Karar Günlüğü')).not.toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'YZ Risk Profili' })).not.toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'YZ Otomatik Tur Periyodu' })).not.toBeInTheDocument();
    expect(screen.queryByText(/Otomatik YZ:/i)).not.toBeInTheDocument();

    // Üst 3'lü özet KPI şeridi (KpiStrip) ve alttaki mükerrer Canlı Portföy Eğrisi kaldırılmış olmalı
    expect(screen.queryByText(/Toplam Portföy \(Equity\)/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Net Realize Kâr \/ Zarar/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Kazanma Oranı \(Win Rate\)/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Canlı Portföy Eğrisi/i)).not.toBeInTheDocument();

    fireEvent.click(account);
    expect(screen.getByRole('button', { name: 'YZ Turu Çalıştır' })).toBeInTheDocument();
  });

  it('SpotMarketTab isAdmin=false iken izleme listesinden sembol silme (✕) butonunu gizler', async () => {
    render(
      <SpotMarketTab
        tick={null}
        openPositions={[]}
        cashUsd={1000}
        spotFeePct={0.1}
        isAdmin={false}
        onTradeSuccess={vi.fn()}
        onTradeError={vi.fn()}
      />,
    );

    expect(await screen.findByText('Türk Hava Yolları')).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /izleme listesinden kaldır/i }),
    ).not.toBeInTheDocument();
  });

  it('yönetici (role=admin, pending_count=2) Yönetim rozeti + Ayarlar görür ve AdminUsersDrawer üzerinden Onayla/Reddet yapabilir', async () => {
    vi.spyOn(apiClient, 'getAuthMe').mockResolvedValue({
      auth_enabled: true,
      authenticated: true,
      google_configured: true,
      user: {
        id: 1,
        email: 'admin@example.com',
        name: 'Tuncay Yönetici',
        avatar_url: null,
        role: 'admin',
        status: 'active',
        is_admin: true,
      },
      pending_count: 2,
    });

    const initialUsers: AdminUsersResponse = {
      users: [
        {
          id: 10,
          email: 'bekleyen1@example.com',
          name: 'Bekleyen Bir',
          avatar_url: null,
          role: 'user',
          status: 'pending',
          is_admin: false,
          created_at: '2026-12-08T10:00:00Z',
          approved_at: null,
          approved_by: null,
          last_login_at: null,
        },
        {
          id: 11,
          email: 'bekleyen2@example.com',
          name: 'Bekleyen İki',
          avatar_url: null,
          role: 'user',
          status: 'pending',
          is_admin: false,
          created_at: '2026-12-08T11:00:00Z',
          approved_at: null,
          approved_by: null,
          last_login_at: null,
        },
        {
          id: 1,
          email: 'admin@example.com',
          name: 'Tuncay Yönetici',
          avatar_url: null,
          role: 'admin',
          status: 'active',
          is_admin: true,
          created_at: '2026-12-01T08:00:00Z',
          approved_at: '2026-12-01T08:00:00Z',
          approved_by: 1,
          last_login_at: '2026-12-08T12:00:00Z',
        },
      ],
      pending_count: 2,
      total: 3,
    };

    const afterApproveUsers: AdminUsersResponse = {
      users: [
        initialUsers.users[1],
        { ...initialUsers.users[0], status: 'active', approved_at: '2026-12-08T12:05:00Z', approved_by: 1 },
        initialUsers.users[2],
      ],
      pending_count: 1,
      total: 3,
    };

    const afterRejectUsers: AdminUsersResponse = {
      users: [
        { ...initialUsers.users[1], status: 'rejected' },
        { ...initialUsers.users[0], status: 'active', approved_at: '2026-12-08T12:05:00Z', approved_by: 1 },
        initialUsers.users[2],
      ],
      pending_count: 0,
      total: 3,
    };

    const getUsersSpy = vi
      .spyOn(apiClient, 'getAdminUsers')
      .mockResolvedValueOnce(initialUsers)
      .mockResolvedValueOnce(afterApproveUsers)
      .mockResolvedValueOnce(afterRejectUsers);

    const approveSpy = vi.spyOn(apiClient, 'approveAdminUser').mockResolvedValue({
      ok: true,
      user: { ...initialUsers.users[0], status: 'active' },
      portfolios: { user: 'USER_10', ai: 'AI_10' },
    });

    const rejectSpy = vi.spyOn(apiClient, 'rejectAdminUser').mockResolvedValue({
      ok: true,
      user: { ...initialUsers.users[1], status: 'rejected' },
    });

    render(<App />);

    fireEvent.click(await screen.findByRole('button', { name: 'Hesap menüsü' }));
    const adminBtn = await screen.findByTestId('topbar-admin-btn');
    expect(screen.getByTestId('topbar-admin-badge')).toHaveTextContent('2');
    expect(screen.getByRole('button', { name: 'Ayarlar' })).toBeInTheDocument();
    expect(apiClient.getPortfolioSettings).toHaveBeenCalled();

    // Çekmeceyi aç
    fireEvent.click(adminBtn);

    expect(await screen.findByTestId('admin-users-drawer')).toBeInTheDocument();
    expect(getUsersSpy).toHaveBeenCalledTimes(1);
    expect(await screen.findByText('Bekleyen Bir')).toBeInTheDocument();

    // İlk kullanıcıyı onayla
    fireEvent.click(screen.getByTestId('approve-user-10'));

    await waitFor(() => {
      expect(approveSpy).toHaveBeenCalledWith(10);
      expect(screen.getByTestId('topbar-admin-badge')).toHaveTextContent('1');
    });

    // İkinci kullanıcıyı reddet
    fireEvent.click(screen.getByTestId('reject-user-11'));

    await waitFor(() => {
      expect(rejectSpy).toHaveBeenCalledWith(11);
      expect(screen.queryByTestId('topbar-admin-badge')).not.toBeInTheDocument();
    });
  });
});

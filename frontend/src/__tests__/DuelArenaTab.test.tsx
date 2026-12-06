import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { DuelArenaTab } from '../components/DuelArenaTab';
import type {
  AIConfig,
  AIDecisionLog,
  DuelEquityCurveResponse,
  DuelOverviewResponse,
  PositionItem,
} from '../types/api';

const mockOverview: DuelOverviewResponse = {
  user: {
    portfolio_id: 'USER',
    equity_usd: 1125.5,
    cash_usd: 420.0,
    initial_balance_usd: 1000,
    total_return_usd: 125.5,
    total_return_pct: 12.55,
    open_positions_count: 1,
  },
  ai: {
    portfolio_id: 'AI',
    equity_usd: 1080.0,
    cash_usd: 350.0,
    initial_balance_usd: 1000,
    total_return_usd: 80.0,
    total_return_pct: 8.0,
    open_positions_count: 1,
  },
  leader: 'USER',
  spread_usd: 45.5,
  spread_pct: 4.21,
  ai_config: {
    enabled: true,
    risk_profile: 'BALANCED',
    interval_minutes: 60,
    engine_mode: 'LLM_GEMINI',
    model_name: 'gemini-2.5-flash',
  },
};

const mockCurve: DuelEquityCurveResponse = {
  range: '7d',
  user: [
    { time: 1733400000, value: 1000 },
    { time: 1733486400, value: 1125.5 },
  ],
  ai: [
    { time: 1733400000, value: 1000 },
    { time: 1733486400, value: 1080.0 },
  ],
};

const mockDecisions: AIDecisionLog[] = [
  {
    id: 11,
    created_at: '2026-12-06T16:30:00Z',
    engine_mode: 'LLM_GEMINI',
    model_name: 'gemini-2.5-flash',
    risk_profile: 'BALANCED',
    market_regime: 'RISK_ON',
    summary_tr: 'Ilımlı risk iştahı sürüyor; <b>NVDA</b> ve altın ağırlığı dengelendi.',
    actions: [
      {
        action_type: 'SPOT_BUY',
        symbol: 'NVDA',
        currency: 'USD',
        amount_usd: 150,
        reason_tr: 'Güçlü momentum nedeniyle kademeli alım yapıldı.',
      },
    ],
  },
];

const mockUserPositions: PositionItem[] = [
  {
    id: 1,
    portfolio_id: 'USER',
    asset_type: 'BIST_STOCK',
    symbol: 'THYAO.IS',
    side: 'LONG',
    currency: 'TRY',
    quantity: 10,
    entry_price: 300,
    mark_price: 318,
    cost_basis_usd: 85,
    market_value_usd: 90,
    pnl_usd: 5,
    pnl_pct: 5.88,
    status: 'OPEN',
    opened_at: '2026-12-06T12:00:00Z',
  },
];

const mockAiPositions: PositionItem[] = [
  {
    id: 2,
    portfolio_id: 'AI',
    asset_type: 'US_STOCK',
    symbol: 'NVDA',
    side: 'LONG',
    currency: 'USD',
    quantity: 1.5,
    entry_price: 135,
    mark_price: 140,
    cost_basis_usd: 202.5,
    market_value_usd: 210,
    pnl_usd: 7.5,
    pnl_pct: 3.7,
    status: 'OPEN',
    opened_at: '2026-12-06T13:00:00Z',
  },
];

describe('DuelArenaTab', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(apiClient, 'getDuelOverview').mockResolvedValue(mockOverview);
    vi.spyOn(apiClient, 'getDuelEquityCurve').mockResolvedValue(mockCurve);
    vi.spyOn(apiClient, 'getAiDecisions').mockResolvedValue(mockDecisions);
    vi.spyOn(apiClient, 'getPositions').mockImplementation(async (_status, _asset, portfolioId) => {
      return portfolioId === 'AI' ? mockAiPositions : mockUserPositions;
    });
  });

  it('renders scoreboard, leader badge, plain-text AI decisions and side-by-side positions', async () => {
    render(
      <DuelArenaTab
        onJumpMarkets={vi.fn()}
        onActionSuccess={vi.fn()}
        onActionError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('duel-leader-badge')).toHaveTextContent('SEN ÖNDESİN +$45.50');
    });

    expect(screen.getByText('Senin Portföyün')).toBeInTheDocument();
    expect(screen.getByText('Yapay Zekâ Portföyü')).toBeInTheDocument();
    expect(screen.getByText('THYAO.IS')).toBeInTheDocument();
    expect(screen.getAllByText('NVDA').length).toBeGreaterThanOrEqual(1);

    // HTML etiketi içeren AI metni düz metin olarak görünmeli (XSS koruması)
    const summaryEl = screen.getByText(/Ilımlı risk iştahı sürüyor/i);
    expect(summaryEl.textContent).toContain('<b>NVDA</b>');
    expect(summaryEl.querySelector('b')).toBeNull();
  });

  it('triggers quick-allocate, AI config update and manual AI turn', async () => {
    const quickSpy = vi.spyOn(apiClient, 'quickAllocateUser').mockResolvedValue({
      preset: 'DEFENSIVE_GOLD_FAIZ',
      budget_usd: 1000,
      executed_count: 4,
      cash_after_usd: 0,
    });
    const configSpy = vi.spyOn(apiClient, 'updateAiConfig').mockResolvedValue({
      enabled: true,
      risk_profile: 'AGGRESSIVE',
      interval_minutes: 60,
      engine_mode: 'LLM_GEMINI',
    } as AIConfig);
    const runSpy = vi.spyOn(apiClient, 'runAiTurn').mockResolvedValue(mockDecisions[0]);
    const onSuccess = vi.fn();

    render(
      <DuelArenaTab
        onJumpMarkets={vi.fn()}
        onActionSuccess={onSuccess}
        onActionError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('duel-leader-badge')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Defansif Altın \+ Faiz/i }));
    await waitFor(() => {
      expect(quickSpy).toHaveBeenCalledWith('DEFENSIVE_GOLD_FAIZ');
    });

    fireEvent.click(screen.getByRole('button', { name: 'Agresif' }));
    await waitFor(() => {
      expect(configSpy).toHaveBeenCalledWith(
        expect.objectContaining({ risk_profile: 'AGGRESSIVE' }),
      );
    });

    fireEvent.click(screen.getByRole('button', { name: 'YZ Karar Turu Çalıştır' }));
    await waitFor(() => {
      expect(runSpy).toHaveBeenCalledTimes(1);
    });

    expect(onSuccess).toHaveBeenCalled();
  });

  it('normalizes backend duel equity-curve and ai config payloads in apiClient', async () => {
    vi.restoreAllMocks();
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            range: '7d',
            user: [{ ts_ms: 1733400000000, equity_usd: 1012.5 }],
            ai: [{ ts_ms: 1733400000000, equity_usd: 1005.0 }],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ai_enabled: true,
            ai_risk_profile: 'CONSERVATIVE',
            ai_schedule_minutes: 15,
            ai_last_run_at: '2026-12-06T17:00:00Z',
            engine_mode_configured: 'LLM',
            llm_provider: 'gemini',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      );

    const curve = await apiClient.getDuelEquityCurve('7d');
    expect(curve.user[0]).toEqual({ time: 1733400000, value: 1012.5 });
    expect(curve.ai[0]).toEqual({ time: 1733400000, value: 1005.0 });

    const cfg = await apiClient.updateAiConfig({
      enabled: true,
      risk_profile: 'CONSERVATIVE',
      interval_minutes: 15,
    });
    expect(cfg).toMatchObject({
      enabled: true,
      risk_profile: 'CONSERVATIVE',
      interval_minutes: 15,
      engine_mode: 'LLM_GEMINI',
      llm_configured: true,
      last_run_at: '2026-12-06T17:00:00Z',
    });

    const putCall = fetchMock.mock.calls[1];
    expect(JSON.parse(String(putCall[1]?.body))).toEqual({
      ai_enabled: true,
      ai_risk_profile: 'CONSERVATIVE',
      ai_schedule_minutes: 15,
    });
  });

  it('calls topUpBothPortfolios from quick preset and custom form', async () => {
    const topUpSpy = vi.spyOn(apiClient, 'topUpBothPortfolios').mockResolvedValue({
      added_usd: 5000,
      user: { ...mockOverview.user, equity_usd: 6125.5, cash_usd: 5420, initial_balance_usd: 6000 },
      ai: { ...mockOverview.ai, equity_usd: 6080.0, cash_usd: 5350, initial_balance_usd: 6000 },
      leader: 'USER',
      spread_usd: 45.5,
      spread_pct: 0.75,
    });
    const onSuccess = vi.fn();

    render(
      <DuelArenaTab
        onJumpMarkets={vi.fn()}
        onActionSuccess={onSuccess}
        onActionError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('duel-leader-badge')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'İkisine de Ekle' }));
    await waitFor(() => {
      expect(topUpSpy).toHaveBeenCalledWith(5000);
    });

    expect(onSuccess).toHaveBeenCalledWith(expect.stringContaining('+$5,000'));
  });
});

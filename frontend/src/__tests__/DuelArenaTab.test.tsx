import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { AllocationBar } from '../components/AllocationBar';
import { DuelArenaTab } from '../components/DuelArenaTab';
import type {
  AIDecisionLog,
  DuelEquityCurveResponse,
  DuelOverviewResponse,
  InterestAccountsResponse,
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

const mockUserInterest: InterestAccountsResponse = {
  usd_try_rate: 35.0,
  accounts: [
    {
      currency: 'TRY',
      principal_local: 3500,
      accrued_interest_local: 100,
      total_local: 3600,
      total_usd: 102.86,
      annual_rate_pct: 40,
      daily_yield_local: 3.9,
    },
    {
      currency: 'USD',
      principal_local: 0.2,
      accrued_interest_local: 0,
      total_local: 0.2,
      total_usd: 0.2,
      annual_rate_pct: 4.5,
      daily_yield_local: 0,
    },
  ],
  recent_ledger: [],
};

const mockAiInterest: InterestAccountsResponse = {
  usd_try_rate: 35.0,
  accounts: [
    {
      currency: 'TRY',
      principal_local: 10500,
      accrued_interest_local: 0,
      total_local: 10500,
      total_usd: 300.0,
      annual_rate_pct: 40,
      daily_yield_local: 11.5,
    },
    {
      currency: 'USD',
      principal_local: 150,
      accrued_interest_local: 0,
      total_local: 150,
      total_usd: 150.0,
      annual_rate_pct: 4.5,
      daily_yield_local: 0.02,
    },
  ],
  recent_ledger: [],
};

describe('DuelArenaTab', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(apiClient, 'getDuelOverview').mockResolvedValue(mockOverview);
    vi.spyOn(apiClient, 'getDuelEquityCurve').mockResolvedValue(mockCurve);
    vi.spyOn(apiClient, 'getAiDecisions').mockResolvedValue(mockDecisions);
    vi.spyOn(apiClient, 'getPositions').mockImplementation(async (_status, _asset, portfolioId) => {
      return portfolioId === 'AI' ? mockAiPositions : mockUserPositions;
    });
    vi.spyOn(apiClient, 'getInterestAccounts').mockImplementation(async (portfolioId) => {
      return portfolioId === 'AI' ? mockAiInterest : mockUserInterest;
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
      expect(screen.getByTestId('duel-leader-badge')).toHaveTextContent('Öndesin +$45.50');
    });

    expect(screen.getByText('Senin Portföyün')).toBeInTheDocument();
    expect(screen.getByText('Yapay Zekâ Portföyü')).toBeInTheDocument();
    expect(screen.getAllByText('THYAO.IS').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('NVDA').length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByText('Açık pozisyonlar ve kâr / zarar'));
    const positions = within(screen.getByRole('table', { name: 'Senin Pozisyonların' }));
    expect(positions.getAllByRole('columnheader')).toHaveLength(3);
    expect(positions.getByText('THYAO.IS').closest('td')).toHaveTextContent('BIST');
    expect(positions.getByRole('button', { name: 'THYAO.IS temel analiz detayı' })).toBeEnabled();
    expect(positions.getByText('+5.88%').closest('td')).toHaveTextContent('+$5.00');
    expect(screen.getByRole('table', { name: 'Yapay Zekâ Pozisyonları' })).toHaveTextContent('NVDA');

    // Sağ kolon (Yapay Zekâ Kontrol Paneli & YZ Karar Günlüğü) kaldırılmış olmalı
    expect(screen.queryByText('Yapay Zekâ Kontrol Paneli')).not.toBeInTheDocument();
    expect(screen.queryByText('YZ Karar Günlüğü')).not.toBeInTheDocument();

    // HTML etiketi içeren AI metni YZ skor kartındaki Son YZ Kararı alanında düz metin olarak görünmeli (XSS koruması)
    const summaryEls = screen.getAllByText(/Ilımlı risk iştahı sürüyor/i);
    expect(summaryEls.length).toBeGreaterThanOrEqual(1);
    for (const el of summaryEls) {
      expect(el.textContent).toContain('<b>NVDA</b>');
      expect(el.querySelector('b')).toBeNull();
    }
  });

  it('triggers quick-allocate for both User and AI, wires AI market pick, and renders full-width 320px comparison equity chart', async () => {
    const quickSpy = vi.spyOn(apiClient, 'quickAllocateUser').mockResolvedValue({
      preset: 'DEFENSIVE_GOLD_FAIZ',
      budget_usd: 1000,
      executed_count: 4,
      cash_after_usd: 0,
    });
    const quickAiSpy = vi.spyOn(apiClient, 'quickAllocateAi').mockResolvedValue({
      preset: 'AGGRESSIVE_CRYPTO_TECH',
      portfolio_id: 'AI',
      risk_profile: 'AGGRESSIVE',
      budget_usd: 1000,
      executed_count: 5,
      cash_after_usd: 0,
    });
    const runAiSpy = vi.spyOn(apiClient, 'runAiTurn').mockResolvedValue({
      id: 99,
      created_at: '2026-12-06T18:00:00Z',
      engine_mode: 'LLM_GEMINI',
      model_name: 'gemini-2.5-flash',
      risk_profile: 'AGGRESSIVE',
      market_regime: 'RISK_ON',
      summary_tr: 'Yapay Zekâ piyasayı taradı ve portföyü kurdu.',
      actions: [],
    });
    const onSuccess = vi.fn();

    const { container } = render(
      <DuelArenaTab
        onJumpMarkets={vi.fn()}
        onActionSuccess={onSuccess}
        onActionError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('duel-leader-badge')).toBeInTheDocument();
    });

    const scoreboard = container.querySelector('.duel-scoreboard')!;
    const userQuickCard = screen.getByTestId('quick-define-user');
    const aiQuickCard = screen.getByTestId('quick-define-ai');
    const chartHeading = screen.getByText('Portföy performansı');

    expect(scoreboard.compareDocumentPosition(chartHeading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(chartHeading.compareDocumentPosition(userQuickCard) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(chartHeading.compareDocumentPosition(aiQuickCard) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(userQuickCard.closest('details')).not.toHaveAttribute('open');
    fireEvent.click(screen.getByText('Hazır portföy oluştur'));
    expect(userQuickCard.closest('details')).toHaveAttribute('open');

    const mainGrid = container.querySelector('.duel-main-grid');
    expect(mainGrid).not.toBeNull();
    expect(mainGrid?.children).toHaveLength(1);
    const chartBox = screen.getByRole('img', { name: /karşılaştırmalı portföy eğrisi/i });
    expect(chartBox).toHaveStyle({ height: '320px' });

    // Sol kart: Senin Portföyün hızlı şablonu
    fireEvent.click(within(userQuickCard).getByRole('button', { name: /Defansif Altın \+ Faiz/i }));
    await waitFor(() => {
      expect(quickSpy).toHaveBeenCalledWith('DEFENSIVE_GOLD_FAIZ');
    });
    expect(onSuccess).toHaveBeenCalledWith('Portföy şablonu uygulandı (4 emir)');

    // Sağ kart: Yapay Zekâ Portföyü hızlı şablonu
    fireEvent.click(within(aiQuickCard).getByRole('button', { name: /Agresif Kripto \+ Tech/i }));
    await waitFor(() => {
      expect(quickAiSpy).toHaveBeenCalledWith('AGGRESSIVE_CRYPTO_TECH');
    });
    expect(onSuccess).toHaveBeenCalledWith('Yapay Zekâ portföy şablonu uygulandı (5 emir)');

    // Sağ kart: YZ'ye Piyasadan Seçtir butonu
    fireEvent.click(within(aiQuickCard).getByRole('button', { name: /YZ'ye Piyasadan Seçtir/i }));
    await waitFor(() => {
      expect(runAiSpy).toHaveBeenCalled();
    });
    expect(onSuccess).toHaveBeenCalledWith('YZ karar turu tamamlandı (RISK_ON)');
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

    fireEvent.click(screen.getByText('İki portföye eşit sermaye ekle'));
    fireEvent.click(screen.getByRole('button', { name: '+$5.000' }));
    expect(topUpSpy).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'İkisine de Ekle' }));
    await waitFor(() => {
      expect(topUpSpy).toHaveBeenCalledWith(5000);
    });

    expect(onSuccess).toHaveBeenCalledWith(expect.stringContaining('+$5,000'));
  });

  it('shows inline holdings, interest vaults, mini allocation and expand toggle directly inside AI card', async () => {
    const overviewWithAlloc: DuelOverviewResponse = {
      ...mockOverview,
      ai: {
        ...mockOverview.ai,
        allocation: [
          { key: 'gold', label: 'Altın', value_usd: 150, pct: 13.9 },
          { key: 'stocks_us', label: 'ABD', value_usd: 210, pct: 19.4 },
          { key: 'crypto_spot', label: 'Kripto', value_usd: 120, pct: 11.1 },
          { key: 'interest', label: 'Faiz', value_usd: 450, pct: 41.7 },
          { key: 'cash', label: 'Nakit', value_usd: 150, pct: 13.9 },
        ],
      },
    };
    const manyAiPositions: PositionItem[] = [
      ...mockAiPositions,
      { ...mockAiPositions[0], id: 3, symbol: 'XAUUSD', asset_type: 'GOLD', market_value_usd: 180, cost_basis_usd: 170, pnl_usd: 10, pnl_pct: 5.88 },
      { ...mockAiPositions[0], id: 4, symbol: 'BTCUSDT', asset_type: 'CRYPTO_SPOT', market_value_usd: 120, cost_basis_usd: 115, pnl_usd: 5, pnl_pct: 4.35 },
      { ...mockAiPositions[0], id: 5, symbol: 'THYAO.IS', asset_type: 'BIST_STOCK', market_value_usd: 95, cost_basis_usd: 90, pnl_usd: 5, pnl_pct: 5.56 },
      { ...mockAiPositions[0], id: 6, symbol: 'TI2', asset_type: 'TEFAS_FUND', market_value_usd: 60, cost_basis_usd: 58, pnl_usd: 2, pnl_pct: 3.45 },
    ];
    vi.spyOn(apiClient, 'getDuelOverview').mockResolvedValue(overviewWithAlloc);
    vi.spyOn(apiClient, 'getPositions').mockImplementation(async (_status, _asset, portfolioId) => {
      return portfolioId === 'AI' ? manyAiPositions : mockUserPositions;
    });

    render(
      <DuelArenaTab
        onJumpMarkets={vi.fn()}
        onActionSuccess={vi.fn()}
        onActionError={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByText('Varlıklar ve nakit'));
    const aiCard = await screen.findByTestId('duel-card-ai');
    await waitFor(() => {
      expect(within(aiCard).getByText('NVDA')).toBeInTheDocument();
    });

    // Mini dağılım rozetleri
    expect(within(aiCard).getByText('Altın %13.9')).toBeInTheDocument();
    expect(within(aiCard).getByText('Hisseler %19.4')).toBeInTheDocument();
    expect(within(aiCard).getByText('Faiz %41.7')).toBeInTheDocument();

    // Yatırımlar ve Faiz kasaları doğrudan YZ kartında görünmeli
    expect(within(aiCard).getByText('TRY Faiz %40')).toBeInTheDocument();
    expect(within(aiCard).getByText('$300.00')).toBeInTheDocument();
    expect(within(aiCard).getByText('₺10,500')).toBeInTheDocument();
    expect(within(aiCard).getByText('$210.00')).toBeInTheDocument();

    // 5 pozisyon + 2 faiz kasası = 7 kalem -> ilk 6 görünür, 7. (TI2, $60) gizli
    expect(within(aiCard).queryByText('TI2')).not.toBeInTheDocument();
    const expandBtn = within(aiCard).getByRole('button', { name: 'Tümünü Göster (7)' });
    fireEvent.click(expandBtn);
    expect(within(aiCard).getByText('TI2')).toBeInTheDocument();
    expect(within(aiCard).getByRole('button', { name: 'Daralt' })).toBeInTheDocument();

    // Kullanıcı kartında $0.20'lik USD faiz kasası (<= $0.50) filtrelenmiş olmalı
    const userCard = screen.getByTestId('duel-card-user');
    expect(within(userCard).getByText('TRY Faiz %40')).toBeInTheDocument();
    expect(within(userCard).queryByText(/USD Faiz/)).not.toBeInTheDocument();
  });

  it('includes crypto_spot and commodities in AllocationBar so total reaches 100.0%', () => {
    render(
      <AllocationBar
        allocation={[
          { key: 'cash', label: 'Nakit', value_usd: 100, pct: 10 },
          { key: 'options', label: 'Opsiyon', value_usd: 50, pct: 5 },
          { key: 'crypto_spot', label: 'Kripto Spot', value_usd: 150, pct: 15 },
          { key: 'gold', label: 'Altın', value_usd: 120, pct: 12 },
          { key: 'commodities', label: 'Emtia', value_usd: 80, pct: 8 },
          { key: 'stocks_us', label: 'ABD', value_usd: 200, pct: 20 },
          { key: 'funds', label: 'TEFAS', value_usd: 100, pct: 10 },
          { key: 'interest', label: 'Faiz', value_usd: 200, pct: 20 },
        ]}
        onJumpTab={vi.fn()}
      />,
    );

    expect(screen.getByText('Kripto Spot')).toBeInTheDocument();
    expect(screen.getByText('15.0%')).toBeInTheDocument();
    expect(screen.getByText('Altın & Emtia')).toBeInTheDocument();
    // gold (12%) + commodities (8%) = 20.0%
    const goldButton = screen.getByRole('button', { name: /Altın & Emtia/i });
    expect(goldButton).toHaveTextContent('20.0%');
  });

  it('renders separate aligned user and AI allocation strips when aiAllocation is provided', () => {
    const onJumpTab = vi.fn();
    render(
      <AllocationBar
        allocation={[
          { key: 'cash', label: 'Nakit', value_usd: 600, pct: 60 },
          { key: 'crypto_spot', label: 'Kripto Spot', value_usd: 250, pct: 25 },
          { key: 'stocks_bist', label: 'BIST', value_usd: 150, pct: 15 },
        ]}
        aiAllocation={[
          { key: 'cash', label: 'Nakit', value_usd: 200, pct: 20 },
          { key: 'gold', label: 'Altın', value_usd: 300, pct: 30 },
          { key: 'commodities', label: 'Emtia', value_usd: 100, pct: 10 },
          { key: 'funds', label: 'TEFAS', value_usd: 150, pct: 15 },
          { key: 'interest', label: 'Faiz', value_usd: 250, pct: 25 },
        ]}
        onJumpTab={onJumpTab}
      />,
    );

    const userStrip = screen.getByTestId('alloc-strip-user');
    const aiStrip = screen.getByTestId('alloc-strip-ai');

    expect(within(userStrip).getByText('Senin Dağılımın')).toBeInTheDocument();
    expect(within(userStrip).getByRole('button', { name: /Nakit/i })).toHaveTextContent('60.0%');
    expect(within(userStrip).getByRole('button', { name: /Kripto Spot/i })).toHaveTextContent('25.0%');
    expect(within(userStrip).getByRole('button', { name: /Hisseler/i })).toHaveTextContent('15.0%');
    expect(within(userStrip).getByRole('button', { name: /Faiz Kasası/i })).toHaveTextContent('0.0%');

    expect(within(aiStrip).getByText('Yapay Zekâ Dağılımı')).toBeInTheDocument();
    expect(within(aiStrip).getByRole('button', { name: /Nakit/i })).toHaveTextContent('20.0%');
    expect(within(aiStrip).getByRole('button', { name: /Altın & Emtia/i })).toHaveTextContent('40.0%');
    expect(within(aiStrip).getByRole('button', { name: /TEFAS Fonları/i })).toHaveTextContent('15.0%');
    expect(within(aiStrip).getByRole('button', { name: /Faiz Kasası/i })).toHaveTextContent('25.0%');

    fireEvent.click(within(aiStrip).getByRole('button', { name: /Faiz Kasası/i }));
    expect(onJumpTab).toHaveBeenCalledWith('vault');
  });

  it('requests benchmark equity curve when Altın benchmark chip is selected and shows legend', async () => {
    const curveSpy = vi.spyOn(apiClient, 'getDuelEquityCurve').mockImplementation(async (range = '7d', bm) => {
      if (bm === 'GOLD') {
        return {
          ...mockCurve,
          range,
          benchmark: 'GOLD',
          benchmark_label: 'Altın (Ons)',
          benchmark_series: [
            { time: 1733400000, value: 1000 },
            { time: 1733486400, value: 1042.5 },
          ],
        };
      }
      return mockCurve;
    });

    render(
      <DuelArenaTab
        onJumpMarkets={vi.fn()}
        onActionSuccess={vi.fn()}
        onActionError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('duel-leader-badge')).toBeInTheDocument();
    });

    const benchmarkGroup = screen.getByRole('group', { name: 'Benchmark kıyaslama' });
    fireEvent.click(within(benchmarkGroup).getByRole('button', { name: 'Altın' }));

    await waitFor(() => {
      expect(curveSpy).toHaveBeenCalledWith('7d', 'GOLD');
      expect(screen.getByTestId('duel-benchmark-legend')).toHaveTextContent('Altın (Ons)');
    });
  });

  it('renders Trend sparkline column in portfolio table and opens AssetDetailDrawer on click', async () => {
    const userPosWithSpark: PositionItem[] = [
      {
        ...mockUserPositions[0],
        sparkline: [300, 308, 312, 318],
      },
    ];
    vi.spyOn(apiClient, 'getPositions').mockImplementation(async (_status, _asset, portfolioId) => {
      return portfolioId === 'AI' ? mockAiPositions : userPosWithSpark;
    });
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue({
      symbol: 'THYAO.IS',
      asset_class: 'BIST_STOCK',
      pe_ratio: 6.4,
      pb_ratio: 1.2,
      roe_pct: 22.0,
      market_cap_try: 400_000_000_000,
      market_cap_usd: null,
      return_1m_pct: null,
      return_3m_pct: null,
      return_1y_pct: null,
      allocation: [],
      kap_disclosures: [],
      source: 'ISYATIRIM',
      updated_at: null,
      stale: false,
    });
    vi.spyOn(apiClient, 'getTechnicalSummary').mockResolvedValue({
      symbol: 'THYAO.IS',
      timeframe: '1d',
      overall: { signal: 'NEUTRAL', label_tr: 'Nötr', buy: 0, sell: 0, neutral: 0 },
      moving_averages: { items: [], summary: { signal: 'NEUTRAL', buy: 0, sell: 0, neutral: 0 } },
      indicators: { items: [], summary: { signal: 'NEUTRAL', buy: 0, sell: 0, neutral: 0 } },
      pivots: null,
      updated_at: null,
      stale: false,
      insufficient_data: true,
    });
    vi.spyOn(apiClient, 'getAssetHistory').mockResolvedValue({
      symbol: 'THYAO.IS',
      range: '1m',
      currency: 'TRY',
      asset_class: 'BIST_STOCK',
      source: 'YAHOO',
      points: [
        { time: 1730419200, value: 300 },
        { time: 1732924800, value: 318 },
      ],
      change_abs: 18,
      change_pct: 6.0,
      period_high: 320,
      period_low: 298,
      last_price: 318,
    });

    render(
      <DuelArenaTab
        onJumpMarkets={vi.fn()}
        onActionSuccess={vi.fn()}
        onActionError={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByText('Varlıklar ve nakit'));
    const userCard = await screen.findByTestId('duel-card-user');
    await waitFor(() => {
      expect(within(userCard).getByText('THYAO.IS')).toBeInTheDocument();
    });

    // Trend kolonu başlığı ve col-sparkline sınıfı
    const trendHeader = within(userCard).getByRole('columnheader', { name: 'Trend' });
    expect(trendHeader).toHaveClass('col-sparkline');

    // THYAO.IS satırında SVG sparkline butonu, Faiz satırında "—" olmalı
    const sparkBtn = within(userCard).getByRole('button', { name: 'THYAO.IS fiyat grafiği' });
    expect(sparkBtn.querySelector('svg polyline')).not.toBeNull();

    const interestRow = within(userCard).getByText('TRY Faiz %40').closest('tr')!;
    expect(interestRow.querySelector('.duel-sparkline-empty')).toHaveTextContent('—');

    // Sparkline'a tıklayınca AssetDetailDrawer açılmalı
    fireEvent.click(sparkBtn);
    await waitFor(() => {
      expect(screen.getByTestId('asset-detail-drawer')).toBeInTheDocument();
    });
    expect(within(screen.getByTestId('asset-detail-drawer')).getByText('THYAO.IS')).toBeInTheDocument();
  });

  it('hides dust positions (<$0.01) and 0.0% allocation segments, keeps counters consistent, and wires sellAll from drawer', async () => {
    const dustUserPositions: PositionItem[] = [
      ...mockUserPositions,
      {
        id: 99,
        portfolio_id: 'USER',
        asset_type: 'CRYPTO_SPOT',
        symbol: 'DUSTUSDT',
        side: 'LONG',
        currency: 'USD',
        quantity: 0.00001,
        entry_price: 10,
        mark_price: 10,
        cost_basis_usd: 0.0001,
        market_value_usd: 0.0001,
        pnl_usd: 0,
        pnl_pct: 0,
        status: 'OPEN',
        opened_at: '2026-12-06T12:00:00Z',
      },
    ];

    const overviewWithDustAndTinyCash: DuelOverviewResponse = {
      ...mockOverview,
      user: {
        ...mockOverview.user,
        open_positions_count: 2,
        allocation: [
          { key: 'stocks_bist', label: 'BIST', value_usd: 999.9, pct: 99.96 },
          { key: 'cash', label: 'Nakit', value_usd: 0.4, pct: 0.04 },
        ],
      },
    };

    vi.spyOn(apiClient, 'getDuelOverview').mockResolvedValue(overviewWithDustAndTinyCash);
    vi.spyOn(apiClient, 'getPositions').mockImplementation(async (_status, _assetClass, portfolioId) =>
      portfolioId === 'AI' ? mockAiPositions : dustUserPositions,
    );
    vi.spyOn(apiClient, 'getInterestAccounts').mockResolvedValue({
      usd_try_rate: 35.0,
      accounts: [],
      recent_ledger: [],
    });
    vi.spyOn(apiClient, 'getAssetFundamentals').mockResolvedValue({
      symbol: 'THYAO.IS',
      asset_class: 'BIST_STOCK',
      pe_ratio: 6.4,
      pb_ratio: 1.2,
      roe_pct: 22.0,
      market_cap_try: 400_000_000_000,
      market_cap_usd: null,
      return_1m_pct: null,
      return_3m_pct: null,
      return_1y_pct: null,
      allocation: [],
      kap_disclosures: [],
      source: 'ISYATIRIM',
      updated_at: '2026-12-08T10:00:00Z',
      stale: false,
    });
    vi.spyOn(apiClient, 'getTechnicalSummary').mockResolvedValue({
      symbol: 'THYAO.IS',
      timeframe: '1d',
      overall: { signal: 'NEUTRAL', label_tr: 'Nötr', buy: 0, sell: 0, neutral: 0 },
      moving_averages: { items: [], summary: { signal: 'NEUTRAL', buy: 0, sell: 0, neutral: 0 } },
      indicators: { items: [], summary: { signal: 'NEUTRAL', buy: 0, sell: 0, neutral: 0 } },
      pivots: null,
      updated_at: null,
      stale: false,
      insufficient_data: true,
    });
    vi.spyOn(apiClient, 'getAssetHistory').mockResolvedValue({
      symbol: 'THYAO.IS',
      range: '1m',
      currency: 'TRY',
      asset_class: 'BIST_STOCK',
      source: 'YAHOO',
      points: [
        { time: 1730419200, value: 300 },
        { time: 1732924800, value: 318 },
      ],
      change_abs: 18,
      change_pct: 6.0,
      period_high: 320,
      period_low: 298,
      last_price: 318,
    });

    const onOpenQuickTrade = vi.fn();

    render(
      <DuelArenaTab
        onJumpMarkets={vi.fn()}
        onOpenQuickTrade={onOpenQuickTrade}
        onActionSuccess={vi.fn()}
        onActionError={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByText('Varlıklar ve nakit'));
    const userCard = await screen.findByTestId('duel-card-user');
    await waitFor(() => {
      expect(within(userCard).getByText('THYAO.IS')).toBeInTheDocument();
    });

    // Toz pozisyon ne kartta ne de yan yana tabloda görünmemeli
    expect(screen.queryByText('DUSTUSDT')).not.toBeInTheDocument();
    // %0.04 (<0.05) nakit dağılım etiketi "%0.0" olarak görünmemeli
    expect(within(userCard).queryByText(/Nakit %0\.0/i)).not.toBeInTheDocument();
    expect(within(userCard).getByText(/Hisseler %100\.0/i)).toBeInTheDocument();
    // Sayaçlar sadece aktif 1 pozisyonu göstermeli
    expect(within(userCard).getByText('1 Pozisyon')).toBeInTheDocument();
    expect(within(userCard).getByText('1 Kalem')).toBeInTheDocument();

    // Detay çekmecesinden "Tümünü Sat" tıklanınca quick trade sellAll ile açılmalı
    const detailBtn = within(userCard).getByRole('button', { name: 'THYAO.IS temel analiz detayı' });
    fireEvent.click(detailBtn);
    const drawer = await screen.findByTestId('asset-detail-drawer');
    const sellAllBtn = within(drawer).getByRole('button', { name: 'Tümünü Sat' });
    fireEvent.click(sellAllBtn);

    expect(onOpenQuickTrade).toHaveBeenCalledWith('THYAO.IS', {
      initialAction: 'SELL',
      sellAll: true,
    });
  });
});

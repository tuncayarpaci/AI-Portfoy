import type {
  AdminUserActionResponse,
  AdminUsersResponse,
  AIAskResponse,
  AIConfig,
  AIDecisionLog,
  AIRiskProfile,
  AlertsListResponse,
  AssetFundamentalsResponse,
  AssetHistoryRange,
  AssetHistoryResponse,
  AuthMeResponse,
  BacktestRunRequest,
  BacktestRunResponse,
  BacktestRunSummary,
  BenchmarkId,
  CalendarScope,
  CreateAlertRequest,
  DiscoverCategory,
  DiscoverResponse,
  DuelEquityCurveResponse,
  DuelOverviewResponse,
  DuelTopUpResponse,
  EconomicCalendarResponse,
  EquityCurveResponse,
  EquityPoint,
  EquityRange,
  HealthResponse,
  InterestAccountsResponse,
  LLMModelOption,
  LLMModelsResponse,
  LLMProviderId,
  LLMSettingsResponse,
  LLMSettingsUpdatePayload,
  LLMTestPayload,
  LLMTestResponse,
  MacroSummaryResponse,
  MarketHint,
  MarketTick,
  OptionCloseResponse,
  OptionOrderRequest,
  OptionOrderResponse,
  PortfolioId,
  PortfolioSettings,
  PortfolioSummary,
  DailyPerformance,
  PositionItem,
  PriceAlertItem,
  QuickAllocateResponse,
  QuickAllocateTemplate,
  ResetScope,
  SpotOrderRequest,
  SpotOrderResponse,
  SpotWatchlistResponse,
  TechnicalSummaryResponse,
  TechnicalTimeframe,
  TefasRefreshResponse,
  TefasScreenerQuery,
  TefasScreenerResponse,
  TradeItem,
  UserStatus,
} from '../types/api';

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    let code: string | undefined;
    try {
      const body = await res.json();
      if (typeof body?.detail === 'string') {
        message = body.detail;
      } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
        message = body.detail[0].msg;
      }
      if (typeof body?.code === 'string') {
        code = body.code;
      }
    } catch {
      // JSON olmayan hata gövdesi
    }
    throw new ApiError(message, res.status, code);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

function normalizeAiConfig(raw: Record<string, unknown> | undefined | null): AIConfig {
  const src = raw ?? {};
  const provider = typeof src.llm_provider === 'string' ? src.llm_provider.toLowerCase() : undefined;
  const configured =
    typeof src.engine_mode_configured === 'string' ? src.engine_mode_configured.toUpperCase() : undefined;
  let engineMode = typeof src.engine_mode === 'string' ? src.engine_mode : undefined;
  if (!engineMode) {
    if (configured === 'LLM' && provider && provider !== 'builtin') {
      engineMode = `LLM_${provider.toUpperCase()}`;
    } else {
      engineMode = configured ?? 'QUANT_BUILTIN';
    }
  }
  const llmConfigured =
    typeof src.llm_configured === 'boolean'
      ? src.llm_configured
      : provider !== undefined
        ? provider !== 'builtin'
        : configured === 'LLM';

  return {
    enabled: Boolean(src.ai_enabled ?? src.enabled ?? false),
    risk_profile: String(src.ai_risk_profile ?? src.risk_profile ?? 'BALANCED').toUpperCase() as AIRiskProfile,
    interval_minutes: Number(src.ai_schedule_minutes ?? src.interval_minutes ?? 60),
    engine_mode: engineMode,
    llm_configured: llmConfigured,
    llm_provider: provider ?? null,
    model_name:
      typeof src.llm_model === 'string'
        ? src.llm_model
        : typeof src.model_name === 'string'
          ? src.model_name
          : null,
    last_run_at:
      typeof src.ai_last_run_at === 'string'
        ? src.ai_last_run_at
        : typeof src.last_run_at === 'string'
          ? src.last_run_at
          : null,
  };
}

function normalizeDecisionLog(raw: Record<string, unknown>): AIDecisionLog {
  const inner =
    raw.decision && typeof raw.decision === 'object'
      ? ({ ...raw, ...(raw.decision as Record<string, unknown>) } as Record<string, unknown>)
      : raw;
  const provider = typeof inner.provider === 'string' ? inner.provider.toLowerCase() : '';
  let engineMode = typeof inner.engine_mode === 'string' ? inner.engine_mode : 'QUANT_BUILTIN';
  if (engineMode.toUpperCase() === 'LLM' && provider && provider !== 'builtin') {
    engineMode = `LLM_${provider.toUpperCase()}`;
  }
  const latency = inner.latency_ms ?? inner.duration_ms;

  return {
    id: Number(inner.id ?? inner.decision_id ?? 0),
    created_at: String(inner.created_at ?? inner.ts ?? ''),
    engine_mode: engineMode,
    model_name: typeof inner.model_name === 'string' ? inner.model_name : null,
    risk_profile: typeof inner.risk_profile === 'string' ? inner.risk_profile : undefined,
    market_regime: String(inner.market_regime ?? 'NEUTRAL'),
    summary_tr: String(inner.summary_tr ?? ''),
    actions: Array.isArray(inner.actions) ? (inner.actions as AIDecisionLog['actions']) : [],
    latency_ms: typeof latency === 'number' ? latency : null,
    equity_before_usd: typeof inner.equity_before_usd === 'number' ? inner.equity_before_usd : null,
    equity_after_usd: typeof inner.equity_after_usd === 'number' ? inner.equity_after_usd : null,
  };
}

function normalizeEquityPoints(rawList: unknown): EquityPoint[] {
  if (!Array.isArray(rawList)) return [];
  const out: EquityPoint[] = [];
  for (const item of rawList) {
    if (!item || typeof item !== 'object') continue;
    const rec = item as Record<string, unknown>;
    const time =
      typeof rec.time === 'number'
        ? rec.time
        : typeof rec.ts_ms === 'number'
          ? Math.floor(rec.ts_ms / 1000)
          : NaN;
    const value =
      typeof rec.value === 'number'
        ? rec.value
        : typeof rec.equity_usd === 'number'
          ? rec.equity_usd
          : NaN;
    if (Number.isFinite(time) && Number.isFinite(value)) {
      out.push({ time, value });
    }
  }
  return out;
}

function normalizeLlmSettings(raw: Record<string, unknown>): LLMSettingsResponse {
  const hasApiKey = Boolean(raw.has_api_key);
  const masked =
    typeof raw.api_key_hint === 'string'
      ? raw.api_key_hint
      : typeof raw.api_key_masked === 'string'
        ? raw.api_key_masked
        : null;
  const source =
    typeof raw.source === 'string'
      ? raw.source
      : typeof raw.api_key_source === 'string'
        ? raw.api_key_source
        : 'none';
  const modelName =
    typeof raw.model === 'string'
      ? raw.model
      : typeof raw.model_name === 'string'
        ? raw.model_name
        : '';

  return {
    provider: typeof raw.provider === 'string' ? raw.provider : 'gemini',
    model_name: modelName,
    has_api_key: hasApiKey,
    api_key_masked: masked,
    api_key_source: source,
    active_engine_mode:
      typeof raw.active_engine_mode === 'string' ? raw.active_engine_mode : undefined,
    llm_active: Boolean(raw.llm_active ?? hasApiKey),
    updated_at: typeof raw.updated_at === 'string' ? raw.updated_at : null,
    providers: Array.isArray(raw.providers)
      ? (raw.providers as LLMSettingsResponse['providers'])
      : [],
  };
}

export const apiClient = {
  getHealth: () => request<HealthResponse>('/api/health'),

  getMarketSnapshot: () => request<MarketTick>('/api/market/snapshot'),

  getAssetFundamentals: (symbol: string) =>
    request<AssetFundamentalsResponse>(
      `/api/market/fundamentals/${encodeURIComponent(symbol.trim().toUpperCase())}`,
    ),

  getAssetHistory: (symbol: string, range: AssetHistoryRange = '1m') =>
    request<AssetHistoryResponse>(
      `/api/market/history/${encodeURIComponent(symbol.trim().toUpperCase())}?range=${encodeURIComponent(range)}`,
    ),

  getTechnicalSummary: (symbol: string, timeframe: TechnicalTimeframe = '1d') =>
    request<TechnicalSummaryResponse>(
      `/api/market/technical/${encodeURIComponent(symbol.trim().toUpperCase())}?timeframe=${encodeURIComponent(timeframe)}`,
    ),

  getMacroSummary: () => request<MacroSummaryResponse>('/api/market/macro'),

  getDiscoverList: (category: DiscoverCategory = 'all') =>
    request<DiscoverResponse>(`/api/market/discover?category=${encodeURIComponent(category)}`),

  getEconomicCalendar: (scope: CalendarScope = 'all') =>
    request<EconomicCalendarResponse>(`/api/market/calendar?scope=${encodeURIComponent(scope)}`),

  getTefasScreener: (params: TefasScreenerQuery = {}) => {
    const qs = new URLSearchParams();
    if (params.q && params.q.trim()) qs.set('q', params.q.trim());
    if (params.fund_type) qs.set('fund_type', params.fund_type);
    if (params.category && params.category.trim()) qs.set('category', params.category.trim());
    if (params.include_non_tefas !== undefined) {
      qs.set('include_non_tefas', params.include_non_tefas ? 'true' : 'false');
    }
    if (typeof params.min_risk === 'number') qs.set('min_risk', String(params.min_risk));
    if (typeof params.max_risk === 'number') qs.set('max_risk', String(params.max_risk));
    if (params.sort_by) qs.set('sort_by', params.sort_by);
    if (params.sort_dir) qs.set('sort_dir', params.sort_dir);
    if (typeof params.page === 'number') qs.set('page', String(params.page));
    if (typeof params.page_size === 'number') qs.set('page_size', String(params.page_size));
    const queryStr = qs.toString();
    return request<TefasScreenerResponse>(
      queryStr ? `/api/market/tefas/screener?${queryStr}` : '/api/market/tefas/screener',
    );
  },

  refreshTefasCatalog: () =>
    request<TefasRefreshResponse>('/api/market/tefas/screener/refresh', {
      method: 'POST',
    }),

  getAlerts: () => request<AlertsListResponse>('/api/alerts'),

  createAlert: (payload: CreateAlertRequest) =>
    request<PriceAlertItem>('/api/alerts', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  deleteAlert: (id: number) =>
    request<{ deleted: boolean; id: number }>(`/api/alerts/${id}`, {
      method: 'DELETE',
    }),

  acknowledgeAlert: (id: number) =>
    request<PriceAlertItem>(`/api/alerts/${id}/ack`, {
      method: 'POST',
    }),

  getDailyPerformance: () => request<DailyPerformance>('/api/portfolio/daily'),

  getPortfolioSummary: (portfolioId: PortfolioId = 'USER') =>
    request<PortfolioSummary>(
      portfolioId === 'USER'
        ? '/api/portfolio/summary'
        : `/api/portfolio/summary?portfolio_id=${encodeURIComponent(portfolioId)}`,
    ),

  getPortfolioSettings: () => request<PortfolioSettings>('/api/portfolio/settings'),

  updatePortfolioSettings: (payload: Partial<PortfolioSettings>) =>
    request<PortfolioSettings>('/api/portfolio/settings', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  resetPortfolio: (initialBalanceUsd: number, scope: ResetScope = 'BOTH') =>
    request<{ status: string; cash_usd?: number; auto_trade_enabled?: boolean; scope?: ResetScope }>(
      '/api/portfolio/reset',
      {
        method: 'POST',
        body: JSON.stringify({ initial_balance_usd: initialBalanceUsd, confirm: true, scope }),
      },
    ),

  getEquityCurve: (range: EquityRange = '7d', portfolioId: PortfolioId = 'USER') =>
    request<EquityCurveResponse>(
      `/api/portfolio/equity-curve?range=${encodeURIComponent(range)}&portfolio_id=${encodeURIComponent(portfolioId)}`,
    ),

  getPositions: async (
    status: 'open' | 'closed' | 'all' = 'open',
    assetType = 'all',
    portfolioId: PortfolioId = 'USER',
  ) => {
    const res = await request<{ positions?: PositionItem[] } | PositionItem[]>(
      `/api/positions?status=${encodeURIComponent(status)}&asset_type=${encodeURIComponent(assetType)}&portfolio_id=${encodeURIComponent(portfolioId)}`,
    );
    return Array.isArray(res) ? res : (res.positions ?? []);
  },

  getTrades: async (
    assetType = 'all',
    limit = 200,
    offset = 0,
    portfolioId: PortfolioId = 'USER',
  ) => {
    const res = await request<{ trades?: TradeItem[] } | TradeItem[]>(
      `/api/trades?asset_type=${encodeURIComponent(assetType)}&limit=${limit}&offset=${offset}&portfolio_id=${encodeURIComponent(portfolioId)}`,
    );
    return Array.isArray(res) ? res : (res.trades ?? []);
  },

  getTradesCsvUrl: (assetType = 'all', portfolioId: PortfolioId = 'USER') =>
    `/api/trades/export.csv?asset_type=${encodeURIComponent(assetType)}&portfolio_id=${encodeURIComponent(portfolioId)}`,

  placeOptionOrder: (payload: OptionOrderRequest) =>
    request<OptionOrderResponse>('/api/options/order', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  closeOptionPosition: (positionId: number) =>
    request<OptionCloseResponse>(`/api/options/close/${positionId}`, {
      method: 'POST',
    }),

  setAutoTrade: (enabled: boolean) =>
    request<{ auto_trade_enabled: boolean; updated_at: string }>('/api/options/auto-trade', {
      method: 'PUT',
      body: JSON.stringify({ enabled }),
    }),

  getSpotWatchlist: () => request<SpotWatchlistResponse>('/api/spot/watchlist'),

  addWatchlistSymbol: (symbol: string, marketHint: MarketHint = 'AUTO', displayName?: string) =>
    request<{
      symbol: string;
      market: string;
      currency: 'USD' | 'TRY';
      display_name: string;
      price_local: number;
    }>('/api/spot/watchlist', {
      method: 'POST',
      body: JSON.stringify({
        symbol,
        market_hint: marketHint,
        ...(displayName && displayName.trim() ? { display_name: displayName.trim().slice(0, 160) } : {}),
      }),
    }),

  removeWatchlistSymbol: (symbol: string) =>
    request<{ status: string }>(`/api/spot/watchlist/${encodeURIComponent(symbol)}`, {
      method: 'DELETE',
    }),

  placeSpotOrder: (payload: SpotOrderRequest) =>
    request<SpotOrderResponse>('/api/spot/order', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getInterestAccounts: (portfolioId: PortfolioId = 'USER') =>
    request<InterestAccountsResponse>(
      `/api/interest/accounts?portfolio_id=${encodeURIComponent(portfolioId)}`,
    ),

  updateInterestRate: (currency: 'USD' | 'TRY', annualRatePct: number) =>
    request<{ currency: string; annual_rate_pct: number }>(
      `/api/interest/accounts/${currency}`,
      {
        method: 'PUT',
        body: JSON.stringify({ annual_rate_pct: annualRatePct }),
      },
    ),

  depositInterest: (currency: 'USD' | 'TRY', amountUsd: number) =>
    request<{ status?: string; cash_after_usd?: number }>('/api/interest/deposit', {
      method: 'POST',
      body: JSON.stringify({ currency, amount_usd: amountUsd }),
    }),

  withdrawInterest: (
    currency: 'USD' | 'TRY',
    amountLocal: number | null,
    withdrawAll = false,
    amountUsd: number | null = null,
  ) =>
    request<{ status?: string; cash_after_usd?: number }>('/api/interest/withdraw', {
      method: 'POST',
      body: JSON.stringify({
        currency,
        amount_local: withdrawAll ? null : amountLocal,
        amount_usd: withdrawAll ? null : amountUsd,
        withdraw_all: withdrawAll,
      }),
    }),

  accrueInterest: (days = 1) =>
    request<{
      days_accrued: number;
      accrued_total_usd: number;
      accounts: InterestAccountsResponse['accounts'];
    }>('/api/interest/accrue', {
      method: 'POST',
      body: JSON.stringify({ days }),
    }),

  runBacktest: (payload: BacktestRunRequest) =>
    request<BacktestRunResponse>('/api/backtest/run', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getBacktestRuns: async () => {
    const res = await request<{ runs?: BacktestRunSummary[] } | BacktestRunSummary[]>(
      '/api/backtest/runs',
    );
    return Array.isArray(res) ? res : (res.runs ?? []);
  },

  getBacktestRunDetail: (runId: number) =>
    request<BacktestRunResponse>(`/api/backtest/runs/${runId}`),

  // Sen vs Yapay Zekâ (Duel & AI)
  getDuelOverview: async (): Promise<DuelOverviewResponse> => {
    const raw = await request<DuelOverviewResponse & { ai_config?: Record<string, unknown> }>(
      '/api/duel/overview',
    );
    const userWin = (raw.user as unknown as { win_rate?: { open_count?: number } })?.win_rate;
    const aiWin = (raw.ai as unknown as { win_rate?: { open_count?: number } })?.win_rate;
    return {
      ...raw,
      user: {
        ...raw.user,
        open_positions_count: raw.user.open_positions_count ?? userWin?.open_count,
      },
      ai: {
        ...raw.ai,
        open_positions_count: raw.ai.open_positions_count ?? aiWin?.open_count,
      },
      ai_config: raw.ai_config ? normalizeAiConfig(raw.ai_config) : undefined,
    };
  },

  getDuelEquityCurve: async (
    range: EquityRange = '7d',
    benchmark: BenchmarkId = 'NONE',
  ): Promise<DuelEquityCurveResponse> => {
    const bmParam =
      benchmark && benchmark !== 'NONE' ? `&benchmark=${encodeURIComponent(benchmark)}` : '';
    const raw = await request<{
      range?: EquityRange;
      user?: unknown;
      ai?: unknown;
      benchmark?: BenchmarkId;
      benchmark_label?: string | null;
      benchmark_series?: unknown;
    }>(`/api/duel/equity-curve?range=${encodeURIComponent(range)}${bmParam}`);
    const out: DuelEquityCurveResponse = {
      range: raw.range ?? range,
      user: normalizeEquityPoints(raw.user),
      ai: normalizeEquityPoints(raw.ai),
    };
    if (raw.benchmark && raw.benchmark !== 'NONE') {
      out.benchmark = raw.benchmark;
      out.benchmark_label = raw.benchmark_label ?? null;
      out.benchmark_series = normalizeEquityPoints(raw.benchmark_series);
    }
    return out;
  },

  quickAllocateUser: (preset: QuickAllocateTemplate) =>
    request<QuickAllocateResponse>('/api/duel/quick-allocate', {
      method: 'POST',
      body: JSON.stringify({ preset }),
    }),

  quickAllocateAi: (preset: QuickAllocateTemplate) =>
    request<QuickAllocateResponse & { portfolio_id?: PortfolioId; risk_profile?: string }>(
      '/api/duel/quick-allocate',
      {
        method: 'POST',
        body: JSON.stringify({ preset, portfolio_id: 'AI' }),
      },
    ),

  topUpBothPortfolios: (amountUsd: number) =>
    request<DuelTopUpResponse>('/api/duel/top-up', {
      method: 'POST',
      body: JSON.stringify({ amount_usd: amountUsd }),
    }),

  runAiTurn: async (): Promise<AIDecisionLog> => {
    const raw = await request<Record<string, unknown>>('/api/ai/run', {
      method: 'POST',
    });
    return normalizeDecisionLog(raw);
  },

  getAiDecisions: async (limit = 20): Promise<AIDecisionLog[]> => {
    const res = await request<{ decisions?: Record<string, unknown>[] } | Record<string, unknown>[]>(
      `/api/ai/decisions?limit=${limit}`,
    );
    const list = Array.isArray(res) ? res : (res.decisions ?? []);
    return list.map(normalizeDecisionLog);
  },

  getAiConfig: async (): Promise<AIConfig> => {
    const raw = await request<Record<string, unknown>>('/api/ai/config');
    return normalizeAiConfig(raw);
  },

  updateAiConfig: async (payload: Partial<AIConfig>): Promise<AIConfig> => {
    const body: Record<string, unknown> = {};
    if (payload.enabled !== undefined) body.ai_enabled = payload.enabled;
    if (payload.risk_profile !== undefined) body.ai_risk_profile = payload.risk_profile;
    if (payload.interval_minutes !== undefined) body.ai_schedule_minutes = payload.interval_minutes;

    const raw = await request<Record<string, unknown>>('/api/ai/config', {
      method: 'PUT',
      body: JSON.stringify(body),
    });
    return normalizeAiConfig(raw);
  },

  getLlmSettings: async (): Promise<LLMSettingsResponse> => {
    const raw = await request<Record<string, unknown>>('/api/ai/llm-settings');
    return normalizeLlmSettings(raw);
  },

  updateLlmSettings: async (payload: LLMSettingsUpdatePayload): Promise<LLMSettingsResponse> => {
    const model = payload.model_name ?? payload.model;
    const body: Record<string, unknown> = {
      provider: payload.provider,
      ...(model !== undefined ? { model } : {}),
      ...(payload.api_key ? { api_key: payload.api_key } : {}),
      ...(payload.clear_api_key ? { clear_api_key: true } : {}),
    };
    const raw = await request<Record<string, unknown>>('/api/ai/llm-settings', {
      method: 'PUT',
      body: JSON.stringify(body),
    });
    return normalizeLlmSettings(raw);
  },

  testLlmConnection: async (payload?: LLMTestPayload): Promise<LLMTestResponse> => {
    const model = payload?.model_name ?? payload?.model;
    const body: Record<string, unknown> = {
      ...(payload?.provider ? { provider: payload.provider } : {}),
      ...(model ? { model } : {}),
      ...(payload?.api_key ? { api_key: payload.api_key } : {}),
    };
    const raw = await request<Record<string, unknown>>('/api/ai/llm-test', {
      method: 'POST',
      body: JSON.stringify(body),
    });
    return {
      ok: Boolean(raw.ok),
      provider: typeof raw.provider === 'string' ? raw.provider : undefined,
      model_name:
        typeof raw.model === 'string'
          ? raw.model
          : typeof raw.model_name === 'string'
            ? raw.model_name
            : undefined,
      latency_ms: typeof raw.latency_ms === 'number' ? raw.latency_ms : null,
      message_tr: typeof raw.message_tr === 'string' ? raw.message_tr : undefined,
      message: typeof raw.message === 'string' ? raw.message : undefined,
      error: typeof raw.error === 'string' ? raw.error : null,
      available_models: Array.isArray(raw.available_models)
        ? (raw.available_models as LLMModelOption[])
        : undefined,
    };
  },

  fetchLiveLlmModels: async (
    provider: LLMProviderId,
    apiKey?: string,
  ): Promise<LLMModelsResponse> => {
    const trimmedKey = apiKey?.trim();
    const body: Record<string, unknown> = {
      provider,
      ...(trimmedKey ? { api_key: trimmedKey } : {}),
    };
    const raw = await request<Record<string, unknown>>('/api/ai/llm-models', {
      method: 'POST',
      body: JSON.stringify(body),
    });
    const models = Array.isArray(raw.models) ? (raw.models as LLMModelOption[]) : [];
    return {
      ok: Boolean(raw.ok),
      provider: typeof raw.provider === 'string' ? raw.provider : provider,
      count: typeof raw.count === 'number' ? raw.count : models.length,
      models,
      message: typeof raw.message === 'string' ? raw.message : undefined,
    };
  },

  askAssistant: (question: string) =>
    request<AIAskResponse>('/api/ai/ask', {
      method: 'POST',
      body: JSON.stringify({ question }),
    }),

  // Kimlik Doğrulama & Yönetici Kullanıcı Yönetimi
  getAuthMe: () => request<AuthMeResponse>('/auth/me'),

  logout: () =>
    request<{ ok: boolean }>('/auth/logout', {
      method: 'POST',
    }),

  getAdminUsers: (status?: 'all' | UserStatus) =>
    request<AdminUsersResponse>(
      status ? `/api/admin/users?status=${encodeURIComponent(status)}` : '/api/admin/users',
    ),

  approveAdminUser: (userId: number) =>
    request<AdminUserActionResponse>(`/api/admin/users/${userId}/approve`, {
      method: 'POST',
    }),

  rejectAdminUser: (userId: number) =>
    request<AdminUserActionResponse>(`/api/admin/users/${userId}/reject`, {
      method: 'POST',
    }),
};

export type TabId = 'arena' | 'portfolio' | 'more' | 'spot' | 'vault' | 'crypto' | 'backtest';
export type EquityRange = '1d' | '7d' | '30d' | 'all';
export type BenchmarkId = 'NONE' | 'GOLD' | 'BIST100' | 'SP500';
export type TechnicalTimeframe = '15m' | '1h' | '1d' | '1w';
export type AssetHistoryRange = '1d' | '1w' | '1m' | '3m' | '6m' | '1y' | '5y';
export type TechnicalSignal = 'STRONG_BUY' | 'BUY' | 'NEUTRAL' | 'SELL' | 'STRONG_SELL';
export type PortfolioId = 'USER' | 'AI';
export type ResetScope = 'BOTH' | 'USER' | 'AI';
export type AssetType =
  | 'OPTION'
  | 'GOLD'
  | 'COMMODITY'
  | 'US_STOCK'
  | 'BIST_STOCK'
  | 'TEFAS_FUND'
  | 'WORLD_STOCK'
  | 'CRYPTO_SPOT'
  | 'INTEREST';
export type MarketHint = 'AUTO' | 'BIST' | 'TEFAS' | 'US';
export type AIRiskProfile = 'CONSERVATIVE' | 'BALANCED' | 'AGGRESSIVE';
export type MarketRegime = 'RISK_ON' | 'NEUTRAL' | 'RISK_OFF';
export type QuickAllocateTemplate =
  | 'BALANCED_TR_GLOBAL'
  | 'AGGRESSIVE_CRYPTO_TECH'
  | 'DEFENSIVE_GOLD_FAIZ';

export interface HealthResponse {
  status: string;
  uptime_sec: number;
  db: { ok: boolean; journal_mode: string };
  binance_ws: { connected: boolean; last_msg_age_ms: number; reconnect_count: number };
  yahoo_feed: { cached_symbols: number; rate_limited: boolean };
}

export interface AllocationItem {
  key: 'cash' | 'options' | 'gold' | 'stocks_us' | 'stocks_bist' | 'interest' | string;
  label: string;
  value_usd: number;
  pct: number;
}

export interface WinRateSummary {
  pct: number;
  wins: number;
  losses: number;
  total_closed: number;
  open_count: number;
}

export interface RiskShieldSummary {
  auto_trade_enabled: boolean;
  open_positions: number;
  max_open_positions: number;
  window_risk_used_usd: number;
  max_window_risk_usd: number;
  kelly_fraction: number;
  max_spread_pct?: number;
}

export interface DailyPerformance {
  since: string;
  pnl_usd: number;
  other_usd: number;
  contributions: { symbol: string; pnl_usd: number }[];
}

export interface PortfolioSummary {
  equity_usd: number;
  equity_try: number;
  cash_usd: number;
  spot_cash_usd?: number;
  initial_balance_usd: number;
  total_return_usd: number;
  total_return_pct: number;
  realized_pnl_usd: number;
  unrealized_pnl_usd: number;
  usd_try_rate: number;
  win_rate: WinRateSummary;
  allocation: AllocationItem[];
  risk_shield: RiskShieldSummary;
  spot_fee_pct?: number;
}

export interface PortfolioSettings {
  initial_balance_usd: number;
  cash_usd?: number;
  auto_trade_enabled?: boolean;
  max_open_positions?: number;
  max_window_risk_usd?: number;
  min_edge_bps: number;
  max_spread_pct?: number;
  tp_pct: number;
  sl_pct: number;
  spot_fee_pct: number;
  kelly_fraction: number;
  default_trade_usd: number;
  updated_at?: string;
}

export interface EquityPoint {
  time: number; // Unix seconds (UTCTimestamp)
  value: number;
  phase?: 'IS' | 'OOS';
}

export interface EquityCurveResponse {
  range: EquityRange;
  points: EquityPoint[];
}

export interface PositionItem {
  id: number;
  portfolio_id?: PortfolioId;
  asset_type: AssetType;
  symbol: string;
  side: 'UP' | 'DOWN' | 'LONG';
  currency: 'USD' | 'TRY';
  quantity: number;
  entry_price: number;
  mark_price?: number;
  cost_basis_usd: number;
  market_value_usd?: number;
  pnl_usd?: number;
  pnl_pct?: number;
  strike_price?: number | null;
  window_end_ms?: number | null;
  status: 'OPEN' | 'CLOSED' | 'SETTLED';
  is_auto?: boolean;
  sparkline?: number[];
  opened_at: string;
  closed_at?: string | null;
  close_reason?: string | null;
}

export interface TradeItem {
  id: number;
  portfolio_id?: PortfolioId;
  asset_type: AssetType;
  symbol: string;
  action: string;
  side: string;
  currency: 'USD' | 'TRY';
  quantity: number;
  price_local: number;
  fx_rate: number;
  gross_usd: number;
  fee_usd: number;
  realized_pnl_usd: number;
  close_reason?: string | null;
  created_at: string;
}

export interface OptionClob {
  up_bid: number;
  up_ask: number;
  dn_bid: number;
  dn_ask: number;
  spread: number;
}

export interface OptionMicro {
  cvd_1m_usd: number;
  obi: number;
  mom_15s_bps: number;
  vol_1s_bps: number;
  sigma_annual: number;
}

export interface OptionSignal {
  direction: 'UP' | 'DOWN' | 'NONE';
  net_edge_bps: number;
  kelly_stake_usd: number;
  shield_ok: boolean;
  shield_reason: string | null;
}

export interface OptionCoinSnapshot {
  price: number;
  strike: number;
  diff_bps: number;
  bs_p_up: number;
  model_p_up: number;
  model_p_dn: number;
  clob: OptionClob;
  micro: OptionMicro;
  signal: OptionSignal;
  sparkline: number[];
}

export interface MarketTick {
  type: 'market_tick';
  ts_ms: number;
  ws_latency_ms: number;
  binance_connected: boolean;
  usd_try: number;
  gold: {
    ons_usd: number;
    gram_try: number;
    gram_usd: number;
    change_24h_pct: number;
  };
  window: {
    start_ms: number;
    end_ms: number;
    tau_sec: number;
  };
  options: Record<string, OptionCoinSnapshot>;
  portfolio?: PortfolioSummary;
  ai_portfolio?: PortfolioSummary;
}

export interface OptionOrderRequest {
  symbol: string;
  side: 'UP' | 'DOWN';
  stake_usd?: number | null;
  use_kelly?: boolean;
}

export interface OptionOrderResponse {
  position_id: number;
  symbol: string;
  side: 'UP' | 'DOWN';
  strike_price: number;
  entry_price: number;
  quantity: number;
  stake_usd: number;
  window_end_ms: number;
  cash_after_usd: number;
}

export interface OptionCloseResponse {
  position_id: number;
  close_price: number;
  proceeds_usd: number;
  realized_pnl_usd: number;
  close_reason: string;
  cash_after_usd: number;
}

export interface SpotGoldOns {
  symbol: string;
  price_usd: number;
  change_24h_pct: number;
  source: string;
  ref_yahoo_usd?: number | null;
}

export interface SpotGoldGram {
  symbol: string;
  price_try: number;
  price_usd: number;
  change_24h_pct: number;
  source: string;
}

export type SpotMarketCode =
  | 'US'
  | 'BIST'
  | 'TEFAS'
  | 'WORLD'
  | 'CRYPTO_SPOT'
  | 'COMMODITY'
  | 'GOLD'
  | string;

export interface SpotStockItem {
  symbol: string;
  market: SpotMarketCode;
  asset_type?: AssetType | string;
  display_name: string;
  currency: 'USD' | 'TRY';
  price_local: number;
  price_usd: number;
  change_pct: number;
  sparkline: number[];
  market_open: boolean;
  stale: boolean;
  fetched_age_sec?: number;
  last_fetched_at?: string | null;
  is_participation?: boolean;
  participation_indices?: string[];
  allocation?: TefasAllocationItem[];
  allocation_date?: string | null;
  aum_try?: number | null;
  investor_count?: number | null;
  risk_level?: number | null;
  category?: string | null;
}

export interface SpotWatchlistResponse {
  usd_try_rate: number;
  gold: {
    ons: SpotGoldOns;
    gram: SpotGoldGram;
  };
  stocks: SpotStockItem[];
  crypto?: SpotStockItem[];
  assets?: SpotStockItem[];
}

export interface SpotOrderRequest {
  symbol: string;
  action: 'BUY' | 'SELL';
  amount_usd?: number | null;
  quantity?: number | null;
}

export interface SpotOrderResponse {
  trade_id: number;
  position_id: number;
  symbol: string;
  action: 'BUY' | 'SELL';
  currency: 'USD' | 'TRY';
  quantity: number;
  exec_price_local: number;
  fx_rate: number;
  gross_usd: number;
  fee_usd: number;
  avg_entry_price_local: number;
  realized_pnl_usd: number;
  cash_after_usd: number;
  market_closed_warning: boolean;
}

export interface InterestAccount {
  currency: 'USD' | 'TRY';
  principal_local: number;
  accrued_interest_local: number;
  total_local: number;
  total_usd: number;
  annual_rate_pct: number;
  daily_yield_local: number;
  last_accrual_date?: string;
}

export interface InterestLedgerItem {
  id: number;
  currency: 'USD' | 'TRY';
  entry_type: string;
  amount_local: number;
  amount_usd: number;
  fx_rate: number;
  rate_pct?: number | null;
  accrual_date: string;
  is_simulated: boolean | number;
  note?: string | null;
  created_at: string;
}

export interface InterestAccountsResponse {
  usd_try_rate: number;
  accounts: InterestAccount[];
  recent_ledger: InterestLedgerItem[];
}

export interface BacktestMetrics {
  trades: number;
  win_rate_pct: number;
  net_pnl_usd: number;
  net_return_pct: number;
  max_drawdown_pct: number;
  sharpe: number;
}

export interface BacktestRunRequest {
  symbol: string;
  interval?: '1m' | '5m';
  days: number;
  initial_balance_usd: number;
  min_edge_bps: number;
  kelly_fraction: number;
}

export interface BacktestRunResponse {
  run_id: number;
  symbol: string;
  days: number;
  candles_used: number;
  in_sample: BacktestMetrics;
  out_of_sample: BacktestMetrics;
  equity_curve: EquityPoint[];
  created_at?: string;
}

export interface BacktestRunSummary {
  id: number;
  symbol: string;
  days: number;
  initial_balance_usd: number;
  min_edge_bps: number;
  kelly_fraction: number;
  in_sample: BacktestMetrics;
  out_of_sample: BacktestMetrics;
  created_at: string;
}

export interface AIConfig {
  enabled: boolean;
  risk_profile: AIRiskProfile;
  interval_minutes: number;
  engine_mode?: string;
  llm_configured?: boolean;
  llm_provider?: string | null;
  model_name?: string | null;
  last_run_at?: string | null;
}

export type LLMProviderId =
  | 'gemini'
  | 'openai'
  | 'anthropic'
  | 'deepseek'
  | 'grok'
  | 'openrouter';

export interface LLMModelOption {
  id: string;
  label: string;
  recommended?: boolean;
  note?: string;
  description_tr?: string;
}

export interface LLMProviderMeta {
  id: LLMProviderId;
  name: string;
  description_tr: string;
  default_model: string;
  models: LLMModelOption[];
  docs_url?: string;
  key_prefix?: string;
}

export type LLMApiKeySource = 'db' | 'env' | 'none' | string;

export interface LLMSettingsResponse {
  provider: LLMProviderId | 'builtin' | string;
  model_name: string;
  has_api_key: boolean;
  api_key_masked: string | null;
  api_key_source: LLMApiKeySource;
  active_engine_mode?: string;
  llm_active?: boolean;
  updated_at?: string | null;
  providers: LLMProviderMeta[];
}

export interface LLMSettingsUpdatePayload {
  provider: LLMProviderId;
  model_name?: string;
  model?: string;
  api_key?: string | null;
  clear_api_key?: boolean;
}

export interface LLMTestPayload {
  provider?: LLMProviderId;
  model_name?: string;
  model?: string;
  api_key?: string | null;
}

export interface LLMTestResponse {
  ok: boolean;
  provider?: string;
  model_name?: string;
  latency_ms?: number | null;
  message_tr?: string;
  message?: string;
  error?: string | null;
  available_models?: LLMModelOption[];
}

export interface LLMModelsResponse {
  ok: boolean;
  provider: string;
  count: number;
  models: LLMModelOption[];
  message?: string;
}

export interface DuelPortfolioSnapshot {
  portfolio_id: PortfolioId;
  equity_usd: number;
  equity_try?: number;
  cash_usd: number;
  initial_balance_usd: number;
  total_return_usd: number;
  total_return_pct: number;
  realized_pnl_usd?: number;
  unrealized_pnl_usd?: number;
  open_positions_count?: number;
  positions?: PositionItem[];
  allocation?: AllocationItem[];
}

export interface DuelOverviewResponse {
  user: DuelPortfolioSnapshot;
  ai: DuelPortfolioSnapshot;
  leader: 'USER' | 'AI' | 'TIE';
  spread_usd: number;
  spread_pct?: number;
  usd_try_rate?: number;
  ai_config?: AIConfig;
}

export interface DuelEquityCurveResponse {
  range: EquityRange;
  user: EquityPoint[];
  ai: EquityPoint[];
  benchmark?: BenchmarkId;
  benchmark_label?: string | null;
  benchmark_series?: EquityPoint[];
}

export interface DuelTopUpResponse {
  added_usd: number;
  user: DuelPortfolioSnapshot;
  ai: DuelPortfolioSnapshot;
  leader: 'USER' | 'AI' | 'TIE';
  spread_usd: number;
  spread_pct: number;
}

export interface QuickAllocateResponse {
  status?: string;
  preset?: QuickAllocateTemplate | string;
  template?: QuickAllocateTemplate | string;
  budget_usd?: number;
  executed_count?: number;
  executed_orders?: number;
  cash_after_usd?: number;
  summary_tr?: string;
  message?: string;
}

export interface AIDecisionAction {
  action_type: 'SPOT_BUY' | 'SPOT_SELL' | 'INTEREST_DEPOSIT' | 'INTEREST_WITHDRAW' | 'HOLD' | string;
  symbol: string;
  currency?: 'USD' | 'TRY' | string;
  amount_usd: number;
  reason_tr: string;
  executed?: boolean;
}

export interface AIDecisionLog {
  id: number;
  created_at: string;
  engine_mode: string;
  model_name?: string | null;
  risk_profile?: AIRiskProfile | string;
  market_regime: MarketRegime | string;
  summary_tr: string;
  actions: AIDecisionAction[];
  latency_ms?: number | null;
  equity_before_usd?: number | null;
  equity_after_usd?: number | null;
}

export interface KapDisclosureItem {
  symbol?: string;
  title: string;
  published_at: string | null;
  url: string | null;
  fetched_at?: string | null;
}

export interface TefasAllocationItem {
  label: string;
  pct: number;
}

export interface AssetHistoryPoint {
  time: number; // unix seconds
  value: number;
  open?: number;
  high?: number;
  low?: number;
  close?: number;
}

export interface AssetHistoryResponse {
  symbol: string;
  range: AssetHistoryRange;
  currency: 'USD' | 'TRY' | 'EUR' | 'GBP' | string;
  asset_class: string;
  source: string;
  points: AssetHistoryPoint[];
  change_abs: number | null;
  change_pct: number | null;
  period_high: number | null;
  period_low: number | null;
  last_price: number | null;
  note?: string | null;
}

export interface AssetFundamentalsResponse {
  symbol: string;
  asset_class: AssetType | string | null;
  pe_ratio: number | null;
  pb_ratio: number | null;
  roe_pct: number | null;
  market_cap_try: number | null;
  market_cap_usd: number | null;
  return_1m_pct: number | null;
  return_3m_pct: number | null;
  return_1y_pct: number | null;
  day_low?: number | null;
  day_high?: number | null;
  week_52_low?: number | null;
  week_52_high?: number | null;
  target_mean_price?: number | null;
  target_upside_pct?: number | null;
  analyst_consensus?: string | null;
  analyst_count?: number | null;
  allocation: TefasAllocationItem[];
  allocation_date?: string | null;
  kap_disclosures: KapDisclosureItem[];
  source: string | null;
  updated_at: string | null;
  stale: boolean;
  fund_type?: TefasFundType | string | null;
  category?: string | null;
  risk_level?: number | null;
  aum_try?: number | null;
  investor_count?: number | null;
  return_6m_pct?: number | null;
  return_ytd_pct?: number | null;
  return_3y_pct?: number | null;
  return_5y_pct?: number | null;
  tefas_traded?: boolean;
  is_participation?: boolean;
  participation_indices?: string[];
}

export interface TechnicalSummaryCounts {
  signal: TechnicalSignal;
  label_tr?: string;
  buy: number;
  sell: number;
  neutral: number;
}

export interface TechnicalMovingAverageItem {
  period: number;
  name: string;
  sma: number;
  sma_signal: 'BUY' | 'SELL' | 'NEUTRAL' | string;
  ema: number;
  ema_signal: 'BUY' | 'SELL' | 'NEUTRAL' | string;
}

export interface TechnicalIndicatorItem {
  name: string;
  value: number;
  signal: 'BUY' | 'SELL' | 'NEUTRAL' | 'OVERBOUGHT' | 'OVERSOLD' | string;
  signal_line?: number;
  histogram?: number;
  d?: number;
}

export interface TechnicalPivots {
  s2: number;
  s1: number;
  pivot: number;
  r1: number;
  r2: number;
}

export interface TechnicalSummaryResponse {
  symbol: string;
  timeframe: TechnicalTimeframe;
  overall: TechnicalSummaryCounts & { label_tr: string };
  moving_averages: {
    items: TechnicalMovingAverageItem[];
    summary: TechnicalSummaryCounts;
  };
  indicators: {
    items: TechnicalIndicatorItem[];
    summary: TechnicalSummaryCounts;
  };
  pivots: TechnicalPivots | null;
  timeframe_badges?: Partial<Record<TechnicalTimeframe, TechnicalSignal | null>>;
  updated_at: string | null;
  stale: boolean;
  insufficient_data: boolean;
}

export interface MacroSummaryResponse {
  tufe_yoy_pct: number | null;
  tufe_mom_pct: number | null;
  tr_bond_2y_pct: number | null;
  tr_bond_10y_pct: number | null;
  period: string | null;
  source: string | null;
  updated_at: string | null;
  stale: boolean;
}

export type DiscoverCategory =
  | 'all'
  | 'tefas_top'
  | 'bist_value'
  | 'momentum'
  | 'near_52w_low';

export interface DiscoverStrategyCard {
  id: DiscoverCategory;
  title_tr: string;
  subtitle_tr: string;
  risk_level: 'Düşük' | 'Orta' | 'Yüksek' | string;
  count: number;
}

export interface DiscoverItem {
  symbol: string;
  display_name: string;
  market: 'TEFAS' | 'BIST' | string;
  market_hint: MarketHint;
  currency: 'TRY' | 'USD' | string;
  price_local: number | null;
  change_pct: number | null;
  pe_ratio: number | null;
  pb_ratio: number | null;
  roe_pct: number | null;
  return_1m_pct: number | null;
  return_3m_pct: number | null;
  return_1y_pct: number | null;
  in_watchlist: boolean;
  reason_tr: string;
  is_participation?: boolean;
  participation_indices?: string[];
}

export interface DiscoverResponse {
  category: DiscoverCategory;
  count: number;
  cached: boolean;
  updated_at: string | null;
  strategies?: DiscoverStrategyCard[];
  items: DiscoverItem[];
}

export type AlertCondition =
  | 'PRICE_ABOVE'
  | 'PRICE_BELOW'
  | 'TECH_STRONG_BUY'
  | 'TECH_STRONG_SELL';

export interface PriceAlertItem {
  id: number;
  symbol: string;
  condition: AlertCondition;
  target_value: number | null;
  status: 'ACTIVE' | 'TRIGGERED' | 'ACKNOWLEDGED' | string;
  triggered_at: string | null;
  triggered_price: number | null;
  note: string;
  created_at: string;
}

export interface AlertsListResponse {
  alerts: PriceAlertItem[];
  active_count: number;
  triggered_count: number;
}

export interface CreateAlertRequest {
  symbol: string;
  condition: AlertCondition;
  target_value?: number | null;
  note?: string;
}

export type CalendarScope = 'all' | 'TR' | 'US';

export interface EconomicCalendarEvent {
  id: string;
  date: string;
  time_tr: string;
  country: 'TR' | 'US' | string;
  currency: 'TRY' | 'USD' | string;
  title_tr: string;
  importance: number;
  actual: string | null;
  forecast: string | null;
  previous: string | null;
  status: 'RELEASED' | 'UPCOMING' | string;
  impact_hint_tr: string;
}

export interface EconomicCalendarResponse {
  scope: CalendarScope | string;
  count: number;
  updated_at: string | null;
  events: EconomicCalendarEvent[];
}

export interface AIAskContextSummary {
  positions_count: number;
  kap_count: number;
  tufe_yoy_pct: number | null;
}

export interface AIAskResponse {
  answer_tr: string;
  engine_mode: 'LLM' | 'BUILTIN' | 'BUILTIN_FALLBACK' | string;
  model_name: string | null;
  latency_ms: number;
  context_summary: AIAskContextSummary;
}

export type UserRole = 'admin' | 'user';
export type UserStatus = 'pending' | 'active' | 'rejected';

export interface AuthUser {
  id: number;
  email: string;
  name: string;
  avatar_url: string | null;
  role: UserRole;
  status: UserStatus;
  is_admin: boolean;
}

export interface AuthMeResponse {
  auth_enabled: boolean;
  authenticated: boolean;
  google_configured: boolean;
  user: AuthUser | null;
  pending_count: number;
}

export interface AdminUserItem extends AuthUser {
  created_at: string | null;
  approved_at: string | null;
  approved_by: number | null;
  last_login_at: string | null;
}

export interface AdminUsersResponse {
  users: AdminUserItem[];
  pending_count: number;
  total: number;
}

export interface AdminUserActionResponse {
  ok: boolean;
  user: AdminUserItem;
  portfolios?: { user: string; ai: string };
}

export type TefasFundType = 'YAT' | 'EMK' | 'BYF';
export type TefasFundTypeFilter = TefasFundType | 'ALL' | 'KATILIM';
export type TefasScreenerSortBy =
  | 'return_1m'
  | 'return_3m'
  | 'return_6m'
  | 'return_ytd'
  | 'return_1y'
  | 'return_3y'
  | 'return_5y'
  | 'daily_change'
  | 'price'
  | 'aum'
  | 'investors'
  | 'risk'
  | 'symbol';
export type TefasSortDir = 'asc' | 'desc';

export interface TefasScreenerQuery {
  q?: string;
  fund_type?: TefasFundTypeFilter;
  category?: string;
  include_non_tefas?: boolean;
  min_risk?: number;
  max_risk?: number;
  sort_by?: TefasScreenerSortBy;
  sort_dir?: TefasSortDir;
  page?: number;
  page_size?: number;
}

export interface TefasScreenerItem {
  symbol: string;
  code?: string;
  fund_type: TefasFundType | string;
  title: string;
  category: string | null;
  tefas_traded: boolean;
  risk_level: number | null;
  risk_value?: number | null;
  price_try: number | null;
  prev_price_try: number | null;
  daily_change_pct: number | null;
  change_1d_pct?: number | null;
  price_date: string | null;
  aum_try: number | null;
  fund_size_try?: number | null;
  investor_count: number | null;
  return_1m_pct: number | null;
  return_3m_pct: number | null;
  return_6m_pct: number | null;
  return_ytd_pct: number | null;
  return_1y_pct: number | null;
  return_3y_pct: number | null;
  return_5y_pct: number | null;
  in_watchlist: boolean;
  held_quantity: number;
  tradable: boolean;
  is_participation?: boolean;
  updated_at: string | null;
}

export interface TefasScreenerCategory {
  name: string;
  count: number;
}

export interface TefasCategoryLeader {
  short_label: string;
  category: string;
  symbol: string;
  code?: string;
  title: string;
  fund_type: TefasFundType | string;
  price_try: number | null;
  daily_change_pct: number | null;
  return_1m_pct: number | null;
  return_1y_pct: number | null;
  risk_level: number | null;
}

export interface TefasScreenerMeta {
  updated_at: string | null;
  is_stale: boolean;
  refreshing: boolean;
  tefas_traded_count: number;
  non_tefas_count: number;
  total_catalog_count: number;
}

export interface TefasTypeCounts {
  ALL?: number;
  YAT?: number;
  EMK?: number;
  BYF?: number;
  KATILIM?: number;
  [key: string]: number | undefined;
}

export interface TefasScreenerResponse {
  items: TefasScreenerItem[];
  total: number;
  total_count: number;
  page: number;
  page_size: number;
  total_pages: number;
  categories: TefasScreenerCategory[];
  type_counts: TefasTypeCounts;
  counts_by_type: TefasTypeCounts;
  category_leaders: TefasCategoryLeader[];
  updated_at: string | null;
  stale: boolean;
  refreshing: boolean;
  meta: TefasScreenerMeta;
}

export interface TefasRefreshResponse {
  status: string;
  refreshing?: boolean;
  count: number;
  updated_at: string | null;
  is_stale: boolean;
}

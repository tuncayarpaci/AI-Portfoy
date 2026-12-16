import React, { useCallback, useEffect, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type {
  AIConfig,
  AIDecisionLog,
  AIRiskProfile,
  AllocationItem,
  BenchmarkId,
  DuelEquityCurveResponse,
  DuelOverviewResponse,
  EquityRange,
  InterestAccount,
  PortfolioId,
  PositionItem,
  QuickAllocateTemplate,
} from '../types/api';
import { formatPct, formatTry, formatUsd } from '../utils/format';
import { AssetDetailDrawer, type AssetDetailContext } from './AssetDetailDrawer';
import { AssetTooltip } from './AssetTooltip';
import { DuelEquityChart } from './DuelEquityChart';
import { EconomicCalendarCard } from './EconomicCalendarCard';
import { SvgSparkline } from './SvgSparkline';

interface DuelArenaTabProps {
  refreshKey?: number;
  aiRunBusy?: boolean;
  isAdmin?: boolean;
  onRunAiTurnExternal?: () => Promise<void>;
  onJumpMarkets: () => void;
  onOpenQuickTrade?: (
    symbol: string,
    options?: { initialAction?: 'BUY' | 'SELL'; sellAll?: boolean },
  ) => void;
  onOpenLlmSettings?: () => void;
  onCreateAlert?: (symbol: string) => void;
  onActionSuccess: (message: string) => void;
  onActionError: (message: string) => void;
}

const RANGES: Array<{ key: EquityRange; label: string }> = [
  { key: '1d', label: '1G' },
  { key: '7d', label: '7G' },
  { key: '30d', label: '30G' },
  { key: 'all', label: 'Tümü' },
];

const BENCHMARKS: Array<{ key: BenchmarkId; label: string }> = [
  { key: 'NONE', label: 'Kapalı' },
  { key: 'GOLD', label: 'Altın' },
  { key: 'BIST100', label: 'BIST 100' },
  { key: 'SP500', label: 'S&P 500' },
];

const RISK_PROFILES: Array<{ value: AIRiskProfile; label: string }> = [
  { value: 'CONSERVATIVE', label: 'Defansif' },
  { value: 'BALANCED', label: 'Dengeli' },
  { value: 'AGGRESSIVE', label: 'Agresif' },
];

const INTERVAL_OPTIONS: Array<{ value: number; label: string }> = [
  { value: 0, label: 'Kapalı' },
  { value: 15, label: '15dk' },
  { value: 60, label: '60dk' },
  { value: 1440, label: 'Günlük' },
];

const TOP_UP_PRESETS: Array<{ amount: number; label: string }> = [
  { amount: 1000, label: '+$1.000' },
  { amount: 5000, label: '+$5.000' },
  { amount: 10000, label: '+$10.000' },
  { amount: 50000, label: '+$50.000' },
];

const QUICK_TEMPLATES: Array<{
  id: QuickAllocateTemplate;
  title: string;
  desc: string;
}> = [
  {
    id: 'BALANCED_TR_GLOBAL',
    title: 'Dengeli TR + Global',
    desc: 'BIST, ABD hisseleri, altın ve faiz dengesi',
  },
  {
    id: 'AGGRESSIVE_CRYPTO_TECH',
    title: 'Agresif Kripto + Tech',
    desc: 'Yüksek büyüme odaklı kripto spot ve ABD teknoloji',
  },
  {
    id: 'DEFENSIVE_GOLD_FAIZ',
    title: 'Defansif Altın + Faiz',
    desc: 'Altın, emtia ve USD/TRY faiz koruma ağırlıklı',
  },
];

const ASSET_CLASS_LABELS: Record<string, string> = {
  OPTION: 'Kripto 15m',
  CRYPTO_SPOT: 'Kripto Spot',
  GOLD: 'Altın',
  COMMODITY: 'Emtia',
  US_STOCK: 'ABD',
  BIST_STOCK: 'BIST',
  TEFAS_FUND: 'TEFAS Fon',
  WORLD_STOCK: 'Dünya',
  INTEREST: 'Faiz',
};

const SHORT_ASSET_LABELS: Record<string, string> = {
  OPTION: 'Kripto',
  CRYPTO_SPOT: 'Kripto',
  GOLD: 'Altın',
  COMMODITY: 'Emtia',
  US_STOCK: 'ABD',
  BIST_STOCK: 'BIST',
  TEFAS_FUND: 'TEFAS',
  WORLD_STOCK: 'Dünya',
  INTEREST: 'Faiz',
};

interface MiniAllocSegment {
  id: string;
  label: string;
  color: string;
  pct: number;
}

interface HoldingRow {
  key: string;
  kind: 'position' | 'interest';
  symbol: string;
  tooltipSymbol: string;
  assetType?: string;
  currency?: 'USD' | 'TRY';
  priceLocal?: number;
  badge: string;
  badgeCls: string;
  valueUsd: number;
  weightPct: number;
  pnlUsd?: number;
  pnlPct?: number;
  sparkline?: number[];
  localText?: string;
}

function isActivePosition(p: PositionItem): boolean {
  const valueUsd = p.market_value_usd ?? p.cost_basis_usd ?? 0;
  return Number.isFinite(valueUsd) && valueUsd >= 0.01;
}

function buildMiniAllocation(allocation?: AllocationItem[]): MiniAllocSegment[] {
  if (!Array.isArray(allocation) || allocation.length === 0) return [];
  const byKey = new Map<string, number>();
  for (const item of allocation) {
    if (typeof item.pct === 'number' && Number.isFinite(item.pct) && item.pct > 0) {
      byKey.set(item.key, (byKey.get(item.key) ?? 0) + item.pct);
    }
  }

  const goldPct = byKey.get('gold') ?? 0;
  const commoditiesPct = byKey.get('commodities') ?? 0;
  const goldTotal = goldPct + commoditiesPct;
  const stocksTotal =
    (byKey.get('stocks_us') ?? 0) +
    (byKey.get('stocks_bist') ?? 0) +
    (byKey.get('stocks_world') ?? 0);
  const cryptoTotal = (byKey.get('crypto_spot') ?? 0) + (byKey.get('options') ?? 0);
  const tefasTotal = (byKey.get('funds') ?? 0) + (byKey.get('tefas_funds') ?? 0);
  const interestTotal = byKey.get('interest') ?? 0;
  const cashTotal = byKey.get('cash') ?? 0;

  const grouped: MiniAllocSegment[] = [
    {
      id: 'gold',
      label: goldPct === 0 && commoditiesPct > 0 ? 'Emtia' : 'Altın',
      color: '#f59e0b',
      pct: goldTotal,
    },
    { id: 'stocks', label: 'Hisseler', color: '#38bdf8', pct: stocksTotal },
    { id: 'crypto', label: 'Kripto', color: '#22d3ee', pct: cryptoTotal },
    { id: 'tefas', label: 'TEFAS', color: '#14b8a6', pct: tefasTotal },
    { id: 'interest', label: 'Faiz', color: '#818cf8', pct: interestTotal },
    { id: 'cash', label: 'Nakit', color: '#64748b', pct: cashTotal },
  ];

  return grouped.filter((seg) => seg.pct >= 0.05);
}

function buildHoldingRows(
  positions: PositionItem[],
  interestAccounts: InterestAccount[],
  equityUsd: number,
): HoldingRow[] {
  const safeEquity = equityUsd > 0 ? equityUsd : 0;
  const rows: HoldingRow[] = [];

  for (const pos of positions) {
    const valueUsd = pos.market_value_usd ?? pos.cost_basis_usd ?? 0;
    if (!Number.isFinite(valueUsd) || valueUsd < 0.01) continue;
    const weightPct = safeEquity > 0 ? (valueUsd / safeEquity) * 100 : 0;
    rows.push({
      key: `pos-${pos.portfolio_id ?? 'P'}-${pos.asset_type}-${pos.id}`,
      kind: 'position',
      symbol: pos.symbol,
      tooltipSymbol: pos.symbol,
      assetType: pos.asset_type,
      currency: pos.currency,
      priceLocal: pos.mark_price ?? pos.entry_price,
      badge: SHORT_ASSET_LABELS[pos.asset_type] ?? pos.asset_type,
      badgeCls: 'pill-neutral',
      valueUsd,
      weightPct,
      pnlUsd: pos.pnl_usd ?? 0,
      pnlPct: pos.pnl_pct ?? 0,
      sparkline: Array.isArray(pos.sparkline) ? pos.sparkline : undefined,
    });
  }

  for (const acc of interestAccounts) {
    if (!Number.isFinite(acc.total_usd) || acc.total_usd <= 0.5) continue;
    const rateStr = Number(acc.annual_rate_pct.toFixed(1)).toString();
    const weightPct = safeEquity > 0 ? (acc.total_usd / safeEquity) * 100 : 0;
    rows.push({
      key: `int-${acc.currency}`,
      kind: 'interest',
      symbol: `${acc.currency} Faiz %${rateStr}`,
      tooltipSymbol: acc.currency === 'TRY' ? 'VAULT_TRY' : 'VAULT_USD',
      assetType: 'INTEREST',
      badge: 'Faiz',
      badgeCls: 'pill-indigo',
      valueUsd: acc.total_usd,
      weightPct,
      localText:
        acc.currency === 'TRY'
          ? formatTry(acc.total_local, { decimals: 0 })
          : formatUsd(acc.total_local),
    });
  }

  rows.sort((a, b) => b.valueUsd - a.valueUsd);
  return rows;
}

const ACTION_LABELS: Record<string, { label: string; pill: string }> = {
  SPOT_BUY: { label: 'ALIM', pill: 'pill-live' },
  SPOT_SELL: { label: 'SATIM', pill: 'pill-rose' },
  INTEREST_DEPOSIT: { label: 'FAİZE YATIR', pill: 'pill-indigo' },
  INTEREST_WITHDRAW: { label: 'FAİZDEN ÇEK', pill: 'pill-amber' },
  HOLD: { label: 'BEKLE', pill: 'pill-neutral' },
};

const FRIENDLY_MODEL_NAMES: Record<string, string> = {
  'gemini-2.5-flash': 'Gemini 2.5 Flash',
  'gemini-2.5-pro': 'Gemini 2.5 Pro',
  'gemini-2.0-flash': 'Gemini 2.0 Flash',
  'gemini-3.8-flash': 'Gemini 3.8 Flash',
  'gemini-4-argon': 'Gemini 4 Argon',
  'gpt-4o': 'OpenAI GPT-4o',
  'gpt-4o-mini': 'OpenAI GPT-4o Mini',
  'gpt-4.1': 'OpenAI GPT-4.1',
  'gpt-4.1-mini': 'OpenAI GPT-4.1 Mini',
  'claude-sonnet-5-5': 'Claude Sonnet 5.5',
  'claude-haiku-5-5': 'Claude Haiku 5.5',
  'claude-opus-5-5': 'Claude Opus 5.5',
  'claude-sonnet-4-20250514': 'Claude Sonnet 4',
  'claude-3-7-sonnet-20250219': 'Claude 3.7 Sonnet',
  'claude-3-5-haiku-20241022': 'Claude 3.5 Haiku',
  'deepseek-chat': 'DeepSeek V3',
  'deepseek-reasoner': 'DeepSeek R1',
  'grok-3': 'Grok 3',
  'grok-3-mini': 'Grok 3 Mini',
  'qwen/qwen3-235b-a22b': 'OpenRouter • Qwen 3',
};

const PROVIDER_DISPLAY_NAMES: Record<string, string> = {
  GEMINI: 'Gemini',
  OPENAI: 'OpenAI',
  ANTHROPIC: 'Claude',
  CLAUDE: 'Claude',
  DEEPSEEK: 'DeepSeek',
  GROK: 'Grok',
  XAI: 'Grok',
  OPENROUTER: 'OpenRouter',
};

function formatEngineBadge(
  engineMode?: string | null,
  modelName?: string | null,
  llmProvider?: string | null,
): string {
  const mode = (engineMode ?? '').toUpperCase();
  const prov = (llmProvider ?? '').toUpperCase();
  const isLlm =
    mode.includes('LLM') ||
    mode.includes('GEMINI') ||
    mode.includes('OPENAI') ||
    mode.includes('ANTHROPIC') ||
    mode.includes('CLAUDE') ||
    mode.includes('DEEPSEEK') ||
    mode.includes('GROK') ||
    mode.includes('OPENROUTER') ||
    (prov !== '' && prov !== 'BUILTIN');

  if (!isLlm) return 'Kantitatif AI';

  const trimmedModel = (modelName ?? '').trim();
  if (trimmedModel) {
    const friendly = FRIENDLY_MODEL_NAMES[trimmedModel.toLowerCase()];
    if (friendly) return friendly;
  }

  let providerLabel = PROVIDER_DISPLAY_NAMES[prov];
  if (!providerLabel) {
    for (const [key, label] of Object.entries(PROVIDER_DISPLAY_NAMES)) {
      if (mode.includes(key)) {
        providerLabel = label;
        break;
      }
    }
  }

  if (providerLabel && trimmedModel) return `${providerLabel} • ${trimmedModel}`;
  if (trimmedModel) return trimmedModel;
  if (providerLabel) return providerLabel;
  return 'LLM Aktif';
}

function formatRiskProfileLabel(profile?: string | null): string {
  switch ((profile ?? '').toUpperCase()) {
    case 'CONSERVATIVE':
    case 'DEFANSIF':
      return 'Defansif';
    case 'AGGRESSIVE':
    case 'AGRESIF':
      return 'Agresif';
    default:
      return 'Dengeli';
  }
}

function formatRegimePill(regime?: string | null): { label: string; cls: string } {
  switch ((regime ?? '').toUpperCase()) {
    case 'RISK_ON':
      return { label: 'RISK_ON', cls: 'pill-live' };
    case 'RISK_OFF':
      return { label: 'RISK_OFF', cls: 'pill-rose' };
    default:
      return { label: 'NEUTRAL', cls: 'pill-neutral' };
  }
}

function formatDecisionTime(iso?: string | null): string {
  if (!iso) return '—';
  return iso.replace('T', ' ').slice(0, 16);
}

export const DuelArenaTab: React.FC<DuelArenaTabProps> = ({
  refreshKey = 0,
  aiRunBusy = false,
  isAdmin = true,
  onRunAiTurnExternal,
  onJumpMarkets,
  onOpenQuickTrade,
  onOpenLlmSettings,
  onCreateAlert,
  onActionSuccess,
  onActionError,
}) => {
  const [overview, setOverview] = useState<DuelOverviewResponse | null>(null);
  const [curve, setCurve] = useState<DuelEquityCurveResponse>({ range: '7d', user: [], ai: [] });
  const [curveRange, setCurveRange] = useState<EquityRange>('7d');
  const [benchmark, setBenchmark] = useState<BenchmarkId>('NONE');
  const [decisions, setDecisions] = useState<AIDecisionLog[]>([]);
  const [userPositions, setUserPositions] = useState<PositionItem[]>([]);
  const [aiPositions, setAiPositions] = useState<PositionItem[]>([]);
  const [userInterest, setUserInterest] = useState<InterestAccount[]>([]);
  const [aiInterest, setAiInterest] = useState<InterestAccount[]>([]);
  const [userHoldingsExpanded, setUserHoldingsExpanded] = useState(false);
  const [aiHoldingsExpanded, setAiHoldingsExpanded] = useState(false);
  const [aiConfig, setAiConfig] = useState<AIConfig>({
    enabled: false,
    risk_profile: 'BALANCED',
    interval_minutes: 60,
    engine_mode: 'QUANT_AI',
  });
  const [loading, setLoading] = useState(true);
  const [localAiBusy, setLocalAiBusy] = useState(false);
  const [configBusy, setConfigBusy] = useState(false);
  const [quickAllocBusy, setQuickAllocBusy] = useState<QuickAllocateTemplate | null>(null);
  const [topUpAmount, setTopUpAmount] = useState<string>('5000');
  const [topUpBusy, setTopUpBusy] = useState(false);
  const [detailAsset, setDetailAsset] = useState<AssetDetailContext | null>(null);

  const loadArenaData = useCallback(
    async (rangeOverride?: EquityRange, benchmarkOverride?: BenchmarkId) => {
      const targetRange = rangeOverride ?? curveRange;
      const targetBenchmark = benchmarkOverride ?? benchmark;
      const results = await Promise.allSettled([
        apiClient.getDuelOverview(),
        apiClient.getDuelEquityCurve(targetRange, targetBenchmark),
        apiClient.getAiDecisions(15),
        apiClient.getPositions('open', 'all', 'USER'),
        apiClient.getPositions('open', 'all', 'AI'),
        apiClient.getInterestAccounts('USER'),
        apiClient.getInterestAccounts('AI'),
      ]);

      let overviewUserSparkBySym: Map<string, number[]> | null = null;
      let overviewAiSparkBySym: Map<string, number[]> | null = null;

      if (results[0].status === 'fulfilled') {
        const ov = results[0].value;
        setOverview(ov);
        if (ov.ai_config) {
          setAiConfig(ov.ai_config);
        }
        if (Array.isArray(ov.user?.positions)) {
          setUserPositions(ov.user.positions);
          overviewUserSparkBySym = new Map(
            ov.user.positions
              .filter((p) => Array.isArray(p.sparkline) && p.sparkline.length >= 2)
              .map((p) => [p.symbol, p.sparkline as number[]]),
          );
        }
        if (Array.isArray(ov.ai?.positions)) {
          setAiPositions(ov.ai.positions);
          overviewAiSparkBySym = new Map(
            ov.ai.positions
              .filter((p) => Array.isArray(p.sparkline) && p.sparkline.length >= 2)
              .map((p) => [p.symbol, p.sparkline as number[]]),
          );
        }
      }
      if (results[1].status === 'fulfilled') {
        setCurve(results[1].value);
      }
      if (results[2].status === 'fulfilled') {
        setDecisions(results[2].value);
      }
      if (results[3].status === 'fulfilled') {
        const mergedUser = results[3].value.map((p) =>
          Array.isArray(p.sparkline) && p.sparkline.length >= 2
            ? p
            : overviewUserSparkBySym?.has(p.symbol)
              ? { ...p, sparkline: overviewUserSparkBySym.get(p.symbol) }
              : p,
        );
        setUserPositions(mergedUser);
      }
      if (results[4].status === 'fulfilled') {
        const mergedAi = results[4].value.map((p) =>
          Array.isArray(p.sparkline) && p.sparkline.length >= 2
            ? p
            : overviewAiSparkBySym?.has(p.symbol)
              ? { ...p, sparkline: overviewAiSparkBySym.get(p.symbol) }
              : p,
        );
        setAiPositions(mergedAi);
      }
      if (results[5].status === 'fulfilled') {
        setUserInterest(results[5].value?.accounts ?? []);
      } else {
        setUserInterest([]);
      }
      if (results[6].status === 'fulfilled') {
        setAiInterest(results[6].value?.accounts ?? []);
      } else {
        setAiInterest([]);
      }
      setLoading(false);
    },
    [curveRange, benchmark],
  );

  useEffect(() => {
    void loadArenaData();
    const timer = window.setInterval(() => {
      void loadArenaData();
    }, 12000);
    return () => window.clearInterval(timer);
  }, [loadArenaData, refreshKey]);

  const handleRangeChange = (next: EquityRange) => {
    setCurveRange(next);
    void loadArenaData(next, benchmark);
  };

  const handleBenchmarkChange = (next: BenchmarkId) => {
    setBenchmark(next);
    void loadArenaData(curveRange, next);
  };

  const handleQuickAllocate = async (template: QuickAllocateTemplate) => {
    setQuickAllocBusy(template);
    try {
      const res = await apiClient.quickAllocateUser(template);
      const count = res.executed_count ?? res.executed_orders ?? 0;
      const msg =
        res.summary_tr ||
        res.message ||
        `Portföy şablonu uygulandı (${count} emir)`;
      onActionSuccess(msg);
      await loadArenaData();
    } catch (err) {
      onActionError(err instanceof ApiError ? err.message : 'Hızlı portföy dağılımı uygulanamadı');
    } finally {
      setQuickAllocBusy(null);
    }
  };

  const handleTopUp = async (amountUsd: number) => {
    if (!Number.isFinite(amountUsd) || amountUsd < 10 || amountUsd > 10_000_000) {
      onActionError('Sermaye ekleme tutarı $10 ile $10,000,000 arasında olmalıdır.');
      return;
    }
    setTopUpBusy(true);
    try {
      const res = await apiClient.topUpBothPortfolios(amountUsd);
      setOverview((prev) =>
        prev
          ? {
              ...prev,
              user: res.user,
              ai: res.ai,
              leader: res.leader,
              spread_usd: res.spread_usd,
              spread_pct: res.spread_pct,
            }
          : prev,
      );
      onActionSuccess(`Her iki portföye +${formatUsd(res.added_usd, { decimals: 0 })} eklendi`);
      await loadArenaData();
    } catch (err) {
      onActionError(err instanceof ApiError ? err.message : 'Sermaye eklenemedi');
    } finally {
      setTopUpBusy(false);
    }
  };

  const handleTopUpSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void handleTopUp(Number(topUpAmount));
  };

  const handleUpdateAiConfig = async (patch: Partial<AIConfig>) => {
    const nextConfig: AIConfig = { ...aiConfig, ...patch };
    setConfigBusy(true);
    try {
      const updated = await apiClient.updateAiConfig({
        enabled: nextConfig.enabled,
        risk_profile: nextConfig.risk_profile,
        interval_minutes: nextConfig.interval_minutes,
      });
      setAiConfig(updated);
      onActionSuccess('Yapay Zekâ portföy ayarları güncellendi');
    } catch (err) {
      onActionError(err instanceof ApiError ? err.message : 'YZ ayarları güncellenemedi');
    } finally {
      setConfigBusy(false);
    }
  };

  const handleRunAiTurn = async () => {
    if (onRunAiTurnExternal) {
      await onRunAiTurnExternal();
      await loadArenaData();
      return;
    }
    setLocalAiBusy(true);
    try {
      const log = await apiClient.runAiTurn();
      onActionSuccess(`YZ karar turu tamamlandı (${formatEngineBadge(log.engine_mode, log.model_name)})`);
      await loadArenaData();
    } catch (err) {
      onActionError(err instanceof ApiError ? err.message : 'YZ karar turu çalıştırılamadı');
    } finally {
      setLocalAiBusy(false);
    }
  };

  const isAiRunning = aiRunBusy || localAiBusy;
  const activeUserPositions = userPositions.filter(isActivePosition);
  const activeAiPositions = aiPositions.filter(isActivePosition);

  const userSnap = overview?.user ?? {
    portfolio_id: 'USER' as const,
    equity_usd: 1000,
    cash_usd: 1000,
    initial_balance_usd: 1000,
    total_return_usd: 0,
    total_return_pct: 0,
    open_positions_count: activeUserPositions.length,
  };

  const aiSnap = overview?.ai ?? {
    portfolio_id: 'AI' as const,
    equity_usd: 1000,
    cash_usd: 1000,
    initial_balance_usd: 1000,
    total_return_usd: 0,
    total_return_pct: 0,
    open_positions_count: activeAiPositions.length,
  };

  const userPositionsCount =
    loading && userPositions.length === 0
      ? (userSnap.open_positions_count ?? 0)
      : activeUserPositions.length;

  const detailHeldQuantity = detailAsset
    ? (activeUserPositions.find(
        (p) =>
          p.symbol === detailAsset.symbol &&
          p.asset_type !== 'OPTION' &&
          p.asset_type !== 'INTEREST',
      )?.quantity ?? 0)
    : 0;

  const diffUsd = userSnap.equity_usd - aiSnap.equity_usd;
  const absDiffUsd = Math.abs(overview?.spread_usd ?? diffUsd);
  const leader: 'USER' | 'AI' | 'TIE' =
    overview?.leader ?? (Math.abs(diffUsd) < 0.01 ? 'TIE' : diffUsd > 0 ? 'USER' : 'AI');

  const leaderBadge =
    leader === 'USER'
      ? {
          cls: 'pill-live',
          text: `SEN ÖNDESİN +${formatUsd(absDiffUsd)}`,
        }
      : leader === 'AI'
        ? {
            cls: 'pill-ai',
            text: `YAPAY ZEKÂ ÖNDE +${formatUsd(absDiffUsd)}`,
          }
        : {
            cls: 'pill-neutral',
            text: 'BERABERE',
          };

  const latestEngineLabel = formatEngineBadge(
    aiConfig.engine_mode ?? decisions[0]?.engine_mode,
    aiConfig.model_name ?? decisions[0]?.model_name,
    aiConfig.llm_provider,
  );

  const renderHoldingsDetails = (
    portfolioId: PortfolioId,
    allocation: AllocationItem[] | undefined,
    positions: PositionItem[],
    interestAccounts: InterestAccount[],
    equityUsd: number,
    expanded: boolean,
    onToggleExpand: () => void,
    emptyText: string,
  ) => {
    const miniAlloc = buildMiniAllocation(allocation);
    const rows = buildHoldingRows(positions, interestAccounts, equityUsd);
    const visibleRows = expanded ? rows : rows.slice(0, 6);
    const hasMore = rows.length > 6;

    return (
      <div className="duel-holdings-section" aria-label="Yatırım Ayrıntıları">
        <div className="duel-holdings-head">
          <span className="duel-holdings-title">Yatırım Ayrıntıları</span>
          <span className="duel-holdings-count mono">{rows.length} Kalem</span>
        </div>

        {miniAlloc.length > 0 && (
          <div className="duel-mini-alloc">
            <div
              className="duel-mini-bar"
              role="img"
              aria-label={miniAlloc.map((s) => `${s.label} %${s.pct.toFixed(1)}`).join(', ')}
            >
              {miniAlloc.map((seg) => (
                <div
                  key={seg.id}
                  className="duel-mini-seg"
                  style={{ width: `${Math.max(seg.pct, 1)}%`, background: seg.color }}
                  title={`${seg.label} %${seg.pct.toFixed(1)}`}
                />
              ))}
            </div>
            <div className="duel-mini-badges">
              {miniAlloc.map((seg) => (
                <span key={seg.id} className="duel-mini-badge mono">
                  <span className="dot" style={{ background: seg.color }} aria-hidden="true" />
                  <span>
                    {seg.label} %{seg.pct.toFixed(1)}
                  </span>
                </span>
              ))}
            </div>
          </div>
        )}

        {rows.length === 0 ? (
          <div className="duel-holdings-empty">{emptyText}</div>
        ) : (
          <div className="duel-holdings-table-wrap">
            <table className="duel-holdings-table">
              <thead>
                <tr>
                  <th>Varlık</th>
                  <th className="col-sparkline">Trend</th>
                  <th className="num">Değer</th>
                  <th className="num">Ağırlık</th>
                  <th className="num">K/Z • Tutar</th>
                </tr>
              </thead>
              <tbody>
                {visibleRows.map((row) => {
                  const pnl = row.pnlUsd ?? 0;
                  const pnlPct = row.pnlPct ?? 0;
                  const isPosition = row.kind === 'position';
                  const hasSparkline =
                    isPosition && Array.isArray(row.sparkline) && row.sparkline.length >= 2;
                  const openRowDetail = () => {
                    if (!isPosition) return;
                    setDetailAsset({
                      symbol: row.symbol,
                      assetType: row.assetType,
                      currency: row.currency,
                      priceLocal: row.priceLocal,
                      sparkline: row.sparkline,
                    });
                  };
                  return (
                    <tr
                      key={`${portfolioId}-${row.key}`}
                      className={isPosition ? 'duel-holding-row-clickable' : undefined}
                      onClick={isPosition ? openRowDetail : undefined}
                    >
                      <td>
                        <div className="duel-holding-symbol-cell">
                          <AssetTooltip symbol={row.tooltipSymbol} assetType={row.assetType}>
                            <strong className="mono">{row.symbol}</strong>
                          </AssetTooltip>
                          <span className={`duel-type-badge ${row.badgeCls}`}>{row.badge}</span>
                          {isPosition && (
                            <button
                              type="button"
                              className="duel-detail-btn"
                              title={`${row.symbol} temel analiz detayı`}
                              aria-label={`${row.symbol} temel analiz detayı`}
                              onClick={(e) => {
                                e.stopPropagation();
                                openRowDetail();
                              }}
                            >
                              ℹ
                            </button>
                          )}
                        </div>
                      </td>
                      <td className="col-sparkline">
                        {hasSparkline ? (
                          <button
                            type="button"
                            className="duel-sparkline-btn"
                            title={`${row.symbol} fiyat grafiği ve analiz`}
                            aria-label={`${row.symbol} fiyat grafiği`}
                            onClick={(e) => {
                              e.stopPropagation();
                              openRowDetail();
                            }}
                          >
                            <SvgSparkline
                              points={row.sparkline as number[]}
                              width={68}
                              height={22}
                              positive={pnlPct >= 0}
                              strokeWidth={1.6}
                            />
                          </button>
                        ) : (
                          <span className="duel-sparkline-empty" aria-hidden="true">
                            —
                          </span>
                        )}
                      </td>
                      <td className="num mono">{formatUsd(row.valueUsd)}</td>
                      <td className="num mono">{formatPct(row.weightPct, { decimals: 1 })}</td>
                      {row.kind === 'interest' ? (
                        <td className="num mono duel-holding-local">{row.localText}</td>
                      ) : (
                        <td className={`num mono ${pnl > 0 ? 'pos' : pnl < 0 ? 'neg' : ''}`}>
                          <span>{formatUsd(pnl, { signed: true })}</span>{' '}
                          <span className="duel-holding-pct">
                            ({formatPct(pnlPct, { signed: true, decimals: 1 })})
                          </span>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>

            {hasMore && (
              <button
                type="button"
                className="duel-expand-btn"
                onClick={onToggleExpand}
              >
                {expanded ? 'Daralt' : `Tümünü Göster (${rows.length})`}
              </button>
            )}
          </div>
        )}
      </div>
    );
  };

  const renderPositionTable = (
    title: string,
    positions: PositionItem[],
    accentClass: 'pill-live' | 'pill-ai',
    emptyText: string,
  ) => (
    <div className="panel-card" style={{ marginBottom: 0 }}>
      <div className="panel-header">
        <h3 className="panel-title">{title}</h3>
        <span className={`pill ${accentClass} mono`}>{positions.length} Pozisyon</span>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Varlık</th>
              <th>Sınıf</th>
              <th className="num">Değer ($)</th>
              <th className="num">Anlık K/Z</th>
            </tr>
          </thead>
          <tbody>
            {positions.length === 0 ? (
              <tr>
                <td colSpan={4} style={{ textAlign: 'center', color: 'var(--text-secondary)', padding: 18 }}>
                  {emptyText}
                </td>
              </tr>
            ) : (
              positions.map((pos) => {
                const pnl = pos.pnl_usd ?? 0;
                const pnlPct = pos.pnl_pct ?? 0;
                return (
                  <tr key={`${pos.portfolio_id ?? title}-${pos.asset_type}-${pos.id}`}>
                    <td>
                      <div className="duel-holding-symbol-cell">
                        <AssetTooltip symbol={pos.symbol} assetType={pos.asset_type}>
                          <strong>{pos.symbol}</strong>
                        </AssetTooltip>
                        <button
                          type="button"
                          className="duel-detail-btn"
                          title={`${pos.symbol} temel analiz detayı`}
                          aria-label={`${pos.symbol} temel analiz detayı`}
                          onClick={() =>
                            setDetailAsset({
                              symbol: pos.symbol,
                              assetType: pos.asset_type,
                              currency: pos.currency,
                              priceLocal: pos.mark_price ?? pos.entry_price,
                            })
                          }
                        >
                          ℹ
                        </button>
                      </div>
                    </td>
                    <td>
                      <span className="pill pill-neutral">
                        {ASSET_CLASS_LABELS[pos.asset_type] ?? pos.asset_type}
                      </span>
                    </td>
                    <td className="num mono">{formatUsd(pos.market_value_usd ?? pos.cost_basis_usd)}</td>
                    <td className={`num mono ${pnl > 0 ? 'pos' : pnl < 0 ? 'neg' : ''}`}>
                      {formatUsd(pnl, { signed: true })} ({formatPct(pnlPct, { signed: true })})
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );

  return (
    <section role="tabpanel" id="panel-arena" aria-label="Sen vs Yapay Zekâ Portföy Arenası">
      {/* 1. Skor & Liderlik Bandı */}
      <div className="duel-scoreboard" aria-label="Portföy Yarışı Skor Tablosu">
        {/* Sol Kart: Senin Portföyün */}
        <article className="duel-card duel-card-user" data-testid="duel-card-user">
          <div className="duel-card-head">
            <h2 className="duel-card-title">
              <span className="duel-legend-dot" style={{ background: '#10b981' }} aria-hidden="true" />
              Senin Portföyün
            </h2>
            <span className="pill pill-live mono">
              {userPositionsCount} Pozisyon
            </span>
          </div>

          <div className="kpi-value mono">
            {loading && !overview ? '—' : formatUsd(userSnap.equity_usd)}
          </div>

          <div className="duel-metrics">
            <div>
              <div className="duel-metric-label">Nakit</div>
              <div className="duel-metric-val mono">{formatUsd(userSnap.cash_usd)}</div>
            </div>
            <div>
              <div className="duel-metric-label">Kâr / Zarar ($)</div>
              <div
                className={`duel-metric-val mono ${
                  userSnap.total_return_usd > 0
                    ? 'pos'
                    : userSnap.total_return_usd < 0
                      ? 'neg'
                      : ''
                }`}
              >
                {formatUsd(userSnap.total_return_usd, { signed: true })}
              </div>
            </div>
            <div>
              <div className="duel-metric-label">Getiri (%)</div>
              <div
                className={`duel-metric-val mono ${
                  userSnap.total_return_pct > 0
                    ? 'pos'
                    : userSnap.total_return_pct < 0
                      ? 'neg'
                      : ''
                }`}
              >
                {formatPct(userSnap.total_return_pct, { signed: true })}
              </div>
            </div>
          </div>

          {renderHoldingsDetails(
            'USER',
            userSnap.allocation,
            activeUserPositions,
            userInterest,
            userSnap.equity_usd,
            userHoldingsExpanded,
            () => setUserHoldingsExpanded((prev) => !prev),
            'Açık yatırım yok — tüm bakiye nakitte.',
          )}
        </article>

        {/* Orta Kart: Liderlik & Fark Rozeti */}
        <div className="duel-vs-card" aria-live="polite">
          <span className="duel-vs-kicker">SEN vs YAPAY ZEKÂ</span>
          <span className={`pill ${leaderBadge.cls} mono`} data-testid="duel-leader-badge">
            {leaderBadge.text}
          </span>
          <div className="duel-vs-diff mono">
            {leader === 'TIE' ? '$0.00' : formatUsd(absDiffUsd)}
          </div>
          {typeof overview?.spread_pct === 'number' && (
            <span className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
              Fark: {formatPct(Math.abs(overview.spread_pct))}
            </span>
          )}
        </div>

        {/* Sağ Kart: Yapay Zekâ Portföyü */}
        <article className="duel-card duel-card-ai" data-testid="duel-card-ai">
          <div className="duel-card-head">
            <h2 className="duel-card-title">
              <span className="duel-legend-dot" style={{ background: '#8b5cf6' }} aria-hidden="true" />
              Yapay Zekâ Portföyü
            </h2>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
              <span className="pill pill-ai">{formatRiskProfileLabel(aiConfig.risk_profile)}</span>
              <span className="pill pill-neutral" data-testid="ai-engine-badge">
                {latestEngineLabel}
              </span>
              {isAdmin && (
                <button
                  type="button"
                  className="duel-engine-btn"
                  onClick={() => onOpenLlmSettings?.()}
                  aria-label="Yapay Zekâ API ve Model Ayarları"
                  title="Yapay Zekâ sağlayıcı, model ve API anahtarı ayarlarını aç"
                >
                  ⚙ API / Model
                </button>
              )}
            </div>
          </div>

          <div className="kpi-value mono">
            {loading && !overview ? '—' : formatUsd(aiSnap.equity_usd)}
          </div>

          <div className="duel-metrics">
            <div>
              <div className="duel-metric-label">Nakit</div>
              <div className="duel-metric-val mono">{formatUsd(aiSnap.cash_usd)}</div>
            </div>
            <div>
              <div className="duel-metric-label">Kâr / Zarar ($)</div>
              <div
                className={`duel-metric-val mono ${
                  aiSnap.total_return_usd > 0
                    ? 'pos'
                    : aiSnap.total_return_usd < 0
                      ? 'neg'
                      : ''
                }`}
              >
                {formatUsd(aiSnap.total_return_usd, { signed: true })}
              </div>
            </div>
            <div>
              <div className="duel-metric-label">Getiri (%)</div>
              <div
                className={`duel-metric-val mono ${
                  aiSnap.total_return_pct > 0
                    ? 'pos'
                    : aiSnap.total_return_pct < 0
                      ? 'neg'
                      : ''
                }`}
              >
                {formatPct(aiSnap.total_return_pct, { signed: true })}
              </div>
            </div>
          </div>

          {renderHoldingsDetails(
            'AI',
            aiSnap.allocation,
            activeAiPositions,
            aiInterest,
            aiSnap.equity_usd,
            aiHoldingsExpanded,
            () => setAiHoldingsExpanded((prev) => !prev),
            'Yapay Zekâ henüz yatırım açmadı — "YZ Karar Turu Çalıştır" ile başlat.',
          )}

          {decisions[0] && (
            <div className="duel-ai-last-decision" aria-label="Son Yapay Zekâ Kararı">
              <div className="duel-ai-last-head">
                <span className="duel-ai-last-label">Son YZ Kararı</span>
                <span className="mono duel-ai-last-time">
                  {formatDecisionTime(decisions[0].created_at ?? aiConfig.last_run_at)}
                </span>
              </div>
              <p className="duel-ai-last-summary">{decisions[0].summary_tr}</p>
            </div>
          )}
        </article>
      </div>

      {/* 1.5 Eşit Sermaye Ekle (Sen + YZ) */}
      <div className="duel-topup-strip" aria-label="Eşit Sermaye Ekle">
        <div className="duel-topup-row">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <strong style={{ fontSize: 13 }}>Eşit Sermaye Ekle (Sen + YZ)</strong>
            <div className="filter-chips" role="group" aria-label="Hızlı sermaye tutarları">
              {TOP_UP_PRESETS.map((p) => (
                <button
                  key={p.amount}
                  type="button"
                  className="chip mono"
                  disabled={topUpBusy}
                  onClick={() => {
                    setTopUpAmount(String(p.amount));
                    void handleTopUp(p.amount);
                  }}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          <form className="duel-topup-form" onSubmit={handleTopUpSubmit}>
            <label htmlFor="duelTopUpInput" className="sr-only">
              Özel sermaye tutarı (USD)
            </label>
            <input
              id="duelTopUpInput"
              type="number"
              className="duel-topup-input"
              min={10}
              max={10000000}
              step="any"
              value={topUpAmount}
              disabled={topUpBusy}
              onChange={(e) => setTopUpAmount(e.target.value)}
            />
            <button type="submit" className="btn btn-auto" disabled={topUpBusy}>
              {topUpBusy ? 'Ekleniyor...' : 'İkisine de Ekle'}
            </button>
          </form>
        </div>
        <p className="duel-topup-note">
          Her iki portföyün nakit ve başlangıç bakiyesi aynı tutarda artar; getiri yarışı adil kalır.
        </p>
      </div>

      {/* 2. Çift Çizgili Karşılaştırmalı Equity Curve + YZ Kontrol & Karar Günlüğü */}
      <div className="duel-main-grid">
        {/* Sol Kolon: Karşılaştırmalı Grafik + Hızlı Portföy Tanımlama */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div className="panel-card" style={{ marginBottom: 0 }}>
            <div className="panel-header">
              <div>
                <h2 className="panel-title">Karşılaştırmalı Portföy Eğrisi</h2>
                <div className="duel-chart-legend" style={{ marginTop: 4 }}>
                  <span className="duel-legend-item">
                    <span className="duel-legend-dot" style={{ background: '#10b981' }} />
                    Sen (<strong className="mono">{formatUsd(userSnap.equity_usd)}</strong>)
                  </span>
                  <span className="duel-legend-item">
                    <span className="duel-legend-dot" style={{ background: '#8b5cf6' }} />
                    Yapay Zekâ (<strong className="mono">{formatUsd(aiSnap.equity_usd)}</strong>)
                  </span>
                  {benchmark !== 'NONE' && (
                    <span className="duel-legend-item" data-testid="duel-benchmark-legend">
                      <span className="duel-legend-dash" aria-hidden="true" />
                      {curve.benchmark_label ||
                        BENCHMARKS.find((b) => b.key === benchmark)?.label ||
                        benchmark}
                    </span>
                  )}
                </div>
              </div>
              <div className="duel-chart-controls">
                <div className="filter-chips" role="group" aria-label="Karşılaştırma zaman aralığı">
                  {RANGES.map((r) => (
                    <button
                      key={r.key}
                      type="button"
                      className={`chip mono ${curveRange === r.key ? 'active' : ''}`}
                      aria-pressed={curveRange === r.key}
                      onClick={() => handleRangeChange(r.key)}
                    >
                      {r.label}
                    </button>
                  ))}
                </div>
                <div className="benchmark-chips" role="group" aria-label="Benchmark kıyaslama">
                  <span className="benchmark-label">Kıyasla:</span>
                  {BENCHMARKS.map((bm) => (
                    <button
                      key={bm.key}
                      type="button"
                      className={`chip ${benchmark === bm.key ? 'active is-benchmark' : ''}`}
                      aria-pressed={benchmark === bm.key}
                      onClick={() => handleBenchmarkChange(bm.key)}
                    >
                      {bm.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <DuelEquityChart
              userPoints={curve.user ?? []}
              aiPoints={curve.ai ?? []}
              benchmarkPoints={benchmark !== 'NONE' ? (curve.benchmark_series ?? []) : []}
              benchmarkLabel={benchmark !== 'NONE' ? (curve.benchmark_label ?? undefined) : undefined}
              height={260}
              ariaLabel={`Sen (${formatUsd(userSnap.equity_usd)}) ve Yapay Zekâ (${formatUsd(aiSnap.equity_usd)}) karşılaştırmalı portföy eğrisi`}
            />
          </div>

          {/* Hızlı Portföy Tanımlama (Senin Portföyün) */}
          <div className="panel-card" style={{ marginBottom: 0 }}>
            <div className="panel-header">
              <div>
                <h2 className="panel-title">Hızlı Portföy Tanımlama (Senin Portföyün)</h2>
                <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 2 }}>
                  Tek tıkla hazır stratejiyle başla ya da 16+ BIST hissesi ve 10+ TEFAS fonundan dilediğini tek tek al.
                </div>
              </div>
              <button type="button" className="btn" onClick={onJumpMarkets}>
                Piyasalardan Tek Tek Seç (BIST • TEFAS • Kripto) →
              </button>
            </div>

            <div className="quick-alloc-bar">
              {QUICK_TEMPLATES.map((tpl) => {
                const isBusy = quickAllocBusy === tpl.id;
                return (
                  <button
                    key={tpl.id}
                    type="button"
                    className="quick-alloc-btn"
                    disabled={quickAllocBusy !== null}
                    onClick={() => void handleQuickAllocate(tpl.id)}
                  >
                    <span className="quick-alloc-title">
                      {isBusy ? 'Uygulanıyor...' : tpl.title}
                    </span>
                    <span className="quick-alloc-desc">{tpl.desc}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Sağ Kolon: Yapay Zekâ Kontrol Paneli & Karar Günlüğü */}
        <div className="panel-card" style={{ marginBottom: 0 }}>
          <div className="panel-header">
            <h2 className="panel-title">Yapay Zekâ Kontrol Paneli</h2>
            <span className="pill pill-ai">{latestEngineLabel}</span>
          </div>

          <div className="ai-controls-grid" style={{ marginBottom: 14 }}>
            {isAdmin && (
              <>
                <div className="ai-control-row">
                  <span style={{ fontSize: 12, color: 'var(--text-secondary)', fontWeight: 600 }}>
                    Risk Profili
                  </span>
                  <div className="filter-chips" role="group" aria-label="YZ Risk Profili">
                    {RISK_PROFILES.map((rp) => (
                      <button
                        key={rp.value}
                        type="button"
                        className={`chip ${aiConfig.risk_profile === rp.value ? 'active' : ''}`}
                        aria-pressed={aiConfig.risk_profile === rp.value}
                        disabled={configBusy}
                        onClick={() => void handleUpdateAiConfig({ risk_profile: rp.value })}
                      >
                        {rp.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="ai-control-row">
                  <span style={{ fontSize: 12, color: 'var(--text-secondary)', fontWeight: 600 }}>
                    Otomatik Tur Periyodu
                  </span>
                  <div className="filter-chips" role="group" aria-label="YZ Otomatik Tur Periyodu">
                    {INTERVAL_OPTIONS.map((opt) => (
                      <button
                        key={opt.value}
                        type="button"
                        className={`chip mono ${aiConfig.interval_minutes === opt.value ? 'active' : ''}`}
                        aria-pressed={aiConfig.interval_minutes === opt.value}
                        disabled={configBusy}
                        onClick={() =>
                          void handleUpdateAiConfig({
                            interval_minutes: opt.value,
                            enabled: opt.value > 0 ? true : aiConfig.enabled,
                          })
                        }
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}

            <div className="ai-control-row">
              {isAdmin && (
                <button
                  type="button"
                  className={`btn ${aiConfig.enabled ? 'btn-ai' : ''}`}
                  aria-pressed={aiConfig.enabled}
                  disabled={configBusy}
                  onClick={() => void handleUpdateAiConfig({ enabled: !aiConfig.enabled })}
                >
                  {aiConfig.enabled ? 'Otomatik YZ: AÇIK' : 'Otomatik YZ: KAPALI'}
                </button>
              )}

              <button
                type="button"
                className="btn btn-ai"
                disabled={isAiRunning}
                onClick={() => void handleRunAiTurn()}
                style={{ fontWeight: 700 }}
              >
                {isAiRunning ? 'YZ Analiz Ediyor...' : 'YZ Karar Turu Çalıştır'}
              </button>
            </div>
          </div>

          <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: 12 }}>
            <div className="panel-header" style={{ marginBottom: 10 }}>
              <h3 className="panel-title" style={{ fontSize: 14 }}>
                YZ Karar Günlüğü
              </h3>
              <span className="pill pill-neutral mono">{decisions.length} Kayıt</span>
            </div>

            <div className="ai-decision-list" aria-label="Yapay Zekâ Karar Günlüğü">
              {decisions.length === 0 ? (
                <div style={{ color: 'var(--text-secondary)', fontSize: 13, padding: '12px 4px' }}>
                  Henüz YZ karar turu kaydı yok. İlk turu başlatmak için yukarıdaki &ldquo;YZ Karar Turu Çalıştır&rdquo; düğmesine tıklayın.
                </div>
              ) : (
                decisions.map((dec) => {
                  const regimePill = formatRegimePill(dec.market_regime);
                  const engineLabel = formatEngineBadge(dec.engine_mode, dec.model_name);
                  return (
                    <article key={dec.id} className="ai-decision-item">
                      <div className="ai-decision-meta">
                        <span className="mono">{formatDecisionTime(dec.created_at)}</span>
                        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                          <span className="pill pill-ai">{engineLabel}</span>
                          <span className={`pill ${regimePill.cls} mono`}>{regimePill.label}</span>
                        </div>
                      </div>

                      <p className="ai-decision-summary">{dec.summary_tr}</p>

                      {Array.isArray(dec.actions) && dec.actions.length > 0 && (
                        <ul className="ai-action-list">
                          {dec.actions.map((act, idx) => {
                            const actMeta = ACTION_LABELS[act.action_type] ?? {
                              label: act.action_type,
                              pill: 'pill-neutral',
                            };
                            return (
                              <li key={`${dec.id}-${act.symbol}-${idx}`} className="ai-action-row">
                                <div className="ai-action-head">
                                  <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                                    <span className={`pill ${actMeta.pill}`}>{actMeta.label}</span>
                                    <AssetTooltip
                                      symbol={act.symbol}
                                      assetType={
                                        act.action_type.startsWith('INTEREST') ? 'INTEREST' : undefined
                                      }
                                    >
                                      <strong className="mono">{act.symbol}</strong>
                                    </AssetTooltip>
                                  </div>
                                  {act.action_type !== 'HOLD' && (
                                    <span className="mono">{formatUsd(act.amount_usd)}</span>
                                  )}
                                </div>
                                <span className="ai-action-reason">{act.reason_tr}</span>
                              </li>
                            );
                          })}
                        </ul>
                      )}
                    </article>
                  );
                })
              )}
            </div>
          </div>
        </div>
      </div>

      {/* 3. Yan Yana Açık Pozisyon Karşılaştırması */}
      <div className="duel-positions-grid">
        {renderPositionTable(
          'Senin Pozisyonların',
          activeUserPositions,
          'pill-live',
          'Henüz açık pozisyonun yok. Hızlı şablon seç veya Piyasalar sekmesinden alım yap.',
        )}
        {renderPositionTable(
          'Yapay Zekâ Pozisyonları',
          activeAiPositions,
          'pill-ai',
          'Yapay Zekâ henüz pozisyon açmadı. "YZ Karar Turu Çalıştır" ile ilk hamleyi başlat.',
        )}
      </div>

      {/* 4. Kritik Ekonomik Takvim (TR + ABD 3★) */}
      <EconomicCalendarCard />

      <AssetDetailDrawer
        asset={detailAsset}
        heldQuantity={detailHeldQuantity}
        onClose={() => setDetailAsset(null)}
        onOpenTrade={(symbol) => {
          setDetailAsset(null);
          if (onOpenQuickTrade) {
            onOpenQuickTrade(symbol);
          } else {
            onJumpMarkets();
          }
        }}
        onSellAll={
          onOpenQuickTrade
            ? (symbol) => {
                setDetailAsset(null);
                onOpenQuickTrade(symbol, { initialAction: 'SELL', sellAll: true });
              }
            : undefined
        }
        onCreateAlert={
          onCreateAlert
            ? (sym) => {
                setDetailAsset(null);
                onCreateAlert(sym);
              }
            : undefined
        }
      />
    </section>
  );
};

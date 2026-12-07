import React, { useEffect, useMemo, useRef, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type {
  LLMModelOption,
  LLMProviderId,
  LLMProviderMeta,
  LLMSettingsResponse,
  LLMSettingsUpdatePayload,
  LLMTestResponse,
  PortfolioSettings,
  ResetScope,
} from '../types/api';

export type SettingsModalTab = 'llm' | 'risk';

interface SettingsModalProps {
  open: boolean;
  initialTab?: SettingsModalTab;
  settings: PortfolioSettings | null;
  onClose: () => void;
  onSaved: (message: string) => void;
  onResetDone: (message: string) => void;
  onError: (message: string) => void;
}

const VALID_PROVIDERS: ReadonlySet<string> = new Set<LLMProviderId>([
  'gemini',
  'openai',
  'anthropic',
  'deepseek',
  'grok',
  'openrouter',
]);

const FALLBACK_LLM_PROVIDERS: LLMProviderMeta[] = [
  {
    id: 'gemini',
    name: 'Google Gemini',
    description_tr:
      'Ücretsiz katmanı, yüksek hızı ve uzun bağlam penceresi ile hızlı portföy değerlendirmesi için ideal.',
    default_model: 'gemini-2.5-flash',
    models: [
      { id: 'gemini-2.5-flash', label: 'Gemini 2.5 Flash', recommended: true },
      { id: 'gemini-2.5-pro', label: 'Gemini 2.5 Pro' },
    ],
  },
  {
    id: 'openai',
    name: 'OpenAI',
    description_tr:
      'Tutarlı JSON yapılandırılmış çıktı ve dengeli finansal akıl yürütme performansıyla öne çıkar.',
    default_model: 'gpt-4o-mini',
    models: [
      { id: 'gpt-4o-mini', label: 'GPT-4o Mini', recommended: true },
      { id: 'gpt-4o', label: 'GPT-4o' },
    ],
  },
  {
    id: 'anthropic',
    name: 'Anthropic Claude',
    description_tr:
      'Risk yönetimi, derin makro analiz ve temkinli portföy gerekçelendirmesi konusunda güçlüdür.',
    default_model: 'claude-sonnet-4-20250514',
    models: [
      { id: 'claude-sonnet-4-20250514', label: 'Claude Sonnet 4', recommended: true },
      { id: 'claude-3-5-haiku-20241022', label: 'Claude 3.5 Haiku' },
    ],
  },
  {
    id: 'deepseek',
    name: 'DeepSeek',
    description_tr:
      'Çok düşük token maliyeti ve güçlü kantitatif/matematiksel muhakeme yeteneği ile sık turlara uygundur.',
    default_model: 'deepseek-chat',
    models: [
      { id: 'deepseek-chat', label: 'DeepSeek V3 (Chat)', recommended: true },
      { id: 'deepseek-reasoner', label: 'DeepSeek R1 (Reasoner)' },
    ],
  },
  {
    id: 'grok',
    name: 'xAI Grok',
    description_tr:
      'Güncel piyasa anlatılarını ve kripto/teknoloji momentumunu yakalamada tercih edilir.',
    default_model: 'grok-3',
    models: [
      { id: 'grok-3', label: 'Grok 3', recommended: true },
      { id: 'grok-3-mini', label: 'Grok 3 Mini' },
    ],
  },
  {
    id: 'openrouter',
    name: 'OpenRouter',
    description_tr:
      'Tek API anahtarıyla Qwen, Llama, Mistral ve onlarca açık/kapalı modele esnek erişim sağlar.',
    default_model: 'qwen/qwen3-235b-a22b',
    models: [
      { id: 'qwen/qwen3-235b-a22b', label: 'Qwen 3 235B', recommended: true },
      { id: 'deepseek/deepseek-chat-v3-0324', label: 'DeepSeek V3 (OpenRouter)' },
    ],
  },
];

function isValidProviderId(val: unknown): val is LLMProviderId {
  return typeof val === 'string' && VALID_PROVIDERS.has(val);
}

function getSourceLabel(source?: string | null): string {
  if (source === 'db') return 'Ayarlar DB';
  if (source === 'env') return '.env';
  return 'Yok';
}

export const SettingsModal: React.FC<SettingsModalProps> = ({
  open,
  initialTab = 'llm',
  settings,
  onClose,
  onSaved,
  onResetDone,
  onError,
}) => {
  const [activeTab, setActiveTab] = useState<SettingsModalTab>(initialTab);

  // Risk & Portfolio settings state
  const [form, setForm] = useState<PortfolioSettings>({
    initial_balance_usd: 1000,
    max_open_positions: 4,
    max_window_risk_usd: 100,
    min_edge_bps: 250,
    max_spread_pct: 6,
    tp_pct: 35,
    sl_pct: 40,
    spot_fee_pct: 0.1,
    kelly_fraction: 0.25,
    default_trade_usd: 25,
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  const [resetStep, setResetStep] = useState<0 | 1>(0);
  const [resetBalance, setResetBalance] = useState<number>(1000);
  const [resetScope, setResetScope] = useState<ResetScope>('BOTH');
  const [resetting, setResetting] = useState(false);

  // LLM & API settings state
  const [llmSettings, setLlmSettings] = useState<LLMSettingsResponse | null>(null);
  const [llmLoading, setLlmLoading] = useState(false);
  const [llmLoadError, setLlmLoadError] = useState<string | null>(null);
  const [selectedProvider, setSelectedProvider] = useState<LLMProviderId>('gemini');
  const [selectedModel, setSelectedModel] = useState<string>('gemini-2.5-flash');
  const [customModel, setCustomModel] = useState<string>('');
  const [apiKeyInput, setApiKeyInput] = useState<string>('');
  const [llmSaving, setLlmSaving] = useState(false);
  const [llmClearing, setLlmClearing] = useState(false);
  const [llmTesting, setLlmTesting] = useState(false);
  const [testResult, setTestResult] = useState<LLMTestResponse | null>(null);
  const [liveModelsByProvider, setLiveModelsByProvider] = useState<
    Partial<Record<LLMProviderId, LLMModelOption[]>>
  >({});
  const [liveModelsLoading, setLiveModelsLoading] = useState(false);
  const [liveModelsNotice, setLiveModelsNotice] = useState<{ ok: boolean; text: string } | null>(
    null,
  );

  const firstInputRef = useRef<HTMLInputElement | null>(null);
  const cancelResetRef = useRef<HTMLButtonElement | null>(null);
  const selectedProviderRef = useRef<LLMProviderId>(selectedProvider);
  selectedProviderRef.current = selectedProvider;

  const providers = useMemo<LLMProviderMeta[]>(() => {
    if (llmSettings?.providers && llmSettings.providers.length > 0) {
      return llmSettings.providers;
    }
    return FALLBACK_LLM_PROVIDERS;
  }, [llmSettings]);

  const activeProviderMeta = useMemo<LLMProviderMeta>(() => {
    return providers.find((p) => p.id === selectedProvider) ?? providers[0];
  }, [providers, selectedProvider]);

  const activeModels = useMemo<LLMModelOption[]>(() => {
    const live = liveModelsByProvider[selectedProvider];
    if (live && live.length > 0) {
      return live;
    }
    return activeProviderMeta.models;
  }, [liveModelsByProvider, selectedProvider, activeProviderMeta]);

  const applyLlmResponseToForm = (res: LLMSettingsResponse) => {
    const list = res.providers && res.providers.length > 0 ? res.providers : FALLBACK_LLM_PROVIDERS;
    const providerId: LLMProviderId = isValidProviderId(res.provider) ? res.provider : 'gemini';
    const meta = list.find((p) => p.id === providerId) ?? list[0];
    const cachedLive = liveModelsByProvider[providerId];
    const modelPool = cachedLive && cachedLive.length > 0 ? cachedLive : meta.models;
    const incomingModel = (res.model_name ?? '').trim();
    const matchesPreset = modelPool.some((m) => m.id === incomingModel);

    setLlmSettings(res);
    selectedProviderRef.current = providerId;
    setSelectedProvider(providerId);
    if (incomingModel && matchesPreset) {
      setSelectedModel(incomingModel);
      setCustomModel('');
    } else if (incomingModel) {
      setSelectedModel(meta.default_model || modelPool[0]?.id || '');
      setCustomModel(incomingModel);
    } else {
      setSelectedModel(meta.default_model || modelPool[0]?.id || '');
      setCustomModel('');
    }
  };

  useEffect(() => {
    if (!open) {
      setApiKeyInput('');
      setTestResult(null);
      setLiveModelsByProvider({});
      setLiveModelsNotice(null);
      return;
    }
    setActiveTab(initialTab);
    if (settings) {
      setForm({
        initial_balance_usd: settings.initial_balance_usd,
        max_open_positions: settings.max_open_positions,
        max_window_risk_usd: settings.max_window_risk_usd,
        min_edge_bps: settings.min_edge_bps,
        max_spread_pct: settings.max_spread_pct,
        tp_pct: settings.tp_pct,
        sl_pct: settings.sl_pct,
        spot_fee_pct: settings.spot_fee_pct,
        kelly_fraction: settings.kelly_fraction,
        default_trade_usd: settings.default_trade_usd,
      });
      setResetBalance(settings.initial_balance_usd || 1000);
    }
    setErrors({});
    setResetStep(0);
    setResetScope('BOTH');
    setApiKeyInput('');
    setTestResult(null);
    setLiveModelsByProvider({});
    setLiveModelsNotice(null);
    setLlmLoadError(null);

    if (initialTab === 'risk') {
      window.setTimeout(() => firstInputRef.current?.focus(), 0);
    }

    let cancelled = false;
    setLlmLoading(true);
    apiClient
      .getLlmSettings()
      .then((res) => {
        if (cancelled) return;
        applyLlmResponseToForm(res);
      })
      .catch((err) => {
        if (cancelled) return;
        setLlmLoadError(
          err instanceof ApiError ? err.message : 'LLM ayarları yüklenemedi',
        );
      })
      .finally(() => {
        if (!cancelled) setLlmLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [open, initialTab, settings]);

  useEffect(() => {
    if (resetStep === 1) {
      window.setTimeout(() => cancelResetRef.current?.focus(), 0);
    }
  }, [resetStep]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const effectiveModel = customModel.trim() || selectedModel;

  const applyAvailableModels = (
    providerId: LLMProviderId,
    models: LLMModelOption[],
    forceFirst = false,
  ) => {
    if (!models.length) return;
    setLiveModelsByProvider((prev) => ({ ...prev, [providerId]: models }));
    if (selectedProviderRef.current !== providerId) return;
    const current = (customModel.trim() || selectedModel).trim();
    const matchesCurrent = !forceFirst && Boolean(current) && models.some((m) => m.id === current);
    setSelectedModel(matchesCurrent ? current : models[0].id);
    setCustomModel('');
  };

  const handleSelectProvider = (providerId: LLMProviderId) => {
    selectedProviderRef.current = providerId;
    setSelectedProvider(providerId);
    setTestResult(null);
    setLiveModelsNotice(null);
    const meta = providers.find((p) => p.id === providerId);
    if (!meta) return;

    const cachedLive = liveModelsByProvider[providerId];
    const providerModels = cachedLive && cachedLive.length > 0 ? cachedLive : meta.models;
    const fallbackModel =
      (cachedLive && cachedLive.length > 0 ? cachedLive[0]?.id : meta.default_model) ||
      providerModels[0]?.id ||
      '';

    if (llmSettings && llmSettings.provider === providerId && llmSettings.model_name) {
      const savedModel = llmSettings.model_name.trim();
      const inPreset = providerModels.some((m) => m.id === savedModel);
      if (inPreset) {
        setSelectedModel(savedModel);
        setCustomModel('');
      } else {
        setSelectedModel(fallbackModel);
        setCustomModel(savedModel);
      }
      return;
    }

    setSelectedModel(fallbackModel);
    setCustomModel('');
  };

  const handleFetchLiveModels = async () => {
    const requestProvider = selectedProvider;
    setLiveModelsLoading(true);
    setLiveModelsNotice(null);
    setTestResult(null);
    try {
      const trimmedKey = apiKeyInput.trim();
      const res = await apiClient.fetchLiveLlmModels(
        requestProvider,
        trimmedKey || undefined,
      );
      if (res.ok && res.models.length > 0) {
        applyAvailableModels(requestProvider, res.models, false);
        if (selectedProviderRef.current === requestProvider) {
          const count = res.count || res.models.length;
          setLiveModelsNotice({
            ok: true,
            text: `${count} adet güncel model anahtarınızdan getirildi`,
          });
        }
      } else if (selectedProviderRef.current === requestProvider) {
        setLiveModelsNotice({
          ok: false,
          text: res.message || 'Güncel model listesi getirilemedi',
        });
      }
    } catch (err) {
      if (selectedProviderRef.current === requestProvider) {
        setLiveModelsNotice({
          ok: false,
          text: err instanceof ApiError ? err.message : 'Güncel model listesi getirilemedi',
        });
      }
    } finally {
      setLiveModelsLoading(false);
    }
  };

  const handleTestLlm = async () => {
    if (!effectiveModel) {
      onError('Lütfen bir model seçin veya özel model adı girin.');
      return;
    }
    const requestProvider = selectedProvider;
    setLlmTesting(true);
    setTestResult(null);
    try {
      const trimmedKey = apiKeyInput.trim();
      const res = await apiClient.testLlmConnection({
        provider: requestProvider,
        model_name: effectiveModel,
        ...(trimmedKey ? { api_key: trimmedKey } : {}),
      });
      if (selectedProviderRef.current === requestProvider) {
        setTestResult(res);
      }
      if (res.available_models && res.available_models.length > 0) {
        applyAvailableModels(requestProvider, res.available_models, true);
        if (selectedProviderRef.current === requestProvider) {
          setLiveModelsNotice({
            ok: true,
            text: `${res.available_models.length} adet güncel model anahtarınızdan getirildi — ilk geçerli model seçildi`,
          });
        }
      }
    } catch (err) {
      if (selectedProviderRef.current === requestProvider) {
        setTestResult({
          ok: false,
          message_tr: err instanceof ApiError ? err.message : 'Bağlantı testi başarısız oldu',
        });
      }
    } finally {
      setLlmTesting(false);
    }
  };

  const handleSaveLlm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!effectiveModel) {
      onError('Lütfen bir model seçin veya özel model adı girin.');
      return;
    }
    setLlmSaving(true);
    try {
      const trimmedKey = apiKeyInput.trim();
      const payload: LLMSettingsUpdatePayload = {
        provider: selectedProvider,
        model_name: effectiveModel,
        ...(trimmedKey ? { api_key: trimmedKey } : {}),
      };
      const updated = await apiClient.updateLlmSettings(payload);
      applyLlmResponseToForm(updated);
      setApiKeyInput('');
      setTestResult(null);
      const providerLabel =
        (updated.providers?.find((p) => p.id === updated.provider) ?? activeProviderMeta)?.name ??
        updated.provider;
      onSaved(
        updated.has_api_key
          ? `LLM ayarları kaydedildi (${providerLabel} • ${updated.model_name})`
          : 'LLM ayarları güncellendi (Kantitatif AI aktif)',
      );
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'LLM ayarları kaydedilemedi');
    } finally {
      setLlmSaving(false);
    }
  };

  const handleClearLlmKey = async () => {
    setLlmClearing(true);
    try {
      const updated = await apiClient.updateLlmSettings({
        provider: selectedProvider,
        model_name: effectiveModel || activeProviderMeta.default_model,
        clear_api_key: true,
      });
      applyLlmResponseToForm(updated);
      setApiKeyInput('');
      setTestResult(null);
      onSaved('Kayıtlı API anahtarı silindi — Ücretsiz Yerleşik Kantitatif AI aktif');
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'API anahtarı silinemedi');
    } finally {
      setLlmClearing(false);
    }
  };

  const validate = (): boolean => {
    const next: Record<string, string> = {};
    if (form.max_open_positions < 1 || form.max_open_positions > 20) {
      next.max_open_positions = '1 ile 20 arasında olmalı';
    }
    if (form.max_window_risk_usd <= 0 || form.max_window_risk_usd > 100000) {
      next.max_window_risk_usd = '0 ile 100,000 arasında olmalı';
    }
    if (form.min_edge_bps < 0 || form.min_edge_bps > 3000) {
      next.min_edge_bps = '0 ile 3000 bps arasında olmalı';
    }
    if (form.max_spread_pct < 0.5 || form.max_spread_pct > 50) {
      next.max_spread_pct = '0.5 ile 50 arasında olmalı';
    }
    if (form.tp_pct < 5 || form.tp_pct > 500) {
      next.tp_pct = '5 ile 500 arasında olmalı';
    }
    if (form.sl_pct < 5 || form.sl_pct > 95) {
      next.sl_pct = '5 ile 95 arasında olmalı';
    }
    if (form.spot_fee_pct < 0 || form.spot_fee_pct > 5) {
      next.spot_fee_pct = '0 ile 5 arasında olmalı';
    }
    if (form.kelly_fraction <= 0 || form.kelly_fraction > 1) {
      next.kelly_fraction = '0.01 ile 1.0 arasında olmalı';
    }
    if (form.default_trade_usd <= 0 || form.default_trade_usd > 100000) {
      next.default_trade_usd = 'Pozitif bir USD tutarı olmalı';
    }
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validate()) return;
    setSaving(true);
    try {
      await apiClient.updatePortfolioSettings({
        max_open_positions: form.max_open_positions,
        max_window_risk_usd: form.max_window_risk_usd,
        min_edge_bps: form.min_edge_bps,
        max_spread_pct: form.max_spread_pct,
        tp_pct: form.tp_pct,
        sl_pct: form.sl_pct,
        spot_fee_pct: form.spot_fee_pct,
        kelly_fraction: form.kelly_fraction,
        default_trade_usd: form.default_trade_usd,
      });
      onSaved('Risk kalkanları ve işlem parametreleri güncellendi');
      onClose();
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Ayarlar kaydedilemedi');
    } finally {
      setSaving(false);
    }
  };

  const scopeLabel =
    resetScope === 'BOTH'
      ? 'İki portföy (Sen + Yapay Zekâ)'
      : resetScope === 'USER'
        ? 'Sadece senin portföyün'
        : 'Sadece Yapay Zekâ portföyü';

  const handleConfirmReset = async () => {
    if (!Number.isFinite(resetBalance) || resetBalance < 50) {
      onError('Başlangıç bakiyesi en az $50 olmalıdır.');
      return;
    }
    setResetting(true);
    try {
      await apiClient.resetPortfolio(resetBalance, resetScope);
      onResetDone(`${scopeLabel} $${resetBalance.toFixed(2)} nakit ile sıfırlandı`);
      onClose();
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Portföy sıfırlanamadı');
    } finally {
      setResetting(false);
    }
  };

  const updateNum = (field: keyof PortfolioSettings, raw: string) => {
    setForm((prev) => ({ ...prev, [field]: Number(raw) }));
  };

  const isLlmActive = Boolean(llmSettings?.llm_active ?? llmSettings?.has_api_key);
  const currentSavedProviderName =
    providers.find((p) => p.id === llmSettings?.provider)?.name ?? llmSettings?.provider ?? '';
  const hasDbKey = Boolean(llmSettings?.has_api_key && llmSettings?.api_key_source === 'db');
  const hasKeyForLiveFetch = Boolean(apiKeyInput.trim() || llmSettings?.has_api_key);

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="settings-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-card modal-card-wide">
        <div className="modal-header">
          <h2 id="settings-modal-title" className="panel-title">
            ⚙ Terminal &amp; Yapay Zekâ Ayarları
          </h2>
          <button type="button" className="btn" onClick={onClose} aria-label="Kapat">
            ✕
          </button>
        </div>

        {/* Üst Sekmeler */}
        <div className="modal-tabs" role="tablist" aria-label="Ayarlar Sekmeleri">
          <button
            type="button"
            role="tab"
            id="settings-tab-llm"
            aria-selected={activeTab === 'llm'}
            aria-controls="settings-panel-llm"
            className="modal-tab-btn"
            onClick={() => setActiveTab('llm')}
          >
            🤖 Yapay Zekâ (LLM) &amp; API
          </button>
          <button
            type="button"
            role="tab"
            id="settings-tab-risk"
            aria-selected={activeTab === 'risk'}
            aria-controls="settings-panel-risk"
            className="modal-tab-btn"
            onClick={() => setActiveTab('risk')}
          >
            🛡 Risk, Komisyon &amp; Sıfırlama
          </button>
        </div>

        {/* SEKME 1: Yapay Zekâ (LLM) & API */}
        {activeTab === 'llm' && (
          <div role="tabpanel" id="settings-panel-llm" aria-labelledby="settings-tab-llm">
            {/* Durum Bandı */}
            <div
              className={`llm-status-banner ${isLlmActive ? 'active' : ''}`}
              data-testid="llm-status-banner"
            >
              <div>
                {llmLoading && !llmSettings ? (
                  <span className="pill pill-neutral">LLM durumu yükleniyor...</span>
                ) : isLlmActive ? (
                  <span className="pill pill-ai">
                    LLM Aktif: {currentSavedProviderName} • {llmSettings?.model_name}
                  </span>
                ) : (
                  <span className="pill pill-neutral">Ücretsiz Yerleşik Kantitatif AI</span>
                )}
              </div>

              <div className="llm-status-meta mono">
                {llmSettings?.has_api_key && llmSettings.api_key_masked ? (
                  <>
                    <span>Kayıtlı Anahtar: {llmSettings.api_key_masked}</span>
                    <span className="pill pill-indigo">
                      {getSourceLabel(llmSettings.api_key_source)}
                    </span>
                  </>
                ) : (
                  <span>API anahtarı tanımlı değil</span>
                )}
              </div>
            </div>

            {llmLoadError && (
              <div className="llm-test-result fail" role="alert">
                <span>{llmLoadError}</span>
              </div>
            )}

            <form onSubmit={(e) => void handleSaveLlm(e)}>
              {/* 6 Sağlayıcı Kartları */}
              <div style={{ marginBottom: 6, fontSize: 12, fontWeight: 700, color: 'var(--text-secondary)' }}>
                Yapay Zekâ Sağlayıcısı Seçin
              </div>
              <div
                className="llm-provider-grid"
                role="radiogroup"
                aria-label="Yapay Zekâ Sağlayıcıları"
              >
                {providers.map((prov) => {
                  const isSelected = selectedProvider === prov.id;
                  return (
                    <button
                      key={prov.id}
                      type="button"
                      role="radio"
                      aria-checked={isSelected}
                      className={`llm-provider-card ${isSelected ? 'selected' : ''}`}
                      onClick={() => handleSelectProvider(prov.id)}
                    >
                      <div className="llm-provider-head">
                        <span className="llm-provider-name">{prov.name}</span>
                        {isSelected && <span className="pill pill-ai">Seçili</span>}
                      </div>
                      <span className="llm-provider-desc">{prov.description_tr}</span>
                    </button>
                  );
                })}
              </div>

              {/* Model Seçici + Özel Model Adı */}
              <div className="form-row" style={{ marginBottom: 12 }}>
                <div className="field">
                  <label htmlFor="llmModelSelect">Önerilen Model ({activeProviderMeta.name})</label>
                  <div className="llm-model-select-row">
                    <select
                      id="llmModelSelect"
                      value={customModel.trim() ? '' : selectedModel}
                      onChange={(e) => {
                        setSelectedModel(e.target.value);
                        setCustomModel('');
                        setTestResult(null);
                      }}
                    >
                      {customModel.trim() && (
                        <option value="" disabled>
                          Özel model aktif (listeden seçmek için tıklayın)
                        </option>
                      )}
                      {activeModels.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.label}
                          {m.recommended ? ' (Önerilen)' : ''}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      className="btn llm-live-models-btn"
                      disabled={
                        !hasKeyForLiveFetch ||
                        liveModelsLoading ||
                        llmTesting ||
                        llmSaving ||
                        llmClearing
                      }
                      onClick={() => void handleFetchLiveModels()}
                    >
                      {liveModelsLoading ? 'Getiriliyor...' : 'Canlı Modelleri Getir'}
                    </button>
                  </div>
                  {liveModelsNotice && (
                    <div
                      className={`llm-live-notice ${liveModelsNotice.ok ? 'ok' : 'fail'}`}
                      role="status"
                      data-testid="llm-live-models-notice"
                    >
                      {liveModelsNotice.ok ? '✓ ' : '✕ '}
                      {liveModelsNotice.text}
                    </div>
                  )}
                </div>

                <div className="field">
                  <label htmlFor="llmCustomModel">Özel Model Adı (Opsiyonel)</label>
                  <input
                    id="llmCustomModel"
                    type="text"
                    placeholder={activeProviderMeta.default_model}
                    value={customModel}
                    onChange={(e) => {
                      setCustomModel(e.target.value);
                      setTestResult(null);
                    }}
                  />
                </div>
              </div>

              {/* API Anahtarı Girişi */}
              <div className="field" style={{ marginBottom: 14 }}>
                <label htmlFor="llmApiKey">API Anahtarı</label>
                <input
                  id="llmApiKey"
                  type="password"
                  autoComplete="new-password"
                  spellCheck={false}
                  value={apiKeyInput}
                  placeholder={
                    llmSettings?.has_api_key
                      ? 'Değiştirmek için yeni anahtar girin (boş bırakılırsa mevcut korunur)'
                      : 'API anahtarınızı yapıştırın...'
                  }
                  onChange={(e) => {
                    setApiKeyInput(e.target.value);
                    setTestResult(null);
                  }}
                />
                <p className="llm-security-note">
                  🔒 API anahtarınız sunucuda şifreli saklanır ve tarayıcıya bir daha geri gönderilmez.
                </p>
              </div>

              {/* Satır içi Bağlantı Testi Sonucu */}
              {testResult && (
                <div
                  className={`llm-test-result ${testResult.ok ? 'ok' : 'fail'}`}
                  role="status"
                  data-testid="llm-test-result"
                >
                  <span>
                    {testResult.ok ? '✓ ' : '✕ '}
                    {testResult.message_tr ||
                      testResult.message ||
                      testResult.error ||
                      (testResult.ok ? 'Bağlantı başarılı' : 'Bağlantı başarısız')}
                  </span>
                  {typeof testResult.latency_ms === 'number' && (
                    <span className="pill pill-neutral mono">{Math.round(testResult.latency_ms)} ms</span>
                  )}
                </div>
              )}

              {/* Düğmeler */}
              <div className="llm-actions-row">
                {hasDbKey && (
                  <button
                    type="button"
                    className="btn btn-danger"
                    disabled={llmClearing || llmSaving || llmTesting}
                    onClick={() => void handleClearLlmKey()}
                  >
                    {llmClearing ? 'Siliniyor...' : "Anahtarı Sil (Kantitatif AI'ya Dön)"}
                  </button>
                )}

                <div className="llm-actions-primary">
                  <button
                    type="button"
                    className="btn"
                    disabled={llmTesting || llmSaving || llmClearing}
                    onClick={() => void handleTestLlm()}
                  >
                    {llmTesting ? 'Test Ediliyor...' : 'Bağlantıyı Test Et'}
                  </button>
                  <button
                    type="submit"
                    className="btn btn-ai"
                    disabled={llmSaving || llmTesting || llmClearing}
                  >
                    {llmSaving ? 'Kaydediliyor...' : 'LLM Ayarlarını Kaydet'}
                  </button>
                </div>
              </div>
            </form>
          </div>
        )}

        {/* SEKME 2: Risk, Komisyon & Sıfırlama */}
        {activeTab === 'risk' && (
          <div role="tabpanel" id="settings-panel-risk" aria-labelledby="settings-tab-risk">
            <form onSubmit={handleSave}>
              <div className="form-row" style={{ marginBottom: 10 }}>
                <div className="field">
                  <label htmlFor="setMaxOpen">Maks. Açık Opsiyon (1–20)</label>
                  <input
                    ref={firstInputRef}
                    id="setMaxOpen"
                    type="number"
                    value={form.max_open_positions}
                    onChange={(e) => updateNum('max_open_positions', e.target.value)}
                  />
                  {errors.max_open_positions && (
                    <div className="field-error">{errors.max_open_positions}</div>
                  )}
                </div>
                <div className="field">
                  <label htmlFor="setWinRisk">Maks. Pencere Riski ($)</label>
                  <input
                    id="setWinRisk"
                    type="number"
                    step="5"
                    value={form.max_window_risk_usd}
                    onChange={(e) => updateNum('max_window_risk_usd', e.target.value)}
                  />
                  {errors.max_window_risk_usd && (
                    <div className="field-error">{errors.max_window_risk_usd}</div>
                  )}
                </div>
              </div>

              <div className="form-row" style={{ marginBottom: 10 }}>
                <div className="field">
                  <label htmlFor="setMinEdge">Min Net Edge (bps)</label>
                  <input
                    id="setMinEdge"
                    type="number"
                    step="10"
                    value={form.min_edge_bps}
                    onChange={(e) => updateNum('min_edge_bps', e.target.value)}
                  />
                  {errors.min_edge_bps && <div className="field-error">{errors.min_edge_bps}</div>}
                </div>
                <div className="field">
                  <label htmlFor="setMaxSpread">Maks. Spread (%)</label>
                  <input
                    id="setMaxSpread"
                    type="number"
                    step="0.5"
                    value={form.max_spread_pct}
                    onChange={(e) => updateNum('max_spread_pct', e.target.value)}
                  />
                  {errors.max_spread_pct && (
                    <div className="field-error">{errors.max_spread_pct}</div>
                  )}
                </div>
              </div>

              <div className="form-row" style={{ marginBottom: 10 }}>
                <div className="field">
                  <label htmlFor="setTp">Opsiyon TP (%)</label>
                  <input
                    id="setTp"
                    type="number"
                    step="1"
                    value={form.tp_pct}
                    onChange={(e) => updateNum('tp_pct', e.target.value)}
                  />
                  {errors.tp_pct && <div className="field-error">{errors.tp_pct}</div>}
                </div>
                <div className="field">
                  <label htmlFor="setSl">Opsiyon SL (%)</label>
                  <input
                    id="setSl"
                    type="number"
                    step="1"
                    value={form.sl_pct}
                    onChange={(e) => updateNum('sl_pct', e.target.value)}
                  />
                  {errors.sl_pct && <div className="field-error">{errors.sl_pct}</div>}
                </div>
              </div>

              <div className="form-row" style={{ marginBottom: 10 }}>
                <div className="field">
                  <label htmlFor="setSpotFee">Spot Komisyon (%)</label>
                  <input
                    id="setSpotFee"
                    type="number"
                    step="0.01"
                    value={form.spot_fee_pct}
                    onChange={(e) => updateNum('spot_fee_pct', e.target.value)}
                  />
                  {errors.spot_fee_pct && <div className="field-error">{errors.spot_fee_pct}</div>}
                </div>
                <div className="field">
                  <label htmlFor="setKelly">Kelly Oranı (0.05–1.0)</label>
                  <input
                    id="setKelly"
                    type="number"
                    step="0.05"
                    value={form.kelly_fraction}
                    onChange={(e) => updateNum('kelly_fraction', e.target.value)}
                  />
                  {errors.kelly_fraction && (
                    <div className="field-error">{errors.kelly_fraction}</div>
                  )}
                </div>
              </div>

              <div className="field" style={{ marginBottom: 14 }}>
                <label htmlFor="setDefaultTrade">Varsayılan İşlem Tutarı ($)</label>
                <input
                  id="setDefaultTrade"
                  type="number"
                  step="5"
                  value={form.default_trade_usd}
                  onChange={(e) => updateNum('default_trade_usd', e.target.value)}
                />
                {errors.default_trade_usd && (
                  <div className="field-error">{errors.default_trade_usd}</div>
                )}
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginBottom: 18 }}>
                <button type="button" className="btn" onClick={onClose}>
                  Kapat
                </button>
                <button type="submit" className="btn btn-auto" disabled={saving}>
                  {saving ? 'Kaydediliyor...' : 'Ayarları Kaydet'}
                </button>
              </div>
            </form>

            {/* Tehlikeli Bölge: 2 Adımlı Portföy Sıfırlama */}
            <div
              style={{
                borderTop: '1px solid var(--border)',
                paddingTop: 14,
              }}
            >
              <div className="kpi-label" style={{ color: 'var(--rose-bright)', marginBottom: 8 }}>
                Tehlikeli Bölge — Portföyü Sıfırla
              </div>

              {resetStep === 0 ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div>
                    <div
                      style={{
                        fontSize: 12,
                        color: 'var(--text-secondary)',
                        fontWeight: 600,
                        marginBottom: 6,
                      }}
                    >
                      Sıfırlama Kapsamı
                    </div>
                    <div className="filter-chips" role="group" aria-label="Sıfırlama kapsamı">
                      {(
                        [
                          ['BOTH', 'İkisini de Sıfırla'],
                          ['USER', 'Sadece Benim'],
                          ['AI', 'Sadece YZ'],
                        ] as const
                      ).map(([scopeKey, label]) => (
                        <button
                          key={scopeKey}
                          type="button"
                          className={`chip ${resetScope === scopeKey ? 'active' : ''}`}
                          aria-pressed={resetScope === scopeKey}
                          onClick={() => setResetScope(scopeKey)}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: 10, alignItems: 'flex-end', flexWrap: 'wrap' }}>
                    <div className="field" style={{ flex: 1, minWidth: 180 }}>
                      <label htmlFor="resetBal">Yeni Başlangıç Bakiyesi (USD)</label>
                      <input
                        id="resetBal"
                        type="number"
                        min={50}
                        step={50}
                        value={resetBalance}
                        onChange={(e) => setResetBalance(Number(e.target.value))}
                      />
                    </div>
                    <button
                      type="button"
                      className="btn btn-danger"
                      onClick={() => setResetStep(1)}
                    >
                      Portföyü Sıfırla...
                    </button>
                  </div>
                </div>
              ) : (
                <div
                  className="fv-box"
                  style={{ borderColor: 'var(--rose-border)', background: 'rgba(239, 68, 68, 0.08)' }}
                >
                  <p style={{ margin: '0 0 10px', fontSize: 13 }}>
                    <strong>Ne olacak?</strong> <strong>{scopeLabel}</strong> için açık pozisyonlar,
                    işlem geçmişi, faiz kasaları ve portföy eğrisi silinir; nakit{' '}
                    <strong className="mono">${resetBalance.toFixed(2)}</strong> olarak yeniden başlar
                    ve Otomatik İşlem kapatılır.
                  </p>
                  <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                    <button
                      ref={cancelResetRef}
                      type="button"
                      className="btn"
                      onClick={() => setResetStep(0)}
                    >
                      Vazgeç
                    </button>
                    <button
                      type="button"
                      className="btn btn-danger"
                      disabled={resetting}
                      onClick={() => void handleConfirmReset()}
                    >
                      {resetting ? 'Sıfırlanıyor...' : 'Evet, Portföyü Sıfırla'}
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

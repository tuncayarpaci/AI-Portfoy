import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { DuelArenaTab } from '../components/DuelArenaTab';
import { SettingsModal } from '../components/SettingsModal';
import type { LLMSettingsResponse, PortfolioSettings } from '../types/api';

const mockPortfolioSettings: PortfolioSettings = {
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
};

const mockLlmProviders: LLMSettingsResponse['providers'] = [
  {
    id: 'gemini',
    name: 'Google Gemini',
    description_tr: 'Hızlı ve ekonomik çok modlu analiz.',
    default_model: 'gemini-2.5-flash',
    models: [
      { id: 'gemini-2.5-flash', label: 'Gemini 2.5 Flash', recommended: true },
      { id: 'gemini-2.5-pro', label: 'Gemini 2.5 Pro' },
    ],
  },
  {
    id: 'openai',
    name: 'OpenAI',
    description_tr: 'Dengeli finansal değerlendirme.',
    default_model: 'gpt-4o-mini',
    models: [{ id: 'gpt-4o-mini', label: 'GPT-4o Mini', recommended: true }],
  },
  {
    id: 'anthropic',
    name: 'Anthropic Claude',
    description_tr: 'Temkinli risk analizi ve güçlü muhakeme.',
    default_model: 'claude-sonnet-4-20250514',
    models: [{ id: 'claude-sonnet-4-20250514', label: 'Claude Sonnet 4', recommended: true }],
  },
  {
    id: 'deepseek',
    name: 'DeepSeek',
    description_tr: 'Çok düşük maliyetli kantitatif akıl yürütme.',
    default_model: 'deepseek-chat',
    models: [
      { id: 'deepseek-chat', label: 'DeepSeek V3', recommended: true },
      { id: 'deepseek-reasoner', label: 'DeepSeek R1' },
    ],
  },
  {
    id: 'grok',
    name: 'xAI Grok',
    description_tr: 'Güncel piyasa momentumu takibi.',
    default_model: 'grok-3',
    models: [{ id: 'grok-3', label: 'Grok 3', recommended: true }],
  },
  {
    id: 'openrouter',
    name: 'OpenRouter',
    description_tr: 'Tek anahtarla onlarca modele erişim.',
    default_model: 'qwen/qwen3-235b-a22b',
    models: [{ id: 'qwen/qwen3-235b-a22b', label: 'Qwen 3 235B', recommended: true }],
  },
];

const mockActiveLlmSettings: LLMSettingsResponse = {
  provider: 'gemini',
  model_name: 'gemini-2.5-flash',
  has_api_key: true,
  api_key_masked: '••••1234',
  api_key_source: 'db',
  llm_active: true,
  providers: mockLlmProviders,
};

describe('SettingsModal — LLM & API Ayarları', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(apiClient, 'getLlmSettings').mockResolvedValue(mockActiveLlmSettings);
  });

  it('loads LLM settings, displays status banner and all 6 providers, and tests connection', async () => {
    const testSpy = vi.spyOn(apiClient, 'testLlmConnection').mockResolvedValue({
      ok: true,
      provider: 'deepseek',
      model_name: 'deepseek-chat',
      latency_ms: 142,
      message_tr: 'DeepSeek API bağlantısı başarılı.',
    });

    render(
      <SettingsModal
        open={true}
        initialTab="llm"
        settings={mockPortfolioSettings}
        onClose={vi.fn()}
        onSaved={vi.fn()}
        onResetDone={vi.fn()}
        onError={vi.fn()}
      />,
    );

    const banner = await screen.findByTestId('llm-status-banner');
    await waitFor(() => {
      expect(banner).toHaveTextContent('LLM Aktif: Google Gemini • gemini-2.5-flash');
      expect(banner).toHaveTextContent('Kayıtlı Anahtar: ••••1234');
      expect(banner).toHaveTextContent('Ayarlar DB');
    });

    // 6 sağlayıcı kartı görünmeli
    expect(screen.getAllByRole('radio')).toHaveLength(6);

    // DeepSeek sağlayıcısına geç
    fireEvent.click(screen.getByRole('radio', { name: /DeepSeek/i }));
    const modelSelect = screen.getByLabelText(/Önerilen Model/i) as HTMLSelectElement;
    expect(modelSelect.value).toBe('deepseek-chat');

    // Yeni API anahtarı gir ve bağlantıyı test et
    const keyInput = screen.getByLabelText('API Anahtarı');
    fireEvent.change(keyInput, { target: { value: 'sk-deepseek-test-9999' } });
    fireEvent.click(screen.getByRole('button', { name: 'Bağlantıyı Test Et' }));

    await waitFor(() => {
      expect(testSpy).toHaveBeenCalledWith({
        provider: 'deepseek',
        model_name: 'deepseek-chat',
        api_key: 'sk-deepseek-test-9999',
      });
    });

    const resultBox = await screen.findByTestId('llm-test-result');
    expect(resultBox).toHaveTextContent('DeepSeek API bağlantısı başarılı.');
    expect(resultBox).toHaveTextContent('142 ms');
  });

  it('saves LLM settings (preserving existing key when blank) and supports clearing DB key', async () => {
    const onSaved = vi.fn();
    const updateSpy = vi
      .spyOn(apiClient, 'updateLlmSettings')
      .mockResolvedValueOnce({
        ...mockActiveLlmSettings,
        provider: 'gemini',
        model_name: 'gemini-2.5-pro',
      })
      .mockResolvedValueOnce({
        ...mockActiveLlmSettings,
        has_api_key: false,
        api_key_masked: null,
        api_key_source: 'none',
        llm_active: false,
      });

    render(
      <SettingsModal
        open={true}
        initialTab="llm"
        settings={mockPortfolioSettings}
        onClose={vi.fn()}
        onSaved={onSaved}
        onResetDone={vi.fn()}
        onError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('llm-status-banner')).toHaveTextContent('••••1234');
    });

    // Model değiştir ama API anahtarını boş bırak -> payload'da api_key gönderilmemeli
    fireEvent.change(screen.getByLabelText(/Önerilen Model/i), {
      target: { value: 'gemini-2.5-pro' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'LLM Ayarlarını Kaydet' }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenNthCalledWith(1, {
        provider: 'gemini',
        model_name: 'gemini-2.5-pro',
      });
    });
    expect(onSaved).toHaveBeenCalledWith(expect.stringContaining('gemini-2.5-pro'));

    // Kayıtlı DB anahtarını sil -> Kantitatif AI'ya dön
    fireEvent.click(
      screen.getByRole('button', { name: "Anahtarı Sil (Kantitatif AI'ya Dön)" }),
    );
    await waitFor(() => {
      expect(updateSpy).toHaveBeenNthCalledWith(2, {
        provider: 'gemini',
        model_name: 'gemini-2.5-pro',
        clear_api_key: true,
      });
    });

    await waitFor(() => {
      expect(screen.getByTestId('llm-status-banner')).toHaveTextContent(
        'Ücretsiz Yerleşik Kantitatif AI',
      );
    });
  });

  it('switches to Risk & Reset tab and triggers API/Model shortcut from DuelArenaTab', async () => {
    render(
      <SettingsModal
        open={true}
        initialTab="llm"
        settings={mockPortfolioSettings}
        onClose={vi.fn()}
        onSaved={vi.fn()}
        onResetDone={vi.fn()}
        onError={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole('tab', { name: /İşlem, Komisyon & Sıfırlama/i }));
    expect(screen.getByLabelText(/Spot Komisyon/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Maks\. Açık Opsiyon/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Maks\. Pencere Riski/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Maks\. Spread/i)).not.toBeInTheDocument();

    // DuelArenaTab motor rozeti ve API/Model kısayolu
    vi.spyOn(apiClient, 'getDuelOverview').mockResolvedValue({
      user: {
        portfolio_id: 'USER',
        equity_usd: 1000,
        cash_usd: 1000,
        initial_balance_usd: 1000,
        total_return_usd: 0,
        total_return_pct: 0,
      },
      ai: {
        portfolio_id: 'AI',
        equity_usd: 1000,
        cash_usd: 1000,
        initial_balance_usd: 1000,
        total_return_usd: 0,
        total_return_pct: 0,
      },
      leader: 'TIE',
      spread_usd: 0,
      ai_config: {
        enabled: true,
        risk_profile: 'BALANCED',
        interval_minutes: 60,
        engine_mode: 'LLM_GEMINI',
        llm_provider: 'gemini',
        model_name: 'gemini-2.5-flash',
      },
    });
    vi.spyOn(apiClient, 'getDuelEquityCurve').mockResolvedValue({
      range: '7d',
      user: [],
      ai: [],
    });
    vi.spyOn(apiClient, 'getAiDecisions').mockResolvedValue([]);
    vi.spyOn(apiClient, 'getPositions').mockResolvedValue([]);
    vi.spyOn(apiClient, 'getInterestAccounts').mockResolvedValue({
      usd_try_rate: 35,
      accounts: [],
      recent_ledger: [],
    });

    const onOpenLlmSettings = vi.fn();
    render(
      <DuelArenaTab
        onJumpMarkets={vi.fn()}
        onOpenLlmSettings={onOpenLlmSettings}
        onActionSuccess={vi.fn()}
        onActionError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('ai-engine-badge')).toHaveTextContent('Gemini 2.5 Flash');
    });

    fireEvent.click(screen.getByRole('button', { name: /Yapay Zekâ API ve Model Ayarları/i }));
    expect(onOpenLlmSettings).toHaveBeenCalledTimes(1);
  });

  it('normalizes backend llm-settings, llm-test and ai/config fields in apiClient', async () => {
    vi.restoreAllMocks();
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            provider: 'deepseek',
            model: 'deepseek-chat',
            has_api_key: true,
            api_key_hint: '••••9876',
            source: 'db',
            providers: mockLlmProviders,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            provider: 'deepseek',
            model: 'deepseek-reasoner',
            has_api_key: true,
            api_key_hint: '••••9876',
            source: 'db',
            providers: mockLlmProviders,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            provider: 'deepseek',
            model: 'deepseek-reasoner',
            latency_ms: 95,
            message_tr: 'Bağlantı tamam',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ai_enabled: true,
            ai_risk_profile: 'BALANCED',
            ai_schedule_minutes: 60,
            engine_mode_configured: 'LLM',
            llm_provider: 'deepseek',
            llm_model: 'deepseek-chat',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      );

    const loaded = await apiClient.getLlmSettings();
    expect(loaded).toMatchObject({
      provider: 'deepseek',
      model_name: 'deepseek-chat',
      has_api_key: true,
      api_key_masked: '••••9876',
      api_key_source: 'db',
      llm_active: true,
    });

    const updated = await apiClient.updateLlmSettings({
      provider: 'deepseek',
      model_name: 'deepseek-reasoner',
      api_key: 'sk-test-123',
    });
    expect(updated.model_name).toBe('deepseek-reasoner');
    expect(JSON.parse(String(fetchMock.mock.calls[1][1]?.body))).toEqual({
      provider: 'deepseek',
      model: 'deepseek-reasoner',
      api_key: 'sk-test-123',
    });

    const tested = await apiClient.testLlmConnection({
      provider: 'deepseek',
      model_name: 'deepseek-reasoner',
    });
    expect(tested).toMatchObject({ ok: true, model_name: 'deepseek-reasoner', latency_ms: 95 });
    expect(JSON.parse(String(fetchMock.mock.calls[2][1]?.body))).toEqual({
      provider: 'deepseek',
      model: 'deepseek-reasoner',
    });

    const aiCfg = await apiClient.getAiConfig();
    expect(aiCfg).toMatchObject({
      llm_provider: 'deepseek',
      model_name: 'deepseek-chat',
      engine_mode: 'LLM_DEEPSEEK',
    });
  });

  it('fetches live models on button click, updates dropdown and selects first valid model', async () => {
    const fetchLiveSpy = vi.spyOn(apiClient, 'fetchLiveLlmModels').mockResolvedValue({
      ok: true,
      provider: 'gemini',
      count: 2,
      models: [
        { id: 'gemini-3-flash', label: 'Gemini 3 Flash', recommended: true },
        { id: 'gemini-3-pro', label: 'Gemini 3 Pro' },
      ],
    });

    render(
      <SettingsModal
        open={true}
        initialTab="llm"
        settings={mockPortfolioSettings}
        onClose={vi.fn()}
        onSaved={vi.fn()}
        onResetDone={vi.fn()}
        onError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('llm-status-banner')).toHaveTextContent('••••1234');
    });

    const liveBtn = screen.getByRole('button', { name: 'Canlı Modelleri Getir' });
    expect(liveBtn).not.toBeDisabled();

    fireEvent.click(liveBtn);

    await waitFor(() => {
      expect(fetchLiveSpy).toHaveBeenCalledWith('gemini', undefined);
    });

    const modelSelect = screen.getByLabelText(/Önerilen Model/i) as HTMLSelectElement;
    await waitFor(() => {
      expect(modelSelect.value).toBe('gemini-3-flash');
      expect(Array.from(modelSelect.options).map((o) => o.value)).toEqual([
        'gemini-3-flash',
        'gemini-3-pro',
      ]);
    });

    expect(screen.getByTestId('llm-live-models-notice')).toHaveTextContent(
      '2 adet güncel model anahtarınızdan getirildi',
    );
  });

  it('auto-populates dropdown and selects first model when llm-test returns available_models (404)', async () => {
    vi.spyOn(apiClient, 'testLlmConnection').mockResolvedValue({
      ok: false,
      provider: 'gemini',
      model_name: 'gemini-2.5-flash',
      message_tr: 'Model bulunamadı (404). Kullanılabilir modeller listelendi.',
      available_models: [
        { id: 'gemini-2.5-flash-latest', label: 'Gemini 2.5 Flash Latest', recommended: true },
        { id: 'gemini-2.5-pro-latest', label: 'Gemini 2.5 Pro Latest' },
      ],
    });

    render(
      <SettingsModal
        open={true}
        initialTab="llm"
        settings={mockPortfolioSettings}
        onClose={vi.fn()}
        onSaved={vi.fn()}
        onResetDone={vi.fn()}
        onError={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId('llm-status-banner')).toHaveTextContent('••••1234');
    });

    fireEvent.click(screen.getByRole('button', { name: 'Bağlantıyı Test Et' }));

    const modelSelect = screen.getByLabelText(/Önerilen Model/i) as HTMLSelectElement;
    await waitFor(() => {
      expect(modelSelect.value).toBe('gemini-2.5-flash-latest');
      expect(Array.from(modelSelect.options).map((o) => o.value)).toEqual([
        'gemini-2.5-flash-latest',
        'gemini-2.5-pro-latest',
      ]);
    });

    expect(screen.getByTestId('llm-test-result')).toHaveTextContent('Model bulunamadı (404)');
  });

  it('clears customModel when selecting a dropdown model and submits the new dropdown model on save', async () => {
    vi.spyOn(apiClient, 'getLlmSettings').mockResolvedValue({
      ...mockActiveLlmSettings,
      provider: 'gemini',
      model_name: 'gemini-legacy-custom-001',
    });
    const updateSpy = vi.spyOn(apiClient, 'updateLlmSettings').mockResolvedValue({
      ...mockActiveLlmSettings,
      provider: 'gemini',
      model_name: 'gemini-2.5-flash',
    });

    render(
      <SettingsModal
        open={true}
        initialTab="llm"
        settings={mockPortfolioSettings}
        onClose={vi.fn()}
        onSaved={vi.fn()}
        onResetDone={vi.fn()}
        onError={vi.fn()}
      />,
    );

    const customInput = (await screen.findByLabelText(/Özel Model Adı/i)) as HTMLInputElement;
    await waitFor(() => {
      expect(customInput.value).toBe('gemini-legacy-custom-001');
    });

    // Dropdown'dan varsayılan/yeni modeli seç -> customModel temizlenmeli ve kayıtta yeni model gitmeli
    fireEvent.change(screen.getByLabelText(/Önerilen Model/i), {
      target: { value: 'gemini-2.5-flash' },
    });
    expect(customInput.value).toBe('');

    fireEvent.click(screen.getByRole('button', { name: 'LLM Ayarlarını Kaydet' }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith({
        provider: 'gemini',
        model_name: 'gemini-2.5-flash',
      });
    });
  });
});

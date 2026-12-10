import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient, ApiError } from '../api/client';
import { PortfolioAssistantDrawer } from '../components/PortfolioAssistantDrawer';
import type { AIAskResponse } from '../types/api';

const mockLlmAnswer: AIAskResponse = {
  answer_tr:
    'Portföyünüzdeki THYAO.IS için son KAP bildiriminde yeni uçak siparişi açıklandı.\nRisk dağılımı dengeli görünüyor.',
  engine_mode: 'LLM',
  model_name: 'gemini-2.5-flash',
  latency_ms: 412,
  context_summary: {
    positions_count: 5,
    kap_count: 3,
    tufe_yoy_pct: 44.4,
  },
};

describe('PortfolioAssistantDrawer', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('sends quick chip question to askAssistant and renders plain text answer with meta badges', async () => {
    const askSpy = vi.spyOn(apiClient, 'askAssistant').mockResolvedValue(mockLlmAnswer);

    render(<PortfolioAssistantDrawer open onClose={vi.fn()} />);

    const chip = screen.getByRole('button', {
      name: 'Portföyümdeki BIST hisselerinin son KAP haberleri ne?',
    });
    fireEvent.click(chip);

    await waitFor(() => {
      expect(askSpy).toHaveBeenCalledWith(
        'Portföyümdeki BIST hisselerinin son KAP haberleri ne?',
      );
    });

    expect(
      await screen.findByText(/THYAO\.IS için son KAP bildiriminde yeni uçak siparişi/i),
    ).toBeInTheDocument();
    expect(screen.getByText('LLM · gemini-2.5-flash')).toBeInTheDocument();
    expect(screen.getByText('412 ms')).toBeInTheDocument();
    expect(screen.getByText('5 pozisyon')).toBeInTheDocument();
    expect(screen.getByText('3 KAP')).toBeInTheDocument();
    expect(screen.getByText('TÜFE %44.4')).toBeInTheDocument();
  });

  it('blocks questions shorter than 3 characters', () => {
    const askSpy = vi.spyOn(apiClient, 'askAssistant');

    render(<PortfolioAssistantDrawer open onClose={vi.fn()} />);

    const input = screen.getByLabelText('Portföy asistanına soru sor');
    const submitBtn = screen.getByRole('button', { name: 'Gönder' });

    expect(submitBtn).toBeDisabled();

    fireEvent.change(input, { target: { value: 'ab' } });
    expect(submitBtn).toBeDisabled();

    fireEvent.submit(input.closest('form')!);
    expect(askSpy).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: 'abc' } });
    expect(submitBtn).toBeEnabled();
  });

  it('displays Turkish rate-limit error banner on 429 response', async () => {
    vi.spyOn(apiClient, 'askAssistant').mockRejectedValue(
      new ApiError(
        'Çok fazla soru gönderildi (dakikada en fazla 12 soru). Lütfen kısa süre bekleyin.',
        429,
        'RATE_LIMITED',
      ),
    );

    render(<PortfolioAssistantDrawer open onClose={vi.fn()} />);

    const input = screen.getByLabelText('Portföy asistanına soru sor');
    fireEvent.change(input, { target: { value: 'Portföy durumum nedir?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Gönder' }));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent(/Çok fazla soru gönderildi/i);
  });

  it('closes on Escape key and close button click', () => {
    const onClose = vi.fn();
    render(<PortfolioAssistantDrawer open onClose={onClose} />);

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Asistanı kapat' }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it('renders structured markdown headings, lists, bold text and legal disclaimer', async () => {
    vi.spyOn(apiClient, 'askAssistant').mockResolvedValue({
      ...mockLlmAnswer,
      answer_tr: [
        '### Portföy Değerlendirmesi',
        '- **THYAO.IS**: +%3,58 getiri ile lider.',
        '- **NVDA**: -%0,75 geriledi.',
        '',
        'Not: Bu analiz yatırım tavsiyesi niteliği taşımaz.',
      ].join('\n'),
    });

    render(<PortfolioAssistantDrawer open onClose={vi.fn()} />);

    const input = screen.getByLabelText('Portföy asistanına soru sor');
    fireEvent.change(input, { target: { value: 'Portföyümü özetle' } });
    fireEvent.click(screen.getByRole('button', { name: 'Gönder' }));

    expect(
      await screen.findByRole('heading', { name: 'Portföy Değerlendirmesi' }),
    ).toBeInTheDocument();
    expect(screen.getByText('THYAO.IS').tagName).toBe('STRONG');
    expect(screen.getByText('+%3,58')).toHaveClass('assistant-num-pos');
    expect(screen.getByText('-%0,75')).toHaveClass('assistant-num-neg');
    expect(screen.getByRole('note')).toHaveClass('assistant-disclaimer');
  });
});

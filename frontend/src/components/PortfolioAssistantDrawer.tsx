import React, { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { AIAskResponse } from '../types/api';

export interface PortfolioAssistantDrawerProps {
  open: boolean;
  onClose: () => void;
}

interface AssistantTurn {
  id: number;
  question: string;
  response: AIAskResponse;
}

const QUICK_QUESTIONS: readonly string[] = [
  'Portföyümdeki BIST hisselerinin son KAP haberleri ne?',
  'TRY faiz kasası mı, enflasyona karşı altın/fon mu avantajlı?',
  'Seninle YZ portföyüm arasındaki fark nereden geliyor?',
  'Portföyümdeki en iyi ve en zayıf pozisyon hangisi?',
];

export const PortfolioAssistantDrawer: React.FC<PortfolioAssistantDrawerProps> = ({
  open,
  onClose,
}) => {
  const [question, setQuestion] = useState('');
  const [turns, setTurns] = useState<AssistantTurn[]>([]);
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const turnSeqRef = useRef(0);

  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;
    messagesEndRef.current?.scrollIntoView?.({ behavior: 'smooth' });
  }, [open, turns, pendingQuestion]);

  const sendQuestion = useCallback(
    async (rawQuestion: string) => {
      const clean = rawQuestion.trim();
      if (clean.length < 3 || busy) return;

      setBusy(true);
      setError(null);
      setPendingQuestion(clean);
      setQuestion('');

      try {
        const res = await apiClient.askAssistant(clean);
        turnSeqRef.current += 1;
        setTurns((prev) => [
          ...prev,
          {
            id: turnSeqRef.current,
            question: clean,
            response: res,
          },
        ]);
      } catch (err: unknown) {
        if (err instanceof ApiError) {
          if (err.status === 429) {
            setError(
              err.message ||
                'Çok fazla soru gönderildi (dakikada en fazla 12 soru). Lütfen kısa süre bekleyin.',
            );
          } else {
            setError(err.message || 'Asistan yanıt veremedi. Lütfen tekrar deneyin.');
          }
        } else {
          setError('Asistan yanıt veremedi. Lütfen tekrar deneyin.');
        }
      } finally {
        setPendingQuestion(null);
        setBusy(false);
      }
    },
    [busy],
  );

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void sendQuestion(question);
  };

  if (!open) return null;

  const canSubmit = !busy && question.trim().length >= 3;

  return (
    <div
      className="assistant-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="assistant-drawer-title"
      data-testid="portfolio-assistant-drawer"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <aside className="assistant-drawer">
        <div className="asset-detail-handle" aria-hidden="true" />

        <header className="asset-detail-head">
          <div className="asset-detail-title-col">
            <div className="asset-detail-symbol-row">
              <h2 id="assistant-drawer-title" className="asset-detail-symbol">
                ✨ Portföy &amp; Piyasa Asistanı
              </h2>
              <span className="pill pill-neutral">Salt-Okunur</span>
            </div>
            <div className="asset-detail-name">
              Portföyün, KAP bildirimleri, makro veriler ve YZ düellosu hakkında sor
            </div>
          </div>

          <button
            type="button"
            className="asset-detail-close"
            onClick={onClose}
            aria-label="Asistanı kapat"
          >
            ✕
          </button>
        </header>

        <div className="assistant-quick-chips" aria-label="Hazır sorular">
          {QUICK_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              className="assistant-chip"
              disabled={busy}
              onClick={() => void sendQuestion(q)}
            >
              {q}
            </button>
          ))}
        </div>

        <div className="assistant-messages" aria-live="polite" aria-busy={busy}>
          {turns.length === 0 && !pendingQuestion && (
            <div className="assistant-empty">
              Yukarıdaki hazır sorulardan birini seçebilir veya aşağıya kendi sorunu yazabilirsin.
              Asistan yalnızca analiz üretir, otomatik işlem yapmaz.
            </div>
          )}

          {turns.map((turn) => {
            const { response } = turn;
            const paragraphs = response.answer_tr
              .split(/\n+/)
              .map((line) => line.trim())
              .filter(Boolean);
            const engineLabel =
              response.engine_mode === 'LLM' && response.model_name
                ? `LLM · ${response.model_name}`
                : 'Yerleşik Analiz';
            const ctx = response.context_summary;

            return (
              <div key={turn.id} className="assistant-turn">
                <div className="assistant-msg assistant-msg-user">{turn.question}</div>
                <div className="assistant-msg assistant-msg-bot">
                  <div className="assistant-answer-body">
                    {paragraphs.length > 0 ? (
                      paragraphs.map((p, idx) => <p key={idx}>{p}</p>)
                    ) : (
                      <p>{response.answer_tr}</p>
                    )}
                  </div>
                  <div className="assistant-meta mono">
                    <span className="assistant-meta-pill">{engineLabel}</span>
                    <span className="assistant-meta-pill">{response.latency_ms} ms</span>
                    {ctx && (
                      <>
                        <span className="assistant-meta-pill">
                          {ctx.positions_count} pozisyon
                        </span>
                        <span className="assistant-meta-pill">{ctx.kap_count} KAP</span>
                        {typeof ctx.tufe_yoy_pct === 'number' &&
                          Number.isFinite(ctx.tufe_yoy_pct) && (
                            <span className="assistant-meta-pill">
                              TÜFE %{ctx.tufe_yoy_pct.toFixed(1)}
                            </span>
                          )}
                      </>
                    )}
                  </div>
                </div>
              </div>
            );
          })}

          {pendingQuestion && (
            <div className="assistant-turn">
              <div className="assistant-msg assistant-msg-user">{pendingQuestion}</div>
              <div className="assistant-msg assistant-msg-bot assistant-msg-loading">
                Portföy ve piyasa verileri analiz ediliyor...
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {error && (
          <div className="assistant-error" role="alert">
            {error}
          </div>
        )}

        <form className="assistant-form" onSubmit={handleSubmit}>
          <input
            type="text"
            className="assistant-input"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            maxLength={500}
            placeholder="Portföy veya piyasa hakkında soru sor..."
            aria-label="Portföy asistanına soru sor"
            disabled={busy}
          />
          <button type="submit" className="btn btn-ai assistant-submit" disabled={!canSubmit}>
            {busy ? '...' : 'Gönder'}
          </button>
        </form>
      </aside>
    </div>
  );
};

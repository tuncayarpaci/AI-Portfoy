import React, { useCallback, useEffect, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { CalendarScope, EconomicCalendarEvent } from '../types/api';

const SCOPE_TABS: Array<{ id: CalendarScope; label: string }> = [
  { id: 'all', label: 'Tümü' },
  { id: 'TR', label: '🇹🇷 TR' },
  { id: 'US', label: '🇺🇸 ABD' },
];

function formatShortDate(isoDate: string): string {
  const parts = isoDate.split('-');
  if (parts.length !== 3) return isoDate;
  return `${parts[2]}.${parts[1]}`;
}

export const EconomicCalendarCard: React.FC = () => {
  const [scope, setScope] = useState<CalendarScope>('all');
  const [events, setEvents] = useState<EconomicCalendarEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryToken, setRetryToken] = useState(0);

  const reload = useCallback(() => {
    setRetryToken((t) => t + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    apiClient
      .getEconomicCalendar(scope)
      .then((res) => {
        if (!cancelled) {
          setEvents(Array.isArray(res?.events) ? res.events : []);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          const msg =
            err instanceof ApiError
              ? err.message
              : 'Ekonomik takvim verileri yüklenemedi.';
          setError(msg);
          setEvents([]);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [scope, retryToken]);

  return (
    <section
      className="panel-card calendar-card"
      aria-label="Kritik Ekonomik Takvim"
      data-testid="economic-calendar-card"
    >
      <div className="panel-header calendar-card-head">
        <div>
          <h2 className="panel-title">📅 Kritik Ekonomik Takvim · 3★</h2>
          <div className="calendar-card-sub">
            BIST, TL faiz, Altın ve ABD piyasalarını etkileyen yüksek önemde makro veriler
          </div>
        </div>

        <div className="filter-chips calendar-scope-chips" role="group" aria-label="Takvim kapsamı">
          {SCOPE_TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              className={`chip ${scope === tab.id ? 'active' : ''}`}
              aria-pressed={scope === tab.id}
              onClick={() => setScope(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="calendar-state" data-testid="calendar-loading">
          Takvim verileri yükleniyor...
        </div>
      ) : error ? (
        <div className="calendar-error" role="alert">
          <span>{error}</span>
          <button type="button" className="btn" onClick={reload}>
            Tekrar Dene
          </button>
        </div>
      ) : events.length === 0 ? (
        <div className="calendar-state">
          Seçili kapsamda yaklaşan kritik ekonomik veri bulunamadı.
        </div>
      ) : (
        <ul className="calendar-list">
          {events.slice(0, 8).map((ev) => {
            const isTr = ev.country === 'TR';
            const isReleased = ev.status === 'RELEASED';
            return (
              <li
                key={ev.id}
                className={`calendar-row ${isReleased ? 'is-released' : ''}`}
                data-testid={`calendar-row-${ev.id}`}
              >
                <div className="calendar-row-top">
                  <div className="calendar-row-when mono">
                    <span className="calendar-date">{formatShortDate(ev.date)}</span>
                    <span className="calendar-time">{ev.time_tr}</span>
                    <span className={`pill ${isTr ? 'pill-amber' : 'pill-sky'}`}>
                      {isTr ? '🇹🇷 TR' : '🇺🇸 ABD'}
                    </span>
                    <span
                      className={`pill ${isReleased ? 'pill-live' : 'pill-neutral'}`}
                    >
                      {isReleased ? 'Açıklandı' : 'Yaklaşan'}
                    </span>
                  </div>
                  <span className="calendar-stars" aria-label={`${ev.importance} yıldız önem`}>
                    {'★'.repeat(Math.max(1, Math.min(3, ev.importance || 3)))}
                  </span>
                </div>

                <div className="calendar-row-title">{ev.title_tr}</div>

                <div className="calendar-row-values mono">
                  <div className="calendar-val-cell">
                    <span className="calendar-val-label">Açıklanan</span>
                    <strong className={ev.actual ? 'pos' : ''}>{ev.actual ?? '—'}</strong>
                  </div>
                  <div className="calendar-val-cell">
                    <span className="calendar-val-label">Beklenen</span>
                    <strong>{ev.forecast ?? '—'}</strong>
                  </div>
                  <div className="calendar-val-cell">
                    <span className="calendar-val-label">Önceki</span>
                    <strong>{ev.previous ?? '—'}</strong>
                  </div>
                </div>

                {ev.impact_hint_tr && (
                  <p className="calendar-row-hint">{ev.impact_hint_tr}</p>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
};

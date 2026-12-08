import { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient } from '../api/client';
import type { MarketTick } from '../types/api';

export type StreamStatus = 'live' | 'reconnecting' | 'offline';

export interface UseMarketStreamResult {
  tick: MarketTick | null;
  status: StreamStatus;
  latencyMs: number | null;
  reconnectCount: number;
}

function buildWsUrl(): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${window.location.host}/ws/market`;
}

export interface UseMarketStreamOptions {
  enabled?: boolean;
}

export function useMarketStream(options?: UseMarketStreamOptions): UseMarketStreamResult {
  const enabled = options?.enabled ?? true;
  const [tick, setTick] = useState<MarketTick | null>(null);
  const [status, setStatus] = useState<StreamStatus>('reconnecting');
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [reconnectCount, setReconnectCount] = useState(0);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const fallbackTimerRef = useRef<number | null>(null);
  const attemptRef = useRef(0);
  const unmountedRef = useRef(false);
  const pausedByVisibilityRef = useRef(false);

  const fetchFallback = useCallback(async () => {
    try {
      const snap = await apiClient.getMarketSnapshot();
      if (!unmountedRef.current && snap) {
        setTick(snap);
        setLatencyMs(snap.ws_latency_ms ?? null);
      }
    } catch {
      // REST yedeği de erişilemiyorsa mevcut ekran verisini koru
    }
  }, []);

  useEffect(() => {
    if (!enabled) {
      return;
    }

    unmountedRef.current = false;

    const clearTimers = () => {
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      if (fallbackTimerRef.current !== null) {
        window.clearInterval(fallbackTimerRef.current);
        fallbackTimerRef.current = null;
      }
    };

    const startFallbackPolling = () => {
      if (fallbackTimerRef.current !== null) return;
      void fetchFallback();
      fallbackTimerRef.current = window.setInterval(() => {
        void fetchFallback();
      }, 3000);
    };

    const stopFallbackPolling = () => {
      if (fallbackTimerRef.current !== null) {
        window.clearInterval(fallbackTimerRef.current);
        fallbackTimerRef.current = null;
      }
    };

    const closeSocketQuietly = () => {
      if (wsRef.current) {
        wsRef.current.onopen = null;
        wsRef.current.onclose = null;
        wsRef.current.onerror = null;
        wsRef.current.onmessage = null;
        wsRef.current.close();
        wsRef.current = null;
      }
    };

    const connect = () => {
      if (unmountedRef.current || pausedByVisibilityRef.current) return;
      try {
        const ws = new WebSocket(buildWsUrl());
        wsRef.current = ws;

        ws.onopen = () => {
          if (unmountedRef.current || pausedByVisibilityRef.current) return;
          attemptRef.current = 0;
          setStatus('live');
          stopFallbackPolling();
        };

        ws.onmessage = (event) => {
          if (unmountedRef.current || pausedByVisibilityRef.current) return;
          try {
            const data = JSON.parse(event.data) as MarketTick;
            if (data && data.type === 'market_tick') {
              setTick(data);
              setLatencyMs(
                typeof data.ws_latency_ms === 'number'
                  ? data.ws_latency_ms
                  : Math.max(0, Date.now() - data.ts_ms),
              );
              setStatus('live');
            }
          } catch {
            // Geçersiz JSON mesajını yoksay
          }
        };

        ws.onerror = () => {
          if (!unmountedRef.current && !pausedByVisibilityRef.current) {
            setStatus(attemptRef.current >= 3 ? 'offline' : 'reconnecting');
          }
        };

        ws.onclose = () => {
          if (unmountedRef.current || pausedByVisibilityRef.current) return;
          attemptRef.current += 1;
          setReconnectCount((c) => c + 1);
          setStatus(attemptRef.current >= 3 ? 'offline' : 'reconnecting');
          startFallbackPolling();

          const delayMs = Math.min(1000 * Math.pow(2, attemptRef.current - 1), 15000);
          reconnectTimerRef.current = window.setTimeout(connect, delayMs);
        };
      } catch {
        setStatus('offline');
        startFallbackPolling();
      }
    };

    const handleVisibilityChange = () => {
      if (unmountedRef.current) return;
      if (document.visibilityState === 'hidden') {
        pausedByVisibilityRef.current = true;
        clearTimers();
        closeSocketQuietly();
      } else if (document.visibilityState === 'visible' && pausedByVisibilityRef.current) {
        pausedByVisibilityRef.current = false;
        attemptRef.current = 0;
        setStatus('reconnecting');
        void fetchFallback();
        connect();
      }
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);

    // İlk açılışta hızlı gösterim için REST yedeğini çek + WS aç
    if (document.visibilityState !== 'hidden') {
      pausedByVisibilityRef.current = false;
      void fetchFallback();
      connect();
    } else {
      pausedByVisibilityRef.current = true;
    }

    return () => {
      unmountedRef.current = true;
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      clearTimers();
      closeSocketQuietly();
    };
  }, [enabled, fetchFallback]);

  return { tick, status, latencyMs, reconnectCount };
}

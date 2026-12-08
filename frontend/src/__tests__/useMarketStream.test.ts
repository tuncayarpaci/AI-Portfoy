import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../api/client';
import { useMarketStream } from '../hooks/useMarketStream';

class MockWebSocket {
  static instances: MockWebSocket[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: (() => void) | null = null;
  url: string;

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
  }

  close() {
    this.onclose?.();
  }
}

describe('useMarketStream', () => {
  const OriginalWS = globalThis.WebSocket;

  beforeEach(() => {
    MockWebSocket.instances = [];
    vi.spyOn(apiClient, 'getMarketSnapshot').mockRejectedValue(new Error('offline'));
    globalThis.WebSocket = MockWebSocket as unknown as typeof WebSocket;
  });

  afterEach(() => {
    globalThis.WebSocket = OriginalWS;
    vi.restoreAllMocks();
  });

  it('receives market_tick via WebSocket and transitions to reconnecting on close', () => {
    const { result } = renderHook(() => useMarketStream());
    const ws = MockWebSocket.instances[0];
    expect(ws).toBeDefined();

    act(() => {
      ws.onopen?.();
    });
    expect(result.current.status).toBe('live');

    act(() => {
      ws.onmessage?.({
        data: JSON.stringify({
          type: 'market_tick',
          ts_ms: Date.now(),
          ws_latency_ms: 12,
          binance_connected: true,
          usd_try: 35.6,
          gold: { ons_usd: 2940, gram_try: 3365, gram_usd: 94.5, change_24h_pct: 0.5 },
          window: { start_ms: 0, end_ms: 900000, tau_sec: 120 },
          options: {},
        }),
      });
    });

    expect(result.current.tick?.usd_try).toBe(35.6);
    expect(result.current.latencyMs).toBe(12);

    act(() => {
      ws.onclose?.();
    });
    expect(result.current.status).toBe('reconnecting');
    expect(result.current.reconnectCount).toBe(1);
  });

  it('closes WebSocket cleanly when page becomes hidden and reconnects when visible', () => {
    const { result } = renderHook(() => useMarketStream());
    const firstWs = MockWebSocket.instances[0];
    expect(firstWs).toBeDefined();

    const closeSpy = vi.spyOn(firstWs, 'close');

    act(() => {
      firstWs.onopen?.();
    });
    expect(result.current.status).toBe('live');

    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      value: 'hidden',
    });
    act(() => {
      document.dispatchEvent(new Event('visibilitychange'));
    });
    expect(closeSpy).toHaveBeenCalledTimes(1);

    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      value: 'visible',
    });
    act(() => {
      document.dispatchEvent(new Event('visibilitychange'));
    });

    expect(MockWebSocket.instances.length).toBe(2);
    act(() => {
      MockWebSocket.instances[1].onopen?.();
    });
    expect(result.current.status).toBe('live');
  });
});

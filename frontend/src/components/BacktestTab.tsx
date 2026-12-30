import './tools.css';
import React, { useCallback, useEffect, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { BacktestRunResponse, BacktestRunSummary } from '../types/api';
import { formatPct, formatSignedNumber, formatUsd } from '../utils/format';
import { EquityCurveChart } from './EquityCurveChart';

interface BacktestTabProps {
  onSuccess: (message: string) => void;
  onError: (message: string) => void;
}

export const BacktestTab: React.FC<BacktestTabProps> = ({ onSuccess, onError }) => {
  const [symbol, setSymbol] = useState('BTCUSDT');
  const [days, setDays] = useState('14');
  const [initialBalance, setInitialBalance] = useState('1000');
  const [minEdgeBps, setMinEdgeBps] = useState('250'); // 250 bps = 2.5%
  const [kellyMultiplier, setKellyMultiplier] = useState('0.25');

  const [running, setRunning] = useState(false);
  const [activeRun, setActiveRun] = useState<BacktestRunResponse | null>(null);
  const [history, setHistory] = useState<BacktestRunSummary[]>([]);

  const [historyFailed, setHistoryFailed] = useState(false);
  const loadHistory = useCallback(async () => {
    try {
      const list = await apiClient.getBacktestRuns();
      setHistory(list);
      setHistoryFailed(false);
    } catch {
      setHistoryFailed(true);
    }
  }, []);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunning(true);
    try {
      const res = await apiClient.runBacktest({
        symbol,
        interval: '1m',
        days: Number(days),
        initial_balance_usd: Number(initialBalance),
        min_edge_bps: Number(minEdgeBps),
        kelly_fraction: Number(kellyMultiplier),
      });
      setActiveRun(res);
      onSuccess(
        `Test tamamlandı (${res.symbol}, ${res.days}G • Sharpe ${res.out_of_sample.sharpe.toFixed(2)})`,
      );
      await loadHistory();
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Test çalıştırılamadı');
    } finally {
      setRunning(false);
    }
  };

  const handleSelectHistory = async (runId: number) => {
    try {
      const detail = await apiClient.getBacktestRunDetail(runId);
      setActiveRun(detail);
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Test sonucu yüklenemedi');
    }
  };

  return (
    <section role="tabpanel" id="panel-backtest" aria-label="Strateji testi">
      <div className="panel-card">
        <div className="panel-header">
          <h2 className="panel-title">Strateji testi</h2>
          <p>İlk %70 hazırlık, son %30 test dönemi.</p>
        </div>

        <form onSubmit={handleRun}>
          <div className="bt-controls">
            <div className="field">
              <label htmlFor="btSymbol">Varlık</label>
              <select
                id="btSymbol"
                value={symbol}
                onChange={(e) => setSymbol(e.target.value)}
              >
                <option value="BTCUSDT">BTC/USDT · 15 dk</option>
                <option value="ETHUSDT">ETH/USDT · 15 dk</option>
                <option value="SOLUSDT">SOL/USDT · 15 dk</option>
                <option value="XRPUSDT">XRP/USDT · 15 dk</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="btDays">Süre (3–30 gün)</label>
              <input
                id="btDays"
                type="number"
                min={3}
                max={30}
                value={days}
                required
                onChange={(e) => setDays(e.target.value)}
              />
            </div>

            <div className="field">
              <label htmlFor="btBal">Başlangıç tutarı (USD)</label>
              <input
                id="btBal"
                type="number"
                min={50}
                step={50}
                value={initialBalance}
                required
                onChange={(e) => setInitialBalance(e.target.value)}
              />
            </div>

            <button type="submit" className="btn tool-primary" disabled={running}>
              {running ? 'Hesaplanıyor...' : 'Testi çalıştır'}
            </button>
          </div>
          <details className="tool-fold">
            <summary>Gelişmiş ayarlar</summary>
            <div className="bt-advanced">
              <div className="field">
                <label htmlFor="btEdge">Asgari fark (baz puan)</label>
                <input
                  id="btEdge"
                  type="number"
                  min={0}
                  max={3000}
                  step={25}
                  value={minEdgeBps}
                  required
                  onChange={(e) => setMinEdgeBps(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="btKelly">Kelly oranı</label>
                <input
                  id="btKelly"
                  type="number"
                  min={0.05}
                  max={1}
                  step={0.05}
                  value={kellyMultiplier}
                  required
                  onChange={(e) => setKellyMultiplier(e.target.value)}
                />
              </div>
            </div>
          </details>
        </form>

        {activeRun && (
          <>
            <div style={{ marginBottom: 8, fontSize: 12, color: 'var(--text-secondary)' }} className="mono">
              Sonuç: <strong>{activeRun.symbol}</strong> • {activeRun.days} gün ({activeRun.candles_used.toLocaleString('en-US')} mum)
            </div>

            {/* Out-of-Sample vs In-Sample KPI'ları */}
            <div className="bt-kpis">
              <div className="bt-kpi">
                <div className="kpi-label">Net getiri</div>
                <div
                  className={`kpi-value ${activeRun.out_of_sample.net_pnl_usd >= 0 ? 'pos' : 'neg'}`}
                  style={{ fontSize: 21 }}
                >
                  {formatUsd(activeRun.out_of_sample.net_pnl_usd, { signed: true })}
                </div>
                <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
                  Test {formatPct(activeRun.out_of_sample.net_return_pct, { signed: true })} • Hazırlık{' '}
                  {formatPct(activeRun.in_sample.net_return_pct, { signed: true })}
                </div>
              </div>

              <div className="bt-kpi">
                <div className="kpi-label">Başarı oranı</div>
                <div className="kpi-value" style={{ fontSize: 21 }}>
                  {formatPct(activeRun.out_of_sample.win_rate_pct, { decimals: 1 })}
                </div>
                <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
                  Test {activeRun.out_of_sample.trades} işlem • Hazırlık{' '}
                  {formatPct(activeRun.in_sample.win_rate_pct, { decimals: 1 })} ({activeRun.in_sample.trades})
                </div>
              </div>

              <div className="bt-kpi">
                <div className="kpi-label">Sharpe oranı</div>
                <div className="kpi-value" style={{ fontSize: 21 }}>
                  {formatSignedNumber(activeRun.out_of_sample.sharpe, 2)}
                </div>
                <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
                  Hazırlık {formatSignedNumber(activeRun.in_sample.sharpe, 2)}
                </div>
              </div>

              <div className="bt-kpi">
                <div className="kpi-label">En büyük düşüş</div>
                <div className="kpi-value neg" style={{ fontSize: 21 }}>
                  {formatPct(-Math.abs(activeRun.out_of_sample.max_drawdown_pct))}
                </div>
                <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
                  Hazırlık {formatPct(-Math.abs(activeRun.in_sample.max_drawdown_pct))}
                </div>
              </div>
            </div>

            <div style={{ marginBottom: 14 }}>
              <EquityCurveChart
                points={activeRun.equity_curve}
                height={240}
                ariaLabel={`${activeRun.symbol} Backtest Portföy Eğrisi`}
              />
            </div>
          </>
        )}

        <details className="tool-fold">
          <summary>Geçmiş testler ({history.length})</summary>
          {historyFailed && <p role="alert">Geçmiş yüklenemedi. <button type="button" className="btn" onClick={loadHistory}>Tekrar dene</button></p>}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Tarih</th>
                <th>Sembol</th>
                <th className="num">Gün</th>
                <th className="num">Başarı</th>
                <th className="num">Net kazanç</th>
                <th className="num">Sharpe</th>
                <th className="num">Düşüş</th>
                <th className="num">İncele</th>
              </tr>
            </thead>
            <tbody>
              {history.length === 0 ? (
                <tr>
                  <td colSpan={8} style={{ textAlign: 'center', color: 'var(--text-secondary)', padding: 16 }}>
                    Henüz kayıtlı test yok.
                  </td>
                </tr>
              ) : (
                history.map((run) => (
                  <tr key={run.id}>
                    <td className="mono">{run.created_at.slice(0, 16).replace('T', ' ')}</td>
                    <td>
                      <strong>{run.symbol}</strong>
                    </td>
                    <td className="num mono">{run.days}G</td>
                    <td className="num mono">{formatPct(run.out_of_sample.win_rate_pct, { decimals: 1 })}</td>
                    <td className={`num mono ${run.out_of_sample.net_pnl_usd >= 0 ? 'pos' : 'neg'}`}>
                      {formatUsd(run.out_of_sample.net_pnl_usd, { signed: true })}
                    </td>
                    <td className="num mono">{formatSignedNumber(run.out_of_sample.sharpe, 2)}</td>
                    <td className="num mono neg">
                      {formatPct(-Math.abs(run.out_of_sample.max_drawdown_pct))}
                    </td>
                    <td className="num">
                      <button
                        type="button"
                        className="mini-btn mini-btn-neutral"
                        onClick={() => void handleSelectHistory(run.id)}
                      >
                        Göster
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        </details>
      </div>
    </section>
  );
};

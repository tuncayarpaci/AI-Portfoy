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
  const [days, setDays] = useState(14);
  const [initialBalance, setInitialBalance] = useState(1000);
  const [minEdgeBps, setMinEdgeBps] = useState(250); // 250 bps = 2.5%
  const [kellyMultiplier, setKellyMultiplier] = useState(0.25);

  const [running, setRunning] = useState(false);
  const [activeRun, setActiveRun] = useState<BacktestRunResponse | null>(null);
  const [history, setHistory] = useState<BacktestRunSummary[]>([]);

  const loadHistory = useCallback(async () => {
    try {
      const list = await apiClient.getBacktestRuns();
      setHistory(list);
    } catch {
      // Geçmiş yüklenemezse sessiz geç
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
        days,
        initial_balance_usd: initialBalance,
        min_edge_bps: minEdgeBps,
        kelly_fraction: kellyMultiplier,
      });
      setActiveRun(res);
      onSuccess(
        `REA Backtest tamamlandı (${res.symbol}, ${res.days}G • OOS Sharpe ${res.out_of_sample.sharpe.toFixed(2)})`,
      );
      await loadHistory();
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Backtest çalıştırılamadı');
    } finally {
      setRunning(false);
    }
  };

  const handleSelectHistory = async (runId: number) => {
    try {
      const detail = await apiClient.getBacktestRunDetail(runId);
      setActiveRun(detail);
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Backtest detayı yüklenemedi');
    }
  };

  return (
    <section role="tabpanel" id="panel-backtest" aria-label="Walk-Forward Backtest ve Doğrulama">
      <div className="panel-card">
        <div className="panel-header">
          <h2 className="panel-title">Walk-Forward REA Backtest (Binance 1m Kline • Look-Ahead Sıfır)</h2>
          <span className="pill pill-indigo">In-Sample %70 / Out-of-Sample %30</span>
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
                <option value="BTCUSDT">BTC/USDT (15m)</option>
                <option value="ETHUSDT">ETH/USDT (15m)</option>
                <option value="SOLUSDT">SOL/USDT (15m)</option>
                <option value="XRPUSDT">XRP/USDT (15m)</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="btDays">Gün Sayısı (3–30)</label>
              <input
                id="btDays"
                type="number"
                min={3}
                max={30}
                value={days}
                onChange={(e) => setDays(Math.max(3, Math.min(30, Number(e.target.value) || 7)))}
              />
            </div>

            <div className="field">
              <label htmlFor="btBal">Başlangıç Bakiye ($)</label>
              <input
                id="btBal"
                type="number"
                min={50}
                step={50}
                value={initialBalance}
                onChange={(e) => setInitialBalance(Math.max(50, Number(e.target.value) || 1000))}
              />
            </div>

            <div className="field">
              <label htmlFor="btEdge">Min Edge (bps) / Kelly</label>
              <div style={{ display: 'flex', gap: 6 }}>
                <input
                  id="btEdge"
                  type="number"
                  min={0}
                  max={3000}
                  step={25}
                  value={minEdgeBps}
                  aria-label="Min Edge bps"
                  onChange={(e) => setMinEdgeBps(Math.max(0, Number(e.target.value) || 0))}
                />
                <input
                  id="btKelly"
                  type="number"
                  min={0.05}
                  max={1}
                  step={0.05}
                  value={kellyMultiplier}
                  aria-label="Kelly oranı"
                  onChange={(e) =>
                    setKellyMultiplier(Math.max(0.05, Math.min(1, Number(e.target.value) || 0.25)))
                  }
                />
              </div>
            </div>

            <button type="submit" className="btn btn-indigo" disabled={running}>
              {running ? 'Hesaplanıyor...' : 'Simülasyonu Çalıştır'}
            </button>
          </div>
        </form>

        {activeRun && (
          <>
            <div style={{ marginBottom: 8, fontSize: 12, color: 'var(--text-secondary)' }} className="mono">
              Sonuç: <strong>{activeRun.symbol}</strong> • {activeRun.days} gün ({activeRun.candles_used.toLocaleString('en-US')} mum)
            </div>

            {/* Out-of-Sample vs In-Sample KPI'ları */}
            <div className="bt-kpis">
              <div className="bt-kpi">
                <div className="kpi-label">OOS Net PnL / Getiri</div>
                <div
                  className={`kpi-value ${activeRun.out_of_sample.net_pnl_usd >= 0 ? 'pos' : 'neg'}`}
                  style={{ fontSize: 21 }}
                >
                  {formatUsd(activeRun.out_of_sample.net_pnl_usd, { signed: true })}
                </div>
                <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
                  OOS: {formatPct(activeRun.out_of_sample.net_return_pct, { signed: true })} • IS:{' '}
                  {formatPct(activeRun.in_sample.net_return_pct, { signed: true })}
                </div>
              </div>

              <div className="bt-kpi">
                <div className="kpi-label">OOS Win Rate (vs IS)</div>
                <div className="kpi-value" style={{ fontSize: 21 }}>
                  {formatPct(activeRun.out_of_sample.win_rate_pct, { decimals: 1 })}
                </div>
                <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
                  OOS: {activeRun.out_of_sample.trades} işlem • IS:{' '}
                  {formatPct(activeRun.in_sample.win_rate_pct, { decimals: 1 })} ({activeRun.in_sample.trades})
                </div>
              </div>

              <div className="bt-kpi">
                <div className="kpi-label">OOS Sharpe (vs IS)</div>
                <div className="kpi-value" style={{ fontSize: 21 }}>
                  {formatSignedNumber(activeRun.out_of_sample.sharpe, 2)}
                </div>
                <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
                  IS Sharpe: {formatSignedNumber(activeRun.in_sample.sharpe, 2)}
                </div>
              </div>

              <div className="bt-kpi">
                <div className="kpi-label">OOS Maks. Düşüş (DD)</div>
                <div className="kpi-value neg" style={{ fontSize: 21 }}>
                  {formatPct(-Math.abs(activeRun.out_of_sample.max_drawdown_pct))}
                </div>
                <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
                  IS DD: {formatPct(-Math.abs(activeRun.in_sample.max_drawdown_pct))}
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

        {/* Geçmiş Koşular */}
        <div className="panel-header" style={{ marginTop: 8 }}>
          <h3 style={{ margin: 0, fontSize: 14, fontWeight: 700 }}>Geçmiş Backtest Koşuları</h3>
          <span className="pill pill-neutral mono">{history.length} kayıt</span>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Tarih</th>
                <th>Sembol</th>
                <th className="num">Gün</th>
                <th className="num">OOS Win %</th>
                <th className="num">OOS Net PnL</th>
                <th className="num">OOS Sharpe</th>
                <th className="num">OOS DD</th>
                <th className="num">İncele</th>
              </tr>
            </thead>
            <tbody>
              {history.length === 0 ? (
                <tr>
                  <td colSpan={8} style={{ textAlign: 'center', color: 'var(--text-secondary)', padding: 16 }}>
                    Henüz kayıtlı backtest koşusu yok. Yukarıdaki formdan ilk simülasyonu başlatabilirsiniz.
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
      </div>
    </section>
  );
};

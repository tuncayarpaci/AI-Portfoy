import './tools.css';
import React, { useCallback, useEffect, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { InterestAccountsResponse } from '../types/api';
import { formatTry, formatUsd } from '../utils/format';

interface InterestVaultTabProps {
  cashUsd: number;
  onSuccess: (message: string) => void;
  onError: (message: string) => void;
}

export const InterestVaultTab: React.FC<InterestVaultTabProps> = ({
  cashUsd,
  onSuccess,
  onError,
}) => {
  const [data, setData] = useState<InterestAccountsResponse | null>(null);
  const [selectedCurrency, setSelectedCurrency] = useState<'USD' | 'TRY'>('USD');
  const [amountInput, setAmountInput] = useState<string>('100');
  const [rateDrafts, setRateDrafts] = useState<{ USD: string; TRY: string }>({
    USD: '4.75',
    TRY: '46.50',
  });
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);

  const loadAccounts = useCallback(async () => {
    try {
      const res = await apiClient.getInterestAccounts();
      setData(res);
      setFailed(false);
      const usdAcc = res.accounts.find((a) => a.currency === 'USD');
      const tryAcc = res.accounts.find((a) => a.currency === 'TRY');
      setRateDrafts({
        USD: usdAcc ? String(usdAcc.annual_rate_pct) : '4.75',
        TRY: tryAcc ? String(tryAcc.annual_rate_pct) : '46.50',
      });
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  const usdAcc = data?.accounts.find((a) => a.currency === 'USD');
  const tryAcc = data?.accounts.find((a) => a.currency === 'TRY');
  const accruals = data?.recent_ledger ?? [];

  const handleSaveRate = async (currency: 'USD' | 'TRY') => {
    const rate = Number(rateDrafts[currency]);
    if (!rateDrafts[currency].trim() || !Number.isFinite(rate) || rate < 0 || rate > 200) {
      onError('Faiz oranı 0 ile 200 arasında olmalıdır.');
      return;
    }
    setBusy(true);
    try {
      await apiClient.updateInterestRate(currency, rate);
      onSuccess(`${currency} yıllık faiz oranı %${rate.toFixed(2)} olarak güncellendi`);
      await loadAccounts();
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Faiz oranı güncellenemedi');
    } finally {
      setBusy(false);
    }
  };

  const handleDeposit = async () => {
    const amountUsd = Number(amountInput);
    if (!Number.isFinite(amountUsd) || amountUsd <= 0) {
      onError('Geçerli bir pozitif USD tutarı girin.');
      return;
    }
    setBusy(true);
    try {
      await apiClient.depositInterest(selectedCurrency, amountUsd);
      onSuccess(`${selectedCurrency} kasasına ${formatUsd(amountUsd)} yatırıldı`);
      await loadAccounts();
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Kasaya aktarım başarısız');
    } finally {
      setBusy(false);
    }
  };

  const handleWithdraw = async (withdrawAll = false) => {
    const amountLocal = Number(amountInput);
    if (!withdrawAll && (!Number.isFinite(amountLocal) || amountLocal <= 0)) {
      onError('Çekilecek yerel tutarı girin.');
      return;
    }
    setBusy(true);
    try {
      await apiClient.withdrawInterest(selectedCurrency, amountLocal, withdrawAll);
      onSuccess(
        withdrawAll
          ? `${selectedCurrency} kasasındaki tüm bakiye nakde çekildi`
          : `${selectedCurrency} kasasından çekim tamamlandı`,
      );
      await loadAccounts();
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Kasadan çekim başarısız');
    } finally {
      setBusy(false);
    }
  };

  const handleAccrue = async (days: number) => {
    setBusy(true);
    try {
      const res = await apiClient.accrueInterest(days);
      onSuccess(
        `+${res.days_accrued} gün bileşik faiz tahakkuk etti (Toplam: ${formatUsd(res.accrued_total_usd)})`,
      );
      await loadAccounts();
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Faiz tahakkuku başarısız');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section role="tabpanel" id="panel-vault" aria-label="USD ve TL Faiz Kasası">
      <h2 className="tool-heading">Faiz kasası</h2>
      {failed && <p role="alert">Bakiyeler alınamadı. <button className="btn" onClick={loadAccounts}>Tekrar dene</button></p>}
      {!data && !failed && <p role="status">Bakiyeler yükleniyor…</p>}
      {data && <div className="vault-grid">
        {/* USD Kasa */}
        <article className="vault-card">
          <div className="kpi-head">
            <span className="kpi-label">Dolar kasası</span>
            <span className="pill pill-indigo mono">%{usdAcc?.annual_rate_pct.toFixed(2) ?? '4.75'} Yıllık</span>
          </div>
          <div className="kpi-value">{formatUsd(usdAcc?.total_local ?? 0)}</div>
          <div className="kpi-sub mono">
            <span>Anapara: {formatUsd(usdAcc?.principal_local ?? 0)}</span>
            <span>
              Biriken: <strong className="pos">+{formatUsd(usdAcc?.accrued_interest_local ?? 0)}</strong>
            </span>
          </div>
          <div className="kpi-sub mono">
            <span>
              Tahmini günlük kazanç <strong className="pos">+{formatUsd(usdAcc?.daily_yield_local ?? 0)}</strong>
            </span>
          </div>
          <details className="tool-fold">
            <summary>Yıllık oranı değiştir</summary>
          <div className="vault-row">
            <input
              type="number"
              step="0.25"
              aria-label="USD Yıllık Faiz Oranı"
              value={rateDrafts.USD}
              onChange={(e) => setRateDrafts((p) => ({ ...p, USD: e.target.value }))}
              style={{
                width: 90,
                minHeight: 36,
                padding: '0 8px',
                borderRadius: 8,
                border: '1px solid var(--border)',
                background: 'var(--bg-canvas)',
                color: 'var(--text-primary)',
                fontFamily: 'var(--font-mono)',
                fontSize: 13,
              }}
            />
            <button
              type="button"
              className="btn"
              style={{ minHeight: 36, fontSize: 12 }}
              disabled={busy}
              onClick={() => void handleSaveRate('USD')}
            >
              Kaydet (%)
            </button>
          </div>
          </details>
        </article>

        {/* TRY Kasa */}
        <article className="vault-card">
          <div className="kpi-head">
            <span className="kpi-label">TL kasası · PPF</span>
            <span className="pill pill-live mono">%{tryAcc?.annual_rate_pct.toFixed(2) ?? '46.50'} Yıllık</span>
          </div>
          <div className="kpi-value">
            {formatTry(tryAcc?.total_local ?? 0)}{' '}
            <span style={{ fontSize: 14, color: 'var(--text-secondary)' }}>
              ({formatUsd(tryAcc?.total_usd ?? 0)})
            </span>
          </div>
          <div className="kpi-sub mono">
            <span>Anapara: {formatTry(tryAcc?.principal_local ?? 0)}</span>
            <span>
              Biriken: <strong className="pos">+{formatTry(tryAcc?.accrued_interest_local ?? 0)}</strong>
            </span>
          </div>
          <div className="kpi-sub mono">
            <span>
              Tahmini günlük kazanç <strong className="pos">+{formatTry(tryAcc?.daily_yield_local ?? 0)}</strong>
            </span>
          </div>
          <details className="tool-fold">
            <summary>Yıllık oranı değiştir</summary>
          <div className="vault-row">
            <input
              type="number"
              step="0.5"
              aria-label="TRY Yıllık Faiz Oranı"
              value={rateDrafts.TRY}
              onChange={(e) => setRateDrafts((p) => ({ ...p, TRY: e.target.value }))}
              style={{
                width: 90,
                minHeight: 36,
                padding: '0 8px',
                borderRadius: 8,
                border: '1px solid var(--border)',
                background: 'var(--bg-canvas)',
                color: 'var(--text-primary)',
                fontFamily: 'var(--font-mono)',
                fontSize: 13,
              }}
            />
            <button
              type="button"
              className="btn"
              style={{ minHeight: 36, fontSize: 12 }}
              disabled={busy}
              onClick={() => void handleSaveRate('TRY')}
            >
              Kaydet (%)
            </button>
          </div>
          </details>
        </article>

        {/* Hızlı Kasa Transferi + Simülasyon */}
        <article className="vault-card">
          <div className="kpi-head">
            <span className="kpi-label">Para aktar</span>
            <span className="pill pill-neutral mono">Nakit: {formatUsd(cashUsd)}</span>
          </div>
          <div className="form-row">
            <div className="field">
              <label htmlFor="vaultCurrency">Kasa</label>
              <select
                id="vaultCurrency"
                value={selectedCurrency}
                onChange={(e) => setSelectedCurrency(e.target.value as 'USD' | 'TRY')}
              >
                <option value="USD">USD Faiz Kasası</option>
                <option value="TRY">TRY PPF Kasası</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="vaultAmount">Tutar ({selectedCurrency === 'TRY' ? 'Yatır USD / Çek TL' : 'USD'})</label>
              <input
                id="vaultAmount"
                type="number"
                step="any"
                min="0"
                value={amountInput}
                onChange={(e) => setAmountInput(e.target.value)}
              />
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, marginTop: 4, flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn tool-primary"
              style={{ flex: 1 }}
              disabled={busy}
              onClick={() => void handleDeposit()}
            >
              Yatır
            </button>
            <button
              type="button"
              className="btn"
              style={{ flex: 1 }}
              disabled={busy}
              onClick={() => void handleWithdraw(false)}
            >
              Çek
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy}
              onClick={() => void handleWithdraw(true)}
            >
              Tümünü Çek
            </button>
          </div>
          <details className="tool-fold">
            <summary>Faiz simülasyonu</summary>
            <p>Her iki kasa için de faiz hesaplanır.</p>
          <div className="vault-row">
            <button
              type="button"
              className="btn"
              style={{ flex: 1 }}
              disabled={busy}
              onClick={() => void handleAccrue(1)}
            >
              +1 Gün İlerlet
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy}
              onClick={() => void handleAccrue(30)}
            >
              +30 Gün
            </button>
          </div>
          </details>
        </article>
      </div>}

      {data && <details className="tool-fold">
        <summary>Kasa hareketleri ({accruals.length})</summary>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Tarih</th>
                <th>Para Birimi</th>
                <th>İşlem</th>
                <th className="num">Yerel Tutar</th>
                <th className="num">USD Karşılığı</th>
                <th>Tür</th>
              </tr>
            </thead>
            <tbody>
              {accruals.length === 0 ? (
                <tr>
                  <td colSpan={6} style={{ textAlign: 'center', color: 'var(--text-secondary)', padding: 18 }}>
                    Henüz faiz kasası hareketi yok. Kasaya tutar yatırıp "+1 Gün İlerlet" ile simüle edebilirsiniz.
                  </td>
                </tr>
              ) : (
                accruals.map((acc) => (
                  <tr key={acc.id}>
                    <td className="mono">{acc.accrual_date}</td>
                    <td>
                      <span className={`pill ${acc.currency === 'USD' ? 'pill-indigo' : 'pill-live'}`}>
                        {acc.currency}
                      </span>
                    </td>
                    <td>
                      <span className="pill pill-neutral">{acc.entry_type}</span>
                    </td>
                    <td className="num mono pos">
                      {acc.currency === 'TRY' ? formatTry(acc.amount_local) : formatUsd(acc.amount_local)}
                    </td>
                    <td className="num mono pos">{formatUsd(acc.amount_usd)}</td>
                    <td>
                      <span className="pill pill-neutral">
                        {acc.is_simulated ? 'Simülasyon' : acc.note ?? 'Otomatik'}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </details>}
    </section>
  );
};

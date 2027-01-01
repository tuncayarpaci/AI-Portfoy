import './tools.css';
import React, { useCallback, useEffect, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { InterestAccount, InterestAccountsResponse } from '../types/api';
import { formatTry, formatUsd } from '../utils/format';

interface InterestVaultTabProps {
  cashUsd: number;
  onSuccess: (message: string) => void;
  onError: (message: string) => void;
}

type VaultActionMode = 'deposit' | 'withdraw';

function parsePositiveUsd(raw: string): number {
  const normalized = raw.trim().replace(',', '.');
  if (!normalized) return 0;
  const val = Number(normalized);
  return Number.isFinite(val) && val > 0 ? val : 0;
}

function calc30dYield(principal: number, annualRatePct: number): number {
  if (
    !Number.isFinite(principal) ||
    principal <= 0 ||
    !Number.isFinite(annualRatePct) ||
    annualRatePct <= 0
  ) {
    return 0;
  }
  return principal * (Math.pow(1 + annualRatePct / 100 / 365, 30) - 1);
}

function getLedgerEntryMeta(entryType: string): {
  label: string;
  pillCls: string;
  amountCls: string;
  signPrefix: string;
} {
  const norm = (entryType ?? '').toUpperCase();
  if (norm === 'DEPOSIT') {
    return {
      label: 'Kasaya Yatırma',
      pillCls: 'pill-sky',
      amountCls: '',
      signPrefix: '+',
    };
  }
  if (norm === 'WITHDRAW') {
    return {
      label: 'Nakde Çekim',
      pillCls: 'pill-amber',
      amountCls: 'vault-amt-withdraw',
      signPrefix: '-',
    };
  }
  if (norm === 'ACCRUAL') {
    return {
      label: 'Günlük Faiz Kazancı',
      pillCls: 'pill-live',
      amountCls: 'pos',
      signPrefix: '+',
    };
  }
  return {
    label: entryType,
    pillCls: 'pill-neutral',
    amountCls: '',
    signPrefix: '',
  };
}

export const InterestVaultTab: React.FC<InterestVaultTabProps> = ({
  cashUsd,
  onSuccess,
  onError,
}) => {
  const [data, setData] = useState<InterestAccountsResponse | null>(null);
  const [cardModes, setCardModes] = useState<{ USD: VaultActionMode; TRY: VaultActionMode }>({
    USD: 'deposit',
    TRY: 'deposit',
  });
  const [cardAmounts, setCardAmounts] = useState<{ USD: string; TRY: string }>({
    USD: '100',
    TRY: '100',
  });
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

  const usdTryRate = data?.usd_try_rate ?? 0;
  const usdAcc = data?.accounts.find((a) => a.currency === 'USD');
  const tryAcc = data?.accounts.find((a) => a.currency === 'TRY');
  const accruals = data?.recent_ledger ?? [];

  const handleSaveRate = async (currency: 'USD' | 'TRY') => {
    const rate = Number(rateDrafts[currency].trim().replace(',', '.'));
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

  const handleDeposit = async (currency: 'USD' | 'TRY') => {
    const amountUsd = parsePositiveUsd(cardAmounts[currency]);
    if (amountUsd <= 0) {
      onError('Geçerli bir pozitif USD tutarı girin.');
      return;
    }
    setBusy(true);
    try {
      await apiClient.depositInterest(currency, amountUsd);
      const vaultLabel = currency === 'USD' ? 'Dolar' : 'TL';
      onSuccess(`${vaultLabel} kasasına ${formatUsd(amountUsd)} yatırıldı`);
      await loadAccounts();
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'Kasaya aktarım başarısız');
    } finally {
      setBusy(false);
    }
  };

  const handleWithdraw = async (currency: 'USD' | 'TRY', forceWithdrawAll = false) => {
    const acc = currency === 'USD' ? usdAcc : tryAcc;
    if (!acc || acc.total_local <= 0) {
      onError('Bu kasada çekilebilir bakiye bulunmuyor.');
      return;
    }
    const amountUsd = parsePositiveUsd(cardAmounts[currency]);
    if (!forceWithdrawAll && amountUsd <= 0) {
      onError('Çekilecek pozitif USD tutarını girin.');
      return;
    }
    const withdrawAll =
      forceWithdrawAll || (acc.total_usd > 0 && amountUsd >= acc.total_usd - 0.01);

    setBusy(true);
    try {
      await apiClient.withdrawInterest(
        currency,
        null,
        withdrawAll,
        withdrawAll ? null : amountUsd,
      );
      const vaultLabel = currency === 'USD' ? 'Dolar' : 'TL';
      onSuccess(
        withdrawAll
          ? `${vaultLabel} kasasındaki tüm bakiye nakde çekildi`
          : `${vaultLabel} kasasından ${formatUsd(amountUsd)} nakde çekildi`,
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

  const applyPreset = (currency: 'USD' | 'TRY', ratio: number, baseUsd: number) => {
    const safeBase = Math.max(0, baseUsd);
    const computed = Number((safeBase * ratio).toFixed(2));
    setCardAmounts((prev) => ({ ...prev, [currency]: String(computed) }));
  };

  const renderVaultCard = (currency: 'USD' | 'TRY', acc: InterestAccount | undefined) => {
    const isTry = currency === 'TRY';
    const rate = acc?.annual_rate_pct ?? (isTry ? 46.5 : 4.75);
    const totalLocal = acc?.total_local ?? 0;
    const totalUsd = acc?.total_usd ?? 0;
    const principalLocal = acc?.principal_local ?? 0;
    const accruedLocal = acc?.accrued_interest_local ?? 0;
    const dailyLocal = acc?.daily_yield_local ?? 0;
    const est30ExistingLocal = calc30dYield(totalLocal, rate);
    const formatLocal = isTry ? formatTry : formatUsd;

    const mode = cardModes[currency];
    const baseUsd = mode === 'deposit' ? Math.max(0, cashUsd) : Math.max(0, totalUsd);
    const enteredUsd = parsePositiveUsd(cardAmounts[currency]);

    let previewNode: React.ReactNode;
    if (mode === 'deposit') {
      if (enteredUsd > 0) {
        if (isTry && usdTryRate > 0) {
          const enteredTry = enteredUsd * usdTryRate;
          const yield30Try = calc30dYield(enteredTry, rate);
          const yield30Usd = calc30dYield(enteredUsd, rate);
          previewNode = (
            <>
              ≈ <strong className="mono">{formatTry(enteredTry)}</strong> · 30 günde tahmini{' '}
              <strong className="pos mono">+{formatTry(yield30Try)}</strong>{' '}
              <span className="mono">(+{formatUsd(yield30Usd)})</span> getiri
            </>
          );
        } else {
          const yield30Usd = calc30dYield(enteredUsd, rate);
          previewNode = (
            <>
              30 günde tahmini <strong className="pos mono">+{formatUsd(yield30Usd)}</strong> getiri
            </>
          );
        }
      } else if (cashUsd <= 0) {
        previewNode = 'Kullanılabilir nakdin yok. Pozisyon satarak nakit açabilirsin.';
      } else {
        previewNode = 'Yatırmak istediğin USD tutarını gir veya hızlı oran seç.';
      }
    } else if (totalLocal <= 0) {
      previewNode = 'Bu kasada henüz çekilebilir bakiye bulunmuyor.';
    } else if (enteredUsd > 0) {
      const effectiveUsd = totalUsd > 0 ? Math.min(enteredUsd, totalUsd) : enteredUsd;
      if (isTry && usdTryRate > 0) {
        const approxTry = effectiveUsd * usdTryRate;
        previewNode = (
          <>
            Kasadan yaklaşık <strong className="mono">{formatTry(approxTry)}</strong> çekilir → Nakde{' '}
            <strong className="pos mono">+{formatUsd(effectiveUsd)}</strong> geçer
          </>
        );
      } else {
        previewNode = (
          <>
            Kasadan <strong className="mono">{formatUsd(effectiveUsd)}</strong> çekilir → Nakde{' '}
            <strong className="pos mono">+{formatUsd(effectiveUsd)}</strong> komisyonsuz geçer
          </>
        );
      }
    } else {
      previewNode = (
        <>
          Çekilebilir bakiye: <strong className="mono">{formatUsd(totalUsd)}</strong>
        </>
      );
    }

    return (
      <article className="vault-card" data-testid={`vault-card-${currency}`}>
        <div className="kpi-head">
          <span className="kpi-label">{isTry ? 'TL Günlük Faiz' : 'Dolar Günlük Faiz'}</span>
          <span className={`pill ${isTry ? 'pill-live' : 'pill-indigo'} mono`}>
            %{rate.toFixed(2)} Yıllık
          </span>
        </div>

        <div className="kpi-value">
          {formatLocal(totalLocal)}
          {isTry && (
            <>
              {' '}
              <span className="vault-usd-equiv">({formatUsd(totalUsd)})</span>
            </>
          )}
        </div>

        <div className="kpi-sub mono">
          <span>Anapara: {formatLocal(principalLocal)}</span>
          <span>
            Biriken faiz: <strong className="pos">+{formatLocal(accruedLocal)}</strong>
          </span>
        </div>

        <div className="kpi-sub mono">
          <span>
            Günlük tahmini: <strong className="pos">+{formatLocal(dailyLocal)}</strong>
          </span>
          <span>
            30 günlük tahmini: <strong className="pos">+{formatLocal(est30ExistingLocal)}</strong>
          </span>
        </div>

        <div className="vault-action-box">
          <div
            className="vault-mode-tabs"
            role="tablist"
            aria-label={`${isTry ? 'TL' : 'Dolar'} kasa işlemi`}
          >
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'deposit'}
              className={`vault-mode-tab ${mode === 'deposit' ? 'active' : ''}`}
              onClick={() => setCardModes((prev) => ({ ...prev, [currency]: 'deposit' }))}
            >
              Para Yatır
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'withdraw'}
              className={`vault-mode-tab ${mode === 'withdraw' ? 'active' : ''}`}
              onClick={() => setCardModes((prev) => ({ ...prev, [currency]: 'withdraw' }))}
            >
              Nakde Çek
            </button>
          </div>

          <div className="vault-input-row">
            <div className="vault-usd-input-wrap">
              <span className="vault-usd-prefix mono" aria-hidden="true">
                $
              </span>
              <input
                type="number"
                step="any"
                min="0"
                aria-label={`${currency} tutar (USD)`}
                placeholder="0.00"
                value={cardAmounts[currency]}
                onChange={(e) =>
                  setCardAmounts((prev) => ({ ...prev, [currency]: e.target.value }))
                }
              />
            </div>

            <div
              className="vault-presets"
              role="group"
              aria-label={`${currency} hızlı tutar oranları`}
            >
              <button
                type="button"
                className="vault-preset-btn"
                disabled={busy || baseUsd <= 0}
                onClick={() => applyPreset(currency, 0.25, baseUsd)}
              >
                %25
              </button>
              <button
                type="button"
                className="vault-preset-btn"
                disabled={busy || baseUsd <= 0}
                onClick={() => applyPreset(currency, 0.5, baseUsd)}
              >
                %50
              </button>
              <button
                type="button"
                className="vault-preset-btn"
                disabled={busy || baseUsd <= 0}
                onClick={() => applyPreset(currency, 1, baseUsd)}
              >
                Tümü
              </button>
            </div>
          </div>

          <div className="vault-live-preview" data-testid={`vault-preview-${currency}`}>
            {previewNode}
          </div>

          {mode === 'deposit' ? (
            <button
              type="button"
              className="btn tool-primary vault-submit-btn"
              disabled={busy || cashUsd <= 0}
              onClick={() => void handleDeposit(currency)}
            >
              {isTry ? 'TL Kasasına Yatır' : 'Dolar Kasasına Yatır'}
            </button>
          ) : (
            <div className="vault-withdraw-actions">
              <button
                type="button"
                className="btn tool-primary vault-submit-btn"
                disabled={busy || totalLocal <= 0}
                onClick={() => void handleWithdraw(currency, false)}
              >
                Nakde Çek
              </button>
              <button
                type="button"
                className="btn"
                disabled={busy || totalLocal <= 0}
                onClick={() => void handleWithdraw(currency, true)}
              >
                Tümünü Çek
              </button>
            </div>
          )}
        </div>
      </article>
    );
  };

  return (
    <section role="tabpanel" id="panel-vault" aria-label="USD ve TL Faiz Kasası">
      <div className="vault-header-bar">
        <h2 className="tool-heading">Faiz Kasası</h2>
        <span className="pill pill-neutral mono" data-testid="vault-available-cash">
          Kullanılabilir nakit: {formatUsd(cashUsd)}
          {usdTryRate > 0 ? ` ≈ ${formatTry(cashUsd * usdTryRate)}` : ''}
        </span>
      </div>
      <p className="tool-hint">
        Boştaki nakdine her gün otomatik günlük faiz işler. İstediğin an komisyonsuz nakde geri çekip alım-satımda kullanabilirsin.
      </p>

      {failed && (
        <p role="alert">
          Bakiyeler alınamadı.{' '}
          <button type="button" className="btn" onClick={() => void loadAccounts()}>
            Tekrar dene
          </button>
        </p>
      )}
      {!data && !failed && <p role="status">Bakiyeler yükleniyor…</p>}

      {data && (
        <div className="vault-grid">
          {renderVaultCard('USD', usdAcc)}
          {renderVaultCard('TRY', tryAcc)}
        </div>
      )}

      {data && (
        <details className="tool-fold">
          <summary>Test simülasyonu ve faiz oranı ayarları</summary>
          <div className="vault-sim-grid">
            <div className="vault-sim-block">
              <p className="vault-sim-title">Yıllık Faiz Oranları (%)</p>
              <div className="vault-row">
                <label className="mono" htmlFor="vault-rate-usd">
                  USD %
                </label>
                <input
                  id="vault-rate-usd"
                  type="number"
                  step="0.25"
                  aria-label="USD Yıllık Faiz Oranı"
                  className="vault-rate-input"
                  value={rateDrafts.USD}
                  onChange={(e) => setRateDrafts((p) => ({ ...p, USD: e.target.value }))}
                />
                <button
                  type="button"
                  className="btn"
                  disabled={busy}
                  aria-label="USD faiz oranını kaydet"
                  onClick={() => void handleSaveRate('USD')}
                >
                  Kaydet
                </button>
              </div>
              <div className="vault-row">
                <label className="mono" htmlFor="vault-rate-try">
                  TL %
                </label>
                <input
                  id="vault-rate-try"
                  type="number"
                  step="0.5"
                  aria-label="TRY Yıllık Faiz Oranı"
                  className="vault-rate-input"
                  value={rateDrafts.TRY}
                  onChange={(e) => setRateDrafts((p) => ({ ...p, TRY: e.target.value }))}
                />
                <button
                  type="button"
                  className="btn"
                  disabled={busy}
                  aria-label="TRY faiz oranını kaydet"
                  onClick={() => void handleSaveRate('TRY')}
                >
                  Kaydet
                </button>
              </div>
            </div>

            <div className="vault-sim-block">
              <p className="vault-sim-title">Zaman Sarma Testi (Simülasyon)</p>
              <div className="vault-row">
                <button
                  type="button"
                  className="btn"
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
                  +30 Gün İlerlet
                </button>
              </div>
              <p className="vault-sim-note">
                Not: Günlük faiz zaten her gün otomatik işler; bu düğmeler yalnızca sanal zaman sarma testi içindir.
              </p>
            </div>
          </div>
        </details>
      )}

      {data && (
        <details className="tool-fold">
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
                    <td
                      colSpan={6}
                      style={{ textAlign: 'center', color: 'var(--text-secondary)', padding: 18 }}
                    >
                      Henüz faiz kasası hareketi yok.
                    </td>
                  </tr>
                ) : (
                  accruals.map((acc) => {
                    const meta = getLedgerEntryMeta(acc.entry_type);
                    const absLocal = Math.abs(acc.amount_local);
                    const absUsd = Math.abs(acc.amount_usd);
                    const formattedLocal =
                      acc.currency === 'TRY' ? formatTry(absLocal) : formatUsd(absLocal);
                    return (
                      <tr key={acc.id}>
                        <td className="mono">{acc.accrual_date}</td>
                        <td>
                          <span
                            className={`pill ${acc.currency === 'USD' ? 'pill-indigo' : 'pill-live'}`}
                          >
                            {acc.currency}
                          </span>
                        </td>
                        <td>
                          <span className={`pill ${meta.pillCls}`}>{meta.label}</span>
                        </td>
                        <td className={`num mono ${meta.amountCls}`}>
                          {meta.signPrefix}
                          {formattedLocal}
                        </td>
                        <td className={`num mono ${meta.amountCls}`}>
                          {meta.signPrefix}
                          {formatUsd(absUsd)}
                        </td>
                        <td>
                          <span className="pill pill-neutral">
                            {acc.is_simulated ? 'Test (Simülasyon)' : acc.note || 'Otomatik'}
                          </span>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </section>
  );
};

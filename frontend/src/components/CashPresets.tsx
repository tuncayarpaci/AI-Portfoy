import { formatUsd } from '../utils/format';

interface CashPresetsProps {
  cashUsd: number;
  disabled: boolean;
  onSelect: (value: string) => void;
}

export function CashPresets({ cashUsd, disabled, onSelect }: CashPresetsProps) {
  // The API supplies spendable cash truncated to four decimals. Use integer
  // units so a percentage never rounds above the available amount.
  const units = Number.isFinite(cashUsd) ? Math.max(0, Math.round(cashUsd * 10_000)) : 0;
  const decimals = units % 100 === 0 ? 2 : 4;
  return (
    <div className="cash-presets" role="group" aria-label="Kullanılabilir nakitten tutar seç">
      <div>Kullanılabilir nakit <strong>{formatUsd(cashUsd, { decimals })}</strong></div>
      {[25, 50, 75, 100].map(percent => {
        const part = Math.floor(units * percent / 100);
        const amount = (part / 10_000).toFixed(part % 100 === 0 ? 2 : 4);
        return (
          <button key={percent} type="button" className="mobile-preset-btn"
            disabled={disabled || !part} onClick={() => onSelect(amount)}>
            {percent === 100 ? 'Tümü' : '%' + percent}
          </button>
        );
      })}
    </div>
  );
}

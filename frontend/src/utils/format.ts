export const MINUS_SIGN = '\u2212'; // Matematiksel eksi işareti (−)

function normalizeZero(value: number): number {
  return Object.is(value, -0) || Math.abs(value) < 1e-12 ? 0 : value;
}

export function formatUsd(
  value: number,
  options?: { signed?: boolean; decimals?: number },
): string {
  const decimals = options?.decimals ?? 2;
  const signed = options?.signed ?? false;
  const clean = normalizeZero(Number.isFinite(value) ? value : 0);
  const abs = Math.abs(clean);
  const formatted = abs.toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  if (clean < 0) {
    return `${MINUS_SIGN}$${formatted}`;
  }
  if (signed && clean > 0) {
    return `+$${formatted}`;
  }
  return `$${formatted}`;
}

export function formatTry(
  value: number,
  options?: { signed?: boolean; decimals?: number },
): string {
  const decimals = options?.decimals ?? 2;
  const signed = options?.signed ?? false;
  const clean = normalizeZero(Number.isFinite(value) ? value : 0);
  const abs = Math.abs(clean);
  const formatted = abs.toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  if (clean < 0) {
    return `${MINUS_SIGN}₺${formatted}`;
  }
  if (signed && clean > 0) {
    return `+₺${formatted}`;
  }
  return `₺${formatted}`;
}

export function formatPct(
  value: number,
  options?: { signed?: boolean; decimals?: number },
): string {
  const decimals = options?.decimals ?? 2;
  const signed = options?.signed ?? false;
  const clean = normalizeZero(Number.isFinite(value) ? value : 0);
  const abs = Math.abs(clean).toFixed(decimals);
  if (clean < 0) {
    return `${MINUS_SIGN}${abs}%`;
  }
  if (signed && clean > 0) {
    return `+${abs}%`;
  }
  return `${abs}%`;
}

export function formatBps(
  value: number,
  options?: { signed?: boolean; decimals?: number; suffix?: string },
): string {
  const decimals = options?.decimals ?? 1;
  const signed = options?.signed ?? true;
  const suffix = options?.suffix ?? 'bps';
  const clean = normalizeZero(Number.isFinite(value) ? value : 0);
  const abs = Math.abs(clean).toFixed(decimals);
  if (clean < 0) {
    return `${MINUS_SIGN}${abs}${suffix ? ' ' + suffix : ''}`;
  }
  if (signed && clean > 0) {
    return `+${abs}${suffix ? ' ' + suffix : ''}`;
  }
  return `${abs}${suffix ? ' ' + suffix : ''}`;
}

export function formatCryptoPrice(price: number): string {
  if (!Number.isFinite(price)) return '$0.00';
  if (price >= 1000) return formatUsd(price, { decimals: 2 });
  if (price >= 10) return formatUsd(price, { decimals: 3 });
  return formatUsd(price, { decimals: 4 });
}

export function formatCompactUsd(value: number): string {
  const clean = normalizeZero(Number.isFinite(value) ? value : 0);
  const abs = Math.abs(clean);
  const sign = clean < 0 ? MINUS_SIGN : clean > 0 ? '+' : '';
  if (abs >= 1_000_000) {
    return `${sign}${(abs / 1_000_000).toFixed(1)}M`;
  }
  if (abs >= 1_000) {
    return `${sign}${(abs / 1_000).toFixed(1)}K`;
  }
  return `${sign}${abs.toFixed(0)}`;
}

export function formatDurationSec(seconds: number): string {
  const s = Math.max(0, Math.floor(Number.isFinite(seconds) ? seconds : 0));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  if (m === 0) return `${rem}s`;
  return `${m}d ${String(rem).padStart(2, '0')}s`;
}

export function formatSignedNumber(value: number, decimals = 2): string {
  const clean = normalizeZero(Number.isFinite(value) ? value : 0);
  const abs = Math.abs(clean).toFixed(decimals);
  if (clean < 0) return `${MINUS_SIGN}${abs}`;
  return abs;
}

export function formatUtcTime(date: Date = new Date()): string {
  const hh = String(date.getUTCHours()).padStart(2, '0');
  const mm = String(date.getUTCMinutes()).padStart(2, '0');
  const ss = String(date.getUTCSeconds()).padStart(2, '0');
  return `${hh}:${mm}:${ss} UTC`;
}

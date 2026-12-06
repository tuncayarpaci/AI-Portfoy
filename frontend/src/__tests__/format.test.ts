import { describe, expect, it } from 'vitest';
import {
  formatBps,
  formatCompactUsd,
  formatCryptoPrice,
  formatDurationSec,
  formatPct,
  formatTry,
  formatUsd,
  MINUS_SIGN,
} from '../utils/format';

describe('format utils', () => {
  it('uses mathematical minus sign (−) for negative numbers', () => {
    expect(formatUsd(-9.5, { signed: true })).toBe(`${MINUS_SIGN}$9.50`);
    expect(formatTry(-120.4)).toBe(`${MINUS_SIGN}₺120.40`);
    expect(formatPct(-2.84, { signed: true })).toBe(`${MINUS_SIGN}2.84%`);
    expect(formatBps(-9.2)).toBe(`${MINUS_SIGN}9.2 bps`);
  });

  it('formats positive signed values with + prefix', () => {
    expect(formatUsd(1234.5, { signed: true })).toBe('+$1,234.50');
    expect(formatPct(14.84, { signed: true })).toBe('+14.84%');
    expect(formatBps(4.8)).toBe('+4.8 bps');
  });

  it('normalizes -0 to 0 without minus sign', () => {
    expect(formatUsd(-0)).toBe('$0.00');
    expect(formatPct(-0)).toBe('0.00%');
  });

  it('formats crypto prices with appropriate decimals', () => {
    expect(formatCryptoPrice(82248)).toBe('$82,248.00');
    expect(formatCryptoPrice(104.25)).toBe('$104.250');
    expect(formatCryptoPrice(1.2999)).toBe('$1.2999');
  });

  it('formats compact USD and duration', () => {
    expect(formatCompactUsd(250200)).toBe('+250.2K');
    expect(formatCompactUsd(-8600)).toBe(`${MINUS_SIGN}8.6K`);
    expect(formatDurationSec(54)).toBe('54s');
    expect(formatDurationSec(125)).toBe('2d 05s');
  });
});

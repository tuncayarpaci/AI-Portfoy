import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { KpiStrip } from '../components/KpiStrip';
import type { PortfolioSummary } from '../types/api';
import { MINUS_SIGN } from '../utils/format';

const sampleSummary: PortfolioSummary = {
  equity_usd: 1084.25,
  equity_try: 38600,
  cash_usd: 412.5,
  initial_balance_usd: 1000,
  total_return_usd: 84.25,
  total_return_pct: 8.43,
  realized_pnl_usd: -12.4,
  unrealized_pnl_usd: 96.65,
  usd_try_rate: 35.6,
  win_rate: { pct: 62.5, wins: 15, losses: 9, total_closed: 24, open_count: 4 },
  allocation: [],
  risk_shield: {
    auto_trade_enabled: false,
    open_positions: 2,
    max_open_positions: 4,
    window_risk_used_usd: 42,
    max_window_risk_usd: 100,
    kelly_fraction: 0.25,
  },
};

describe('KpiStrip', () => {
  it('renders equity, TRY equivalent, negative realized PnL with minus sign, win rate and risk shield', () => {
    render(<KpiStrip summary={sampleSummary} />);

    expect(screen.getByText('$1,084.25')).toBeInTheDocument();
    expect(screen.getByText('Nakit: $412.50')).toBeInTheDocument();
    expect(screen.getByText('≈ ₺38,600')).toBeInTheDocument();
    expect(screen.getByText(`${MINUS_SIGN}$12.40`)).toBeInTheDocument();
    expect(screen.getByText('+$96.65')).toBeInTheDocument();
    expect(screen.getByText('62.5%')).toBeInTheDocument();
    expect(screen.getByText('24 İŞLEM')).toBeInTheDocument();
    expect(screen.getByText('MANUEL')).toBeInTheDocument();
  });
});

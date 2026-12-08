import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { MobileBottomNav } from '../components/MobileBottomNav';

describe('MobileBottomNav', () => {
  it('renders 5 navigation buttons and highlights the active tab', () => {
    const onSelectTab = vi.fn();
    const onOpenQuickTrade = vi.fn();

    render(
      <MobileBottomNav
        activeTab="arena"
        onSelectTab={onSelectTab}
        onOpenQuickTrade={onOpenQuickTrade}
      />,
    );

    const buttons = screen.getAllByRole('button');
    expect(buttons).toHaveLength(5);

    const arenaBtn = screen.getByRole('button', { name: 'Arena' });
    expect(arenaBtn).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('button', { name: 'Portföy' })).not.toHaveAttribute('aria-current');
    expect(screen.getByRole('button', { name: 'Hızlı Al / Sat' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Piyasalar' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Faiz' })).toBeInTheDocument();
  });

  it('triggers tab switches and quick trade CTA', () => {
    const onSelectTab = vi.fn();
    const onOpenQuickTrade = vi.fn();

    render(
      <MobileBottomNav
        activeTab="arena"
        onSelectTab={onSelectTab}
        onOpenQuickTrade={onOpenQuickTrade}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Portföy' }));
    expect(onSelectTab).toHaveBeenCalledWith('portfolio');

    fireEvent.click(screen.getByRole('button', { name: 'Piyasalar' }));
    expect(onSelectTab).toHaveBeenCalledWith('spot');

    fireEvent.click(screen.getByRole('button', { name: 'Faiz' }));
    expect(onSelectTab).toHaveBeenCalledWith('vault');

    fireEvent.click(screen.getByRole('button', { name: 'Hızlı Al / Sat' }));
    expect(onOpenQuickTrade).toHaveBeenCalledTimes(1);
  });
});

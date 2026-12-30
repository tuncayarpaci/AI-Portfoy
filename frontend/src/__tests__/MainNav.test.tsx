import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { MainNav, MoreTools } from '../components/MainNav';

it('dört ana bölüm ve Diğer altındaki araçlar arasında geçiş yapar', () => {
  const select = vi.fn();
  render(<MainNav activeTab="backtest" onSelectTab={select} />);
  expect(screen.getAllByRole('button')).toHaveLength(4);
  expect(screen.getByRole('button', { name: 'Diğer' })).toHaveAttribute('aria-current', 'page');
  render(<MoreTools onSelectTab={select} latencyMs={null} />);
  for (const [name, tab] of [
    ['Portföyüm', 'portfolio'], ['Piyasalar', 'spot'], ['Arena', 'arena'], ['Diğer', 'more'],
    ['Faiz kasası', 'vault'], ['Kripto opsiyonları', 'crypto'], ['Strateji testi', 'backtest'],
  ]) {
    fireEvent.click(screen.getByRole('button', { name: new RegExp(name) }));
    expect(select).toHaveBeenLastCalledWith(tab);
  }
});

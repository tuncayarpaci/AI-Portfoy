import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { TopBar } from '../components/TopBar';

const common = {
  autoTradeBusy: false,
  aiRunBusy: false,
  usdTryRate: 35,
  onRunAiTurn: vi.fn(),
  onOpenSettings: vi.fn(),
  onToggleAutoTrade: vi.fn(),
};

it('otomasyon açıksa durdurma ve bağlantı uyarısı hesap menüsü kapalıyken görünür', () => {
  render(<TopBar {...common} autoTradeEnabled streamStatus="offline">Menü</TopBar>);
  expect(screen.getByRole('status')).toHaveTextContent(/Fiyatlar gecikebilir/);
  expect(screen.queryByText('Ayarlar')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /Durdur/ }));
  expect(common.onToggleAutoTrade).toHaveBeenCalledOnce();
});

it('fotoğraf hatasında baş harfleri gösterir ve hesap menüsünü dışarı tıklanınca kapatır', () => {
  const user = {
    id: 1, name: 'Ali İnce', email: 'ali@example.com', is_admin: true,
    role: 'admin', status: 'active', avatar_url: 'https://example.com/foto',
  } as const;
  render(<TopBar {...common} authEnabled user={user} autoTradeEnabled={false} streamStatus="live">Menü</TopBar>);
  const account = screen.getByRole('button', { name: 'Hesap menüsü' });
  fireEvent.error(account.querySelector('img')!);
  expect(account).toHaveTextContent('Aİ');
  fireEvent.click(account);
  expect(screen.getByText('USD/TRY 35.00')).toBeInTheDocument();
  fireEvent.pointerDown(document.body);
  expect(account).toHaveAttribute('aria-expanded', 'false');
});

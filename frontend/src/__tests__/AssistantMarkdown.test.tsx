import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { AssistantMarkdown } from '../components/AssistantMarkdown';

describe('AssistantMarkdown', () => {
  it('renders headings, bold subheadings, bullet/numbered lists, inline formatting and financial highlights', () => {
    const sample = [
      '## Portföy Özeti',
      '**Öne Çıkanlar:**',
      '- **THYAO.IS**: Günlük +%3,58 ve +$116,06 katkı sağladı.',
      '* *NVDA* pozisyonu -%0,75 (-$2,02) geriledi.',
      '• Nakit kodu `USD` olarak izleniyor.',
      '',
      '1. İlk adım: Risk dağılımını koru.',
      '2. İkinci adım: KAP bildirimlerini takip et.',
    ].join('\n');

    const { container } = render(<AssistantMarkdown content={sample} />);

    // Başlıklar
    expect(screen.getByRole('heading', { name: 'Portföy Özeti' })).toHaveClass('assistant-md-h2');
    expect(screen.getByRole('heading', { name: 'Öne Çıkanlar:' })).toHaveClass('assistant-md-h3');

    // Madde listesi
    const lists = container.querySelectorAll('ul.assistant-md-ul');
    expect(lists).toHaveLength(1);
    expect(within(lists[0] as HTMLElement).getAllByRole('listitem')).toHaveLength(3);

    // Numaralı liste
    const orderedLists = container.querySelectorAll('ol.assistant-md-ol');
    expect(orderedLists).toHaveLength(1);
    expect(within(orderedLists[0] as HTMLElement).getAllByRole('listitem')).toHaveLength(2);

    // Satır içi biçimlendirme: kalın, italik, kod
    expect(container.querySelector('strong.assistant-md-strong')?.textContent).toBe('THYAO.IS');
    expect(container.querySelector('em.assistant-md-em')?.textContent).toBe('NVDA');
    expect(container.querySelector('code.assistant-md-code')?.textContent).toBe('USD');

    // Finansal pozitif / negatif vurgular
    const posNums = Array.from(container.querySelectorAll('.assistant-num-pos')).map(
      (el) => el.textContent,
    );
    const negNums = Array.from(container.querySelectorAll('.assistant-num-neg')).map(
      (el) => el.textContent,
    );
    expect(posNums).toEqual(['+%3,58', '+$116,06']);
    expect(negNums).toEqual(['-%0,75', '-$2,02']);
  });

  it('renders markdown tables and separates legal disclaimer into footnote block', () => {
    const sample = [
      '| Varlık | Getiri |',
      '| --- | --- |',
      '| THYAO.IS | +%4,20 |',
      '| BTCUSDT | -$12,50 |',
      '',
      'Bu yanıt yalnızca bilgilendirme amaçlıdır ve yatırım tavsiyesi niteliği taşımaz.',
    ].join('\n');

    const { container } = render(<AssistantMarkdown content={sample} />);

    const table = screen.getByRole('table');
    expect(within(table).getByText('Varlık')).toBeInTheDocument();
    expect(within(table).getByText('Getiri')).toBeInTheDocument();
    expect(within(table).getByText('THYAO.IS')).toBeInTheDocument();
    expect(within(table).getByText('+%4,20')).toHaveClass('assistant-num-pos');
    expect(within(table).getByText('-$12,50')).toHaveClass('assistant-num-neg');

    const disclaimer = screen.getByRole('note');
    expect(disclaimer).toHaveClass('assistant-disclaimer');
    expect(disclaimer).toHaveTextContent(/yatırım tavsiyesi niteliği taşımaz/i);
    expect(container.querySelectorAll('.assistant-disclaimer')).toHaveLength(1);
  });

  it('keeps raw HTML tags escaped as plain text (XSS safe)', () => {
    const malicious = 'Güvenlik testi <script>alert("xss")</script> ve <img src=x onerror=alert(1)>';
    const { container } = render(<AssistantMarkdown content={malicious} />);

    expect(container.querySelector('script')).toBeNull();
    expect(container.querySelector('img')).toBeNull();
    expect(screen.getByText(/<script>alert\("xss"\)<\/script>/)).toBeInTheDocument();
  });

  it('recognizes built-in backend disclaimer phrasing as footnote block', () => {
    const sample = [
      'Portföy dağılımı dengeli görünüyor.',
      '',
      'Not: Bu yanıt sanal simülasyon verilerine dayanan salt-okunur analizdir; yatırım tavsiyesi değildir.',
    ].join('\n');

    render(<AssistantMarkdown content={sample} />);

    const disclaimer = screen.getByRole('note');
    expect(disclaimer).toHaveClass('assistant-disclaimer');
    expect(disclaimer).toHaveTextContent(/yatırım tavsiyesi değildir/i);
  });
});

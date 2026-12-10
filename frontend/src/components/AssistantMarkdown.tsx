import React from 'react';

export interface AssistantMarkdownProps {
  content: string;
}

// Pozitif/negatif finansal yüzde ve tutar desenleri: +%3,58 | -%0,75 | +$116,06 | -$2,02 | +₺1.250,50 | +5.22% | -1,40%
const FINANCIAL_TOKEN_RE =
  /(^|[^\w$₺€%])([+-](?:%(?:\d{1,3}(?:[.,]\d{3})*(?:[.,]\d+)?|\d+(?:[.,]\d+)?)|[$₺€]\d{1,3}(?:[.,]\d{3})*(?:[.,]\d+)?|\d{1,3}(?:[.,]\d{3})*(?:[.,]\d+)?%))(?![\w%])/g;

// Satır içi biçimlendirme: `kod`, **kalın**, *italik*
const INLINE_TOKEN_RE =
  /(`[^`\n]+`|\*\*[^*\n]+?\*\*|\*(?!\s)[^*\n]+?(?<!\s)\*)/g;

function highlightFinancialNumbers(text: string, keyPrefix: string): React.ReactNode[] {
  if (!text) return [];
  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  FINANCIAL_TOKEN_RE.lastIndex = 0;

  while ((match = FINANCIAL_TOKEN_RE.exec(text)) !== null) {
    const fullStart = match.index;
    const lead = match[1] ?? '';
    const token = match[2];
    const tokenStart = fullStart + lead.length;

    if (tokenStart > lastIndex) {
      nodes.push(text.slice(lastIndex, tokenStart));
    }

    const isPositive = token.startsWith('+');
    nodes.push(
      <span
        key={`${keyPrefix}-num-${tokenStart}`}
        className={`assistant-num ${isPositive ? 'assistant-num-pos' : 'assistant-num-neg'}`}
      >
        {token}
      </span>,
    );

    lastIndex = tokenStart + token.length;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }

  return nodes;
}

function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  if (!text) return [];
  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let seq = 0;
  INLINE_TOKEN_RE.lastIndex = 0;

  while ((match = INLINE_TOKEN_RE.exec(text)) !== null) {
    const start = match.index;
    const raw = match[0];

    if (start > lastIndex) {
      nodes.push(...highlightFinancialNumbers(text.slice(lastIndex, start), `${keyPrefix}-t${seq}`));
    }

    seq += 1;
    if (raw.startsWith('`') && raw.endsWith('`')) {
      nodes.push(
        <code key={`${keyPrefix}-c${seq}`} className="assistant-md-code">
          {raw.slice(1, -1)}
        </code>,
      );
    } else if (raw.startsWith('**') && raw.endsWith('**')) {
      const inner = raw.slice(2, -2);
      nodes.push(
        <strong key={`${keyPrefix}-b${seq}`} className="assistant-md-strong">
          {highlightFinancialNumbers(inner, `${keyPrefix}-bi${seq}`)}
        </strong>,
      );
    } else if (raw.startsWith('*') && raw.endsWith('*')) {
      const inner = raw.slice(1, -1);
      nodes.push(
        <em key={`${keyPrefix}-i${seq}`} className="assistant-md-em">
          {highlightFinancialNumbers(inner, `${keyPrefix}-ii${seq}`)}
        </em>,
      );
    } else {
      nodes.push(raw);
    }

    lastIndex = start + raw.length;
  }

  if (lastIndex < text.length) {
    nodes.push(...highlightFinancialNumbers(text.slice(lastIndex), `${keyPrefix}-tail`));
  }

  return nodes;
}

type BlockNode =
  | { type: 'heading'; level: 1 | 2 | 3; text: string }
  | { type: 'ul'; items: string[] }
  | { type: 'ol'; items: string[] }
  | { type: 'table'; headers: string[]; rows: string[][] }
  | { type: 'disclaimer'; text: string }
  | { type: 'paragraph'; text: string };

function isTableSeparator(line: string): boolean {
  const trimmed = line.trim();
  if (!trimmed.includes('|') || !trimmed.includes('-')) return false;
  const cells = splitTableRow(trimmed);
  return cells.length >= 2 && cells.every((cell) => /^:?-{2,}:?$/.test(cell));
}

function splitTableRow(line: string): string[] {
  let trimmed = line.trim();
  if (trimmed.startsWith('|')) trimmed = trimmed.slice(1);
  if (trimmed.endsWith('|')) trimmed = trimmed.slice(0, -1);
  return trimmed.split('|').map((cell) => cell.trim());
}

function isDisclaimerText(text: string): boolean {
  const lower = text.toLocaleLowerCase('tr-TR');
  if (
    lower.includes('yatırım tavsiyesi niteliği taşımaz') ||
    lower.includes('yatırım tavsiyesi değildir')
  ) {
    return true;
  }
  return (
    lower.includes('yatırım tavsiyesi') &&
    (lower.includes('simülasyon') || lower.includes('değildir') || lower.includes('taşımaz'))
  );
}

function isHeadingLine(line: string): { level: 1 | 2 | 3; text: string } | null {
  const mdMatch = line.match(/^(#{1,3})\s+(.+?)\s*#*$/);
  if (mdMatch) {
    const level = Math.min(3, mdMatch[1].length) as 1 | 2 | 3;
    return { level, text: mdMatch[2].trim() };
  }
  const boldHeadingMatch = line.match(/^\*\*([^*\n]{2,90}?)\*\*:?\s*$/);
  if (boldHeadingMatch) {
    const inner = boldHeadingMatch[1].trim();
    if (inner && !isDisclaimerText(inner)) {
      return { level: 3, text: inner };
    }
  }
  return null;
}

function parseMarkdownBlocks(raw: string): BlockNode[] {
  const normalized = raw.replace(/\r\n?/g, '\n');
  const lines = normalized.split('\n');
  const blocks: BlockNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i].trim();
    if (!line) {
      i += 1;
      continue;
    }

    // 1. Markdown Tablo
    if (line.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = splitTableRow(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length) {
        const rowLine = lines[i].trim();
        if (!rowLine || !rowLine.includes('|')) break;
        rows.push(splitTableRow(rowLine));
        i += 1;
      }
      blocks.push({ type: 'table', headers, rows });
      continue;
    }

    // 2. Başlık (### / ## / # veya tek satırlık **Başlık:**)
    const heading = isHeadingLine(line);
    if (heading) {
      blocks.push({ type: 'heading', level: heading.level, text: heading.text });
      i += 1;
      continue;
    }

    // 3. Madde listesi (- , * , • )
    const ulMatch = line.match(/^[-*•]\s+(.+)$/);
    if (ulMatch) {
      const items: string[] = [ulMatch[1].trim()];
      i += 1;
      while (i < lines.length) {
        const nextLine = lines[i].trim();
        const nextUl = nextLine.match(/^[-*•]\s+(.+)$/);
        if (!nextUl) break;
        items.push(nextUl[1].trim());
        i += 1;
      }
      blocks.push({ type: 'ul', items });
      continue;
    }

    // 4. Numaralı liste (1. , 2. )
    const olMatch = line.match(/^\d+\.\s+(.+)$/);
    if (olMatch) {
      const items: string[] = [olMatch[1].trim()];
      i += 1;
      while (i < lines.length) {
        const nextLine = lines[i].trim();
        const nextOl = nextLine.match(/^\d+\.\s+(.+)$/);
        if (!nextOl) break;
        items.push(nextOl[1].trim());
        i += 1;
      }
      blocks.push({ type: 'ol', items });
      continue;
    }

    // 5. Paragraf (sonraki boş satıra veya özel bloğa kadar topla)
    const paraLines: string[] = [line];
    i += 1;
    while (i < lines.length) {
      const nextLine = lines[i].trim();
      if (!nextLine) break;
      if (isHeadingLine(nextLine)) break;
      if (/^[-*•]\s+/.test(nextLine) || /^\d+\.\s+/.test(nextLine)) break;
      if (nextLine.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) break;
      if (isDisclaimerText(nextLine)) break;
      paraLines.push(nextLine);
      i += 1;
    }

    const joined = paraLines.join(' ');
    if (isDisclaimerText(joined)) {
      blocks.push({ type: 'disclaimer', text: joined });
    } else {
      blocks.push({ type: 'paragraph', text: joined });
    }
  }

  return blocks;
}

export const AssistantMarkdown: React.FC<AssistantMarkdownProps> = ({ content }) => {
  const blocks = parseMarkdownBlocks(content ?? '');

  if (blocks.length === 0) {
    return content ? (
      <div className="assistant-md">
        <p className="assistant-md-p">{content}</p>
      </div>
    ) : null;
  }

  return (
    <div className="assistant-md">
      {blocks.map((block, idx) => {
        const key = `blk-${idx}`;
        switch (block.type) {
          case 'heading': {
            const cls = `assistant-md-heading assistant-md-h${block.level}`;
            return (
              <h4 key={key} className={cls}>
                {renderInline(block.text, key)}
              </h4>
            );
          }
          case 'ul':
            return (
              <ul key={key} className="assistant-md-ul">
                {block.items.map((item, itemIdx) => (
                  <li key={`${key}-li-${itemIdx}`} className="assistant-md-li">
                    {renderInline(item, `${key}-li-${itemIdx}`)}
                  </li>
                ))}
              </ul>
            );
          case 'ol':
            return (
              <ol key={key} className="assistant-md-ol">
                {block.items.map((item, itemIdx) => (
                  <li key={`${key}-li-${itemIdx}`} className="assistant-md-li">
                    {renderInline(item, `${key}-li-${itemIdx}`)}
                  </li>
                ))}
              </ol>
            );
          case 'table':
            return (
              <div key={key} className="assistant-md-table-wrap">
                <table className="assistant-md-table">
                  <thead>
                    <tr>
                      {block.headers.map((h, hIdx) => (
                        <th key={`${key}-th-${hIdx}`}>{renderInline(h, `${key}-th-${hIdx}`)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {block.rows.map((row, rIdx) => (
                      <tr key={`${key}-tr-${rIdx}`}>
                        {block.headers.map((_, cIdx) => (
                          <td key={`${key}-td-${rIdx}-${cIdx}`}>
                            {renderInline(row[cIdx] ?? '', `${key}-td-${rIdx}-${cIdx}`)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          case 'disclaimer':
            return (
              <aside key={key} className="assistant-disclaimer" role="note">
                {renderInline(block.text, key)}
              </aside>
            );
          case 'paragraph':
          default:
            return (
              <p key={key} className="assistant-md-p">
                {renderInline(block.text, key)}
              </p>
            );
        }
      })}
    </div>
  );
};

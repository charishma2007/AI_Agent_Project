import React from 'react';
import { formatINR } from '../api';
import ProductPhoto from './ProductPhoto';

const STATUS_PATTERN =
  /\b(?:Out of Stock|Low Stock|In Stock|Pending|Processing|Completed|Cancelled|Confirmed|Paid|Partial|Unpaid|Overdue|Received|Active|Inactive|Failed|Verified|Resolved|Critical|Warning|Info)\b/gi;
const INLINE_PATTERN = /(\*\*[^*]+\*\*|`[^`]+`|\b(?:Out of Stock|Low Stock|In Stock|Pending|Processing|Completed|Cancelled|Confirmed|Paid|Partial|Unpaid|Overdue|Received|Active|Inactive|Failed|Verified|Resolved|Critical|Warning|Info)\b)/gi;

function statusTone(value) {
  const status = String(value || '').toLowerCase();
  if (/out of stock|overdue|failed|cancelled|unpaid|critical|rejected|error|shortage/.test(status)) return 'red';
  if (/low stock|pending|processing|partial|warning|awaiting/.test(status)) return 'amber';
  if (/in stock|completed|paid|received|confirmed|active|success|verified|resolved|sufficient/.test(status)) return 'green';
  if (/info/.test(status)) return 'blue';
  return null;
}

export function StatusBadge({ status }) {
  const tone = statusTone(status);
  if (!tone) return <>{String(status ?? '')}</>;

  const tones = {
    red: 'bg-red-100 text-red-800 dark:bg-red-950/60 dark:text-red-200',
    amber: 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-200',
    green: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-200',
    blue: 'bg-sky-100 text-sky-800 dark:bg-sky-950/60 dark:text-sky-200',
  };
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ${tones[tone]}`}>
      {String(status)}
    </span>
  );
}

function InlineContent({ text }) {
  const parts = String(text ?? '').split(INLINE_PATTERN);
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={index} className="font-semibold">{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code key={index} className="rounded bg-navy/5 px-1 py-0.5 font-mono text-[0.9em] dark:bg-white/10">
          {part.slice(1, -1)}
        </code>
      );
    }
    if (STATUS_PATTERN.test(part)) {
      STATUS_PATTERN.lastIndex = 0;
      return <StatusBadge key={index} status={part} />;
    }
    STATUS_PATTERN.lastIndex = 0;
    return part;
  });
}

function titleCase(key) {
  return String(key)
    .replace(/_/g, ' ')
    .replace(/\bsku\b/gi, 'SKU')
    .replace(/\bpo\b/gi, 'PO')
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function displayValue(value, field = '') {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'number' && /amount|price|cost|revenue|profit|balance/i.test(field)) {
    return formatINR(value);
  }
  if (Array.isArray(value)) return value.map((item) => displayValue(item)).join(', ');
  if (typeof value === 'object') {
    return Object.entries(value)
      .map(([key, item]) => `${titleCase(key)}: ${displayValue(item, key)}`)
      .join(' · ');
  }
  return String(value);
}

export function DataTable({ title, rows = [], totalRows }) {
  if (!Array.isArray(rows) || rows.length === 0) return null;
  const rowKeys = Object.keys(rows[0]).filter(
    (key) => key !== 'id' && !key.endsWith('_id') && !['images', 'variants'].includes(key)
  );
  const preferredColumns = [
    'product_name', 'name', 'image_url', 'sku', 'size', 'color', 'stock_qty', 'status', 'severity',
    'supplier_name', 'supplier', 'quantity', 'unit_price', 'unit_cost', 'recommended_restock_qty',
    'total_amount', 'amount',
  ];
  const columns = [
    ...preferredColumns.filter((key) => rowKeys.includes(key)),
    ...rowKeys.filter((key) => !preferredColumns.includes(key)),
  ].slice(0, 8);
  if (!columns.length) return null;

  return (
    <section className="mt-3 overflow-hidden rounded-xl border border-beige dark:border-white/10 bg-white dark:bg-[#0D1321]/60">
      {title && (
        <h4 className="border-b border-beige/70 bg-beige/40 px-3 py-2 text-xs font-semibold text-navy dark:border-white/10 dark:bg-white/5 dark:text-ivory">
          {title}
        </h4>
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-charcoal/65 dark:text-beige/65">
              {columns.map((column) => (
                <th key={column} className="px-3 py-2 font-semibold">{titleCase(column)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr key={rowIndex} className="border-t border-beige/60 dark:border-white/5">
                {columns.map((column) => {
                  const value = row[column];
                  const isStatus = /status|severity/i.test(column) && typeof value === 'string';
                  return (
                    <td key={column} className="max-w-[240px] px-3 py-2 align-top">
                      {column === 'image_url' && value ? (
                        <ProductPhoto
                          src={value}
                          alt={row.product_name || row.name || 'Product'}
                          className="h-10 w-8 rounded object-cover"
                          fallbackClassName="h-10 w-8 rounded bg-softBlue dark:bg-[#1B2540]"
                        />
                      ) : isStatus ? (
                        <StatusBadge status={value} />
                      ) : (
                        <InlineContent text={displayValue(value, column)} />
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {Number(totalRows) > rows.length && (
        <div className="border-t border-beige/60 px-3 py-1.5 text-[10px] text-charcoal/60 dark:border-white/10 dark:text-beige/60">
          Showing {rows.length} of {totalRows} records
        </div>
      )}
    </section>
  );
}

function ProductCard({ product }) {
  const variants = product.variants || [];
  const stock = Number(product.total_stock ?? product.stock_qty ?? 0);
  const stockLabel = stock <= 0 ? 'Out of Stock' : stock <= 5 ? 'Low Stock' : 'In Stock';
  const name = product.name || product.product_name || 'Product';
  const sku = product.sku_prefix || product.sku || '';

  return (
    <article className="overflow-hidden rounded-xl border border-beige bg-white shadow-sm dark:border-white/10 dark:bg-[#0D1321]/70">
      <div className="flex gap-3 p-3">
        {product.image_url && (
          <ProductPhoto
            src={product.image_url}
            alt={name}
            className="h-20 w-16 shrink-0 rounded-lg object-cover"
            fallbackClassName="flex h-20 w-16 shrink-0 items-center justify-center rounded-lg bg-softBlue text-slate-400 dark:bg-[#1B2540] dark:text-beige/50"
          />
        )}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-start justify-between gap-1">
            <h4 className="font-semibold leading-snug">{name}</h4>
            <StatusBadge status={stockLabel} />
          </div>
          {sku && <div className="mt-1 font-mono text-[10px] text-charcoal/60 dark:text-beige/60">{sku}</div>}
          {(product.category || product.collection) && (
            <div className="mt-1 text-[10px] text-charcoal/70 dark:text-beige/70">
              {[product.category, product.collection].filter(Boolean).join(' · ')}
            </div>
          )}
          <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px]">
            {product.retail_price !== null && product.retail_price !== undefined && (
              <span>Retail <strong>{formatINR(product.retail_price)}</strong></span>
            )}
            {product.wholesale_price !== null && product.wholesale_price !== undefined && (
              <span>Wholesale <strong>{formatINR(product.wholesale_price)}</strong></span>
            )}
            {(product.total_stock !== undefined || product.stock_qty !== undefined) && (
              <span>Stock <strong>{stock}</strong></span>
            )}
          </div>
        </div>
      </div>
      {variants.length > 0 && (
        <div className="flex flex-wrap gap-1.5 border-t border-beige/70 px-3 py-2 dark:border-white/10">
          {variants.slice(0, 5).map((variant, index) => (
            <span key={variant.sku || index} className="inline-flex items-center gap-1 rounded-lg bg-ivory px-2 py-1 text-[10px] dark:bg-white/5">
              {variant.size} · {variant.color} · {variant.stock_qty ?? 0} units
            </span>
          ))}
          {Number(product.variant_count) > variants.length && (
            <span className="px-1 py-1 text-[10px] text-charcoal/60 dark:text-beige/60">
              +{product.variant_count - variants.length} more
            </span>
          )}
        </div>
      )}
    </article>
  );
}

function ProductCards({ products, totalCount }) {
  if (!products?.length) return null;
  return (
    <section className="mt-3">
      <h4 className="mb-2 text-xs font-semibold text-navy dark:text-gold">Matching products</h4>
      <div className="grid gap-2 sm:grid-cols-2">
        {products.map((product) => <ProductCard key={product.sku_prefix || product.sku || product.name} product={product} />)}
      </div>
      {Number(totalCount) > products.length && (
        <p className="mt-1.5 text-[10px] text-charcoal/60 dark:text-beige/60">
          Showing {products.length} of {totalCount} matching products.
        </p>
      )}
    </section>
  );
}

function SummaryCards({ items }) {
  if (!items?.length) return null;
  return (
    <section className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
      {items.map((item) => (
        <div key={item.label} className="rounded-xl border border-beige bg-white p-3 dark:border-white/10 dark:bg-[#0D1321]/70">
          <div className="text-[10px] text-charcoal/60 dark:text-beige/60">{item.label}</div>
          <div className="mt-1 text-sm font-bold text-navy dark:text-gold">
            {item.format === 'currency'
              ? formatINR(item.value)
              : item.format === 'status'
              ? <StatusBadge status={item.value} />
              : item.format === 'text'
              ? String(item.value)
              : Number(item.value).toLocaleString()}
          </div>
        </div>
      ))}
    </section>
  );
}

function AlertCards({ alerts }) {
  if (!alerts?.length) return null;
  return (
    <section className="mt-3 space-y-2">
      {alerts.map((alert, index) => (
        <article key={alert.alert_key || alert.title || index} className="rounded-xl border border-beige bg-white p-3 dark:border-white/10 dark:bg-[#0D1321]/70">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="text-xs font-semibold">{alert.title || 'Business alert'}</h4>
            <StatusBadge status={alert.severity || alert.status || 'Info'} />
          </div>
          {alert.message && <p className="mt-1 text-[11px] leading-relaxed text-charcoal/75 dark:text-beige/75">{alert.message}</p>}
        </article>
      ))}
    </section>
  );
}

function RecommendationCards({ recommendations }) {
  if (!recommendations?.length) return null;
  return (
    <section className="mt-3 space-y-1.5">
      {recommendations.map((item, index) => (
        <div key={item.title || index} className="rounded-lg border border-beige/80 bg-white/70 px-3 py-2 text-xs dark:border-white/10 dark:bg-white/5">
          <div className="font-semibold">{item.title || item.recommendation}</div>
          {item.category && <div className="mt-0.5 text-[10px] text-charcoal/60 dark:text-beige/60">{titleCase(item.category)}</div>}
        </div>
      ))}
    </section>
  );
}

export function StructuredAgentCards({ cards }) {
  if (!cards) return null;
  return (
    <>
      <ProductCards products={cards.product_cards} totalCount={cards.product_count} />
      <SummaryCards items={cards.summary_cards} />
      <AlertCards alerts={cards.alerts} />
      <RecommendationCards recommendations={cards.recommendations} />
      {cards.tables?.map((table, index) => (
        <DataTable key={`${table.title}-${index}`} title={table.title} rows={table.rows} totalRows={table.total_rows} />
      ))}
    </>
  );
}

function splitTableRow(line) {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim());
}

function isMarkdownTableStart(lines, index) {
  if (!lines[index]?.includes('|') || !lines[index + 1]?.includes('|')) return false;
  return splitTableRow(lines[index + 1]).every((cell) => /^:?-{3,}:?$/.test(cell));
}

function isBlockStart(lines, index) {
  const line = lines[index] || '';
  return (
    /^```/.test(line) ||
    /^#{1,6}\s/.test(line) ||
    /^>\s?/.test(line) ||
    /^\s*[-*]\s+/.test(line) ||
    /^\s*\d+[.)]\s+/.test(line) ||
    isMarkdownTableStart(lines, index)
  );
}

function StructuredJson({ value, title }) {
  if (Array.isArray(value)) {
    if (value.length && value.every((row) => row && typeof row === 'object' && !Array.isArray(row))) {
      const looksLikeProducts = value.some((row) => row.sku_prefix || (row.name && row.retail_price !== undefined));
      if (looksLikeProducts) return <ProductCards products={value} totalCount={value.length} />;
      return <DataTable title={title} rows={value} />;
    }
    return (
      <ul className="mt-2 list-disc space-y-1 pl-5 text-xs">
        {value.map((item, index) => <li key={index}><InlineContent text={displayValue(item)} /></li>)}
      </ul>
    );
  }

  if (value && typeof value === 'object') {
    if (Array.isArray(value.products)) {
      return (
        <div className="mt-2 space-y-2">
          <ProductCards products={value.products} totalCount={value.count ?? value.products.length} />
          {Object.entries(value)
            .filter(([key]) => key !== 'products')
            .map(([key, item]) => (
              <div key={key} className="rounded-lg border border-beige/70 px-3 py-2 text-xs dark:border-white/10">
                <strong>{titleCase(key)}:</strong>{' '}
                {item && typeof item === 'object'
                  ? <StructuredJson value={item} />
                  : <InlineContent text={displayValue(item, key)} />}
              </div>
            ))}
        </div>
      );
    }
    return (
      <dl className="mt-2 grid gap-2 sm:grid-cols-2">
        {Object.entries(value).map(([key, item]) => (
          <div key={key} className="rounded-lg border border-beige/70 bg-white/70 px-3 py-2 dark:border-white/10 dark:bg-white/5">
            <dt className="text-[10px] text-charcoal/60 dark:text-beige/60">{titleCase(key)}</dt>
            <dd className="mt-0.5 break-words text-xs font-medium">
              {item && typeof item === 'object'
                ? <StructuredJson value={item} title={titleCase(key)} />
                : <InlineContent text={displayValue(item, key)} />}
            </dd>
          </div>
        ))}
      </dl>
    );
  }

  return <InlineContent text={displayValue(value)} />;
}

function parseJson(text) {
  const trimmed = text.trim();
  if (!/^[\[{]/.test(trimmed)) return { valid: false };
  try {
    return { valid: true, value: JSON.parse(trimmed) };
  } catch {
    return { valid: false };
  }
}

function MarkdownContent({ content }) {
  const lines = String(content || '').replace(/\r/g, '').split('\n');
  const blocks = [];
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }

    if (line.startsWith('```')) {
      const language = line.slice(3).trim().toLowerCase();
      const codeLines = [];
      index += 1;
      while (index < lines.length && !lines[index].startsWith('```')) {
        codeLines.push(lines[index]);
        index += 1;
      }
      index += 1;
      const codeText = codeLines.join('\n');
      const parsedJson = language === 'json' ? parseJson(codeText) : { valid: false };
      blocks.push(parsedJson.valid
        ? <StructuredJson key={blocks.length} value={parsedJson.value} />
        : <pre key={blocks.length} className="mt-2 overflow-x-auto rounded-xl bg-navy/5 p-3 text-xs dark:bg-black/20"><code>{codeText}</code></pre>);
      continue;
    }

    if (isMarkdownTableStart(lines, index)) {
      const headers = splitTableRow(lines[index]);
      index += 2;
      const rows = [];
      while (index < lines.length && lines[index].includes('|') && lines[index].trim()) {
        const cells = splitTableRow(lines[index]);
        rows.push(Object.fromEntries(headers.map((header, cellIndex) => [header || `Column ${cellIndex + 1}`, cells[cellIndex] || ''])));
        index += 1;
      }
      blocks.push(<DataTable key={blocks.length} rows={rows} />);
      continue;
    }

    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      const HeadingTag = heading[1].length <= 2 ? 'h3' : 'h4';
      blocks.push(
        <HeadingTag key={blocks.length} className="mt-2 font-semibold text-navy dark:text-gold">
          <InlineContent text={heading[2]} />
        </HeadingTag>
      );
      index += 1;
      continue;
    }

    if (/^\s*[-*]\s+/.test(line)) {
      const items = [];
      while (index < lines.length && /^\s*[-*]\s+/.test(lines[index])) {
        items.push(lines[index].replace(/^\s*[-*]\s+/, ''));
        index += 1;
      }
      blocks.push(
        <ul key={blocks.length} className="my-1 list-disc space-y-1 pl-5">
          {items.map((item, itemIndex) => <li key={itemIndex}><InlineContent text={item} /></li>)}
        </ul>
      );
      continue;
    }

    if (/^\s*\d+[.)]\s+/.test(line)) {
      const items = [];
      while (index < lines.length && /^\s*\d+[.)]\s+/.test(lines[index])) {
        items.push(lines[index].replace(/^\s*\d+[.)]\s+/, ''));
        index += 1;
      }
      blocks.push(
        <ol key={blocks.length} className="my-1 list-decimal space-y-1 pl-5">
          {items.map((item, itemIndex) => <li key={itemIndex}><InlineContent text={item} /></li>)}
        </ol>
      );
      continue;
    }

    if (/^>\s?/.test(line)) {
      blocks.push(
        <blockquote key={blocks.length} className="my-2 border-l-2 border-gold pl-3 text-charcoal/75 dark:text-beige/75">
          <InlineContent text={line.replace(/^>\s?/, '')} />
        </blockquote>
      );
      index += 1;
      continue;
    }

    const paragraph = [line];
    index += 1;
    while (index < lines.length && lines[index].trim() && !isBlockStart(lines, index)) {
      paragraph.push(lines[index]);
      index += 1;
    }
    blocks.push(<p key={blocks.length} className="leading-relaxed"><InlineContent text={paragraph.join(' ')} /></p>);
  }

  return <div className="space-y-2">{blocks}</div>;
}

export default function AgentMessageContent({ content }) {
  if (!content) return null;
  const parsedJson = parseJson(content);
  if (parsedJson.valid) return <StructuredJson value={parsedJson.value} />;
  return <MarkdownContent content={content} />;
}

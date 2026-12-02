import React, { useEffect, useState } from 'react';
import { FileDown, Sparkles } from 'lucide-react';
import { apiFetch, formatDateTime, formatINR } from '../api';
import { useApp } from '../context/AppContext';

export default function ReturnsPage() {
  const { syncVersion, openAgentWithPrompt } = useApp();
  const [data, setData] = useState(null);

  useEffect(() => {
    apiFetch('/api/returns').then(setData).catch(() => {});
  }, [syncVersion]);

  const records = [...(data?.exchanges || []), ...(data?.returns || [])].sort(
    (a, b) => new Date(b.created_at) - new Date(a.created_at)
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">Returns &amp; Exchanges</h1>
          <p className="text-xs text-charcoal/65 dark:text-beige/65">
            Policy-validated returns and size/variant exchanges processed via the Central AI Agent.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {[
            { label: 'Process Return with AI', prompt: 'Process a return for an item on order ORD-1025 and check its condition.' },
            { label: 'Process Exchange with AI', prompt: 'Ramesh purchased an L-size Blue Cotton Casual Shirt on ORD-1025. Exchange 1 unit with XL size (returned item is resellable).' },
            { label: 'Check Return Eligibility', prompt: 'Check return eligibility for order ORD-1025.' },
            { label: 'Review Pending Returns', prompt: 'Summarize all recent returns, damaged items, and exchanges.' },
          ].map((b) => (
            <button
              key={b.label}
              onClick={() => openAgentWithPrompt(b.prompt, false)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-navy dark:bg-gold text-ivory dark:text-navy px-3 py-2 text-xs font-semibold hover:opacity-90 transition"
            >
              <Sparkles className="h-3.5 w-3.5 text-gold dark:text-navy" />
              {b.label}
            </button>
          ))}
        </div>
      </div>

      <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] shadow-luxury overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
              <th className="px-4 py-3">ID</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Order</th>
              <th className="px-4 py-3">Customer</th>
              <th className="px-4 py-3">Original Item</th>
              <th className="px-4 py-3">Replacement</th>
              <th className="px-4 py-3">Condition</th>
              <th className="px-4 py-3">Refund / Diff</th>
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Receipt</th>
            </tr>
          </thead>
          <tbody>
            {records.length === 0 ? (
              <tr>
                <td colSpan={10} className="px-4 py-8 text-center opacity-60">No returns or exchanges recorded yet.</td>
              </tr>
            ) : (
              records.map((r) => (
                <tr key={r.record_number} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-3 font-bold text-navy dark:text-gold">{r.record_number}</td>
                  <td className="px-4 py-3">{r.type}</td>
                  <td className="px-4 py-3 font-mono">{r.order_number}</td>
                  <td className="px-4 py-3">{r.customer_name}</td>
                  <td className="px-4 py-3">{r.quantity}× {r.original_product}</td>
                  <td className="px-4 py-3">{r.replacement_product || '—'}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      r.condition === 'DAMAGED' ? 'bg-red-100 text-red-700' : 'bg-emerald-100 text-emerald-800'
                    }`}>
                      {r.condition}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-semibold">{formatINR(r.refund_amount || r.price_difference)}</td>
                  <td className="px-4 py-3 opacity-65">{formatDateTime(r.created_at)}</td>
                  <td className="px-4 py-3">
                    {r.pdf_url ? (
                      <a href={r.pdf_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-navy dark:text-gold hover:underline">
                        <FileDown className="h-3.5 w-3.5" /> PDF
                      </a>
                    ) : '—'}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

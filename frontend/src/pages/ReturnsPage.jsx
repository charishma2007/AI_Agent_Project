import React, { useEffect, useState } from 'react';
import { FileDown, Sparkles } from 'lucide-react';
import { apiFetch, formatDateTime, formatINR } from '../api';
import DocLanguagePicker from '../components/DocLanguagePicker';
import { useApp } from '../context/AppContext';

export default function ReturnsPage() {
  const { syncVersion, openAgentWithPrompt, openDocumentPdf, t, tStatus } = useApp();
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
          <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">{t('returns.title')}</h1>
          <p className="text-xs text-charcoal/65 dark:text-beige/65">{t('returns.subtitle')}</p>
        </div>

        <div className="flex flex-wrap gap-2">
          {[
            { label: t('returns.btnReturn'), prompt: 'Process a return for an item on order ORD-1025 and check its condition.' },
            { label: t('returns.btnExchange'), prompt: 'Ramesh purchased an L-size Blue Cotton Casual Shirt on ORD-1025. Exchange 1 unit with XL size (returned item is resellable).' },
            { label: t('returns.btnEligibility'), prompt: 'Check return eligibility for order ORD-1025.' },
            { label: t('returns.btnReview'), prompt: 'Summarize all recent returns, damaged items, and exchanges.' },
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

      <div className="flex justify-end">
        <DocLanguagePicker />
      </div>

      <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] shadow-luxury overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
              <th className="px-4 py-3">{t('returns.colId')}</th>
              <th className="px-4 py-3">{t('returns.colType')}</th>
              <th className="px-4 py-3">{t('returns.colOrder')}</th>
              <th className="px-4 py-3">{t('returns.colCustomer')}</th>
              <th className="px-4 py-3">{t('returns.colOriginal')}</th>
              <th className="px-4 py-3">{t('returns.colReplacement')}</th>
              <th className="px-4 py-3">{t('returns.colCondition')}</th>
              <th className="px-4 py-3">{t('returns.colRefundDiff')}</th>
              <th className="px-4 py-3">{t('returns.colDate')}</th>
              <th className="px-4 py-3">{t('returns.colReceipt')}</th>
            </tr>
          </thead>
          <tbody>
            {records.length === 0 ? (
              <tr>
                <td colSpan={10} className="px-4 py-8 text-center opacity-60">{t('returns.empty')}</td>
              </tr>
            ) : (
              records.map((r) => (
                <tr key={r.record_number} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-3 font-bold text-navy dark:text-gold">{r.record_number}</td>
                  <td className="px-4 py-3">{tStatus(r.type)}</td>
                  <td className="px-4 py-3 font-mono">{r.order_number}</td>
                  <td className="px-4 py-3">{r.customer_name}</td>
                  <td className="px-4 py-3">{r.quantity}× {r.original_product}</td>
                  <td className="px-4 py-3">{r.replacement_product || '—'}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      r.condition === 'DAMAGED' ? 'bg-red-100 text-red-700' : 'bg-emerald-100 text-emerald-800'
                    }`}>
                      {tStatus(r.condition)}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-semibold">{formatINR(r.refund_amount || r.price_difference)}</td>
                  <td className="px-4 py-3 opacity-65">{formatDateTime(r.created_at)}</td>
                  <td className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => openDocumentPdf(r.type === 'Exchange' ? 'exchange' : 'return', r.record_number)}
                      className="inline-flex items-center gap-1 font-semibold text-navy dark:text-gold hover:underline"
                    >
                      <FileDown className="h-3.5 w-3.5" /> {t('common.pdf')}
                    </button>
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

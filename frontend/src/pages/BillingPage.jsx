import React, { useEffect, useState } from 'react';
import { FileDown, Sparkles } from 'lucide-react';
import { apiFetch, formatDateTime, formatINR } from '../api';
import DocLanguagePicker from '../components/DocLanguagePicker';
import { useApp } from '../context/AppContext';

export default function BillingPage() {
  const { syncVersion, openAgentWithPrompt, openDocumentPdf, t, tStatus } = useApp();
  const [data, setData] = useState(null);
  const [tab, setTab] = useState('quotations');

  useEffect(() => {
    apiFetch('/api/billing').then(setData).catch(() => {});
  }, [syncVersion]);

  const summary = data?.financial_summary || {};
  const rules = data?.pricing_rules || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">{t('billing.title')}</h1>
          <p className="text-xs text-charcoal/65 dark:text-beige/65">
            {t('billing.subtitle', {
              t1d: rules.tier1_discount ?? 5,
              t1q: rules.tier1_qty ?? 25,
              t2d: rules.tier2_discount ?? 10,
              t2q: rules.tier2_qty ?? 75,
            })}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {[
            { label: t('billing.btnQuotation'), prompt: 'Generate a wholesale quotation for Sri Garments for 50 Embroidered Anarkali Sets.' },
            { label: t('billing.btnInvoice'), prompt: 'Generate the invoice for order ORD-1025.' },
            { label: t('billing.btnBulkPrice'), prompt: 'Calculate wholesale bulk pricing for 75 Navy Pique Polo T-Shirts.' },
            { label: t('billing.btnProfitMargin'), prompt: 'Analyze profit margin for Embroidered Anarkali Set in retail and wholesale modes.' },
            { label: t('billing.btnRecordPayment'), prompt: 'Ramesh paid ₹5,000 towards order ORD-1025.' },
            { label: t('billing.btnPendingPayments'), prompt: 'Check all outstanding and overdue customer payments.' },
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

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs opacity-65">{t('billing.totalInvoiced')}</div>
          <div className="mt-1 font-serif text-xl font-bold">{formatINR(summary.total_invoiced)}</div>
        </div>
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs opacity-65">{t('billing.collectedPayments')}</div>
          <div className="mt-1 font-serif text-xl font-bold text-emerald-700 dark:text-emerald-400">{formatINR(summary.total_collected)}</div>
        </div>
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs opacity-65">{t('billing.outstandingBalance')}</div>
          <div className="mt-1 font-serif text-xl font-bold text-red-600">{formatINR(summary.total_outstanding)}</div>
        </div>
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs opacity-65">{t('billing.quotationsIssued')}</div>
          <div className="mt-1 font-serif text-xl font-bold">{summary.quotation_count ?? 0}</div>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          {[
            { key: 'quotations', label: `${t('billing.tabQuotations')} (${data?.quotations?.length || 0})` },
            { key: 'invoices', label: `${t('billing.tabInvoices')} (${data?.invoices?.length || 0})` },
            { key: 'payments', label: `${t('billing.tabPayments')} (${data?.payments?.length || 0})` },
            { key: 'outstanding', label: `${t('billing.tabOutstanding')} (${data?.outstanding_payments?.length || 0})` },
          ].map((tb) => (
            <button
              key={tb.key}
              onClick={() => setTab(tb.key)}
              className={`rounded-xl px-4 py-2 text-xs font-semibold ${tab === tb.key ? 'bg-navy text-ivory dark:bg-gold dark:text-navy' : 'border border-beige dark:border-white/15'}`}
            >
              {tb.label}
            </button>
          ))}
        </div>

        <DocLanguagePicker />
      </div>

      <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] shadow-luxury overflow-x-auto">
        {tab === 'quotations' && (
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">{t('billing.colQuoteNo')}</th>
                <th className="px-4 py-3">{t('billing.colCustomer')}</th>
                <th className="px-4 py-3">{t('billing.colDiscount')}</th>
                <th className="px-4 py-3">{t('billing.colTotal')}</th>
                <th className="px-4 py-3">{t('billing.colStatus')}</th>
                <th className="px-4 py-3">{t('billing.colStockNote')}</th>
                <th className="px-4 py-3">{t('billing.colPdf')}</th>
              </tr>
            </thead>
            <tbody>
              {(data?.quotations || []).map((q) => (
                <tr key={q.id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-3 font-bold text-navy dark:text-gold">{q.quotation_number}</td>
                  <td className="px-4 py-3 font-medium">{q.customer_name}</td>
                  <td className="px-4 py-3">{q.discount_percent}% (-{formatINR(q.discount_amount)})</td>
                  <td className="px-4 py-3 font-bold">{formatINR(q.total_amount)}</td>
                  <td className="px-4 py-3">{tStatus(q.status)}</td>
                  <td className="px-4 py-3 max-w-xs text-[11px] text-amber-700 dark:text-amber-300">
                    {q.has_stock_warning ? q.stock_warning_notes : t('billing.stockAvailable')}
                  </td>
                  <td className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => openDocumentPdf('quotation', q.quotation_number)}
                      className="inline-flex items-center gap-1 font-semibold text-navy dark:text-gold hover:underline"
                    >
                      <FileDown className="h-3.5 w-3.5" /> {t('common.pdf')}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === 'invoices' && (
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">{t('billing.colInvoiceNo')}</th>
                <th className="px-4 py-3">{t('billing.colOrderNo')}</th>
                <th className="px-4 py-3">{t('billing.colCustomer')}</th>
                <th className="px-4 py-3">{t('billing.colTotal')}</th>
                <th className="px-4 py-3">{t('billing.colPaid')}</th>
                <th className="px-4 py-3">{t('billing.colBalanceDue')}</th>
                <th className="px-4 py-3">{t('billing.colIssued')}</th>
                <th className="px-4 py-3">{t('billing.colPdf')}</th>
              </tr>
            </thead>
            <tbody>
              {(data?.invoices || []).map((inv) => (
                <tr key={inv.id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-3 font-bold text-navy dark:text-gold">{inv.invoice_number}</td>
                  <td className="px-4 py-3 font-mono">{inv.order_number}</td>
                  <td className="px-4 py-3">{inv.customer_name}</td>
                  <td className="px-4 py-3 font-semibold">{formatINR(inv.total_amount)}</td>
                  <td className="px-4 py-3 text-emerald-600">{formatINR(inv.paid_amount)}</td>
                  <td className="px-4 py-3 font-bold text-red-600">{formatINR(inv.balance_due)}</td>
                  <td className="px-4 py-3 opacity-65">{formatDateTime(inv.issued_at)}</td>
                  <td className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => openDocumentPdf('invoice', inv.invoice_number)}
                      className="inline-flex items-center gap-1 font-semibold text-navy dark:text-gold hover:underline"
                    >
                      <FileDown className="h-3.5 w-3.5" /> {t('common.pdf')}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === 'payments' && (
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">{t('billing.colPaymentNo')}</th>
                <th className="px-4 py-3">{t('billing.colOrderNo')}</th>
                <th className="px-4 py-3">{t('billing.colCustomer')}</th>
                <th className="px-4 py-3">{t('billing.colAmount')}</th>
                <th className="px-4 py-3">{t('billing.colMethod')}</th>
                <th className="px-4 py-3">{t('billing.colNote')}</th>
                <th className="px-4 py-3">{t('billing.colDate')}</th>
                <th className="px-4 py-3">{t('billing.colReceipt')}</th>
              </tr>
            </thead>
            <tbody>
              {(data?.payments || []).map((p) => (
                <tr key={p.id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-3 font-bold">{p.payment_number}</td>
                  <td className="px-4 py-3 font-mono">{p.order_number}</td>
                  <td className="px-4 py-3">{p.customer_name}</td>
                  <td className="px-4 py-3 font-bold text-emerald-700 dark:text-emerald-400">{formatINR(p.amount)}</td>
                  <td className="px-4 py-3">{p.payment_method}</td>
                  <td className="px-4 py-3 opacity-75">{p.reference_note}</td>
                  <td className="px-4 py-3 opacity-65">{formatDateTime(p.recorded_at)}</td>
                  <td className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => openDocumentPdf('payment', p.payment_number)}
                      className="inline-flex items-center gap-1 font-semibold text-navy dark:text-gold hover:underline"
                    >
                      <FileDown className="h-3.5 w-3.5" /> {t('common.pdf')}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === 'outstanding' && (
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">{t('billing.colOrderNo')}</th>
                <th className="px-4 py-3">{t('billing.colCustomer')}</th>
                <th className="px-4 py-3">{t('billing.colTotal')}</th>
                <th className="px-4 py-3">{t('billing.colPaid')}</th>
                <th className="px-4 py-3">{t('billing.colBalanceDue')}</th>
                <th className="px-4 py-3">{t('billing.colStatus')}</th>
                <th className="px-4 py-3">{t('billing.colAction')}</th>
              </tr>
            </thead>
            <tbody>
              {(data?.outstanding_payments || []).map((o) => (
                <tr key={o.order_id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-3 font-bold">{o.order_number}</td>
                  <td className="px-4 py-3">
                    <div className="font-medium">{o.business_name || o.customer_name}</div>
                    <div className="text-[11px] opacity-65">{o.customer_phone}</div>
                  </td>
                  <td className="px-4 py-3">{formatINR(o.total_amount)}</td>
                  <td className="px-4 py-3">{formatINR(o.paid_amount)}</td>
                  <td className="px-4 py-3 font-bold text-red-600">{formatINR(o.balance_due)}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${o.is_overdue ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-800'}`}>
                      {o.is_overdue ? t('billing.overdue') : t('billing.pending')}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <button
                      onClick={() => openAgentWithPrompt(`Record a payment towards order ${o.order_number} for ${o.customer_name}.`, false)}
                      className="text-navy dark:text-gold font-semibold hover:underline"
                    >
                      {t('billing.recordViaAi')}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

import React, { useEffect, useState } from 'react';
import { FileDown, Sparkles } from 'lucide-react';
import { apiFetch, formatDateTime, formatINR } from '../api';
import DocLanguagePicker from '../components/DocLanguagePicker';
import { useApp } from '../context/AppContext';

export default function SuppliersPage() {
  const { syncVersion, openAgentWithPrompt, openDocumentPdf, t, tStatus } = useApp();
  const [data, setData] = useState(null);
  const [tab, setTab] = useState('pos');

  useEffect(() => {
    apiFetch('/api/suppliers').then(setData).catch(() => {});
  }, [syncVersion]);

  const suppliers = data?.suppliers || [];
  const pos = data?.purchase_orders || [];
  const restock = data?.restock_plan || { items: [] };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">{t('suppliers.title')}</h1>
          <p className="text-xs text-charcoal/65 dark:text-beige/65">{t('suppliers.subtitle')}</p>
        </div>

        <div className="flex flex-wrap gap-2">
          {[
            { label: t('suppliers.btnAdd'), prompt: 'Add a new textile supplier with contact person and phone number.' },
            { label: t('suppliers.btnRestock'), prompt: 'Prepare a restock plan for all low-stock clothing products.' },
            { label: t('suppliers.btnCompare'), prompt: 'Find the best supplier for purchasing 50 Blue Cotton Casual Shirts.' },
            { label: t('suppliers.btnPo'), prompt: 'Create a purchase order for 50 Blue Cotton Casual Shirts from Supplier B.' },
            { label: t('suppliers.btnReceive'), prompt: 'Received all 50 shirts from purchase order PO-1001.' },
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

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          {[
            { key: 'pos', label: `${t('suppliers.tabPos')} (${pos.length})` },
            { key: 'restock', label: `${t('suppliers.tabRestock')} (${restock.items?.length || 0})` },
            { key: 'suppliers', label: `${t('suppliers.tabSuppliers')} (${suppliers.length})` },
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
        {tab === 'pos' && (
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">{t('suppliers.colPoNo')}</th>
                <th className="px-4 py-3">{t('suppliers.colSupplier')}</th>
                <th className="px-4 py-3">{t('suppliers.colItems')}</th>
                <th className="px-4 py-3">{t('suppliers.colTotalCost')}</th>
                <th className="px-4 py-3">{t('suppliers.colExpected')}</th>
                <th className="px-4 py-3">{t('suppliers.colStatus')}</th>
                <th className="px-4 py-3">{t('suppliers.colPdf')}</th>
              </tr>
            </thead>
            <tbody>
              {pos.map((po) => (
                <tr key={po.id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-3 font-bold text-navy dark:text-gold">{po.po_number}</td>
                  <td className="px-4 py-3 font-medium">{po.supplier_name}</td>
                  <td className="px-4 py-3">
                    {po.items.map((it, idx) => (
                      <div key={idx} className="text-[11px]">
                        {it.ordered_qty}× {it.product_name} ({it.size}) — {t('suppliers.recv')}: {it.received_qty}/{it.ordered_qty}
                      </div>
                    ))}
                  </td>
                  <td className="px-4 py-3 font-bold">{formatINR(po.total_amount)}</td>
                  <td className="px-4 py-3">{formatDateTime(po.expected_delivery_date)}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      po.status === 'Received' ? 'bg-emerald-100 text-emerald-800' :
                      po.is_overdue ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-800'
                    }`}>
                      {po.is_overdue ? t('suppliers.overdue') : tStatus(po.status)}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => openDocumentPdf('purchase_order', po.po_number)}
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

        {tab === 'restock' && (
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">{t('suppliers.colVariant')}</th>
                <th className="px-4 py-3">{t('suppliers.colAvailable')}</th>
                <th className="px-4 py-3">{t('suppliers.colTarget')}</th>
                <th className="px-4 py-3">{t('suppliers.colOrderQty')}</th>
                <th className="px-4 py-3">{t('suppliers.colBestSupplier')}</th>
                <th className="px-4 py-3">{t('suppliers.colUnitCost')}</th>
                <th className="px-4 py-3">{t('suppliers.colEstTotal')}</th>
              </tr>
            </thead>
            <tbody>
              {(restock.items || []).map((r) => (
                <tr key={r.variant_id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-2.5 font-medium">{r.product_name} ({r.size}, {r.color})</td>
                  <td className="px-4 py-2.5 text-red-600 font-bold">{r.stock_qty}</td>
                  <td className="px-4 py-2.5">{r.target_stock_qty}</td>
                  <td className="px-4 py-2.5 font-bold text-navy dark:text-gold">{r.recommended_order_qty}</td>
                  <td className="px-4 py-2.5">{r.recommended_supplier_name}</td>
                  <td className="px-4 py-2.5">{formatINR(r.unit_cost)}</td>
                  <td className="px-4 py-2.5 font-semibold">{formatINR(r.estimated_line_cost)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === 'suppliers' && (
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">{t('suppliers.colCode')}</th>
                <th className="px-4 py-3">{t('suppliers.colSupplier')}</th>
                <th className="px-4 py-3">{t('suppliers.colContact')}</th>
                <th className="px-4 py-3">{t('suppliers.colLeadTime')}</th>
                <th className="px-4 py-3">{t('suppliers.colRating')}</th>
                <th className="px-4 py-3">{t('suppliers.colCatalog')}</th>
              </tr>
            </thead>
            <tbody>
              {suppliers.map((s) => (
                <tr key={s.id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-3 font-mono">{s.supplier_code}</td>
                  <td className="px-4 py-3 font-semibold">{s.name}</td>
                  <td className="px-4 py-3">{s.contact_person} • {s.phone}</td>
                  <td className="px-4 py-3">{s.lead_time_days} {t('suppliers.days')}</td>
                  <td className="px-4 py-3">{s.rating > 0 ? `★ ${s.rating}` : '—'}</td>
                  <td className="px-4 py-3">{s.products_supplied?.length || 0} {t('suppliers.productsCount')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

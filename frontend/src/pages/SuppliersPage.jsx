import React, { useEffect, useState } from 'react';
import { FileDown, Sparkles } from 'lucide-react';
import { apiFetch, formatDateTime, formatINR } from '../api';
import { useApp } from '../context/AppContext';

export default function SuppliersPage() {
  const { syncVersion, openAgentWithPrompt } = useApp();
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
          <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">Suppliers &amp; Restocking</h1>
          <p className="text-xs text-charcoal/65 dark:text-beige/65">
            Compare supplier pricing, prepare replenishment plans, and confirm physical stock receipts via AI.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {[
            { label: 'Add Supplier with AI', prompt: 'Add a new textile supplier with contact person and phone number.' },
            { label: 'Prepare Restock Plan', prompt: 'Prepare a restock plan for all low-stock clothing products.' },
            { label: 'Compare Suppliers', prompt: 'Find the best supplier for purchasing 50 Blue Cotton Casual Shirts.' },
            { label: 'Generate Purchase Order', prompt: 'Create a purchase order for 50 Blue Cotton Casual Shirts from Supplier B.' },
            { label: 'Record Received Stock', prompt: 'Received all 50 shirts from purchase order PO-1001.' },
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

      <div className="flex flex-wrap gap-2">
        {[
          { key: 'pos', label: `Purchase Orders (${pos.length})` },
          { key: 'restock', label: `Restock Requirements (${restock.items?.length || 0})` },
          { key: 'suppliers', label: `Suppliers (${suppliers.length})` },
        ].map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`rounded-xl px-4 py-2 text-xs font-semibold ${tab === t.key ? 'bg-navy text-ivory dark:bg-gold dark:text-navy' : 'border border-beige dark:border-white/15'}`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] shadow-luxury overflow-x-auto">
        {tab === 'pos' && (
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">PO #</th>
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Items</th>
                <th className="px-4 py-3">Total Cost</th>
                <th className="px-4 py-3">Expected Delivery</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">PDF</th>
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
                        {it.ordered_qty}× {it.product_name} ({it.size}) — Recv: {it.received_qty}/{it.ordered_qty}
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
                      {po.is_overdue ? 'Overdue' : po.status}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    {po.pdf_url && (
                      <a href={po.pdf_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-navy dark:text-gold hover:underline">
                        <FileDown className="h-3.5 w-3.5" /> PDF
                      </a>
                    )}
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
                <th className="px-4 py-3">Product / Variant</th>
                <th className="px-4 py-3">Available</th>
                <th className="px-4 py-3">Target</th>
                <th className="px-4 py-3">Order Qty</th>
                <th className="px-4 py-3">Best Supplier</th>
                <th className="px-4 py-3">Unit Cost</th>
                <th className="px-4 py-3">Est. Total</th>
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
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Contact</th>
                <th className="px-4 py-3">Lead Time</th>
                <th className="px-4 py-3">Rating</th>
                <th className="px-4 py-3">Catalog Items</th>
              </tr>
            </thead>
            <tbody>
              {suppliers.map((s) => (
                <tr key={s.id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-3 font-mono">{s.supplier_code}</td>
                  <td className="px-4 py-3 font-semibold">{s.name}</td>
                  <td className="px-4 py-3">{s.contact_person} • {s.phone}</td>
                  <td className="px-4 py-3">{s.lead_time_days} days</td>
                  <td className="px-4 py-3">★ {s.rating}</td>
                  <td className="px-4 py-3">{s.products_supplied?.length || 0} products</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

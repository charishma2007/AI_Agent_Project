import React, { useEffect, useState } from 'react';
import { FileDown, Sparkles, Users } from 'lucide-react';
import { apiFetch, formatDateTime, formatINR } from '../api';
import { useApp } from '../context/AppContext';

export default function OrdersPage() {
  const { syncVersion, openAgentWithPrompt } = useApp();
  const [data, setData] = useState(null);
  const [tab, setTab] = useState('orders');
  const [statusFilter, setStatusFilter] = useState('');

  useEffect(() => {
    const params = new URLSearchParams();
    if (statusFilter) params.set('status', statusFilter);
    apiFetch(`/api/orders?${params.toString()}`).then(setData).catch(() => {});
  }, [statusFilter, syncVersion]);

  const orders = data?.orders || [];
  const customers = data?.customers || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">Orders &amp; Internal Customers</h1>
          <p className="text-xs text-charcoal/65 dark:text-beige/65">
            Retail and wholesale orders managed exclusively by the business owner through the AI Agent.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {[
            { label: 'Create Order with AI', prompt: 'Create an order for Ramesh for 5 XL Blue Cotton Casual Shirts and generate the invoice.' },
            { label: 'Review Pending Orders', prompt: 'Review all pending and processing orders.' },
            { label: 'Update Order Status', prompt: 'Update status of order ORD-1028 to Confirmed.' },
            { label: 'Cancel Order with AI', prompt: 'Cancel order ORD-1028 and restore inventory.' },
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

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          <button
            onClick={() => setTab('orders')}
            className={`rounded-xl px-4 py-2 text-xs font-semibold ${tab === 'orders' ? 'bg-navy text-ivory dark:bg-gold dark:text-navy' : 'border border-beige dark:border-white/15'}`}
          >
            Orders ({orders.length})
          </button>
          <button
            onClick={() => setTab('customers')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold ${tab === 'customers' ? 'bg-navy text-ivory dark:bg-gold dark:text-navy' : 'border border-beige dark:border-white/15'}`}
          >
            <Users className="h-3.5 w-3.5" /> Internal Customers ({customers.length})
          </button>
        </div>

        {tab === 'orders' && (
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] px-3 py-1.5 text-xs"
          >
            <option value="">All Order Statuses</option>
            {['Pending', 'Confirmed', 'Processing', 'Ready for Pickup', 'Completed', 'Cancelled'].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        )}
      </div>

      {tab === 'orders' ? (
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] shadow-luxury overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">Order ID</th>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">Mode</th>
                <th className="px-4 py-3">Products</th>
                <th className="px-4 py-3">Total</th>
                <th className="px-4 py-3">Payment</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Invoice</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-3 font-bold text-navy dark:text-gold">{o.order_number}</td>
                  <td className="px-4 py-3">
                    <div className="font-semibold">{o.customer_business || o.customer_name}</div>
                    <div className="text-[11px] opacity-65">{o.customer_phone}</div>
                  </td>
                  <td className="px-4 py-3 capitalize">{o.order_type}</td>
                  <td className="px-4 py-3">
                    {o.items.map((it) => (
                      <div key={it.id} className="text-[11px]">
                        {it.quantity}× {it.product_name} ({it.size}, {it.color})
                      </div>
                    ))}
                  </td>
                  <td className="px-4 py-3 font-bold">{formatINR(o.total_amount)}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      o.payment_status === 'Paid' ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                    }`}>
                      {o.payment_status}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      o.status === 'Completed' ? 'bg-emerald-100 text-emerald-800' :
                      o.status === 'Cancelled' ? 'bg-red-100 text-red-700' :
                      'bg-navy/10 text-navy dark:bg-gold/20 dark:text-gold'
                    }`}>
                      {o.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 opacity-65">{formatDateTime(o.created_at)}</td>
                  <td className="px-4 py-3">
                    {o.invoice_pdf_url ? (
                      <a href={o.invoice_pdf_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-navy dark:text-gold font-semibold hover:underline">
                        <FileDown className="h-3.5 w-3.5" /> PDF
                      </a>
                    ) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] shadow-luxury overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Name / Business</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Contact</th>
                <th className="px-4 py-3">Orders</th>
                <th className="px-4 py-3">Total Purchases</th>
                <th className="px-4 py-3">Outstanding</th>
              </tr>
            </thead>
            <tbody>
              {customers.map((c) => (
                <tr key={c.id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-2.5 font-mono">{c.customer_code}</td>
                  <td className="px-4 py-2.5">
                    <div className="font-semibold">{c.business_name || c.name}</div>
                    {c.business_name && <div className="text-[11px] opacity-65">Contact: {c.name}</div>}
                  </td>
                  <td className="px-4 py-2.5 capitalize">{c.customer_type}</td>
                  <td className="px-4 py-2.5">{c.phone || '—'}</td>
                  <td className="px-4 py-2.5">{c.order_count}</td>
                  <td className="px-4 py-2.5 font-semibold">{formatINR(c.total_spent)}</td>
                  <td className={`px-4 py-2.5 font-bold ${c.outstanding_balance > 0 ? 'text-red-600' : 'text-emerald-600'}`}>
                    {formatINR(c.outstanding_balance)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

import React, { useEffect, useState } from 'react';
import { AlertTriangle, Search, Sparkles } from 'lucide-react';
import { apiFetch, formatDateTime } from '../api';
import ProductPhoto from '../components/ProductPhoto';
import { useApp } from '../context/AppContext';

export default function InventoryPage() {
  const { syncVersion, openAgentWithPrompt, t, tStatus } = useApp();
  const [data, setData] = useState(null);
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [tab, setTab] = useState('stock');

  useEffect(() => {
    const params = new URLSearchParams();
    if (query) params.set('query', query);
    if (statusFilter) params.set('status', statusFilter);
    apiFetch(`/api/inventory?${params.toString()}`).then(setData).catch(() => {});
  }, [query, statusFilter, syncVersion]);

  const variants = data?.variants || [];
  const summary = data?.summary || {};
  const transactions = data?.transactions || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">{t('inventory.title')}</h1>
          <p className="text-xs text-charcoal/65 dark:text-beige/65">{t('inventory.subtitle')}</p>
        </div>

        <div className="flex flex-wrap gap-2">
          {[
            { label: t('inventory.btnUpdate'), prompt: 'Add 20 XL Blue Cotton Casual Shirts to inventory.' },
            { label: t('inventory.btnCheck'), prompt: "Check stock availability for Women's Printed Tunic in Ivory." },
            { label: t('inventory.btnLow'), prompt: 'Identify all low-stock and out-of-stock clothing variants.' },
            { label: t('inventory.btnUnsold'), prompt: 'Analyze products unsold for over 90 days and suggest clearance discounts.' },
            { label: t('inventory.btnRestock'), prompt: 'Prepare a restock plan for all low-stock clothing products.' },
          ].map((btn) => (
            <button
              key={btn.label}
              onClick={() => openAgentWithPrompt(btn.prompt, false)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-navy hover:bg-navy/90 dark:bg-gold dark:text-navy px-3 py-2 text-xs font-semibold text-ivory transition"
            >
              <Sparkles className="h-3.5 w-3.5 text-gold dark:text-navy" />
              {btn.label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs opacity-65">{t('inventory.totalVariants')}</div>
          <div className="mt-1 font-serif text-xl font-bold">{summary.total_variants ?? 0}</div>
        </div>
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs opacity-65">{t('inventory.totalUnits')}</div>
          <div className="mt-1 font-serif text-xl font-bold">{summary.total_units ?? 0}</div>
        </div>
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs text-amber-600">{t('inventory.lowStock')}</div>
          <div className="mt-1 font-serif text-xl font-bold text-amber-600">{summary.low_stock_count ?? 0}</div>
        </div>
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs text-red-600">{t('inventory.outOfStock')}</div>
          <div className="mt-1 font-serif text-xl font-bold text-red-600">{summary.out_of_stock_count ?? 0}</div>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setTab('stock')}
            className={`rounded-xl px-4 py-2 text-xs font-semibold transition ${
              tab === 'stock' ? 'bg-navy text-ivory dark:bg-gold dark:text-navy' : 'border border-beige dark:border-white/15'
            }`}
          >
            {t('inventory.tabLevels')}
          </button>
          <button
            onClick={() => setTab('history')}
            className={`rounded-xl px-4 py-2 text-xs font-semibold transition ${
              tab === 'history' ? 'bg-navy text-ivory dark:bg-gold dark:text-navy' : 'border border-beige dark:border-white/15'
            }`}
          >
            {t('inventory.tabHistory')} ({transactions.length})
          </button>
        </div>

        {tab === 'stock' && (
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="h-3.5 w-3.5 absolute left-3 top-1/2 -translate-y-1/2 opacity-50" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t('inventory.searchPlaceholder')}
                className="rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] pl-8 pr-3 py-1.5 text-xs outline-none focus:border-gold"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] px-3 py-1.5 text-xs"
            >
              <option value="">{t('inventory.allStatuses')}</option>
              <option value="In Stock">{t('inventory.inStock')}</option>
              <option value="Low Stock">{t('inventory.lowStockStatus')}</option>
              <option value="Out of Stock">{t('inventory.outOfStockStatus')}</option>
            </select>
          </div>
        )}
      </div>

      {tab === 'stock' ? (
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] shadow-luxury overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">{t('inventory.colProduct')}</th>
                <th className="px-4 py-3">{t('inventory.colSku')}</th>
                <th className="px-4 py-3">{t('inventory.colCategory')}</th>
                <th className="px-4 py-3">{t('inventory.colSize')}</th>
                <th className="px-4 py-3">{t('inventory.colColor')}</th>
                <th className="px-4 py-3">{t('inventory.colAvailable')}</th>
                <th className="px-4 py-3">{t('inventory.colThreshold')}</th>
                <th className="px-4 py-3">{t('inventory.colStatus')}</th>
                <th className="px-4 py-3">{t('inventory.colLastUpdated')}</th>
              </tr>
            </thead>
            <tbody>
              {variants.map((v) => (
                <tr key={v.variant_id} className="border-t border-beige/60 dark:border-white/5 hover:bg-ivory/40 dark:hover:bg-white/5">
                  <td className="px-4 py-2.5 flex items-center gap-2.5">
                    <ProductPhoto
                      src={v.image_url}
                      alt={v.product_name}
                      className="h-9 w-9 rounded-lg object-cover border border-beige"
                      fallbackClassName="flex h-9 w-9 items-center justify-center rounded-lg border border-beige bg-softBlue/60 text-slate-400 dark:bg-[#0D1321] dark:text-beige/45"
                      iconClassName="h-4 w-4"
                    />
                    <span className="font-semibold">{v.product_name}</span>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px]">{v.sku}</td>
                  <td className="px-4 py-2.5">{v.category}</td>
                  <td className="px-4 py-2.5 font-medium">{v.size}</td>
                  <td className="px-4 py-2.5">{v.color}</td>
                  <td className="px-4 py-2.5 font-bold">{v.stock_qty}</td>
                  <td className="px-4 py-2.5 opacity-70">{v.low_stock_threshold}</td>
                  <td className="px-4 py-2.5">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        v.status === 'In Stock'
                          ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300'
                          : v.status === 'Low Stock'
                          ? 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300'
                          : 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300'
                      }`}
                    >
                      {v.status === 'Low Stock' && <AlertTriangle className="h-3 w-3" />}
                      {tStatus(v.status)}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 opacity-65">{formatDateTime(v.updated_at)}</td>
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
                <th className="px-4 py-3">{t('inventory.colSku')}</th>
                <th className="px-4 py-3">{t('inventory.colProduct')}</th>
                <th className="px-4 py-3">{t('inventory.colChange')}</th>
                <th className="px-4 py-3">{t('inventory.colPrevNew')}</th>
                <th className="px-4 py-3">{t('inventory.colType')}</th>
                <th className="px-4 py-3">{t('inventory.colReason')}</th>
                <th className="px-4 py-3">{t('inventory.colDate')}</th>
              </tr>
            </thead>
            <tbody>
              {transactions.map((tx) => (
                <tr key={tx.id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-2.5 font-mono">{tx.sku}</td>
                  <td className="px-4 py-2.5 font-medium">{tx.product_name} ({tx.size})</td>
                  <td className={`px-4 py-2.5 font-bold ${tx.change_qty >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>
                    {tx.change_qty >= 0 ? `+${tx.change_qty}` : tx.change_qty}
                  </td>
                  <td className="px-4 py-2.5">{tx.previous_qty} → {tx.new_qty}</td>
                  <td className="px-4 py-2.5">{tx.reference_type}</td>
                  <td className="px-4 py-2.5">{tx.reason}</td>
                  <td className="px-4 py-2.5 opacity-65">{formatDateTime(tx.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

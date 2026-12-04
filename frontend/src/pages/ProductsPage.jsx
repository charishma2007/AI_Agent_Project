import React, { useEffect, useState } from 'react';
import { Grid, List, Search, Sparkles } from 'lucide-react';
import { apiFetch, formatINR } from '../api';
import ProductPhoto from '../components/ProductPhoto';
import { useApp } from '../context/AppContext';

export default function ProductsPage() {
  const { syncVersion, openAgentWithPrompt, t } = useApp();
  const [data, setData] = useState(null);
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [viewMode, setViewMode] = useState('grid');

  useEffect(() => {
    const params = new URLSearchParams();
    if (query) params.set('query', query);
    if (category) params.set('category', category);
    apiFetch(`/api/products?${params.toString()}`).then(setData).catch(() => {});
  }, [query, category, syncVersion]);

  const products = data?.products || [];
  const categories = data?.categories || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">{t('products.title')}</h1>
          <p className="text-xs text-charcoal/65 dark:text-beige/65">{t('products.subtitle')}</p>
        </div>

        <div className="flex flex-wrap gap-2">
          {[
            { label: t('products.btnAddProduct'), prompt: 'Add this product in M, L and XL sizes with 20 pieces each. (Attach an image in the drawer!)' },
            { label: t('products.btnAddCollection'), prompt: 'Create a Summer Collection with new clothing designs.' },
            { label: t('products.btnUpdateProduct'), prompt: 'Update the description or collection for a product.' },
            { label: t('products.btnChangePrice'), prompt: 'Increase the retail price of all cotton casual shirts by ₹50.' },
            { label: t('products.btnAnalyzeUnsold'), prompt: 'Analyze unsold products in my catalog and suggest clearance pricing.' },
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
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="h-3.5 w-3.5 absolute left-3 top-1/2 -translate-y-1/2 opacity-50" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t('products.searchPlaceholder')}
              className="rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] pl-8 pr-3 py-1.5 text-xs outline-none focus:border-gold"
            />
          </div>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] px-3 py-1.5 text-xs"
          >
            <option value="">{t('products.allCategories')}</option>
            {categories.map((c) => (
              <option key={c.id} value={c.name}>{c.name}</option>
            ))}
          </select>
        </div>

        <div className="inline-flex rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] p-1">
          <button
            onClick={() => setViewMode('grid')}
            className={`rounded-lg p-1.5 ${viewMode === 'grid' ? 'bg-navy text-ivory dark:bg-gold dark:text-navy' : ''}`}
          >
            <Grid className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => setViewMode('table')}
            className={`rounded-lg p-1.5 ${viewMode === 'table' ? 'bg-navy text-ivory dark:bg-gold dark:text-navy' : ''}`}
          >
            <List className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {viewMode === 'grid' ? (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-5">
          {products.map((p) => (
            <div key={p.id} className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] overflow-hidden shadow-luxury transition-shadow duration-200 hover:shadow-lg flex flex-col">
              <div className="relative h-56 bg-ivory dark:bg-[#0D1321] flex items-center justify-center overflow-hidden">
                <ProductPhoto
                  src={p.image_url}
                  alt={p.name}
                  className="h-full w-full object-cover"
                  fallbackClassName="flex h-full w-full flex-col items-center justify-center gap-2 bg-softBlue/50 text-charcoal/45 dark:bg-[#0D1321] dark:text-beige/45"
                  iconClassName="h-8 w-8"
                  fallbackLabel={t('products.imageUnavailable')}
                />
                {p.collection && (
                  <span className="absolute top-3 left-3 rounded-full bg-navy/85 text-gold px-2.5 py-0.5 text-[10px] font-semibold">
                    {p.collection}
                  </span>
                )}
                {p.is_demo && (
                  <span className="absolute top-3 right-3 rounded-full bg-white/90 dark:bg-black/60 px-2 py-0.5 text-[9px] font-semibold">
                    {t('brand.demo')}
                  </span>
                )}
              </div>
              <div className="p-4 flex-1 flex flex-col justify-between space-y-3">
                <div>
                  <div className="text-[11px] uppercase tracking-wider text-gold font-semibold">{p.category}</div>
                  <h3 className="font-serif text-base font-bold text-navy dark:text-ivory mt-0.5">{p.name}</h3>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {p.sizes.map((s) => (
                      <span key={s} className="rounded-md border border-beige dark:border-white/15 px-1.5 py-0.5 text-[10px]">
                        {s}
                      </span>
                    ))}
                    <span className="text-[10px] opacity-60 ml-1">• {p.colors.join(', ')}</span>
                  </div>
                </div>

                <div className="border-t border-beige/70 dark:border-white/10 pt-3 flex items-center justify-between text-xs">
                  <div>
                    <div className="font-bold text-navy dark:text-gold">{t('products.retail')} {formatINR(p.retail_price)}</div>
                    <div className="opacity-70 text-[11px]">{t('products.wholesale')} {formatINR(p.wholesale_price)} • {t('products.cost')} {formatINR(p.purchase_cost)}</div>
                  </div>
                  <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${p.total_stock > 0 ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300' : 'bg-red-100 text-red-700'}`}>
                    {p.total_stock} {t('products.units')}
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] shadow-luxury overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
                <th className="px-4 py-3">{t('products.colProduct')}</th>
                <th className="px-4 py-3">{t('products.colCategory')}</th>
                <th className="px-4 py-3">{t('products.colCollection')}</th>
                <th className="px-4 py-3">{t('products.colVariants')}</th>
                <th className="px-4 py-3">{t('products.colRetail')}</th>
                <th className="px-4 py-3">{t('products.colWholesale')}</th>
                <th className="px-4 py-3">{t('products.colCost')}</th>
                <th className="px-4 py-3">{t('products.colStock')}</th>
              </tr>
            </thead>
            <tbody>
              {products.map((p) => (
                <tr key={p.id} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-4 py-2.5 flex items-center gap-2.5">
                    <ProductPhoto
                      src={p.image_url}
                      alt={p.name}
                      className="h-9 w-9 rounded-lg object-cover"
                      fallbackClassName="flex h-9 w-9 items-center justify-center rounded-lg bg-softBlue/60 text-slate-400 dark:bg-[#0D1321] dark:text-beige/45"
                      iconClassName="h-4 w-4"
                    />
                    <span className="font-semibold">{p.name}</span>
                  </td>
                  <td className="px-4 py-2.5">{p.category}</td>
                  <td className="px-4 py-2.5">{p.collection || '—'}</td>
                  <td className="px-4 py-2.5">{p.sizes.join(', ')} • {p.colors.join(', ')}</td>
                  <td className="px-4 py-2.5 font-semibold">{formatINR(p.retail_price)}</td>
                  <td className="px-4 py-2.5">{formatINR(p.wholesale_price)}</td>
                  <td className="px-4 py-2.5 opacity-70">{formatINR(p.purchase_cost)}</td>
                  <td className="px-4 py-2.5 font-bold">{p.total_stock}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

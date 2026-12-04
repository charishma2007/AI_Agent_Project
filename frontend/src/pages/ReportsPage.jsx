import React, { useEffect, useState } from 'react';
import { BellRing, FileDown, Play, Sparkles } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiFetch, formatDateTime, formatINR, openAuthenticatedFile } from '../api';
import DocLanguagePicker from '../components/DocLanguagePicker';
import { useApp } from '../context/AppContext';

export default function ReportsPage() {
  const { syncVersion, openAgentWithPrompt, showToast, triggerSync, documentLanguage, openDocumentPdf, t } = useApp();
  const [data, setData] = useState(null);
  const [period, setPeriod] = useState('today');

  const load = () => apiFetch('/api/reports').then(setData).catch(() => {});

  useEffect(() => {
    load();
  }, [syncVersion]);

  const summary = data?.summaries?.[period] || {};
  const unsold = data?.unsold_inventory || { items: [] };
  const alerts = data?.alerts || [];
  const reports = data?.reports || [];
  const scheduled = data?.scheduled_tasks || [];

  const handleRunMonitoring = async () => {
    const res = await apiFetch('/api/reports/run-monitoring', { method: 'POST' });
    showToast(res.summary, 'info');
    triggerSync();
    load();
  };

  const handleGenerateDaily = async () => {
    const res = await apiFetch(`/api/reports/generate-daily?lang=${documentLanguage}`, { method: 'POST' });
    showToast(t('common.generatedToast', { num: res.report_number }), 'success');
    triggerSync();
    load();
  };

  const splitChart = [
    { name: t('reports.retailSales'), amount: summary.retail_sales || 0 },
    { name: t('reports.wholesaleSales'), amount: summary.wholesale_sales || 0 },
    { name: t('reports.estProfit'), amount: summary.estimated_profit || 0 },
    { name: t('reports.collected'), amount: summary.recorded_payments || 0 },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">{t('reports.title')}</h1>
          <p className="text-xs text-charcoal/65 dark:text-beige/65">{t('reports.subtitle')}</p>
        </div>

        <div className="flex flex-wrap gap-2 items-center">
          <DocLanguagePicker />
          <button
            onClick={handleRunMonitoring}
            className="inline-flex items-center gap-1.5 rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] px-3 py-2 text-xs font-semibold hover:bg-beige/40 transition"
          >
            <BellRing className="h-3.5 w-3.5 text-gold" /> {t('reports.runMonitoring')}
          </button>
          <button
            onClick={handleGenerateDaily}
            className="inline-flex items-center gap-1.5 rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] px-3 py-2 text-xs font-semibold hover:bg-beige/40 transition"
          >
            <Play className="h-3.5 w-3.5 text-emerald-600" /> {t('reports.generateDaily')}
          </button>
          {[
            { label: t('reports.btnTodayReport'), prompt: "Generate today's complete business report with AI recommendations." },
            { label: t('reports.btnUnsold'), prompt: 'Analyze unsold inventory and recommend clearance actions.' },
            { label: t('reports.btnPayments'), prompt: 'Check all pending and overdue customer payments.' },
          ].map((b) => (
            <button
              key={b.label}
              onClick={() => openAgentWithPrompt(b.prompt, false)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-navy dark:bg-gold text-ivory dark:text-navy px-3 py-2 text-xs font-semibold"
            >
              <Sparkles className="h-3.5 w-3.5 text-gold dark:text-navy" />
              {b.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex gap-2">
        {[
          { key: 'today', label: t('reports.tabDaily') },
          { key: 'weekly', label: t('reports.tabWeekly') },
          { key: 'monthly', label: t('reports.tabMonthly') },
        ].map((p) => (
          <button
            key={p.key}
            onClick={() => setPeriod(p.key)}
            className={`rounded-xl px-4 py-2 text-xs font-semibold ${
              period === p.key ? 'bg-navy text-ivory dark:bg-gold dark:text-navy' : 'border border-beige dark:border-white/15'
            }`}
          >
            {p.label}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs opacity-65">{t('reports.periodRevenue')}</div>
          <div className="mt-1 font-serif text-xl font-bold">{formatINR(summary.period_sales)}</div>
        </div>
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs opacity-65">{t('reports.estimatedProfit')}</div>
          <div className="mt-1 font-serif text-xl font-bold text-emerald-700 dark:text-emerald-400">{formatINR(summary.estimated_profit)}</div>
        </div>
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs opacity-65">{t('reports.ordersPlaced')}</div>
          <div className="mt-1 font-serif text-xl font-bold">{summary.period_orders_count ?? 0}</div>
        </div>
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury">
          <div className="text-xs opacity-65">{t('reports.outstandingReceivables')}</div>
          <div className="mt-1 font-serif text-xl font-bold text-red-600">{formatINR(summary.outstanding_payments)}</div>
        </div>
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-6 rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-5 shadow-luxury">
          <h2 className="font-serif text-base font-semibold mb-4">{t('reports.chartTitle')}</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={splitChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#DFE8F1" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(val) => formatINR(val)} />
                <Bar dataKey="amount" fill="#557FA5" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="lg:col-span-6 rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-5 shadow-luxury">
          <h2 className="font-serif text-base font-semibold mb-4">{t('reports.bestSellers')}</h2>
          <div className="space-y-2.5">
            {(summary.best_sellers || []).map((bs, idx) => (
              <div key={idx} className="flex items-center justify-between rounded-xl border border-beige/70 dark:border-white/10 px-3.5 py-2.5 text-xs">
                <div>
                  <span className="font-bold text-gold mr-2">#{idx + 1}</span>
                  <span className="font-semibold">{bs.product_name}</span>
                </div>
                <div className="text-right">
                  <div className="font-bold">{bs.units_sold} {t('reports.unitsUnit')}</div>
                  <div className="opacity-65">{formatINR(bs.revenue)}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-5 shadow-luxury">
          <h2 className="font-serif text-base font-semibold mb-3">
            {t('reports.unsoldTitle', { days: unsold.threshold_days || 90 })}
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-beige dark:border-white/10 text-left opacity-70">
                  <th className="py-2">{t('reports.colProduct')}</th>
                  <th className="py-2">{t('reports.colStock')}</th>
                  <th className="py-2">{t('reports.colAge')}</th>
                  <th className="py-2">{t('reports.colClearance')}</th>
                </tr>
              </thead>
              <tbody>
                {(unsold.items || []).map((u) => (
                  <tr key={u.variant_id} className="border-t border-beige/60 dark:border-white/5">
                    <td className="py-2 font-medium">{u.product_name} ({u.size})</td>
                    <td className="py-2">{u.stock_qty}</td>
                    <td className="py-2 text-amber-600 font-semibold">{u.stock_age_days} {t('reports.daysUnit')}</td>
                    <td className="py-2">{u.suggested_clearance_discount_pct}% ({formatINR(u.suggested_clearance_price)})</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-5 shadow-luxury">
          <h2 className="font-serif text-base font-semibold mb-3">{t('reports.savedReports')}</h2>
          <div className="space-y-2.5 mb-4">
            {reports.map((r) => (
              <div key={r.report_number} className="flex items-center justify-between rounded-xl border border-beige dark:border-white/10 p-3 text-xs">
                <div>
                  <div className="font-semibold">{r.title}</div>
                  <div className="opacity-65">{r.generated_by} • {formatDateTime(r.created_at)}</div>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => openDocumentPdf('report', r.report_number)}
                    className="inline-flex items-center gap-1 rounded-lg bg-navy text-ivory dark:bg-gold dark:text-navy px-2.5 py-1 font-semibold"
                  >
                    <FileDown className="h-3 w-3" /> {t('common.pdf')}
                  </button>
                  {r.csv_url && (
                    <button
                      type="button"
                      onClick={() => openAuthenticatedFile(r.csv_url).catch((err) => showToast(err.message, 'error'))}
                      className="inline-flex items-center gap-1 rounded-lg border border-beige dark:border-white/15 px-2.5 py-1 font-semibold"
                    >
                      {t('common.csv')}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>

          <h3 className="text-xs font-semibold uppercase tracking-wider text-gold mb-2">{t('reports.schedulerStatus')}</h3>
          <div className="space-y-2">
            {scheduled.map((s) => (
              <div key={s.job_name} className="rounded-xl bg-ivory dark:bg-[#0D1321]/60 border border-beige dark:border-white/10 p-2.5 text-xs">
                <div className="flex justify-between font-semibold">
                  <span>{s.job_name}</span>
                  <span className="text-emerald-600">{s.schedule_cron}</span>
                </div>
                <div className="opacity-70 mt-0.5">{s.last_summary}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-5 shadow-luxury">
        <h2 className="font-serif text-base font-semibold mb-3">{t('reports.activeAlerts')} ({alerts.length})</h2>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {alerts.map((a) => (
            <div key={a.id} className="rounded-xl border border-beige dark:border-white/10 bg-ivory/60 dark:bg-[#0D1321]/60 p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold">{a.title}</span>
                <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
                  a.severity === 'critical' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-800'
                }`}>{a.severity}</span>
              </div>
              <p className="mt-1 opacity-75">{a.message}</p>
              {a.suggested_action_prompt && (
                <button
                  onClick={() => openAgentWithPrompt(a.suggested_action_prompt, false)}
                  className="mt-2 text-navy dark:text-gold font-semibold hover:underline"
                >
                  {t('reports.resolveViaAi')}
                </button>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

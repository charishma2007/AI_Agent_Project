import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowUpRight,
  BarChart3,
  CheckCircle2,
  ClipboardList,
  IndianRupee,
  Layers,
  Package,
  RefreshCw,
  ShoppingBag,
  Sparkles,
  Truck,
} from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiFetch, formatDateTime, formatINR } from '../api';
import AgentWorkspace from '../components/AgentWorkspace';
import { useApp } from '../context/AppContext';

export default function CommandCenterPage() {
  const { syncVersion, sendCommand, setPrefillPrompt, t, tStatus } = useApp();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedTask, setSelectedTask] = useState(null);

  const loadOverview = async () => {
    try {
      const res = await apiFetch('/api/dashboard/overview');
      setData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOverview();
  }, [syncVersion]);

  const quickCommands = [
    { label: t('dashboard.quickCmds.lowStock'), prompt: 'Check all low-stock and out-of-stock clothing variants and recommend replenishment quantities.' },
    { label: t('dashboard.quickCmds.addCollection'), prompt: 'Help me add a new clothing collection. Ask me for the collection name, products, sizes, colors, and pricing.' },
    { label: t('dashboard.quickCmds.createOrder'), prompt: 'Create a retail order for Ramesh for 2 units of Blue Cotton Casual Shirt size M and generate the invoice.' },
    { label: t('dashboard.quickCmds.quotation'), prompt: 'Generate a wholesale quotation for Sri Garments for 50 Embroidered Anarkali Sets.' },
    { label: t('dashboard.quickCmds.restockPlan'), prompt: 'Prepare a restock plan for all low-stock clothing products using recorded supplier prices.' },
    { label: t('dashboard.quickCmds.compareSuppliers'), prompt: 'Find the best supplier for purchasing 50 Blue Cotton Casual Shirts and compare recorded prices.' },
    { label: t('dashboard.quickCmds.exchange'), prompt: 'Ramesh purchased an L-size Blue Cotton Casual Shirt on ORD-1025. Check eligibility to exchange it with XL size.' },
    { label: t('dashboard.quickCmds.unsold'), prompt: 'Analyze products unsold for more than 90 days and suggest clearance discounts.' },
    { label: t('dashboard.quickCmds.dailyReport'), prompt: "Generate today's complete business report with PDF and CSV downloads." },
  ];

  const metrics = data?.metrics || {};
  const kpis = [
    { label: t('dashboard.kpiTotalProducts'), value: metrics.total_products ?? '—', icon: Layers, tone: 'text-navy dark:text-ivory' },
    { label: t('dashboard.kpiAvailableStock'), value: `${metrics.total_available_stock ?? 0} ${t('agent.units')}`, icon: Package, tone: 'text-navy dark:text-ivory' },
    { label: t('dashboard.kpiTodaySales'), value: formatINR(metrics.period_sales), icon: IndianRupee, tone: 'text-emerald-700 dark:text-emerald-400' },
    { label: t('dashboard.kpiTodayOrders'), value: metrics.period_orders_count ?? 0, icon: ShoppingBag, tone: 'text-navy dark:text-ivory' },
    { label: t('dashboard.kpiLowStock'), value: metrics.low_stock_count ?? 0, icon: AlertTriangle, tone: 'text-amber-600' },
    { label: t('dashboard.kpiPendingOrders'), value: metrics.pending_orders_count ?? 0, icon: ClipboardList, tone: 'text-navy dark:text-ivory' },
    { label: t('dashboard.kpiOutstanding'), value: formatINR(metrics.outstanding_payments), icon: IndianRupee, tone: 'text-red-600 dark:text-red-400' },
    { label: t('dashboard.kpiPendingPos'), value: metrics.pending_purchase_orders_count ?? 0, icon: Truck, tone: 'text-amber-700 dark:text-amber-400' },
  ];
  const kpiIconTones = [
    'bg-softBlue text-accentBlue',
    'bg-softGreen text-emerald-700',
    'bg-softLavender text-violet-700',
  ];

  return (
    <div className="space-y-6">
      <div className="dashboard-hero flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-2xl sm:text-3xl font-bold text-navy dark:text-ivory">
            {t('dashboard.title')}
          </h1>
          <p className="text-sm text-charcoal/70 dark:text-beige/70 mt-0.5">
            {t('dashboard.subtitle')}
          </p>
        </div>
        <button
          onClick={loadOverview}
          className="inline-flex items-center gap-1.5 rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] px-3.5 py-2 text-xs font-medium hover:bg-beige/40 transition"
        >
          <RefreshCw className="h-3.5 w-3.5 text-gold" /> {t('dashboard.refreshMetrics')}
        </button>
      </div>

      <div className="grid min-w-0 xl:grid-cols-12 gap-6 items-start">
        <div className="xl:col-span-8 min-w-0">
          <AgentWorkspace />
        </div>

        <div className="xl:col-span-4 min-w-0 space-y-6">
          <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-5 shadow-luxury">
            <div className="flex items-center gap-2 mb-3.5">
              <Sparkles className="h-4 w-4 text-gold" />
              <h2 className="font-serif text-base font-semibold text-navy dark:text-ivory">{t('dashboard.insightsTitle')}</h2>
            </div>
            <div className="space-y-3">
              {loading ? (
                <div className="animate-pulse space-y-2">
                  <div className="h-16 rounded-xl bg-beige/40 dark:bg-white/5" />
                  <div className="h-16 rounded-xl bg-beige/40 dark:bg-white/5" />
                </div>
              ) : (data?.insights || []).length === 0 ? (
                <p className="text-xs opacity-60">{t('dashboard.allBalanced')}</p>
              ) : (
                data.insights.map((ins, i) => (
                  <div key={i} className="rounded-xl border border-beige dark:border-white/10 bg-ivory/70 dark:bg-[#0D1321]/60 p-3.5">
                    <div className="text-xs font-medium text-charcoal dark:text-ivory">{ins.title}</div>
                    <button
                      onClick={() => sendCommand(ins.action_prompt)}
                      className="mt-2 inline-flex items-center gap-1 rounded-lg bg-navy dark:bg-gold text-ivory dark:text-navy px-2.5 py-1 text-[11px] font-semibold hover:opacity-90 transition"
                    >
                      {ins.action_label} <ArrowUpRight className="h-3 w-3" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-5 shadow-luxury">
            <h2 className="font-serif text-base font-semibold text-navy dark:text-ivory mb-3">{t('dashboard.quickCommandsTitle')}</h2>
            <div className="grid grid-cols-1 gap-2">
              {quickCommands.map((cmd) => (
                <button
                  key={cmd.label}
                  onClick={() => setPrefillPrompt(cmd.prompt)}
                  className="flex items-center justify-between rounded-xl border border-beige dark:border-white/10 bg-ivory/60 dark:bg-[#0D1321]/50 hover:border-gold px-3 py-2 text-left text-xs font-medium transition"
                >
                  <span>{cmd.label}</span>
                  <ArrowUpRight className="h-3.5 w-3.5 text-gold shrink-0" />
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {kpis.map((k, index) => {
          const Icon = k.icon;
          return (
            <div
              key={k.label}
              className="dashboard-kpi rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-4 shadow-luxury"
            >
              <div className="flex items-center justify-between text-xs text-charcoal/60 dark:text-beige/60">
                <span>{k.label}</span>
                <span className={`flex h-8 w-8 items-center justify-center rounded-xl ${kpiIconTones[index % kpiIconTones.length]}`}>
                  <Icon className="h-4 w-4" />
                </span>
              </div>
              <div className={`mt-2 font-serif text-xl font-bold ${k.tone}`}>{k.value}</div>
            </div>
          );
        })}
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 min-w-0 rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-5 shadow-luxury">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-serif text-base font-semibold text-navy dark:text-ivory flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-gold" /> {t('dashboard.salesChartTitle')}
            </h2>
            <span className="text-[11px] opacity-60">{t('dashboard.retailVsWholesale')}</span>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.sales_chart || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#DFE8F1" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(val) => formatINR(val)} />
                <Bar dataKey="retail" name={t('header.retail')} fill="#557FA5" radius={[4, 4, 0, 0]} />
                <Bar dataKey="wholesale" name={t('header.wholesale')} fill="#83B69A" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="lg:col-span-7 min-w-0 rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-5 shadow-luxury">
          <h2 className="font-serif text-base font-semibold text-navy dark:text-ivory mb-4">{t('dashboard.recentTasksTitle')}</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-beige dark:border-white/10 text-left text-charcoal/60 dark:text-beige/60">
                  <th className="pb-2.5">{t('dashboard.colTask')}</th>
                  <th className="pb-2.5">{t('dashboard.colCategory')}</th>
                  <th className="pb-2.5">{t('dashboard.colStatus')}</th>
                  <th className="pb-2.5">{t('dashboard.colTime')}</th>
                  <th className="pb-2.5 text-right">{t('dashboard.colDetails')}</th>
                </tr>
              </thead>
              <tbody>
                {(data?.recent_tasks || []).map((tRow) => (
                  <tr key={tRow.id} className="border-t border-beige/60 dark:border-white/5">
                    <td className="py-2.5 pr-3 max-w-[230px] truncate font-medium">{tRow.instruction}</td>
                    <td className="py-2.5 pr-2">
                      <span className="rounded-md bg-beige/60 dark:bg-white/10 px-2 py-0.5 text-[10px] font-semibold">
                        {tRow.category}
                      </span>
                    </td>
                    <td className="py-2.5 pr-2">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          tRow.execution_status === 'Completed'
                            ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300'
                            : tRow.execution_status === 'Failed'
                            ? 'bg-red-100 text-red-700'
                            : 'bg-amber-100 text-amber-800'
                        }`}
                      >
                        <CheckCircle2 className="h-3 w-3" /> {tStatus(tRow.execution_status)}
                      </span>
                    </td>
                    <td className="py-2.5 pr-2 whitespace-nowrap opacity-70">{formatDateTime(tRow.created_at)}</td>
                    <td className="py-2.5 text-right">
                      <button onClick={() => setSelectedTask(tRow)} className="text-navy dark:text-gold font-semibold hover:underline">
                        {t('dashboard.viewDetails')}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {selectedTask && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setSelectedTask(null)}>
          <div className="max-w-lg w-full rounded-2xl bg-white dark:bg-[#141C2F] border border-beige dark:border-white/15 p-6 space-y-3" onClick={(e) => e.stopPropagation()}>
            <div className="flex justify-between items-center border-b border-beige dark:border-white/10 pb-2">
              <h3 className="font-serif text-lg font-semibold">{selectedTask.task_code} — {t('dashboard.taskDetailsSuffix')}</h3>
              <button onClick={() => setSelectedTask(null)} className="text-xs opacity-60 hover:opacity-100">{t('common.close')}</button>
            </div>
            <div className="text-xs space-y-2">
              <div><strong>{t('dashboard.instruction')}:</strong> {selectedTask.instruction}</div>
              <div><strong>{t('dashboard.status')}:</strong> {tStatus(selectedTask.execution_status)} ({selectedTask.approval_status})</div>
              <div><strong>{t('dashboard.summary')}:</strong> {selectedTask.result_summary}</div>
              <div><strong>{t('dashboard.affectedRecords')}:</strong> {(selectedTask.affected_records || []).join(', ') || '—'}</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

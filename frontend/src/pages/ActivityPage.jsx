import React, { useEffect, useState } from 'react';
import { Activity, Eye } from 'lucide-react';
import { apiFetch, formatDateTime } from '../api';
import { useApp } from '../context/AppContext';

export default function ActivityPage() {
  const { syncVersion, t, tStatus } = useApp();
  const [tasks, setTasks] = useState([]);
  const [category, setCategory] = useState('');
  const [status, setStatus] = useState('');
  const [automaticOnly, setAutomaticOnly] = useState(false);
  const [inspect, setInspect] = useState(null);

  useEffect(() => {
    const params = new URLSearchParams();
    if (category) params.set('category', category);
    if (status) params.set('execution_status', status);
    if (automaticOnly) params.set('automatic_only', 'true');
    apiFetch(`/api/activity?${params.toString()}`)
      .then((res) => setTasks(res.tasks || []))
      .catch(() => {});
  }, [category, status, automaticOnly, syncVersion]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">{t('activity.title')}</h1>
        <p className="text-xs text-charcoal/65 dark:text-beige/65">{t('activity.subtitle')}</p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] px-3 py-2 text-xs"
        >
          <option value="">{t('activity.allCategories')}</option>
          {['INVENTORY', 'PRODUCT', 'ORDER', 'BILLING', 'SUPPLIER', 'RETURN', 'REPORT', 'MONITORING', 'SETTINGS'].map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] px-3 py-2 text-xs"
        >
          <option value="">{t('activity.allStatuses')}</option>
          {['Completed', 'Awaiting Approval', 'Processing', 'Failed'].map((s) => (
            <option key={s} value={s}>{tStatus(s)}</option>
          ))}
        </select>
        <label className="inline-flex items-center gap-2 text-xs cursor-pointer">
          <input type="checkbox" checked={automaticOnly} onChange={(e) => setAutomaticOnly(e.target.checked)} />
          {t('activity.automaticOnly')}
        </label>
      </div>

      <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] shadow-luxury overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-beige dark:border-white/10 bg-ivory/70 dark:bg-white/5 text-left">
              <th className="px-4 py-3">{t('activity.colTaskId')}</th>
              <th className="px-4 py-3">{t('activity.colInstruction')}</th>
              <th className="px-4 py-3">{t('activity.colCategory')}</th>
              <th className="px-4 py-3">{t('activity.colTools')}</th>
              <th className="px-4 py-3">{t('activity.colApproval')}</th>
              <th className="px-4 py-3">{t('activity.colStatus')}</th>
              <th className="px-4 py-3">{t('activity.colExecuted')}</th>
              <th className="px-4 py-3">{t('activity.colInspect')}</th>
            </tr>
          </thead>
          <tbody>
            {tasks.map((tRow) => (
              <tr key={tRow.id} className="border-t border-beige/60 dark:border-white/5">
                <td className="px-4 py-3 font-mono font-bold text-navy dark:text-gold">{tRow.task_code}</td>
                <td className="px-4 py-3 max-w-xs truncate font-medium">{tRow.instruction}</td>
                <td className="px-4 py-3">{tRow.category}</td>
                <td className="px-4 py-3 max-w-[180px] truncate opacity-75">{(tRow.tools_executed || []).join(', ')}</td>
                <td className="px-4 py-3">{tRow.approval_status}</td>
                <td className="px-4 py-3">
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                    tRow.execution_status === 'Completed' ? 'bg-emerald-100 text-emerald-800' :
                    tRow.execution_status === 'Failed' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-800'
                  }`}>
                    {tStatus(tRow.execution_status)}
                  </span>
                </td>
                <td className="px-4 py-3 opacity-65">{formatDateTime(tRow.created_at)}</td>
                <td className="px-4 py-3">
                  <button onClick={() => setInspect(tRow)} className="inline-flex items-center gap-1 text-navy dark:text-gold font-semibold hover:underline">
                    <Eye className="h-3.5 w-3.5" /> {t('activity.details')}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {inspect && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setInspect(null)}>
          <div className="max-w-2xl w-full rounded-2xl bg-white dark:bg-[#141C2F] border border-beige dark:border-white/15 p-6 space-y-3 max-h-[85vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <div className="flex justify-between items-center border-b border-beige dark:border-white/10 pb-2">
              <h3 className="font-serif text-lg font-bold flex items-center gap-2">
                <Activity className="h-4 w-4 text-gold" /> {inspect.task_code} {t('activity.auditTitle')}
              </h3>
              <button onClick={() => setInspect(null)} className="text-xs opacity-60 hover:opacity-100">{t('common.close')}</button>
            </div>
            <div className="text-xs space-y-2.5">
              <div><strong>{t('dashboard.instruction')}:</strong> {inspect.instruction}</div>
              <div><strong>{t('activity.resultSummary')}:</strong> {inspect.result_summary}</div>
              <div><strong>{t('activity.toolsExecuted')}:</strong> {(inspect.tools_executed || []).join(' → ') || '—'}</div>
              <div><strong>{t('activity.affectedRecords')}:</strong> {(inspect.affected_records || []).join(', ') || '—'}</div>
              {inspect.before_state && (
                <div>
                  <strong>{t('activity.beforeState')}:</strong>
                  <pre className="mt-1 rounded-xl bg-ivory dark:bg-[#0D1321] p-3 overflow-x-auto text-[11px]">
                    {JSON.stringify(inspect.before_state, null, 2)}
                  </pre>
                </div>
              )}
              {inspect.after_state && (
                <div>
                  <strong>{t('activity.afterState')}:</strong>
                  <pre className="mt-1 rounded-xl bg-ivory dark:bg-[#0D1321] p-3 overflow-x-auto text-[11px]">
                    {JSON.stringify(inspect.after_state, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

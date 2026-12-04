import React from 'react';
import { Moon, Sliders, Sparkles, Sun } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { SUPPORTED_LANGUAGES } from '../i18n';

export default function SettingsPage() {
  const { settings, language, setLanguage, updatePreferences, openAgentWithPrompt, t } = useApp();

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">{t('settings.title')}</h1>
        <p className="text-xs text-charcoal/65 dark:text-beige/65">{t('settings.subtitle')}</p>
      </div>

      <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-6 shadow-luxury space-y-5">
        <h2 className="font-serif text-lg font-semibold">{t('settings.workspacePrefs')}</h2>

        <div className="grid sm:grid-cols-2 gap-5 text-xs">
          <div>
            <label className="block font-semibold mb-2">{t('settings.activeMode')}</label>
            <div className="inline-flex rounded-xl border border-beige dark:border-white/15 p-1">
              {['retail', 'wholesale'].map((m) => (
                <button
                  key={m}
                  onClick={() => updatePreferences({ mode: m })}
                  className={`rounded-lg px-4 py-1.5 font-semibold ${
                    settings.mode === m ? 'bg-navy text-ivory dark:bg-gold dark:text-navy' : ''
                  }`}
                >
                  {t(`header.${m}`)}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block font-semibold mb-2">{t('settings.themeAppearance')}</label>
            <button
              onClick={() => updatePreferences({ theme: settings.theme === 'dark' ? 'light' : 'dark' })}
              className="inline-flex items-center gap-2 rounded-xl border border-beige dark:border-white/15 px-4 py-2 font-semibold"
            >
              {settings.theme === 'dark' ? <Sun className="h-4 w-4 text-gold" /> : <Moon className="h-4 w-4 text-navy" />}
              {settings.theme === 'dark' ? t('settings.darkTheme') : t('settings.lightTheme')}
            </button>
          </div>

          <div>
            <label className="block font-semibold mb-2">{t('settings.aiLanguage')}</label>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="rounded-xl border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] px-3 py-2 w-full font-medium"
            >
              {SUPPORTED_LANGUAGES.map((opt) => (
                <option key={opt.code} value={opt.code}>
                  {opt.native} ({opt.label})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block font-semibold mb-2">{t('settings.proactiveAlerts')}</label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={!!settings.notifications_enabled}
                onChange={(e) => updatePreferences({ notifications_enabled: e.target.checked })}
              />
              {t('settings.enableAlerts')}
            </label>
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-6 shadow-luxury space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-gold" />
            <h2 className="font-serif text-lg font-semibold">{t('settings.rulesTitle')}</h2>
          </div>
          <button
            onClick={() => openAgentWithPrompt('Change the default low-stock threshold to 5 units.', false)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-navy dark:bg-gold text-ivory dark:text-navy px-3.5 py-2 text-xs font-semibold"
          >
            <Sparkles className="h-3.5 w-3.5 text-gold dark:text-navy" /> {t('settings.updateRulesBtn')}
          </button>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
          {[
            [t('settings.currency'), settings.currency],
            [t('settings.lowStockThresh'), `${settings.default_low_stock_threshold} ${t('agent.units')}`],
            [t('settings.targetStock'), `${settings.default_target_stock} ${t('agent.units')}`],
            [t('settings.tier1'), `${settings.wholesale_tier1_discount}% ≥ ${settings.wholesale_tier1_qty} ${t('agent.units')}`],
            [t('settings.tier2'), `${settings.wholesale_tier2_discount}% ≥ ${settings.wholesale_tier2_qty} ${t('agent.units')}`],
            [t('settings.defaultMoq'), `${settings.default_moq} ${t('agent.units')}`],
            [t('settings.returnWindow'), `${settings.return_window_days} ${t('suppliers.days')}`],
            [t('settings.unsoldThresh'), `${settings.unsold_days_threshold} ${t('suppliers.days')}`],
            [t('settings.dailyReportTime'), `${String(settings.daily_report_hour ?? 20).padStart(2, '0')}:${String(settings.daily_report_minute ?? 0).padStart(2, '0')}`],
          ].map(([k, v]) => (
            <div key={k} className="rounded-xl border border-beige dark:border-white/10 bg-ivory/60 dark:bg-[#0D1321]/50 p-3">
              <div className="opacity-65">{k}</div>
              <div className="mt-0.5 font-semibold text-navy dark:text-gold">{v}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

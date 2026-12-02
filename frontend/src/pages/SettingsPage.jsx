import React from 'react';
import { Moon, Sliders, Sparkles, Sun } from 'lucide-react';
import { useApp } from '../context/AppContext';

export default function SettingsPage() {
  const { settings, updatePreferences, openAgentWithPrompt } = useApp();

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">Settings</h1>
        <p className="text-xs text-charcoal/65 dark:text-beige/65">
          Interface preferences can be toggled directly. Business rules (thresholds, discount tiers, policies) are updated via the Central AI Agent.
        </p>
      </div>

      {/* Interface Preferences */}
      <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-6 shadow-luxury space-y-5">
        <h2 className="font-serif text-lg font-semibold">Workspace Preferences</h2>

        <div className="grid sm:grid-cols-2 gap-5 text-xs">
          <div>
            <label className="block font-semibold mb-2">Active Business Mode</label>
            <div className="inline-flex rounded-xl border border-beige dark:border-white/15 p-1">
              {['retail', 'wholesale'].map((m) => (
                <button
                  key={m}
                  onClick={() => updatePreferences({ mode: m })}
                  className={`rounded-lg px-4 py-1.5 font-semibold capitalize ${
                    settings.mode === m ? 'bg-navy text-ivory dark:bg-gold dark:text-navy' : ''
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block font-semibold mb-2">Theme Appearance</label>
            <button
              onClick={() => updatePreferences({ theme: settings.theme === 'dark' ? 'light' : 'dark' })}
              className="inline-flex items-center gap-2 rounded-xl border border-beige dark:border-white/15 px-4 py-2 font-semibold"
            >
              {settings.theme === 'dark' ? <Sun className="h-4 w-4 text-gold" /> : <Moon className="h-4 w-4 text-navy" />}
              {settings.theme === 'dark' ? 'Dark Luxury Mode' : 'Warm Ivory Light Mode'}
            </button>
          </div>

          <div>
            <label className="block font-semibold mb-2">AI Communication Language</label>
            <select
              value={settings.language}
              onChange={(e) => updatePreferences({ language: e.target.value })}
              className="rounded-xl border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] px-3 py-2 w-full"
            >
              <option value="en">English</option>
              <option value="te">Telugu (తెలుగు)</option>
              <option value="tenglish">Telugu in English Letters (Tenglish)</option>
            </select>
          </div>

          <div>
            <label className="block font-semibold mb-2">Proactive Alerts</label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={!!settings.notifications_enabled}
                onChange={(e) => updatePreferences({ notifications_enabled: e.target.checked })}
              />
              Enable automated monitoring notifications
            </label>
          </div>
        </div>
      </div>

      {/* Business Rules (Read-Only View + AI Edit Trigger) */}
      <div className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-6 shadow-luxury space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-gold" />
            <h2 className="font-serif text-lg font-semibold">AI-Governed Business Rules</h2>
          </div>
          <button
            onClick={() => openAgentWithPrompt('Change the default low-stock threshold to 5 units.', false)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-navy dark:bg-gold text-ivory dark:text-navy px-3.5 py-2 text-xs font-semibold"
          >
            <Sparkles className="h-3.5 w-3.5 text-gold dark:text-navy" /> Update Rules via AI
          </button>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
          {[
            ['Currency', settings.currency],
            ['Default Low-Stock Threshold', `${settings.default_low_stock_threshold} units`],
            ['Default Target Stock', `${settings.default_target_stock} units`],
            ['Wholesale Tier 1', `${settings.wholesale_tier1_discount}% off ≥ ${settings.wholesale_tier1_qty} units`],
            ['Wholesale Tier 2', `${settings.wholesale_tier2_discount}% off ≥ ${settings.wholesale_tier2_qty} units`],
            ['Default Wholesale MOQ', `${settings.default_moq} units`],
            ['Return / Exchange Window', `${settings.return_window_days} days`],
            ['Unsold Inventory Threshold', `${settings.unsold_days_threshold} days`],
            ['Daily Auto-Report Time', `${String(settings.daily_report_hour ?? 20).padStart(2, '0')}:${String(settings.daily_report_minute ?? 0).padStart(2, '0')}`],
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

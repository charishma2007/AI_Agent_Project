import React, { useEffect, useRef, useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CreditCard,
  Globe,
  LogOut,
  Menu,
  Moon,
  Package,
  RefreshCw,
  Settings as SettingsIcon,
  Shirt,
  ShoppingBag,
  Sparkles,
  Sun,
  Truck,
  X,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { SUPPORTED_LANGUAGES } from '../i18n';
import AgentWorkspace from './AgentWorkspace';

const NAV_ITEMS = [
  { to: '/', labelKey: 'nav.commandCenter', icon: Sparkles },
  { to: '/inventory', labelKey: 'nav.inventory', icon: Package },
  { to: '/products', labelKey: 'nav.products', icon: Shirt },
  { to: '/orders', labelKey: 'nav.orders', icon: ShoppingBag },
  { to: '/billing', labelKey: 'nav.billing', icon: CreditCard },
  { to: '/suppliers', labelKey: 'nav.suppliers', icon: Truck },
  { to: '/returns', labelKey: 'nav.returns', icon: RefreshCw },
  { to: '/reports', labelKey: 'nav.reports', icon: BarChart3 },
  { to: '/activity', labelKey: 'nav.activity', icon: Activity },
  { to: '/settings', labelKey: 'nav.settings', icon: SettingsIcon },
];

export default function Layout({ children }) {
  const {
    owner,
    language,
    setLanguage,
    t,
    tStatus,
    settings,
    agentStatus,
    notifications,
    drawerOpen,
    setDrawerOpen,
    toast,
    logout,
    updatePreferences,
    markNotificationRead,
    openAgentWithPrompt,
  } = useApp();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileMenu, setMobileMenu] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [langOpen, setLangOpen] = useState(false);
  const langMenuRef = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    const onDocClick = (e) => {
      if (langMenuRef.current && !langMenuRef.current.contains(e.target)) {
        setLangOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const unreadCount = notifications.filter((n) => !n.is_read).length;
  const localeMap = { en: 'en-IN', te: 'te-IN', hi: 'hi-IN' };
  const todayLabel = new Date().toLocaleDateString(localeMap[language] || 'en-IN', {
    weekday: 'short',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
  const activeLangObj = SUPPORTED_LANGUAGES.find((l) => l.code === language) || SUPPORTED_LANGUAGES[0];

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="app-shell flex min-h-screen bg-ivory dark:bg-[#0D1321] text-charcoal dark:text-[#F4F1EA]">
      {/* Desktop Sidebar */}
      <aside
        className={`app-sidebar hidden lg:flex flex-col border-r border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] text-charcoal dark:text-ivory transition-all duration-200 ${
          collapsed ? 'w-20' : 'w-64'
        }`}
      >
        <div className="flex items-center justify-between px-4 py-5 border-b border-beige dark:border-white/10">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-softBlue text-accentBlue dark:bg-gold/15 dark:text-gold">
              <Sparkles className="h-4 w-4" />
            </span>
            {!collapsed && (
              <div className="min-w-0">
                <div className="truncate font-serif text-lg font-bold tracking-wide text-navy dark:text-gold">{t('brand.shortName')}</div>
                <div className="truncate text-[10px] uppercase tracking-[0.14em] text-charcoal/55 dark:text-ivory/65">{t('brand.tagline')}</div>
              </div>
            )}
          </div>
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="rounded-lg p-1.5 text-charcoal/60 hover:bg-softBlue hover:text-accentBlue dark:text-ivory/70 dark:hover:bg-white/10 dark:hover:text-gold transition"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-4 space-y-1">
          {NAV_ITEMS.map(({ to, labelKey, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3 py-2.5 text-xs font-medium transition ${
                  isActive
                  ? 'bg-softBlue text-navy font-semibold ring-1 ring-blue-100 dark:bg-gold dark:text-navy'
                  : 'text-charcoal/75 hover:bg-ivory hover:text-navy dark:text-ivory/80 dark:hover:bg-white/10 dark:hover:text-ivory'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span className="truncate">{t(labelKey)}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-beige dark:border-white/10 p-3">
          <button
            onClick={handleLogout}
            className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-xs font-medium text-charcoal/70 hover:bg-red-50 hover:text-red-700 dark:text-ivory/80 dark:hover:bg-red-500/20 dark:hover:text-red-200 transition"
          >
            <LogOut className="h-4 w-4 shrink-0" />
            {!collapsed && <span>{t('nav.logout')}</span>}
          </button>
        </div>
      </aside>

      {/* Mobile Sidebar Drawer */}
      {mobileMenu && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/20" onClick={() => setMobileMenu(false)} />
          <aside className="relative z-10 flex w-64 flex-col border-r border-beige bg-white text-charcoal dark:border-white/10 dark:bg-[#141C2F] dark:text-ivory p-4">
            <div className="flex items-center justify-between pb-4 border-b border-beige dark:border-white/10">
              <div className="font-serif text-lg font-bold text-navy dark:text-gold">{t('brand.shortName')}</div>
              <button onClick={() => setMobileMenu(false)}>
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="flex-1 space-y-1 py-4 overflow-y-auto">
              {NAV_ITEMS.map(({ to, labelKey, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === '/'}
                  onClick={() => setMobileMenu(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-xl px-3 py-2.5 text-xs font-medium ${
                      isActive
                        ? 'bg-softBlue text-navy font-semibold ring-1 ring-blue-100 dark:bg-gold dark:text-navy'
                        : 'text-charcoal/75 hover:bg-ivory dark:text-ivory/80 dark:hover:bg-white/10'
                    }`
                  }
                >
                  <Icon className="h-4 w-4" />
                  <span>{t(labelKey)}</span>
                </NavLink>
              ))}
            </nav>
            <button onClick={handleLogout} className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-xs text-red-700 hover:bg-red-50 dark:text-red-200 dark:hover:bg-red-500/20">
              <LogOut className="h-4 w-4" /> {t('nav.logout')}
            </button>
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Top Header */}
        <header className="app-header sticky top-0 z-30 flex flex-wrap items-center justify-between gap-2.5 border-b border-beige dark:border-white/10 bg-white/90 dark:bg-[#141C2F]/90 backdrop-blur px-4 lg:px-7 py-3">
          <div className="flex items-center gap-3">
            <button onClick={() => setMobileMenu(true)} className="lg:hidden rounded-lg p-1.5 border border-beige dark:border-white/15">
              <Menu className="h-4 w-4" />
            </button>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-serif text-base font-bold text-navy dark:text-ivory">{settings.business_name}</span>
                <span className="hidden sm:inline-block rounded-full border border-gold/40 bg-gold/10 px-2 py-0.5 text-[10px] font-medium text-navy dark:text-gold">
                  {t('brand.demoLabel')}
                </span>
              </div>
              <div className="text-[11px] text-charcoal/55 dark:text-beige/60">{todayLabel} • {t('brand.ownerWorkspace')}</div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* Retail / Wholesale Mode Switch */}
            <div className="inline-flex rounded-xl border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] p-0.5 text-xs">
              {['retail', 'wholesale'].map((m) => (
                <button
                  key={m}
                  onClick={() => updatePreferences({ mode: m })}
                  className={`rounded-lg px-2.5 py-1 font-semibold transition ${
                    settings.mode === m
                      ? 'bg-softBlue text-navy dark:bg-gold dark:text-navy'
                      : 'text-charcoal/70 dark:text-beige/70 hover:text-navy'
                  }`}
                >
                  {t(`header.${m}`)}
                </button>
              ))}
            </div>

            {/* Multilingual Language Selector Dropdown */}
            <div className="relative" ref={langMenuRef}>
              <button
                type="button"
                onClick={() => setLangOpen((o) => !o)}
                aria-label={t('header.languageLabel')}
                className="inline-flex items-center gap-1.5 rounded-xl border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] px-2.5 py-1.5 text-xs font-semibold text-navy dark:text-ivory hover:border-gold transition"
              >
                <Globe className="h-3.5 w-3.5 text-gold shrink-0" />
                <span>{activeLangObj.native}</span>
                <ChevronDown className="h-3 w-3 opacity-60" />
              </button>

              {langOpen && (
                <div className="absolute right-0 mt-2 w-44 rounded-2xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] shadow-xl p-1.5 z-50">
                  {SUPPORTED_LANGUAGES.map((opt) => {
                    const selected = opt.code === language;
                    return (
                      <button
                        key={opt.code}
                        type="button"
                        onClick={() => {
                          setLanguage(opt.code);
                          setLangOpen(false);
                        }}
                        className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-xs transition ${
                          selected
                            ? 'bg-navy text-ivory dark:bg-gold dark:text-navy font-semibold'
                            : 'text-charcoal dark:text-ivory hover:bg-beige/40 dark:hover:bg-white/10'
                        }`}
                      >
                        <span>{opt.native}</span>
                        {selected && <Check className="h-3.5 w-3.5" />}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            {/* AI Agent Indicator */}
            <div
              className={`hidden md:inline-flex items-center gap-1.5 rounded-xl border px-2.5 py-1 text-xs font-medium ${
                agentStatus.available
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-700/40 dark:bg-emerald-950/40 dark:text-emerald-300'
                  : 'border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-700/40 dark:bg-amber-950/40 dark:text-amber-300'
              }`}
            >
              <span className={`h-2 w-2 rounded-full ${agentStatus.available ? 'bg-emerald-500 animate-pulse' : 'bg-amber-500'}`} />
              {agentStatus.available ? t('header.aiOnline') : t('header.aiKeyNeeded')}
            </div>

            {/* Theme Switch */}
            <button
              onClick={() => updatePreferences({ theme: settings.theme === 'dark' ? 'light' : 'dark' })}
              className="rounded-xl border border-beige dark:border-white/15 p-2 hover:bg-beige/40 dark:hover:bg-white/10 transition"
              title={t('header.toggleTheme')}
            >
              {settings.theme === 'dark' ? <Sun className="h-4 w-4 text-gold" /> : <Moon className="h-4 w-4 text-navy" />}
            </button>

            {/* Notifications */}
            <div className="relative">
              <button
                onClick={() => setNotifOpen((o) => !o)}
                className="relative rounded-xl border border-beige dark:border-white/15 p-2 hover:bg-beige/40 dark:hover:bg-white/10 transition"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 flex h-4 w-4 items-center justify-center rounded-full bg-red-500 text-[10px] font-bold text-white">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 sm:w-96 rounded-2xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] shadow-xl p-3 z-50">
                  <div className="flex items-center justify-between border-b border-beige dark:border-white/10 pb-2 mb-2">
                    <span className="font-serif text-sm font-semibold">{t('header.alertsTitle')}</span>
                    <button onClick={() => setNotifOpen(false)} className="text-xs opacity-60 hover:opacity-100">
                      {t('header.close')}
                    </button>
                  </div>
                  <div className="max-h-80 overflow-y-auto space-y-2">
                    {notifications.length === 0 ? (
                      <div className="py-6 text-center text-xs opacity-60">{t('header.noAlerts')}</div>
                    ) : (
                      notifications.map((n) => (
                        <div
                          key={n.id}
                          onClick={() => markNotificationRead(n.id)}
                          className={`rounded-xl border p-2.5 text-xs cursor-pointer transition ${
                            n.severity === 'critical'
                              ? 'border-red-200 bg-red-50/70 dark:border-red-800/40 dark:bg-red-950/30'
                              : n.severity === 'warning'
                              ? 'border-amber-200 bg-amber-50/70 dark:border-amber-800/40 dark:bg-amber-950/30'
                              : 'border-beige bg-ivory dark:border-white/10 dark:bg-white/5'
                          }`}
                        >
                          <div className="font-semibold">{n.title}</div>
                          <p className="mt-0.5 opacity-80">{n.message}</p>
                          {n.suggested_action_prompt && (
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                setNotifOpen(false);
                                openAgentWithPrompt(n.suggested_action_prompt, false);
                              }}
                              className="mt-2 inline-flex items-center gap-1 rounded-lg bg-navy text-ivory dark:bg-gold dark:text-navy px-2.5 py-1 text-[11px] font-semibold"
                            >
                              <Sparkles className="h-3 w-3" /> {t('header.askAi')}
                            </button>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Owner Profile */}
            <button
              type="button"
              onClick={() => navigate('/profile')}
              aria-label="Open owner profile"
              className="hidden sm:flex items-center gap-2 rounded-xl border border-beige dark:border-white/15 px-2.5 py-1 text-left hover:border-gold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gold transition"
            >
              <div className="flex h-6 w-6 items-center justify-center rounded-full bg-softBlue text-accentBlue text-xs font-bold dark:bg-navy dark:text-gold">
                {(owner?.username || 'RK').slice(0, 2).toUpperCase()}
              </div>
              <div className="text-xs leading-tight">
                <div className="font-semibold">{owner?.email || owner?.username || 'Owner'}</div>
                <div className="text-[10px] opacity-60">{t('header.businessOwner')}</div>
              </div>
            </button>
          </div>
        </header>

        {/* Page Body */}
        <main className="flex-1 p-4 lg:p-7 max-w-[1440px] w-full mx-auto">{children}</main>
      </div>

      {/* Persistent Floating AI Agent Button */}
      <button
        onClick={() => setDrawerOpen(true)}
        className="fixed bottom-6 right-6 z-40 inline-flex items-center gap-2 rounded-full bg-accentBlue hover:bg-blue-700 dark:bg-gold dark:text-navy px-5 py-3.5 text-sm font-semibold text-white shadow-lg ring-2 ring-softBlue transition"
      >
        <Bot className="h-5 w-5 text-white dark:text-navy" />
        <span>{t('header.aiButton')}</span>
      </button>

      {/* Slide-over AI Agent Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="fixed inset-0 bg-slate-900/20 backdrop-blur-xs" onClick={() => setDrawerOpen(false)} />
          <div className="relative z-10 flex h-full w-full max-w-2xl flex-col bg-ivory dark:bg-[#0D1321] shadow-2xl p-4">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-gold" />
                <span className="font-serif font-semibold text-navy dark:text-ivory">{t('header.drawerTitle')}</span>
              </div>
              <button
                onClick={() => setDrawerOpen(false)}
                className="rounded-xl border border-beige dark:border-white/15 p-1.5 hover:bg-beige/40"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 min-h-0">
              <AgentWorkspace compact />
            </div>
          </div>
        </div>
      )}

      {/* Toast Notification */}
      {toast && (
        <div
          className={`fixed top-16 right-6 z-50 rounded-2xl border px-4 py-3 text-xs font-medium shadow-xl ${
            toast.type === 'error'
              ? 'bg-red-600 text-white border-red-500'
              : toast.type === 'info'
              ? 'bg-softBlue text-navy border-blue-100'
              : 'bg-emerald-700 text-white border-emerald-500'
          }`}
        >
          {toast.message}
        </div>
      )}
    </div>
  );
}

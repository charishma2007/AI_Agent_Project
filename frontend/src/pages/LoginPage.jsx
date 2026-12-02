import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Eye, EyeOff, Lock, ShieldCheck, Sparkles } from 'lucide-react';
import { useApp } from '../context/AppContext';

export default function LoginPage() {
  const { login } = useApp();
  const navigate = useNavigate();
  const [identifier, setIdentifier] = useState('owner@rkfashionworld.com');
  const [password, setPassword] = useState('RKFashion@2026');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await login(identifier, password, rememberMe);
      navigate('/', { replace: true });
    } catch (err) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-ivory dark:bg-[#0D1321]">
      {/* Left Luxury Editorial Section */}
      <div className="relative hidden lg:flex flex-col justify-between overflow-hidden bg-navy p-12 text-ivory">
        <div
          className="absolute inset-0 opacity-20"
          style={{
            backgroundImage:
              'radial-gradient(circle at 20% 25%, #C9A66B 0%, transparent 45%), radial-gradient(circle at 80% 80%, #E8DFD3 0%, transparent 40%)',
          }}
        />
        <div className="relative z-10 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl border border-gold/50 bg-gold/15 text-gold">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <div className="font-serif text-xl font-bold tracking-wider text-gold">RK FASHION WORLD</div>
            <div className="text-xs uppercase tracking-[0.22em] text-ivory/70">Autonomous AI Business Agent</div>
          </div>
        </div>

        <div className="relative z-10 my-auto max-w-lg space-y-6">
          {/* Bespoke Fashion Atelier Visual Frame */}
          <div className="rounded-3xl border border-gold/30 bg-white/5 p-6 backdrop-blur-xs">
            <div className="flex items-center justify-between text-xs uppercase tracking-[0.2em] text-gold mb-4">
              <span>Atelier Command Suite</span>
              <span>Retail &amp; Wholesale</span>
            </div>
            <div className="grid grid-cols-3 gap-3">
              {[
                { label: 'Heritage Silk', tag: 'Festive Edit', color: '#8A243B' },
                { label: 'Tailored Cotton', tag: 'Everyday Luxury', color: '#355C8A' },
                { label: 'Artisan Leather', tag: 'Signature Craft', color: '#4A2E1B' },
              ].map((card) => (
                <div key={card.label} className="rounded-2xl border border-white/10 bg-white/5 p-3">
                  <div className="h-20 rounded-xl mb-2.5 flex items-center justify-center" style={{ backgroundColor: card.color }}>
                    <span className="font-serif text-xs text-ivory/90 tracking-wide">RK</span>
                  </div>
                  <div className="font-serif text-xs font-semibold text-ivory">{card.label}</div>
                  <div className="text-[10px] text-ivory/60">{card.tag}</div>
                </div>
              ))}
            </div>
          </div>

          <h1 className="font-serif text-4xl font-bold leading-tight text-ivory">
            You Command. <span className="text-gold">AI Executes.</span>
          </h1>
          <p className="text-sm leading-relaxed text-ivory/75">
            An exclusive autonomous operations workspace built solely for the owner of RK Fashion World. Issue natural language commands to manage stock, collections, wholesale quotations, supplier restocking, billing, and returns—with full database verification and approval control.
          </p>
        </div>

        <div className="relative z-10 flex items-center gap-2 text-xs text-ivory/60">
          <ShieldCheck className="h-4 w-4 text-gold" />
          <span>Owner-Exclusive Access • Real Tool-Calling Automation • Persistent Ledger</span>
        </div>
      </div>

      {/* Right Owner Login Form */}
      <div className="flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-md space-y-8 rounded-3xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-8 sm:p-10 shadow-luxury">
          <div className="space-y-2">
            <div className="lg:hidden font-serif text-xl font-bold text-navy dark:text-gold">RK FASHION WORLD</div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-gold/15 px-3 py-1 text-[11px] font-semibold text-navy dark:text-gold">
              <Lock className="h-3 w-3" /> Business Owner Portal
            </span>
            <h2 className="font-serif text-2xl font-bold text-navy dark:text-ivory pt-1">Owner Sign In</h2>
            <p className="text-xs text-charcoal/65 dark:text-beige/65">
              Sign in to access the RK Fashion World AI Command Center.
            </p>
          </div>

          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 dark:border-red-800/50 dark:bg-red-950/40 px-4 py-3 text-xs text-red-700 dark:text-red-300">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-navy dark:text-beige mb-1.5">
                Business Owner Email or Username
              </label>
              <input
                type="text"
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="owner@rkfashionworld.com"
                className="w-full rounded-xl border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] px-4 py-2.5 text-sm outline-none focus:border-gold transition"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-navy dark:text-beige mb-1.5">Password</label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-xl border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] px-4 py-2.5 pr-10 text-sm outline-none focus:border-gold transition"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-charcoal/50 hover:text-navy dark:text-beige/50"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <div className="flex items-center justify-between text-xs">
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  className="rounded border-beige text-navy focus:ring-gold"
                />
                <span>Remember me</span>
              </label>
              <span className="text-[11px] text-charcoal/50 dark:text-beige/50">Role: Business Owner</span>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-xl bg-navy hover:bg-navy/90 dark:bg-gold dark:text-navy py-3 text-sm font-semibold text-ivory shadow-md transition disabled:opacity-60"
            >
              {loading ? 'Authenticating...' : 'Enter AI Command Center'}
            </button>
          </form>

          <div className="rounded-xl border border-beige dark:border-white/10 bg-ivory/70 dark:bg-[#0D1321]/60 p-3 text-[11px] text-charcoal/70 dark:text-beige/70">
            <div className="font-semibold text-navy dark:text-gold mb-0.5">Demo Owner Credentials</div>
            <div>Email: <code>owner@rkfashionworld.com</code> (or <code>rkowner</code>)</div>
            <div>Password: <code>RKFashion@2026</code></div>
          </div>
        </div>
      </div>
    </div>
  );
}

import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { apiFetch, getApiErrorMessage } from '../api';

function AuthPageFrame({ title, subtitle, children }) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-ivory dark:bg-[#0D1321] p-6">
      <div className="w-full max-w-md space-y-6 rounded-3xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-8 sm:p-10 shadow-luxury">
        <div className="space-y-1.5">
          <div className="font-serif text-xl font-bold text-navy dark:text-gold">RK Fashion World</div>
          <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">{title}</h1>
          <p className="text-xs text-charcoal/65 dark:text-beige/65">{subtitle}</p>
        </div>
        {children}
      </div>
    </div>
  );
}

function StatusMessage({ message, error = false }) {
  if (message == null || message === '') return null;
  const displayMessage = typeof message === 'string'
    ? message
    : getApiErrorMessage(message);
  return (
    <div className={`rounded-xl border px-4 py-3 text-xs ${
      error
        ? 'border-red-200 bg-red-50 text-red-700 dark:border-red-800/50 dark:bg-red-950/40 dark:text-red-300'
        : 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800/50 dark:bg-emerald-950/40 dark:text-emerald-300'
    }`}>
      {displayMessage}
    </div>
  );
}

function AuthField({ label, type = 'text', ...props }) {
  return (
    <label className="block text-xs font-semibold text-navy dark:text-beige">
      <span className="mb-1.5 block">{label}</span>
      <input
        type={type}
        required
        {...props}
        className="w-full rounded-xl border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] px-4 py-2.5 text-sm outline-none focus:border-gold transition"
      />
    </label>
  );
}

function SubmitButton({ loading, children }) {
  return (
    <button
      type="submit"
      disabled={loading}
      className="w-full rounded-xl bg-navy hover:bg-navy/90 dark:bg-gold dark:text-navy py-3 text-sm font-semibold text-ivory shadow-md transition disabled:opacity-60"
    >
      {loading ? 'Please wait…' : children}
    </button>
  );
}

export function OwnerRegistrationPage() {
  const [values, setValues] = useState({
    owner_name: '',
    shop_name: '',
    email: '',
    phone_number: '',
    password: '',
    confirm_password: '',
  });
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const update = (key) => (event) => setValues((current) => ({ ...current, [key]: event.target.value }));
  const submit = async (event) => {
    event.preventDefault();
    setMessage('');
    setError('');
    setLoading(true);
    try {
      const result = await apiFetch('/api/auth/register', {
        method: 'POST',
        body: JSON.stringify(values),
      });
      setMessage(result.message);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Registration failed. Please try again.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthPageFrame title="Create an owner account" subtitle="Set up your independent clothing business workspace.">
      <StatusMessage message={error} error />
      <StatusMessage message={message} />
      <form onSubmit={submit} className="space-y-4">
        <AuthField label="Owner Name" autoComplete="name" value={values.owner_name} onChange={update('owner_name')} />
        <AuthField label="Shop Name" autoComplete="organization" value={values.shop_name} onChange={update('shop_name')} />
        <AuthField label="Email" type="email" autoComplete="email" value={values.email} onChange={update('email')} />
        <AuthField label="Phone Number" type="tel" autoComplete="tel" value={values.phone_number} onChange={update('phone_number')} />
        <AuthField label="Password (at least 10 characters)" type="password" autoComplete="new-password" minLength={10} value={values.password} onChange={update('password')} />
        <AuthField label="Confirm Password" type="password" autoComplete="new-password" minLength={10} value={values.confirm_password} onChange={update('confirm_password')} />
        <SubmitButton loading={loading}>Register Owner Account</SubmitButton>
      </form>
      <p className="text-center text-xs text-charcoal/65 dark:text-beige/65">
        Already registered? <Link className="font-semibold text-navy dark:text-gold" to="/login">Sign in</Link>
      </p>
    </AuthPageFrame>
  );
}

export function VerifyOwnerEmailPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const requested = useRef(false);

  useEffect(() => {
    if (!token || requested.current) {
      if (!token) setError('Verification link is missing its token.');
      return;
    }
    requested.current = true;
    apiFetch('/api/auth/verify-email', {
      method: 'POST',
      body: JSON.stringify({ token }),
    })
      .then((result) => setMessage(result.message))
      .catch((err) => setError(getApiErrorMessage(err, 'Email verification failed. Please request a new link.')));
  }, [token]);

  return (
    <AuthPageFrame title="Verify your email" subtitle="Confirm your owner account email address.">
      <StatusMessage message={error} error />
      <StatusMessage message={message} />
      <Link className="block text-center text-sm font-semibold text-navy dark:text-gold" to="/login">Continue to sign in</Link>
    </AuthPageFrame>
  );
}

export function ForgotOwnerPasswordPage() {
  const [email, setEmail] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    setLoading(true);
    try {
      const result = await apiFetch('/api/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({ email }),
      });
      setMessage(result.message);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthPageFrame title="Forgot password" subtitle="We’ll send reset instructions to your owner email address.">
      <StatusMessage message={error} error />
      <StatusMessage message={message} />
      <form onSubmit={submit} className="space-y-4">
        <AuthField label="Email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} />
        <SubmitButton loading={loading}>Send Reset Instructions</SubmitButton>
      </form>
      <Link className="block text-center text-xs font-semibold text-navy dark:text-gold" to="/login">Return to sign in</Link>
    </AuthPageFrame>
  );
}

export function ResetOwnerPasswordPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const token = searchParams.get('token') || '';
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    if (!token) {
      setError('Password reset link is missing its token.');
      return;
    }
    setLoading(true);
    try {
      const result = await apiFetch('/api/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify({ token, password, confirm_password: confirmPassword }),
      });
      setMessage(result.message);
      setTimeout(() => navigate('/login', { replace: true }), 1200);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthPageFrame title="Set a new password" subtitle="Choose a new password for your owner account.">
      <StatusMessage message={error} error />
      <StatusMessage message={message} />
      <form onSubmit={submit} className="space-y-4">
        <AuthField label="New Password (at least 10 characters)" type="password" autoComplete="new-password" minLength={10} value={password} onChange={(event) => setPassword(event.target.value)} />
        <AuthField label="Confirm New Password" type="password" autoComplete="new-password" minLength={10} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} />
        <SubmitButton loading={loading}>Update Password</SubmitButton>
      </form>
      <Link className="block text-center text-xs font-semibold text-navy dark:text-gold" to="/login">Return to sign in</Link>
    </AuthPageFrame>
  );
}

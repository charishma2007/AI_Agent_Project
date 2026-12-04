import React, { useEffect, useState } from 'react';
import { ArrowLeft, KeyRound, LogOut, Save, UserRound, X } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { apiFetch, getApiErrorMessage } from '../api';
import { useApp } from '../context/AppContext';

const fieldClass = 'w-full rounded-xl border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] px-4 py-2.5 text-sm outline-none focus:border-gold transition';

function ProfileField({ label, value, editing = false, onChange, type = 'text', autoComplete }) {
  return (
    <label className="block text-xs font-semibold text-navy dark:text-beige">
      <span className="mb-1.5 block">{label}</span>
      {editing ? (
        <input
          required
          type={type}
          value={value || ''}
          onChange={onChange}
          autoComplete={autoComplete}
          className={fieldClass}
        />
      ) : (
        <div className="min-h-10 rounded-xl border border-beige/70 dark:border-white/10 bg-ivory/60 dark:bg-[#0D1321]/50 px-4 py-2.5 text-sm font-medium text-charcoal dark:text-ivory">
          {value || 'Not provided'}
        </div>
      )}
    </label>
  );
}

function StatusMessage({ message, error = false }) {
  if (!message) return null;
  return (
    <div className={`rounded-xl border px-4 py-3 text-xs ${
      error
        ? 'border-red-200 bg-red-50 text-red-700 dark:border-red-800/50 dark:bg-red-950/40 dark:text-red-300'
        : 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800/50 dark:bg-emerald-950/40 dark:text-emerald-300'
    }`}>
      {message}
    </div>
  );
}

export default function OwnerProfilePage() {
  const { owner, logout, setOwnerProfile } = useApp();
  const navigate = useNavigate();
  const location = useLocation();
  const [profile, setProfile] = useState(owner);
  const [form, setForm] = useState({});
  const [editing, setEditing] = useState(false);
  const [passwords, setPasswords] = useState({
    current_password: '',
    new_password: '',
    confirm_password: '',
  });
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [savingProfile, setSavingProfile] = useState(false);
  const [savingPassword, setSavingPassword] = useState(false);

  useEffect(() => {
    setProfile(owner);
    setForm({
      full_name: owner?.full_name || '',
      business_name: owner?.business_name || '',
      email: owner?.email || '',
      phone_number: owner?.phone_number || '',
    });
  }, [owner]);

  const updateForm = (key) => (event) => {
    setForm((current) => ({ ...current, [key]: event.target.value }));
  };
  const updatePassword = (key) => (event) => {
    setPasswords((current) => ({ ...current, [key]: event.target.value }));
  };

  const saveProfile = async (event) => {
    event.preventDefault();
    setMessage('');
    setError('');
    setSavingProfile(true);
    try {
      const result = await apiFetch('/api/auth/me', {
        method: 'PATCH',
        body: JSON.stringify(form),
      });
      setProfile(result.owner);
      setOwnerProfile(result.owner);
      setEditing(false);
      if (result.email_verification_required) {
        await logout({ sessionAlreadyRevoked: true });
        navigate('/login', {
          replace: true,
          state: { authMessage: result.message },
        });
        return;
      }
      setMessage(result.message);
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'Could not update your profile.'));
    } finally {
      setSavingProfile(false);
    }
  };

  const changePassword = async (event) => {
    event.preventDefault();
    setMessage('');
    setError('');
    setSavingPassword(true);
    try {
      const result = await apiFetch('/api/auth/change-password', {
        method: 'POST',
        body: JSON.stringify(passwords),
      });
      setPasswords({ current_password: '', new_password: '', confirm_password: '' });
      setMessage(result.message);
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'Could not change your password.'));
    } finally {
      setSavingPassword(false);
    }
  };

  const handleLogout = async () => {
    if (!window.confirm('Are you sure you want to log out?')) return;
    await logout();
    navigate('/login', { replace: true });
  };

  const cancelEditing = () => {
    setForm({
      full_name: profile?.full_name || '',
      business_name: profile?.business_name || '',
      email: profile?.email || '',
      phone_number: profile?.phone_number || '',
    });
    setEditing(false);
    setError('');
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-serif text-2xl font-bold text-navy dark:text-ivory">Owner Profile</h1>
          <p className="text-xs text-charcoal/65 dark:text-beige/65">Manage your owner account and security.</p>
        </div>
        <button
          type="button"
          onClick={() => navigate('/')}
          className="inline-flex items-center gap-2 rounded-xl border border-beige dark:border-white/15 px-3.5 py-2 text-xs font-semibold text-navy dark:text-ivory hover:border-gold transition"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Dashboard
        </button>
      </div>

      <StatusMessage message={location.state?.authMessage} />
      <StatusMessage message={message} />
      <StatusMessage message={error} error />

      <section className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-6 shadow-luxury space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <UserRound className="h-4 w-4 text-gold" />
            <h2 className="font-serif text-lg font-semibold text-navy dark:text-ivory">Owner details</h2>
          </div>
          {!editing && (
            <button
              type="button"
              onClick={() => {
                setMessage('');
                setError('');
                setEditing(true);
              }}
              className="rounded-xl bg-navy px-3.5 py-2 text-xs font-semibold text-ivory hover:bg-navy/90 dark:bg-gold dark:text-navy transition"
            >
              Edit Profile
            </button>
          )}
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span className={`rounded-full px-2.5 py-1 font-semibold ${
            profile?.is_email_verified
              ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300'
              : 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300'
          }`}>
            {profile?.is_email_verified ? 'Email verified · Active' : 'Email verification pending'}
          </span>
        </div>

        <form onSubmit={saveProfile} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <ProfileField label="Owner Name" value={editing ? form.full_name : profile?.full_name} editing={editing} onChange={updateForm('full_name')} autoComplete="name" />
            <ProfileField label="Shop / Business Name" value={editing ? form.business_name : profile?.business_name} editing={editing} onChange={updateForm('business_name')} autoComplete="organization" />
            <ProfileField label="Email Address" value={editing ? form.email : profile?.email} editing={editing} onChange={updateForm('email')} type="email" autoComplete="email" />
            <ProfileField label="Phone Number" value={editing ? form.phone_number : profile?.phone_number} editing={editing} onChange={updateForm('phone_number')} type="tel" autoComplete="tel" />
          </div>
          {editing && (
            <div className="flex flex-wrap justify-end gap-2">
              <button
                type="button"
                onClick={cancelEditing}
                className="inline-flex items-center gap-1.5 rounded-xl border border-beige dark:border-white/15 px-3.5 py-2 text-xs font-semibold"
              >
                <X className="h-3.5 w-3.5" /> Cancel
              </button>
              <button
                type="submit"
                disabled={savingProfile}
                className="inline-flex items-center gap-1.5 rounded-xl bg-navy px-3.5 py-2 text-xs font-semibold text-ivory disabled:opacity-60 dark:bg-gold dark:text-navy"
              >
                <Save className="h-3.5 w-3.5" /> {savingProfile ? 'Saving…' : 'Save Profile'}
              </button>
            </div>
          )}
        </form>
      </section>

      <section className="rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] p-6 shadow-luxury space-y-5">
        <div className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-gold" />
          <h2 className="font-serif text-lg font-semibold text-navy dark:text-ivory">Change password</h2>
        </div>
        <form onSubmit={changePassword} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <ProfileField label="Current Password" value={passwords.current_password} editing onChange={updatePassword('current_password')} type="password" autoComplete="current-password" />
            <ProfileField label="New Password (at least 10 characters)" value={passwords.new_password} editing onChange={updatePassword('new_password')} type="password" autoComplete="new-password" />
            <ProfileField label="Confirm New Password" value={passwords.confirm_password} editing onChange={updatePassword('confirm_password')} type="password" autoComplete="new-password" />
          </div>
          <button
            type="submit"
            disabled={savingPassword}
            className="rounded-xl bg-navy px-3.5 py-2 text-xs font-semibold text-ivory disabled:opacity-60 dark:bg-gold dark:text-navy"
          >
            {savingPassword ? 'Updating…' : 'Change Password'}
          </button>
        </form>
      </section>

      <div className="flex justify-end">
        <button
          type="button"
          onClick={handleLogout}
          className="inline-flex items-center gap-2 rounded-xl border border-red-200 px-3.5 py-2 text-xs font-semibold text-red-700 hover:bg-red-50 dark:border-red-800/50 dark:text-red-300 dark:hover:bg-red-950/40 transition"
        >
          <LogOut className="h-4 w-4" /> Logout
        </button>
      </div>
    </div>
  );
}

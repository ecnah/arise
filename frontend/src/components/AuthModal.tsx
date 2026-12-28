import React, { useState } from 'react';
import { LogOut, ShieldCheck, User, X } from 'lucide-react';
import { isSupabaseConfigured, supabase } from '../lib/supabase';

import type { HealthInfo } from '../types/arise';

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  userEmail: string | null;
  health?: HealthInfo | null;
  onAuthChange: (userId: string | null, email: string | null) => void;
}

export const AuthModal: React.FC<AuthModalProps> = ({ open, onClose, userEmail, health, onAuthChange }) => {
  const [mode, setMode] = useState<'signin' | 'signup'>('signin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!open) return null;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!supabase) return;
    setBusy(true);
    setMessage(null);
    try {
      if (mode === 'signin') {
        const { data, error } = await supabase.auth.signInWithPassword({ email, password });
        if (error) throw error;
        onAuthChange(data.user?.id || null, data.user?.email || null);
        onClose();
      } else {
        const { data, error } = await supabase.auth.signUp({ email, password });
        if (error) throw error;
        setMessage('Account created! Check your email to confirm (if enabled) or sign in.');
        if (data.user && data.session) {
          onAuthChange(data.user.id, data.user.email || null);
          onClose();
        }
      }
    } catch (err) {
      setMessage(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setBusy(false);
    }
  };

  const signOut = async () => {
    if (!supabase) return;
    await supabase.auth.signOut();
    onAuthChange(null, null);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-3">
      <div className="hud-panel hud-corner-brackets w-full max-w-md overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-cyan-500/20">
          <div className="flex items-center gap-2">
            <User className="w-5 h-5 text-amber-400" />
            <h2 className="font-display text-sm tracking-[0.2em] uppercase text-white">Operator Identity</h2>
          </div>
          <button onClick={onClose} className="p-1.5 rounded hover:bg-cyan-900/50 text-cyan-300">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          {health?.supabase_connected && !health.supabase_schema_ready && (
            <div className="p-3 rounded-lg border border-amber-400/50 bg-amber-950/40 text-xs text-amber-100 space-y-1">
              <p className="font-display uppercase tracking-wider text-amber-300">Supabase Connected — One Step Left</p>
              <p className="leading-relaxed">
                Your Supabase project is reachable and JWKS auth is active, but the ARISE tables haven&apos;t been created yet.
                Paste <code className="font-mono text-cyan-200">supabase/arise_full_setup.sql</code> into your Supabase SQL Editor and click <strong>Run</strong>.
              </p>
            </div>
          )}
          {!isSupabaseConfigured ? (
            <div className="space-y-3 text-sm text-slate-200">
              <div className="flex items-center gap-2 text-emerald-300 font-display text-xs uppercase tracking-wider">
                <ShieldCheck className="w-4 h-4" /> Local Private Session Active
              </div>
              <p className="text-xs text-slate-300 leading-relaxed">
                ARISE is currently storing your conversation history, memories, reminders, and projects locally in{' '}
                <code className="text-cyan-300 font-mono">backend/data/arise.db</code>.
              </p>
              <p className="text-xs text-slate-400 leading-relaxed">
                To enable cloud multi-device sync with Supabase Auth & PostgreSQL RLS, run{' '}
                <code className="text-cyan-300 font-mono">supabase/migrations/001_arise_schema.sql</code> and set{' '}
                <code className="text-cyan-300 font-mono">VITE_SUPABASE_URL</code>,{' '}
                <code className="text-cyan-300 font-mono">VITE_SUPABASE_ANON_KEY</code>, and backend Supabase keys in{' '}
                <code className="text-cyan-300 font-mono">.env</code>.
              </p>
            </div>
          ) : userEmail ? (
            <div className="space-y-4">
              <p className="text-sm text-cyan-100">
                Signed in as <strong className="text-white">{userEmail}</strong>
              </p>
              <button
                onClick={signOut}
                className="w-full inline-flex items-center justify-center gap-2 px-4 py-2 rounded border border-rose-400/60 bg-rose-500/20 text-rose-200 text-xs font-display uppercase tracking-wider"
              >
                <LogOut className="w-4 h-4" /> Sign Out
              </button>
            </div>
          ) : (
            <form onSubmit={submit} className="space-y-3">
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setMode('signin')}
                  className={`py-1.5 rounded border text-xs font-display uppercase ${
                    mode === 'signin' ? 'border-cyan-300 bg-cyan-500/20 text-white' : 'border-cyan-500/20 text-slate-400'
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => setMode('signup')}
                  className={`py-1.5 rounded border text-xs font-display uppercase ${
                    mode === 'signup' ? 'border-cyan-300 bg-cyan-500/20 text-white' : 'border-cyan-500/20 text-slate-400'
                  }`}
                >
                  Create Account
                </button>
              </div>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Email address"
                className="w-full px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
              />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Password"
                className="w-full px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
              />
              {message && <p className="text-xs font-mono text-amber-300">{message}</p>}
              <button
                type="submit"
                disabled={busy}
                className="w-full py-2.5 rounded border border-cyan-400/70 bg-cyan-500/25 text-white text-xs font-display uppercase tracking-wider disabled:opacity-50"
              >
                {busy ? 'Authenticating…' : mode === 'signin' ? 'Sign In' : 'Sign Up'}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};

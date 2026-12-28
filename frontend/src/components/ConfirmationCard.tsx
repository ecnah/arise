import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, ShieldAlert, XCircle } from 'lucide-react';
import type { PendingConfirmation } from '../types/arise';

interface ConfirmationCardProps {
  confirmation: PendingConfirmation;
  onResolve: (id: string, approved: boolean) => Promise<void>;
}

export const ConfirmationCard: React.FC<ConfirmationCardProps> = ({ confirmation, onResolve }) => {
  const [busy, setBusy] = useState(false);

  const decide = async (approved: boolean) => {
    setBusy(true);
    try {
      await onResolve(confirmation.id, approved);
    } finally {
      setBusy(false);
    }
  };

  const isResolved = confirmation.status !== 'pending';
  const riskColor =
    confirmation.risk_level === 'critical'
      ? 'border-rose-500/70 bg-rose-950/50'
      : 'border-amber-400/70 bg-amber-950/40';

  return (
    <div className={`mt-2.5 rounded-lg border p-3 ${isResolved ? 'border-slate-600/50 bg-slate-900/50' : riskColor}`}>
      <div className="flex items-start gap-2.5">
        {confirmation.risk_level === 'critical' ? (
          <ShieldAlert className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
        ) : (
          <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
        )}
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <p className="font-display text-xs tracking-wider uppercase text-amber-200">{confirmation.title}</p>
            <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-black/40 border border-white/10 uppercase text-amber-300">
              {isResolved ? confirmation.status : `${confirmation.risk_level} risk`}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-200/90 whitespace-pre-wrap">{confirmation.description}</p>

          {!isResolved && (
            <div className="mt-2.5 flex items-center gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => decide(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-emerald-400/70 bg-emerald-500/20 text-emerald-200 hover:bg-emerald-500/35 text-xs font-display tracking-wider uppercase transition disabled:opacity-50"
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                Approve & Execute
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => decide(false)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-rose-400/60 bg-rose-500/15 text-rose-200 hover:bg-rose-500/30 text-xs font-display tracking-wider uppercase transition disabled:opacity-50"
              >
                <XCircle className="w-3.5 h-3.5" />
                Deny
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

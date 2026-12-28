import React, { useEffect, useState } from 'react';
import {
  Bot,
  CheckCircle2,
  Download,
  Loader2,
  Play,
  Sparkles,
  Square,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  Volume2,
  X,
} from 'lucide-react';
import { api } from '../lib/api';
import type { AgentTask } from '../types/arise';

interface AgentMissionModalProps {
  open: boolean;
  onClose: () => void;
  tasks: AgentTask[];
  onRefresh: () => Promise<void>;
  onReadAloud: (text: string) => void;
  userId?: string | null;
}

const STATUS_BADGE: Record<string, string> = {
  queued: 'border-slate-500/50 bg-slate-800/60 text-slate-300',
  planning: 'border-cyan-400/60 bg-cyan-950/60 text-cyan-200',
  running: 'border-amber-400/70 bg-amber-950/60 text-amber-200',
  awaiting_confirmation: 'border-rose-400/70 bg-rose-950/60 text-rose-200',
  completed: 'border-emerald-400/60 bg-emerald-950/60 text-emerald-200',
  failed: 'border-rose-500/70 bg-rose-950/70 text-rose-200',
  cancelled: 'border-slate-500/60 bg-slate-900 text-slate-400',
};

export const AgentMissionModal: React.FC<AgentMissionModalProps> = ({
  open,
  onClose,
  tasks,
  onRefresh,
  onReadAloud,
  userId,
}) => {
  const [goal, setGoal] = useState('');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [correction, setCorrection] = useState('');
  const [fbToast, setFbToast] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      onRefresh().catch(() => {});
    }
  }, [open]);

  useEffect(() => {
    if (!selectedId && tasks.length > 0) setSelectedId(tasks[0].id);
  }, [tasks, selectedId]);

  if (!open) return null;

  const selected = tasks.find((t) => t.id === selectedId) || tasks[0] || null;

  const launchMission = async (e: React.FormEvent) => {
    e.preventDefault();
    const g = goal.trim();
    if (!g) return;
    setSubmitting(true);
    try {
      const created = await api.createAgentTask(g, userId);
      setGoal('');
      setSelectedId(created.id);
      await onRefresh();
    } finally {
      setSubmitting(false);
    }
  };

  const sendFeedback = async (rating: 'up' | 'down') => {
    if (!selected) return;
    const res = await api.submitTaskFeedback(
      selected.id,
      { rating, correction: correction.trim() },
      userId
    );
    setCorrection('');
    setFbToast(`Learned: "${res.lesson.lesson}"`);
    window.setTimeout(() => setFbToast(null), 5000);
    await onRefresh();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-3">
      <div className="hud-panel hud-corner-brackets w-full max-w-5xl max-h-[90vh] flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-cyan-500/20">
          <div className="flex items-center gap-2.5">
            <Bot className="w-5 h-5 text-cyan-400" />
            <h2 className="font-display text-sm sm:text-base tracking-[0.2em] uppercase text-white">
              Autonomous Agent Missions
            </h2>
          </div>
          <button onClick={onClose} className="p-1.5 rounded hover:bg-cyan-900/50 text-cyan-300">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Mission Assignment Bar */}
        <form onSubmit={launchMission} className="p-4 border-b border-cyan-500/15 bg-slate-950/60 flex flex-col sm:flex-row gap-2">
          <input
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            placeholder="Assign any task… e.g. 'Research top AI frameworks, write a comparison markdown file, and summarize key takeaways'"
            className="flex-1 px-3.5 py-2.5 rounded-lg bg-slate-900 border border-cyan-500/35 focus:border-cyan-300 focus:outline-none text-sm font-hud text-white placeholder:text-slate-400"
          />
          <button
            type="submit"
            disabled={submitting || goal.trim().length < 3}
            className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg border border-cyan-300/70 bg-cyan-500/25 hover:bg-cyan-500/40 text-xs font-display tracking-widest uppercase text-white disabled:opacity-45 shrink-0"
          >
            {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            Deploy Agent
          </button>
        </form>

        {/* Body */}
        <div className="grid grid-cols-1 md:grid-cols-12 flex-1 min-h-0 overflow-hidden">
          {/* Mission List */}
          <div className="md:col-span-4 border-r border-cyan-500/15 p-3 overflow-y-auto space-y-2">
            {tasks.length === 0 ? (
              <p className="text-xs font-mono text-slate-400 p-4 text-center border border-dashed border-cyan-500/20 rounded-lg">
                No missions assigned yet. Give ARISE a complex goal above!
              </p>
            ) : (
              tasks.map((t) => (
                <button
                  key={t.id}
                  onClick={() => setSelectedId(t.id)}
                  className={`w-full text-left p-3 rounded-lg border transition ${
                    selected?.id === t.id
                      ? 'border-cyan-300 bg-cyan-500/15'
                      : 'border-cyan-500/15 bg-slate-950/55 hover:border-cyan-400/40'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className={`font-mono text-[9px] px-1.5 py-0.5 rounded border uppercase ${STATUS_BADGE[t.status] || ''}`}>
                      {t.status.replace('_', ' ')}
                    </span>
                    <span className="font-mono text-[9px] text-slate-400">{t.steps.length} steps</span>
                  </div>
                  <p className="text-sm font-hud font-semibold text-white line-clamp-2">{t.goal}</p>
                </button>
              ))
            )}
          </div>

          {/* Selected Mission Detail */}
          <div className="md:col-span-8 p-4 overflow-y-auto space-y-4">
            {!selected ? (
              <p className="text-sm font-mono text-slate-400">Select a mission to inspect its live execution log.</p>
            ) : (
              <>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <span className={`font-mono text-[10px] px-2 py-0.5 rounded border uppercase ${STATUS_BADGE[selected.status] || ''}`}>
                      {selected.status.replace('_', ' ')}
                    </span>
                    <h3 className="mt-1.5 font-hud text-lg font-bold text-white">{selected.goal}</h3>
                  </div>
                  <div className="flex gap-1.5 shrink-0">
                    {['queued', 'planning', 'running'].includes(selected.status) && (
                      <button
                        onClick={() => api.cancelAgentTask(selected.id, userId).then(onRefresh)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-amber-400/60 bg-amber-950/50 text-amber-200 text-xs font-mono"
                      >
                        <Square className="w-3 h-3 fill-current" /> Cancel
                      </button>
                    )}
                    <button
                      onClick={() =>
                        api.deleteAgentTask(selected.id, userId).then(() => {
                          setSelectedId(null);
                          onRefresh();
                        })
                      }
                      className="p-1.5 rounded border border-rose-500/40 bg-rose-950/40 text-rose-300"
                      title="Delete mission"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                {/* Plan */}
                {selected.plan.length > 0 && (
                  <div className="p-3 rounded-lg bg-slate-950/60 border border-cyan-500/20">
                    <h4 className="font-display text-[11px] tracking-wider uppercase text-cyan-300 mb-2">
                      Execution Plan
                    </h4>
                    <ol className="space-y-1 text-xs font-hud text-slate-200 list-decimal list-inside">
                      {selected.plan.map((p, i) => (
                        <li key={i}>{p}</li>
                      ))}
                    </ol>
                  </div>
                )}

                {/* Tool Steps Stream */}
                <div className="space-y-2">
                  <h4 className="font-display text-[11px] tracking-wider uppercase text-amber-300 flex items-center gap-1.5">
                    {['planning', 'running'].includes(selected.status) && (
                      <Loader2 className="w-3.5 h-3.5 animate-spin text-amber-400" />
                    )}
                    Action Trace ({selected.steps.length})
                  </h4>
                  {selected.steps.length === 0 ? (
                    <p className="text-xs font-mono text-slate-400">Initializing agent reasoning loop…</p>
                  ) : (
                    selected.steps.map((s) => (
                      <div key={s.step_num} className="p-2.5 rounded-lg bg-slate-950/65 border border-cyan-500/15">
                        <div className="flex items-center justify-between text-[11px] font-mono mb-1">
                          <span className="text-cyan-200 font-semibold flex items-center gap-1.5">
                            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                            Step {s.step_num}: {s.tool}
                          </span>
                          <span className="text-slate-500">
                            {new Date(s.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                          </span>
                        </div>
                        <p className="text-xs text-slate-300 whitespace-pre-wrap break-words font-mono max-h-32 overflow-y-auto">
                          {s.output}
                        </p>
                      </div>
                    ))
                  )}
                </div>

                {/* Artifacts */}
                {selected.artifacts.length > 0 && (
                  <div className="p-3 rounded-lg bg-slate-950/60 border border-amber-400/30 space-y-2">
                    <h4 className="font-display text-[11px] tracking-wider uppercase text-amber-300">
                      Generated Artifacts
                    </h4>
                    <div className="flex flex-wrap gap-2">
                      {selected.artifacts.map((art, idx) =>
                        art.url ? (
                          <a
                            key={idx}
                            href={art.url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-cyan-400/50 bg-cyan-500/15 hover:bg-cyan-500/30 text-xs font-mono text-cyan-100"
                          >
                            <Download className="w-3.5 h-3.5" /> {art.title}
                          </a>
                        ) : (
                          <span
                            key={idx}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-amber-400/50 bg-amber-500/15 text-xs font-mono text-amber-200"
                          >
                            {art.title}
                          </span>
                        )
                      )}
                    </div>
                  </div>
                )}

                {/* Final Deliverable */}
                {selected.final_result && (
                  <div className="p-3.5 rounded-lg bg-cyan-950/35 border border-cyan-400/35 space-y-2">
                    <div className="flex items-center justify-between">
                      <h4 className="font-display text-[11px] tracking-wider uppercase text-cyan-200">
                        Final Deliverable
                      </h4>
                      <button
                        onClick={() => onReadAloud(selected.final_result)}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded bg-cyan-500/20 border border-cyan-400/40 text-[10px] font-mono text-cyan-100"
                      >
                        <Volume2 className="w-3 h-3" /> Read Aloud
                      </button>
                    </div>
                    <p className="text-sm font-hud text-slate-100 whitespace-pre-wrap leading-relaxed">
                      {selected.final_result}
                    </p>
                  </div>
                )}

                {/* Self-Reflection & Learning Feedback */}
                {selected.reflection && (
                  <div className="p-3 rounded-lg bg-emerald-950/25 border border-emerald-400/35">
                    <div className="flex items-center gap-1.5 font-display text-[10px] tracking-wider uppercase text-emerald-300 mb-1">
                      <Sparkles className="w-3.5 h-3.5" /> Self-Learned Takeaway
                    </div>
                    <p className="text-xs text-emerald-100/90">{selected.reflection}</p>
                  </div>
                )}

                {selected.status === 'completed' && (
                  <div className="p-3 rounded-lg bg-slate-950/55 border border-cyan-500/20 space-y-2">
                    <p className="font-mono text-[10px] uppercase text-cyan-300">
                      Train ARISE from this mission:
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <input
                        value={correction}
                        onChange={(e) => setCorrection(e.target.value)}
                        placeholder="Optional correction or tip for next time…"
                        className="flex-1 min-w-[180px] px-3 py-1.5 rounded bg-slate-900 border border-cyan-500/25 text-xs text-white"
                      />
                      <button
                        onClick={() => sendFeedback('up')}
                        className={`inline-flex items-center gap-1 px-3 py-1.5 rounded border text-xs font-mono ${
                          selected.feedback === 'up'
                            ? 'border-emerald-300 bg-emerald-500/30 text-white'
                            : 'border-emerald-500/40 bg-emerald-950/40 text-emerald-200 hover:bg-emerald-500/25'
                        }`}
                      >
                        <ThumbsUp className="w-3.5 h-3.5" /> Good Job
                      </button>
                      <button
                        onClick={() => sendFeedback('down')}
                        className={`inline-flex items-center gap-1 px-3 py-1.5 rounded border text-xs font-mono ${
                          selected.feedback === 'down'
                            ? 'border-rose-300 bg-rose-500/30 text-white'
                            : 'border-rose-500/40 bg-rose-950/40 text-rose-200 hover:bg-rose-500/25'
                        }`}
                      >
                        <ThumbsDown className="w-3.5 h-3.5" /> Improve
                      </button>
                    </div>
                    {fbToast && <p className="text-[11px] font-mono text-emerald-300">{fbToast}</p>}
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

import React, { useEffect, useState } from 'react';
import {
  Brain,
  Cpu,
  Loader2,
  Play,
  Plus,
  ShieldCheck,
  Sparkles,
  Trash2,
  Wrench,
  X,
} from 'lucide-react';
import { api } from '../lib/api';
import type {
  AgentDirective,
  CustomSkill,
  EvolutionAuditResult,
  EvolutionStats,
  LearnedLesson,
} from '../types/arise';

interface EvolutionLabModalProps {
  open: boolean;
  onClose: () => void;
  userId?: string | null;
  onStatsUpdated?: (stats: EvolutionStats) => void;
}

export const EvolutionLabModal: React.FC<EvolutionLabModalProps> = ({
  open,
  onClose,
  userId,
  onStatsUpdated,
}) => {
  const [tab, setTab] = useState<'overview' | 'skills' | 'lessons' | 'directives'>('overview');
  const [stats, setStats] = useState<EvolutionStats | null>(null);
  const [skills, setSkills] = useState<CustomSkill[]>([]);
  const [lessons, setLessons] = useState<LearnedLesson[]>([]);
  const [directives, setDirectives] = useState<AgentDirective[]>([]);
  const [audit, setAudit] = useState<EvolutionAuditResult | null>(null);
  const [auditing, setAuditing] = useState(false);

  // Forge form
  const [forgeDesc, setForgeDesc] = useState('');
  const [forgeName, setForgeName] = useState('');
  const [forgeType, setForgeType] = useState<'python' | 'workflow'>('python');
  const [forging, setForging] = useState(false);
  const [runOutputs, setRunOutputs] = useState<Record<string, string>>({});
  const [runParams, setRunParams] = useState<Record<string, string>>({});

  // Lesson & Directive forms
  const [lessonTopic, setLessonTopic] = useState('');
  const [lessonBody, setLessonBody] = useState('');
  const [dirTitle, setDirTitle] = useState('');
  const [dirBody, setDirBody] = useState('');

  const loadAll = async () => {
    const [st, sk, ls, dr] = await Promise.all([
      api.getEvolutionStats(userId),
      api.listSkills(userId),
      api.listLessons(undefined, userId),
      api.listDirectives(userId),
    ]);
    setStats(st);
    setSkills(sk);
    setLessons(ls);
    setDirectives(dr);
    onStatsUpdated?.(st);
  };

  useEffect(() => {
    if (open) loadAll().catch(() => {});
  }, [open]);

  if (!open) return null;

  const handleForge = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!forgeDesc.trim()) return;
    setForging(true);
    try {
      await api.forgeSkill(
        { description: forgeDesc, skill_type: forgeType, preferred_name: forgeName.trim() || undefined },
        userId
      );
      setForgeDesc('');
      setForgeName('');
      await loadAll();
    } finally {
      setForging(false);
    }
  };

  const handleAudit = async () => {
    setAuditing(true);
    try {
      const res = await api.runEvolutionAudit(userId);
      setAudit(res);
      await loadAll();
    } finally {
      setAuditing(false);
    }
  };

  const handleRunSkill = async (s: CustomSkill) => {
    let parsed: Record<string, unknown> = {};
    const raw = runParams[s.id] || '{}';
    try {
      parsed = JSON.parse(raw);
    } catch {
      setRunOutputs((p) => ({ ...p, [s.id]: 'Invalid JSON params.' }));
      return;
    }
    const res = await api.runSkill(s.id, parsed, userId);
    setRunOutputs((p) => ({ ...p, [s.id]: res.summary }));
    await loadAll();
  };

  const addLesson = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!lessonTopic.trim() || !lessonBody.trim()) return;
    await api.createLesson({ topic: lessonTopic, lesson: lessonBody, source: 'user_taught' }, userId);
    setLessonTopic('');
    setLessonBody('');
    await loadAll();
  };

  const addDirective = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!dirTitle.trim() || !dirBody.trim()) return;
    await api.createDirective({ title: dirTitle, directive: dirBody, active: true }, userId);
    setDirTitle('');
    setDirBody('');
    await loadAll();
  };

  const xpPct = stats ? Math.min(100, Math.round(((stats.xp % 100) / 100) * 100)) : 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-3">
      <div className="hud-panel hud-corner-brackets w-full max-w-5xl max-h-[90vh] flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-cyan-500/20">
          <div className="flex items-center gap-2.5">
            <Sparkles className="w-5 h-5 text-amber-400" />
            <h2 className="font-display text-sm sm:text-base tracking-[0.2em] uppercase text-white">
              Self-Evolution & Skill Forge Lab
            </h2>
          </div>
          <button onClick={onClose} className="p-1.5 rounded hover:bg-cyan-900/50 text-cyan-300">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Navigation Tabs */}
        <div className="flex flex-wrap gap-1.5 px-5 pt-3 border-b border-cyan-500/15">
          {[
            { id: 'overview' as const, label: 'Growth & Audit', icon: Cpu },
            { id: 'skills' as const, label: `Skill Forge (${skills.length})`, icon: Wrench },
            { id: 'lessons' as const, label: `Lessons (${lessons.length})`, icon: Brain },
            { id: 'directives' as const, label: `Directives (${directives.length})`, icon: ShieldCheck },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-t border-b-2 text-xs font-display tracking-wider uppercase transition ${
                tab === t.id
                  ? 'border-amber-400 bg-amber-500/15 text-white'
                  : 'border-transparent text-slate-400 hover:text-cyan-200'
              }`}
            >
              <t.icon className="w-3.5 h-3.5" />
              {t.label}
            </button>
          ))}
        </div>

        <div className="p-5 overflow-y-auto flex-1 space-y-4">
          {tab === 'overview' && (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                {[
                  { label: 'Evolution Lvl', val: `LV ${stats?.level ?? 1}`, accent: 'text-amber-300' },
                  { label: 'Missions Done', val: stats?.missions_completed ?? 0, accent: 'text-cyan-300' },
                  { label: 'Lessons Learned', val: stats?.lessons_count ?? 0, accent: 'text-emerald-300' },
                  { label: 'Verified Skills', val: stats?.skills_verified ?? 0, accent: 'text-cyan-200' },
                  { label: 'Approval Rate', val: `${stats?.approval_rate ?? 100}%`, accent: 'text-amber-200' },
                ].map((kpi) => (
                  <div key={kpi.label} className="p-3 rounded-lg bg-slate-950/65 border border-cyan-500/20 text-center">
                    <div className={`font-display text-xl font-bold ${kpi.accent}`}>{kpi.val}</div>
                    <div className="font-mono text-[10px] text-slate-400 uppercase mt-1">{kpi.label}</div>
                  </div>
                ))}
              </div>

              {/* XP Progress Bar */}
              <div className="p-3.5 rounded-lg bg-slate-950/55 border border-cyan-500/20">
                <div className="flex justify-between font-mono text-[11px] text-cyan-200 mb-1.5">
                  <span>Neural Experience (XP: {stats?.xp ?? 0})</span>
                  <span>Next level at {stats?.next_level_xp ?? 100} XP</span>
                </div>
                <div className="h-2.5 rounded-full bg-slate-900 overflow-hidden border border-cyan-500/25">
                  <div
                    className="h-full bg-gradient-to-r from-cyan-400 to-amber-400 transition-all duration-500"
                    style={{ width: `${xpPct}%` }}
                  />
                </div>
              </div>

              {/* Self-Improvement Audit */}
              <div className="p-4 rounded-lg bg-slate-950/60 border border-amber-400/35 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="font-display text-xs tracking-wider uppercase text-amber-300">
                      Self-Improvement Diagnostic Audit
                    </h3>
                    <p className="text-xs text-slate-400">
                      ARISE analyzes its own missions, feedback, and skill gaps to propose safe self-upgrades.
                    </p>
                  </div>
                  <button
                    onClick={handleAudit}
                    disabled={auditing}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-amber-400/70 bg-amber-500/20 hover:bg-amber-500/35 text-xs font-display tracking-wider uppercase text-amber-100 disabled:opacity-50"
                  >
                    {auditing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
                    Run Self-Audit
                  </button>
                </div>

                {audit && (
                  <div className="space-y-3 pt-2 border-t border-amber-500/20">
                    <p className="text-sm font-hud text-cyan-50">{audit.assessment}</p>

                    {audit.proposed_skills.length > 0 && (
                      <div className="space-y-2">
                        <h4 className="font-mono text-[10px] uppercase text-cyan-300">Proposed New Skills:</h4>
                        {audit.proposed_skills.map((ps) => (
                          <div
                            key={ps.name}
                            className="flex items-center justify-between gap-3 p-2.5 rounded bg-slate-900/80 border border-cyan-500/20"
                          >
                            <div>
                              <p className="font-mono text-xs text-white">{ps.name}</p>
                              <p className="text-xs text-slate-300">{ps.description}</p>
                            </div>
                            <button
                              onClick={async () => {
                                await api.forgeSkill(
                                  { description: ps.description, preferred_name: ps.name, skill_type: 'python' },
                                  userId
                                );
                                await loadAll();
                                setTab('skills');
                              }}
                              className="px-3 py-1.5 rounded border border-cyan-400/60 bg-cyan-500/20 text-[10px] font-display uppercase text-white shrink-0"
                            >
                              Forge Now
                            </button>
                          </div>
                        ))}
                      </div>
                    )}

                    {audit.proposed_directives.length > 0 && (
                      <div className="space-y-2">
                        <h4 className="font-mono text-[10px] uppercase text-emerald-300">Proposed Directives:</h4>
                        {audit.proposed_directives.map((pd) => (
                          <div
                            key={pd.title}
                            className="flex items-center justify-between gap-3 p-2.5 rounded bg-slate-900/80 border border-emerald-500/20"
                          >
                            <div>
                              <p className="text-xs font-semibold text-white">{pd.title}</p>
                              <p className="text-xs text-slate-300">{pd.directive}</p>
                            </div>
                            <button
                              onClick={async () => {
                                await api.createDirective({ title: pd.title, directive: pd.directive, active: true }, userId);
                                await loadAll();
                                setTab('directives');
                              }}
                              className="px-3 py-1.5 rounded border border-emerald-400/60 bg-emerald-500/20 text-[10px] font-display uppercase text-emerald-100 shrink-0"
                            >
                              Adopt Rule
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </>
          )}

          {tab === 'skills' && (
            <div className="space-y-4">
              <form onSubmit={handleForge} className="p-4 rounded-lg bg-slate-950/60 border border-cyan-500/25 space-y-3">
                <h3 className="font-display text-xs tracking-wider uppercase text-cyan-300">
                  Forge New Reusable Skill (Auto-Coded, AST-Validated & Self-Tested)
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
                  <input
                    value={forgeName}
                    onChange={(e) => setForgeName(e.target.value)}
                    placeholder="Optional skill_name"
                    className="px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-xs font-mono text-white"
                  />
                  <select
                    value={forgeType}
                    onChange={(e) => setForgeType(e.target.value as 'python' | 'workflow')}
                    className="px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-xs font-mono text-cyan-200"
                  >
                    <option value="python">Python Sandbox Skill</option>
                    <option value="workflow">Workflow Prompt Skill</option>
                  </select>
                  <input
                    value={forgeDesc}
                    onChange={(e) => setForgeDesc(e.target.value)}
                    placeholder="Describe what the new skill should do…"
                    className="sm:col-span-2 px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
                  />
                </div>
                <button
                  type="submit"
                  disabled={forging || !forgeDesc.trim()}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded border border-cyan-300/70 bg-cyan-500/25 hover:bg-cyan-500/40 text-xs font-display tracking-wider uppercase text-white disabled:opacity-45"
                >
                  {forging ? <Loader2 className="w-4 h-4 animate-spin" /> : <Wrench className="w-4 h-4" />}
                  {forging ? 'Coding & Testing Skill…' : 'Forge & Install Skill'}
                </button>
              </form>

              <div className="space-y-3">
                {skills.map((s) => (
                  <div key={s.id} className="p-3.5 rounded-lg bg-slate-950/60 border border-cyan-500/20 space-y-2">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-sm font-bold text-cyan-200">{s.name}</span>
                          <span
                            className={`font-mono text-[9px] px-1.5 py-0.5 rounded border uppercase ${
                              s.test_status === 'verified'
                                ? 'border-emerald-400/50 bg-emerald-950/60 text-emerald-300'
                                : 'border-rose-400/50 bg-rose-950/60 text-rose-300'
                            }`}
                          >
                            {s.test_status}
                          </span>
                          <span className="font-mono text-[9px] text-slate-400">used {s.times_used}×</span>
                        </div>
                        <p className="text-xs text-slate-300 mt-0.5">{s.description}</p>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <button
                          onClick={() => api.updateSkill(s.id, { enabled: !s.enabled }, userId).then(loadAll)}
                          className={`px-2 py-1 rounded border text-[10px] font-mono uppercase ${
                            s.enabled
                              ? 'border-cyan-400/60 bg-cyan-500/20 text-cyan-100'
                              : 'border-slate-600 text-slate-400'
                          }`}
                        >
                          {s.enabled ? 'Enabled' : 'Disabled'}
                        </button>
                        <button
                          onClick={() => api.deleteSkill(s.id, userId).then(loadAll)}
                          className="p-1.5 rounded hover:bg-rose-900/40 text-rose-300"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>

                    <div className="flex gap-2">
                      <input
                        value={runParams[s.id] ?? '{}'}
                        onChange={(e) => setRunParams((p) => ({ ...p, [s.id]: e.target.value }))}
                        placeholder='JSON params e.g. {"text": "hello"}'
                        className="flex-1 px-2.5 py-1.5 rounded bg-slate-900 border border-cyan-500/20 text-xs font-mono text-cyan-100"
                      />
                      <button
                        onClick={() => handleRunSkill(s)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded border border-amber-400/60 bg-amber-500/20 text-xs font-mono text-amber-100"
                      >
                        <Play className="w-3 h-3" /> Run
                      </button>
                    </div>
                    {runOutputs[s.id] && (
                      <pre className="p-2 rounded bg-slate-900/90 border border-emerald-500/20 text-[11px] font-mono text-emerald-200 whitespace-pre-wrap max-h-36 overflow-y-auto">
                        {runOutputs[s.id]}
                      </pre>
                    )}
                  </div>
                ))}
                {skills.length === 0 && (
                  <p className="text-sm font-mono text-slate-400">No custom skills forged yet. Create one above!</p>
                )}
              </div>
            </div>
          )}

          {tab === 'lessons' && (
            <div className="space-y-4">
              <form onSubmit={addLesson} className="grid grid-cols-1 sm:grid-cols-4 gap-2 p-3.5 rounded-lg bg-slate-950/55 border border-cyan-500/20">
                <input
                  value={lessonTopic}
                  onChange={(e) => setLessonTopic(e.target.value)}
                  placeholder="Topic (e.g. coding style)"
                  className="px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
                />
                <input
                  value={lessonBody}
                  onChange={(e) => setLessonBody(e.target.value)}
                  placeholder="What lesson should ARISE permanently apply?"
                  className="sm:col-span-2 px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
                />
                <button
                  type="submit"
                  className="inline-flex items-center justify-center gap-1 px-3 py-2 rounded border border-emerald-400/60 bg-emerald-500/20 text-xs font-display uppercase text-emerald-100"
                >
                  <Plus className="w-3.5 h-3.5" /> Teach Lesson
                </button>
              </form>

              <div className="space-y-2">
                {lessons.map((l) => (
                  <div key={l.id} className="flex items-start justify-between gap-3 p-3 rounded-lg bg-slate-950/60 border border-cyan-500/20">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-emerald-950/60 border border-emerald-400/30 text-emerald-300 uppercase">
                          {l.source}
                        </span>
                        <span className="font-mono text-xs text-cyan-300">{l.topic}</span>
                        <span className="font-mono text-[10px] text-slate-500">applied {l.times_applied}×</span>
                      </div>
                      <p className="mt-1 text-sm text-slate-100">{l.lesson}</p>
                    </div>
                    <button
                      onClick={() => api.deleteLesson(l.id, userId).then(loadAll)}
                      className="p-1.5 rounded hover:bg-rose-900/40 text-rose-300"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
                {lessons.length === 0 && (
                  <p className="text-sm font-mono text-slate-400">No learned lessons yet. Complete missions or teach one above.</p>
                )}
              </div>
            </div>
          )}

          {tab === 'directives' && (
            <div className="space-y-4">
              <form onSubmit={addDirective} className="grid grid-cols-1 sm:grid-cols-4 gap-2 p-3.5 rounded-lg bg-slate-950/55 border border-cyan-500/20">
                <input
                  value={dirTitle}
                  onChange={(e) => setDirTitle(e.target.value)}
                  placeholder="Directive title"
                  className="px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
                />
                <input
                  value={dirBody}
                  onChange={(e) => setDirBody(e.target.value)}
                  placeholder="Always follow this rule…"
                  className="sm:col-span-2 px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
                />
                <button
                  type="submit"
                  className="inline-flex items-center justify-center gap-1 px-3 py-2 rounded border border-cyan-400/60 bg-cyan-500/20 text-xs font-display uppercase text-white"
                >
                  <Plus className="w-3.5 h-3.5" /> Add Rule
                </button>
              </form>

              <div className="space-y-2">
                {directives.map((d) => (
                  <div key={d.id} className="flex items-start justify-between gap-3 p-3 rounded-lg bg-slate-950/60 border border-cyan-500/20">
                    <div>
                      <h4 className="text-sm font-semibold text-white">{d.title}</h4>
                      <p className="text-xs text-slate-300 mt-0.5">{d.directive}</p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        onClick={() => api.updateDirective(d.id, { active: !d.active }, userId).then(loadAll)}
                        className={`px-2 py-1 rounded border text-[10px] font-mono uppercase ${
                          d.active ? 'border-emerald-400/60 bg-emerald-500/20 text-emerald-200' : 'border-slate-600 text-slate-400'
                        }`}
                      >
                        {d.active ? 'Active' : 'Paused'}
                      </button>
                      <button
                        onClick={() => api.deleteDirective(d.id, userId).then(loadAll)}
                        className="p-1.5 rounded hover:bg-rose-900/40 text-rose-300"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
                {directives.length === 0 && (
                  <p className="text-sm font-mono text-slate-400">No custom directives configured yet.</p>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

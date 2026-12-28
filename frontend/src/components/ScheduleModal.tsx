import React, { useEffect, useState } from 'react';
import { CalendarClock, CheckCircle2, Circle, FolderKanban, Plus, Trash2, X } from 'lucide-react';
import { api } from '../lib/api';
import type { CalendarEventItem, ProjectItem, ReminderItem } from '../types/arise';

interface ScheduleModalProps {
  open: boolean;
  onClose: () => void;
  userId?: string | null;
}

export const ScheduleModal: React.FC<ScheduleModalProps> = ({ open, onClose, userId }) => {
  const [tab, setTab] = useState<'reminders' | 'calendar' | 'projects'>('reminders');
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [events, setEvents] = useState<CalendarEventItem[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);

  // Form states
  const [remTitle, setRemTitle] = useState('');
  const [remDue, setRemDue] = useState(() => new Date(Date.now() + 3600000).toISOString().slice(0, 16));
  const [remPriority, setRemPriority] = useState<'low' | 'normal' | 'high' | 'critical'>('normal');

  const [evTitle, setEvTitle] = useState('');
  const [evStart, setEvStart] = useState(() => new Date(Date.now() + 7200000).toISOString().slice(0, 16));
  const [evLocation, setEvLocation] = useState('');

  const [projName, setProjName] = useState('');
  const [projNext, setProjNext] = useState('');

  const loadAll = async () => {
    const [r, e, p] = await Promise.all([
      api.listReminders(userId),
      api.listEvents(userId),
      api.listProjects(userId),
    ]);
    setReminders(r);
    setEvents(e);
    setProjects(p);
  };

  useEffect(() => {
    if (open) loadAll().catch(() => {});
  }, [open]);

  if (!open) return null;

  const addReminder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!remTitle.trim()) return;
    await api.createReminder({ title: remTitle, due_at: new Date(remDue).toISOString(), priority: remPriority }, userId);
    setRemTitle('');
    loadAll();
  };

  const toggleReminder = async (r: ReminderItem) => {
    await api.updateReminder(r.id, { completed: !r.completed }, userId);
    loadAll();
  };

  const addEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!evTitle.trim()) return;
    const start = new Date(evStart);
    const end = new Date(start.getTime() + 3600000);
    await api.createEvent(
      { title: evTitle, start_at: start.toISOString(), end_at: end.toISOString(), location: evLocation },
      userId
    );
    setEvTitle('');
    setEvLocation('');
    loadAll();
  };

  const addProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!projName.trim()) return;
    await api.createProject({ name: projName, next_step: projNext, status: 'active', progress: 0 }, userId);
    setProjName('');
    setProjNext('');
    loadAll();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-3">
      <div className="hud-panel hud-corner-brackets w-full max-w-4xl max-h-[88vh] flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-cyan-500/20">
          <div className="flex items-center gap-2.5">
            <CalendarClock className="w-5 h-5 text-cyan-400" />
            <h2 className="font-display text-sm sm:text-base tracking-[0.2em] uppercase text-white">
              Schedule, Reminders & Projects
            </h2>
          </div>
          <button onClick={onClose} className="p-1.5 rounded hover:bg-cyan-900/50 text-cyan-300">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex gap-2 px-5 pt-4">
          {(['reminders', 'calendar', 'projects'] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`px-3.5 py-1.5 rounded-t-md border-b-2 text-xs font-display tracking-wider uppercase transition ${
                tab === t
                  ? 'border-cyan-400 text-white bg-cyan-500/15'
                  : 'border-transparent text-slate-400 hover:text-cyan-200'
              }`}
            >
              {t} ({t === 'reminders' ? reminders.length : t === 'calendar' ? events.length : projects.length})
            </button>
          ))}
        </div>

        <div className="p-5 overflow-y-auto flex-1 space-y-4">
          {tab === 'reminders' && (
            <>
              <form onSubmit={addReminder} className="grid grid-cols-1 sm:grid-cols-4 gap-2 bg-slate-950/55 p-3 rounded-lg border border-cyan-500/20">
                <input
                  value={remTitle}
                  onChange={(e) => setRemTitle(e.target.value)}
                  placeholder="New reminder…"
                  className="sm:col-span-2 px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
                />
                <input
                  type="datetime-local"
                  value={remDue}
                  onChange={(e) => setRemDue(e.target.value)}
                  className="px-2 py-2 rounded bg-slate-900 border border-cyan-500/30 text-xs text-white"
                />
                <div className="flex gap-1.5">
                  <select
                    value={remPriority}
                    onChange={(e) => setRemPriority(e.target.value as 'low' | 'normal' | 'high' | 'critical')}
                    className="flex-1 px-2 py-2 rounded bg-slate-900 border border-cyan-500/30 text-xs text-cyan-200"
                  >
                    <option value="low">Low</option>
                    <option value="normal">Normal</option>
                    <option value="high">High</option>
                    <option value="critical">Critical</option>
                  </select>
                  <button type="submit" className="px-3 rounded border border-cyan-400/60 bg-cyan-500/25 text-white">
                    <Plus className="w-4 h-4" />
                  </button>
                </div>
              </form>
              <div className="space-y-2">
                {reminders.map((r) => (
                  <div
                    key={r.id}
                    className="flex items-center justify-between gap-3 p-3 rounded-lg bg-slate-950/60 border border-cyan-500/20"
                  >
                    <button onClick={() => toggleReminder(r)} className="flex items-center gap-2.5 text-left flex-1">
                      {r.completed ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                      ) : (
                        <Circle className="w-4 h-4 text-cyan-400 shrink-0" />
                      )}
                      <div>
                        <p className={`text-sm font-medium ${r.completed ? 'line-through text-slate-500' : 'text-white'}`}>
                          {r.title}
                        </p>
                        <p className="font-mono text-[10px] text-slate-400">
                          Due: {new Date(r.due_at).toLocaleString()} · {r.priority.toUpperCase()}
                        </p>
                      </div>
                    </button>
                    <button
                      onClick={() => api.deleteReminder(r.id, userId).then(loadAll)}
                      className="p-1.5 rounded hover:bg-rose-900/40 text-rose-300"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
                {reminders.length === 0 && <p className="text-sm text-slate-400 font-mono">No reminders scheduled.</p>}
              </div>
            </>
          )}

          {tab === 'calendar' && (
            <>
              <form onSubmit={addEvent} className="grid grid-cols-1 sm:grid-cols-4 gap-2 bg-slate-950/55 p-3 rounded-lg border border-cyan-500/20">
                <input
                  value={evTitle}
                  onChange={(e) => setEvTitle(e.target.value)}
                  placeholder="Event title…"
                  className="px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
                />
                <input
                  type="datetime-local"
                  value={evStart}
                  onChange={(e) => setEvStart(e.target.value)}
                  className="px-2 py-2 rounded bg-slate-900 border border-cyan-500/30 text-xs text-white"
                />
                <input
                  value={evLocation}
                  onChange={(e) => setEvLocation(e.target.value)}
                  placeholder="Location / Link"
                  className="px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
                />
                <button type="submit" className="inline-flex items-center justify-center gap-1 px-3 py-2 rounded border border-cyan-400/60 bg-cyan-500/25 text-xs font-display uppercase text-white">
                  <Plus className="w-3.5 h-3.5" /> Add Event
                </button>
              </form>
              <div className="space-y-2">
                {events.map((ev) => (
                  <div key={ev.id} className="flex items-center justify-between p-3 rounded-lg bg-slate-950/60 border border-cyan-500/20">
                    <div>
                      <p className="text-sm font-semibold text-white">{ev.title}</p>
                      <p className="font-mono text-[10px] text-cyan-300/80">
                        {new Date(ev.start_at).toLocaleString()} {ev.location ? `· ${ev.location}` : ''}
                      </p>
                    </div>
                    <button
                      onClick={() => api.deleteEvent(ev.id, userId).then(loadAll)}
                      className="p-1.5 rounded hover:bg-rose-900/40 text-rose-300"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
                {events.length === 0 && <p className="text-sm text-slate-400 font-mono">No calendar events yet.</p>}
              </div>
            </>
          )}

          {tab === 'projects' && (
            <>
              <form onSubmit={addProject} className="grid grid-cols-1 sm:grid-cols-3 gap-2 bg-slate-950/55 p-3 rounded-lg border border-cyan-500/20">
                <input
                  value={projName}
                  onChange={(e) => setProjName(e.target.value)}
                  placeholder="Project name…"
                  className="px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
                />
                <input
                  value={projNext}
                  onChange={(e) => setProjNext(e.target.value)}
                  placeholder="Next milestone…"
                  className="px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
                />
                <button type="submit" className="inline-flex items-center justify-center gap-1 px-3 py-2 rounded border border-amber-400/60 bg-amber-500/20 text-xs font-display uppercase text-amber-100">
                  <FolderKanban className="w-3.5 h-3.5" /> Create Project
                </button>
              </form>
              <div className="space-y-2.5">
                {projects.map((p) => (
                  <div key={p.id} className="p-3.5 rounded-lg bg-slate-950/60 border border-cyan-500/20">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-amber-950/60 border border-amber-400/40 text-amber-300 uppercase">
                          {p.status}
                        </span>
                        <h4 className="text-base font-semibold text-white mt-1">{p.name}</h4>
                        {p.next_step && <p className="text-xs text-cyan-200/80">Next: {p.next_step}</p>}
                      </div>
                      <button
                        onClick={() => api.deleteProject(p.id, userId).then(loadAll)}
                        className="p-1.5 rounded hover:bg-rose-900/40 text-rose-300"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <div className="mt-2.5 flex items-center gap-3">
                      <input
                        type="range"
                        min={0}
                        max={100}
                        value={p.progress}
                        onChange={async (e) => {
                          const val = Number(e.target.value);
                          await api.updateProject(
                            p.id,
                            { progress: val, status: val === 100 ? 'completed' : 'active' },
                            userId
                          );
                          loadAll();
                        }}
                        className="flex-1 accent-cyan-400"
                      />
                      <span className="font-mono text-xs text-cyan-300 w-10 text-right">{p.progress}%</span>
                    </div>
                  </div>
                ))}
                {projects.length === 0 && <p className="text-sm text-slate-400 font-mono">No tracked projects yet.</p>}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};

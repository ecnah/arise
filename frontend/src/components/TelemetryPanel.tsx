import React, { useEffect, useRef } from 'react';
import {
  Activity,
  Calendar,
  CloudSun,
  Cpu,
  FileBarChart2,
  Globe,
  Moon,
  Newspaper,
  Terminal,
} from 'lucide-react';
import type { AIState, ActivityLogItem, EvolutionStats, SystemStats } from '../types/arise';

interface TelemetryPanelProps {
  aiState: AIState;
  stats: SystemStats | null;
  evolutionStats?: EvolutionStats | null;
  activity: ActivityLogItem[];
  speechActivityRef: React.MutableRefObject<number>;
  onQuickAction: (prompt: string) => void;
  onOpenDocuments: () => void;
  onOpenEvolution?: () => void;
  onOpenAgent?: () => void;
}

const DialGauge: React.FC<{ label: string; value: number; unit?: string; accent?: 'cyan' | 'gold' }> = ({
  label,
  value,
  unit = '%',
  accent = 'cyan',
}) => {
  const clamped = Math.max(0, Math.min(100, value || 0));
  const r = 28;
  const circ = 2 * Math.PI * r;
  const dash = (clamped / 100) * circ;
  const stroke = accent === 'gold' ? '#FBBF24' : '#00E5FF';

  return (
    <div className="flex flex-col items-center p-2 rounded-lg bg-slate-950/50 border border-cyan-500/15">
      <div className="relative w-16 h-16 flex items-center justify-center">
        <svg viewBox="0 0 72 72" className="w-16 h-16 -rotate-90">
          <circle cx="36" cy="36" r={r} fill="none" stroke="rgba(148,163,184,0.16)" strokeWidth="5" />
          <circle
            cx="36"
            cy="36"
            r={r}
            fill="none"
            stroke={stroke}
            strokeWidth="5"
            strokeDasharray={`${dash} ${circ}`}
            strokeLinecap="round"
            style={{ transition: 'stroke-dasharray 0.5s ease' }}
          />
        </svg>
        <span className="absolute font-mono text-xs font-semibold text-white">
          {Math.round(clamped)}
          {unit}
        </span>
      </div>
      <span className="mt-1 font-mono text-[10px] tracking-[0.16em] text-cyan-300/80 uppercase">{label}</span>
    </div>
  );
};

export const TelemetryPanel: React.FC<TelemetryPanelProps> = ({
  aiState,
  stats,
  evolutionStats,
  activity,
  speechActivityRef,
  onQuickAction,
  onOpenDocuments,
  onOpenEvolution,
  onOpenAgent,
}) => {
  const waveCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const stateRef = useRef(aiState);
  stateRef.current = aiState;

  useEffect(() => {
    const canvas = waveCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let raf = 0;
    let tick = 0;
    let lastDraw = 0;
    const draw = (now: number) => {
      raf = requestAnimationFrame(draw);
      if (document.hidden || now - lastDraw < 42) return; // ~24fps smooth, low CPU
      lastDraw = now;
      const w = canvas.width;
      const h = canvas.height;
      const bars = 32;
      const barW = w / bars;
      const energy = speechActivityRef.current;
      const st = stateRef.current;
      tick += st === 'SPEAKING' ? 0.22 : st === 'THINKING' ? 0.16 : 0.08;

      ctx.clearRect(0, 0, w, h);
      for (let i = 0; i < bars; i++) {
        const synth =
          st === 'SPEAKING'
            ? 0.28 + 0.56 * Math.abs(Math.sin(tick * 1.4 + i * 0.38))
            : st === 'THINKING'
            ? 0.2 + 0.36 * Math.abs(Math.sin(tick * 2 + i * 0.52))
            : st === 'LISTENING'
            ? 0.18 + 0.4 * energy + 0.25 * Math.abs(Math.sin(tick * 1.8 + i * 0.4))
            : 0.08 + 0.07 * Math.abs(Math.sin(tick * 0.7 + i * 0.3)) + energy * 0.35;
        const val = Math.min(1, synth);
        const barH = Math.max(3, val * (h - 6));
        const y = (h - barH) / 2;

        ctx.fillStyle =
          st === 'THINKING' && i % 2 === 0
            ? 'rgba(251, 191, 36, 0.85)'
            : i % 6 === 0
            ? 'rgba(245, 158, 11, 0.85)'
            : 'rgba(0, 229, 255, 0.82)';
        ctx.fillRect(i * barW + 1, y, Math.max(2, barW - 3), barH);
      }
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [speechActivityRef]);

  const shortcuts = [
    { icon: CloudSun, label: 'Weather', prompt: 'What is the weather in New York?' },
    { icon: Newspaper, label: 'Tech News', prompt: 'Latest tech news' },
    { icon: Calendar, label: 'My Schedule', prompt: 'Show my daily schedule' },
    { icon: Globe, label: 'Open Browser', prompt: 'Open browser' },
    { icon: FileBarChart2, label: 'Brief Report', prompt: 'Generate a report on AI productivity workflows' },
    { icon: Terminal, label: 'Calculator', prompt: 'Open calculator' },
    { icon: Activity, label: 'Identity', prompt: 'Who are you?' },
    { icon: Moon, label: 'Standby', prompt: 'Go to sleep' },
  ];

  return (
    <aside className="flex flex-col gap-3 h-full min-h-0">
      {/* Live Audio Spectrum */}
      <section className="hud-panel hud-corner-brackets p-3.5">
        <div className="flex items-center justify-between mb-2">
          <h2 className="font-display text-[11px] tracking-[0.2em] text-cyan-300 uppercase">Voice Signal</h2>
          <span className="font-mono text-[10px] text-amber-300/90 uppercase">{aiState}</span>
        </div>
        <canvas
          ref={waveCanvasRef}
          width={280}
          height={54}
          className="w-full h-[54px] rounded bg-slate-950/60 border border-cyan-500/15"
        />
      </section>

      {/* System Telemetry Dials */}
      <section className="hud-panel p-3.5">
        <div className="flex items-center justify-between mb-2.5">
          <h2 className="font-display text-[11px] tracking-[0.2em] text-cyan-300 uppercase flex items-center gap-1.5">
            <Cpu className="w-3.5 h-3.5" /> System Status
          </h2>
          <span className="font-mono text-[10px] text-emerald-300">
            {stats?.engine_mode === 'gemini' ? 'GEMINI' : stats?.engine_mode === 'openai' ? 'GPT-4O' : 'HYBRID'}
          </span>
        </div>
        <div className="grid grid-cols-3 gap-2">
          <DialGauge label="CPU" value={stats?.cpu_percent ?? 0} accent="cyan" />
          <DialGauge label="RAM" value={stats?.memory_percent ?? 0} accent="gold" />
          <DialGauge label="DISK" value={stats?.disk_percent ?? 0} accent="cyan" />
        </div>
        <div className="mt-2.5 flex items-center justify-between text-[10px] font-mono text-cyan-300/75 border-t border-cyan-500/15 pt-2">
          <span>
            DB:{' '}
            {stats?.db_mode === 'supabase_postgres'
              ? 'SUPABASE'
              : stats?.db_mode === 'supabase_pending_migration'
              ? 'SB SETUP'
              : 'SQLITE'}
          </span>
          <span>OS: {stats?.os || 'Windows'}</span>
        </div>
        {evolutionStats && (
          <button
            type="button"
            onClick={onOpenEvolution}
            className="mt-2 w-full flex items-center justify-between px-2.5 py-1.5 rounded bg-amber-950/35 border border-amber-400/35 hover:border-amber-300 font-mono text-[10px] text-amber-200 transition"
          >
            <span>EVO LV {evolutionStats.level}</span>
            <span>{evolutionStats.skills_verified} skills · {evolutionStats.lessons_count} lessons</span>
          </button>
        )}
      </section>

      {/* Quick Actions */}
      <section className="hud-panel p-3.5">
        <div className="flex items-center justify-between mb-2.5">
          <h2 className="font-display text-[11px] tracking-[0.2em] text-cyan-300 uppercase">Quick Actions</h2>
          <div className="flex gap-2">
            {onOpenAgent && (
              <button
                type="button"
                onClick={onOpenAgent}
                className="font-mono text-[10px] text-cyan-300 hover:text-white underline underline-offset-2"
              >
                Agent
              </button>
            )}
            <button
              type="button"
              onClick={onOpenDocuments}
              className="font-mono text-[10px] text-amber-300 hover:text-amber-200 underline underline-offset-2"
            >
              PDF
            </button>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-1.5">
          {shortcuts.map((s) => (
            <button
              key={s.label}
              type="button"
              onClick={() => onQuickAction(s.prompt)}
              className="flex items-center gap-2 px-2.5 py-2 rounded-md border border-cyan-500/20 bg-slate-950/50 hover:border-cyan-300/60 hover:bg-cyan-950/50 text-left text-xs font-hud font-medium text-cyan-100 transition"
            >
              <s.icon className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
              <span className="truncate">{s.label}</span>
            </button>
          ))}
        </div>
      </section>

      {/* AI Activity Monitor */}
      <section className="hud-panel p-3.5 flex-1 min-h-[150px] flex flex-col overflow-hidden">
        <div className="flex items-center justify-between mb-2">
          <h2 className="font-display text-[11px] tracking-[0.2em] text-cyan-300 uppercase">Activity Monitor</h2>
          <span className="font-mono text-[10px] text-cyan-400/70">{activity.length} events</span>
        </div>
        <div className="flex-1 overflow-y-auto space-y-1.5 pr-1">
          {activity.length === 0 ? (
            <p className="text-xs text-slate-400 font-mono">Awaiting commands…</p>
          ) : (
            activity.slice(0, 12).map((ev) => (
              <div
                key={ev.id}
                className="flex items-start gap-2 text-[11px] font-mono border-l-2 pl-2 py-0.5 border-cyan-500/40 bg-slate-950/35 rounded-r"
              >
                <span
                  className={`mt-1 h-1.5 w-1.5 rounded-full shrink-0 ${
                    ev.status === 'success'
                      ? 'bg-emerald-400'
                      : ev.status === 'warning' || ev.status === 'pending'
                      ? 'bg-amber-400'
                      : ev.status === 'error'
                      ? 'bg-rose-400'
                      : 'bg-cyan-400'
                  }`}
                />
                <div className="min-w-0 flex-1">
                  <div className="text-cyan-100/90 truncate">{ev.summary}</div>
                  <div className="text-[9px] text-slate-400">
                    {new Date(ev.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </section>
    </aside>
  );
};

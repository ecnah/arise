import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import {
  Bot,
  BrainCircuit,
  CalendarClock,
  FileText,
  Mic,
  MicOff,
  Settings,
  ShieldCheck,
  Sparkles,
  User,
  Wifi,
  WifiOff,
} from 'lucide-react';
import type { AIState, MicPermission } from '../types/arise';

interface TopHudBarProps {
  aiState: AIState;
  wsConnected: boolean;
  micPermission: MicPermission;
  isMuted: boolean;
  preferredName: string;
  activeMissions?: number;
  onToggleMute: () => void;
  onOpenModal: (tab: 'agent' | 'evolve' | 'memory' | 'schedule' | 'documents' | 'settings' | 'auth') => void;
  authLabel?: string;
}

export const TopHudBar: React.FC<TopHudBarProps> = ({
  aiState,
  wsConnected,
  micPermission,
  isMuted,
  preferredName,
  activeMissions = 0,
  onToggleMute,
  onOpenModal,
  authLabel,
}) => {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const t = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(t);
  }, []);

  const timeStr = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  const dateStr = now.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });

  const micLabel =
    micPermission === 'denied'
      ? 'MIC BLOCKED'
      : micPermission === 'prompt'
      ? 'MIC STANDBY'
      : isMuted
      ? 'MIC MUTED'
      : aiState === 'LISTENING'
      ? 'MIC ACTIVE'
      : 'WAKE ARMED';

  return (
    <header className="relative z-20 flex flex-wrap items-center justify-between gap-3 px-4 sm:px-6 py-3 border-b border-cyan-500/20 bg-arise-deep/80 backdrop-blur-xl">
      {/* Animated ARISE AI Logo */}
      <div className="flex items-center gap-3">
        <div className="relative w-10 h-10 flex items-center justify-center">
          <motion.svg
            viewBox="0 0 48 48"
            className="w-10 h-10"
            animate={{ rotate: 360 }}
            transition={{ repeat: Infinity, duration: 24, ease: 'linear' }}
          >
            <polygon
              points="24,3 42,13.5 42,34.5 24,45 6,34.5 6,13.5"
              fill="none"
              stroke="#00E5FF"
              strokeWidth="1.6"
              opacity="0.85"
            />
            <circle cx="24" cy="24" r="10" fill="none" stroke="#F59E0B" strokeWidth="1.6" strokeDasharray="8 4" />
          </motion.svg>
          <span className="absolute h-2.5 w-2.5 rounded-full bg-cyan-300 shadow-[0_0_12px_#00E5FF]" />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <h1 className="font-display text-lg sm:text-xl font-bold tracking-[0.26em] text-cyan-100 text-glow-cyan">
              ARISE<span className="text-amber-400 ml-1">AI</span>
            </h1>
            <span className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded border border-cyan-500/30 bg-cyan-950/60 font-mono text-[10px] text-cyan-300">
              {wsConnected ? <Wifi className="w-3 h-3 text-emerald-400" /> : <WifiOff className="w-3 h-3 text-rose-400" />}
              {wsConnected ? 'ONLINE' : 'SYNC'}
            </span>
          </div>
          <p className="font-mono text-[10px] tracking-[0.18em] text-cyan-400/75 uppercase">
            {preferredName ? `Operator: ${preferredName}` : 'Personal Intelligent Assistant'}
          </p>
        </div>
      </div>

      {/* Center live privacy & mic badge + clock */}
      <div className="hidden md:flex items-center gap-4">
        <button
          type="button"
          onClick={onToggleMute}
          title="Toggle Microphone Mute"
          className={`flex items-center gap-2 px-3 py-1.5 rounded-md border font-mono text-[11px] tracking-wider transition ${
            micPermission === 'granted' && !isMuted
              ? aiState === 'LISTENING'
                ? 'border-cyan-300 bg-cyan-500/20 text-white shadow-cyan-glow'
                : 'border-emerald-400/50 bg-emerald-950/40 text-emerald-300'
              : isMuted || micPermission === 'denied'
              ? 'border-rose-500/50 bg-rose-950/40 text-rose-300'
              : 'border-cyan-500/30 bg-cyan-950/30 text-cyan-300'
          }`}
        >
          {isMuted || micPermission === 'denied' ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
          <span>{micLabel}</span>
          <ShieldCheck className="w-3.5 h-3.5 opacity-70" />
        </button>

        <div className="text-right font-mono leading-tight border-l border-cyan-500/20 pl-4">
          <div className="text-sm font-semibold text-cyan-100 tracking-widest">{timeStr}</div>
          <div className="text-[10px] text-amber-300/80 uppercase tracking-wider">{dateStr}</div>
        </div>
      </div>

      {/* Navigation Modules */}
      <nav className="flex items-center gap-1.5 sm:gap-2">
        <button
          type="button"
          onClick={onToggleMute}
          className="md:hidden p-2 rounded-lg border border-cyan-500/30 bg-cyan-950/40 text-cyan-200 hover:bg-cyan-900/50"
          aria-label="Toggle mute"
        >
          {isMuted || micPermission === 'denied' ? <MicOff className="w-4 h-4 text-rose-300" /> : <Mic className="w-4 h-4" />}
        </button>
        <button
          type="button"
          onClick={() => onOpenModal('agent')}
          className="relative inline-flex items-center gap-1.5 px-2.5 py-2 rounded-lg border border-cyan-400/55 bg-cyan-500/15 text-cyan-100 hover:border-cyan-200 hover:bg-cyan-500/30 text-xs font-hud font-semibold tracking-wider uppercase transition"
        >
          <Bot className="w-3.5 h-3.5 text-cyan-300" />
          <span className="hidden sm:inline">Agent</span>
          {activeMissions > 0 && (
            <span className="absolute -top-1 -right-1 h-2.5 w-2.5 rounded-full bg-amber-400 animate-ping" />
          )}
        </button>
        <NavBtn icon={Sparkles} label="Evolve" onClick={() => onOpenModal('evolve')} />
        <NavBtn icon={BrainCircuit} label="Memory" onClick={() => onOpenModal('memory')} />
        <NavBtn icon={CalendarClock} label="Schedule" onClick={() => onOpenModal('schedule')} />
        <NavBtn icon={FileText} label="Docs" onClick={() => onOpenModal('documents')} />
        <NavBtn icon={Settings} label="Settings" onClick={() => onOpenModal('settings')} />
        <button
          type="button"
          onClick={() => onOpenModal('auth')}
          className="inline-flex items-center gap-1.5 px-2.5 py-2 rounded-lg border border-amber-400/35 bg-amber-950/30 text-amber-200 hover:border-amber-300 hover:bg-amber-900/40 text-xs font-hud font-semibold tracking-wider uppercase transition"
          title="Account / Supabase Auth"
        >
          <User className="w-3.5 h-3.5" />
          <span className="hidden lg:inline">{authLabel || 'Local'}</span>
        </button>
      </nav>
    </header>
  );
};

interface NavBtnProps {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  onClick: () => void;
}

const NavBtn: React.FC<NavBtnProps> = ({ icon: Icon, label, onClick }) => (
  <button
    type="button"
    onClick={onClick}
    className="inline-flex items-center gap-1.5 px-2.5 py-2 rounded-lg border border-cyan-500/30 bg-cyan-950/35 text-cyan-200 hover:border-cyan-300 hover:bg-cyan-900/50 hover:text-white text-xs font-hud font-semibold tracking-wider uppercase transition"
  >
    <Icon className="w-3.5 h-3.5 text-cyan-400" />
    <span className="hidden sm:inline">{label}</span>
  </button>
);

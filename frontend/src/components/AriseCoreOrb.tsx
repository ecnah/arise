import React, { useEffect, useRef } from 'react';
import { Square } from 'lucide-react';
import type { AIState, MicPermission } from '../types/arise';

interface AriseCoreOrbProps {
  aiState: AIState;
  micPermission: MicPermission;
  isMuted: boolean;
  liveTranscript: string;
  speechActivityRef: React.MutableRefObject<number>;
  onStopSpeaking: () => void;
}

const STATE_META: Record<
  AIState,
  { label: string; subtitle: string; ringColor: string; badgeBg: string }
> = {
  STANDBY: {
    label: 'STANDBY',
    subtitle: 'Say "Arise" to activate',
    ringColor: '#00E5FF',
    badgeBg: 'border-cyan-400/40 bg-cyan-950/50 text-cyan-300',
  },
  LISTENING: {
    label: 'LISTENING',
    subtitle: 'Listening for your command…',
    ringColor: '#22D3EE',
    badgeBg: 'border-cyan-300 bg-cyan-500/20 text-white shadow-cyan-glow',
  },
  THINKING: {
    label: 'THINKING',
    subtitle: 'Processing request…',
    ringColor: '#F59E0B',
    badgeBg: 'border-amber-400/80 bg-amber-500/20 text-amber-200 shadow-gold-glow',
  },
  SPEAKING: {
    label: 'SPEAKING',
    subtitle: 'Tap core or press Esc to interrupt',
    ringColor: '#FBBF24',
    badgeBg: 'border-amber-300/80 bg-gradient-to-r from-cyan-500/25 to-amber-500/25 text-white',
  },
};

interface Particle {
  theta: number;
  phi: number;
  size: number;
  isGold: boolean;
}

function createSphereParticles(count: number): Particle[] {
  const pts: Particle[] = [];
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < count; i++) {
    const y = 1 - (i / (count - 1)) * 2;
    pts.push({
      theta: golden * i,
      phi: Math.acos(Math.max(-1, Math.min(1, y))),
      size: 1.0 + ((i * 13) % 8) * 0.14,
      isGold: i % 8 === 0,
    });
  }
  return pts;
}

const SPHERE_PARTICLES = createSphereParticles(120);

const OUTER_TICKS = Array.from({ length: 48 }).map((_, i) => {
  const ang = (i * 7.5 * Math.PI) / 180;
  const major = i % 4 === 0;
  const r1 = major ? 174 : 180;
  const r2 = 186;
  return {
    x1: 200 + Math.cos(ang) * r1,
    y1: 200 + Math.sin(ang) * r1,
    x2: 200 + Math.cos(ang) * r2,
    y2: 200 + Math.sin(ang) * r2,
    major,
  };
});

export const AriseCoreOrb: React.FC<AriseCoreOrbProps> = ({
  aiState,
  micPermission,
  isMuted,
  liveTranscript,
  speechActivityRef,
  onStopSpeaking,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const sizeRef = useRef<{ w: number; h: number }>({ w: 340, h: 340 });
  const stateRef = useRef<AIState>(aiState);
  stateRef.current = aiState;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d', { alpha: true });
    if (!ctx) return;

    const updateSize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      const rect = canvas.getBoundingClientRect();
      const w = Math.max(1, Math.floor(rect.width));
      const h = Math.max(1, Math.floor(rect.height));
      sizeRef.current = { w, h };
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    updateSize();
    const ro = new ResizeObserver(updateSize);
    ro.observe(canvas);

    let rafId = 0;
    let phase = 0;
    let lastDraw = 0;

    const render = (now: number) => {
      rafId = requestAnimationFrame(render);
      if (document.hidden || now - lastDraw < 32) return; // Cap ~30fps, zero background lag
      lastDraw = now;

      const { w, h } = sizeRef.current;
      const cx = w / 2;
      const cy = h / 2;
      const baseR = Math.min(w, h) * 0.255;
      const st = stateRef.current;

      // Decay speech activity smoothly
      speechActivityRef.current *= 0.9;
      const energy = speechActivityRef.current;

      const speed =
        st === 'THINKING' ? 0.08 : st === 'SPEAKING' ? 0.062 : st === 'LISTENING' ? 0.044 : 0.022;
      phase += speed;

      ctx.clearRect(0, 0, w, h);

      // Ambient volumetric glow
      const glowR = baseR * (st === 'SPEAKING' ? 1.8 : st === 'LISTENING' ? 1.62 + energy * 0.35 : 1.48);
      const bgGrad = ctx.createRadialGradient(cx, cy, baseR * 0.08, cx, cy, glowR);
      if (st === 'THINKING') {
        bgGrad.addColorStop(0, 'rgba(255, 250, 220, 0.9)');
        bgGrad.addColorStop(0.24, 'rgba(251, 191, 36, 0.42)');
        bgGrad.addColorStop(0.55, 'rgba(0, 229, 255, 0.18)');
        bgGrad.addColorStop(1, 'rgba(2, 7, 16, 0)');
      } else if (st === 'SPEAKING') {
        bgGrad.addColorStop(0, 'rgba(255, 255, 255, 0.65)');
        bgGrad.addColorStop(0.3, 'rgba(0, 229, 255, 0.34)');
        bgGrad.addColorStop(0.62, 'rgba(245, 158, 11, 0.14)');
        bgGrad.addColorStop(1, 'rgba(2, 7, 16, 0)');
      } else {
        bgGrad.addColorStop(0, st === 'LISTENING' ? 'rgba(235, 255, 255, 0.9)' : 'rgba(210, 250, 255, 0.72)');
        bgGrad.addColorStop(0.28, st === 'LISTENING' ? 'rgba(0, 229, 255, 0.5)' : 'rgba(0, 200, 255, 0.34)');
        bgGrad.addColorStop(0.65, 'rgba(14, 116, 200, 0.1)');
        bgGrad.addColorStop(1, 'rgba(2, 7, 16, 0)');
      }
      ctx.fillStyle = bgGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, glowR, 0, Math.PI * 2);
      ctx.fill();

      // Rotating 3D Fibonacci Particle Sphere
      const rotY = phase * 0.9;
      const cosX = Math.cos(Math.sin(phase * 0.4) * 0.32);
      const sinX = Math.sin(Math.sin(phase * 0.4) * 0.32);
      const sphereR = baseR * (st === 'SPEAKING' ? 1.15 : 1.0 + energy * 0.18);

      for (let i = 0; i < SPHERE_PARTICLES.length; i++) {
        const p = SPHERE_PARTICLES[i];
        const sinP = Math.sin(p.phi);
        const x = sphereR * sinP * Math.cos(p.theta + rotY);
        const y = sphereR * Math.cos(p.phi);
        const z = sphereR * sinP * Math.sin(p.theta + rotY);
        const y2 = y * cosX - z * sinX;
        const z2 = y * sinX + z * cosX;
        const depth = (z2 + sphereR) / (2 * sphereR);
        const alpha = 0.18 + depth * (st === 'STANDBY' ? 0.52 : 0.78);

        ctx.fillStyle = p.isGold
          ? `rgba(251, 191, 36, ${alpha * (st === 'SPEAKING' || st === 'THINKING' ? 0.95 : 0.5)})`
          : `rgba(103, 232, 249, ${alpha})`;
        ctx.beginPath();
        ctx.arc(cx + x, cy + y2, p.size * (0.7 + depth * 0.55), 0, Math.PI * 2);
        ctx.fill();
      }

      // Flare rays inside core (STANDBY & THINKING)
      if (st === 'STANDBY' || st === 'THINKING') {
        const rays = st === 'THINKING' ? 22 : 16;
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(phase * (st === 'THINKING' ? 0.7 : 0.2));
        for (let r = 0; r < rays; r++) {
          const ang = (r / rays) * Math.PI * 2;
          const len = baseR * (0.56 + 0.3 * Math.sin(phase * 2.5 + r * 1.7));
          ctx.strokeStyle =
            r % 4 === 0 && st === 'THINKING'
              ? 'rgba(251, 191, 36, 0.55)'
              : 'rgba(186, 245, 255, 0.42)';
          ctx.lineWidth = r % 3 === 0 ? 1.6 : 0.9;
          ctx.beginPath();
          ctx.moveTo(0, 0);
          ctx.lineTo(Math.cos(ang) * len, Math.sin(ang) * len);
          ctx.stroke();
        }
        ctx.restore();
      }

      // Reactive radial bars (LISTENING)
      if (st === 'LISTENING') {
        const barCount = 44;
        ctx.save();
        ctx.translate(cx, cy);
        for (let i = 0; i < barCount; i++) {
          const ang = (i / barCount) * Math.PI * 2 - Math.PI / 2;
          const wave = 0.24 + 0.22 * Math.sin(phase * 5 + i * 0.52) + energy * 0.55;
          const r1 = baseR * 0.92;
          const r2 = r1 + baseR * Math.max(0.12, wave * 0.45);
          ctx.strokeStyle = i % 6 === 0 ? 'rgba(251, 191, 36, 0.9)' : 'rgba(0, 229, 255, 0.85)';
          ctx.lineWidth = 2.4;
          ctx.beginPath();
          ctx.moveTo(Math.cos(ang) * r1, Math.sin(ang) * r1);
          ctx.lineTo(Math.cos(ang) * r2, Math.sin(ang) * r2);
          ctx.stroke();
        }
        ctx.restore();
      }

      // Dual-tone cyan + amber harmonic waves (SPEAKING — fast dual-stroke glow, zero shadowBlur lag!)
      if (st === 'SPEAKING') {
        const waveWidth = baseR * 2.7;
        const leftX = cx - waveWidth / 2;
        const layers = [
          { rgb: '251, 191, 36', w: 2.2, amp: 0.4, f: 3.0, p: 0 },
          { rgb: '0, 229, 255', w: 2.6, amp: 0.36, f: 2.4, p: 1.5 },
          { rgb: '186, 250, 255', w: 1.6, amp: 0.26, f: 4.2, p: 2.8 },
        ];
        const steps = 64;
        for (const layer of layers) {
          ctx.beginPath();
          for (let s = 0; s <= steps; s++) {
            const t = s / steps;
            const env = Math.sin(t * Math.PI);
            const x = leftX + t * waveWidth;
            const yOff =
              Math.sin(t * Math.PI * layer.f + phase * 4.5 + layer.p) *
              baseR *
              layer.amp *
              env *
              (0.75 + 0.3 * Math.sin(phase * 2.8 + t * 7));
            if (s === 0) ctx.moveTo(x, cy + yOff);
            else ctx.lineTo(x, cy + yOff);
          }
          // Soft outer halo stroke
          ctx.strokeStyle = `rgba(${layer.rgb}, 0.24)`;
          ctx.lineWidth = layer.w * 3.2;
          ctx.stroke();
          // Crisp bright core stroke
          ctx.strokeStyle = `rgba(${layer.rgb}, 0.94)`;
          ctx.lineWidth = layer.w;
          ctx.stroke();
        }
      }

      // Luminous inner core nucleus
      const coreR = baseR * (st === 'SPEAKING' ? 0.26 : 0.31 + Math.sin(phase * 2) * 0.025);
      const nucGrad = ctx.createRadialGradient(cx, cy, 0, cx, cy, coreR * 1.55);
      nucGrad.addColorStop(0, 'rgba(255, 255, 255, 0.95)');
      nucGrad.addColorStop(0.5, st === 'THINKING' ? 'rgba(251, 191, 36, 0.72)' : 'rgba(103, 232, 249, 0.68)');
      nucGrad.addColorStop(1, 'rgba(0, 229, 255, 0)');
      ctx.fillStyle = nucGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, coreR * 1.55, 0, Math.PI * 2);
      ctx.fill();
    };

    rafId = requestAnimationFrame(render);
    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
    };
  }, [speechActivityRef]);

  const meta = STATE_META[aiState];
  const outerDur = aiState === 'THINKING' ? '10s' : aiState === 'SPEAKING' ? '16s' : aiState === 'LISTENING' ? '22s' : '42s';
  const innerDur = aiState === 'THINKING' ? '11s' : aiState === 'SPEAKING' ? '16s' : '34s';

  return (
    <div className="relative flex flex-col items-center justify-center w-full select-none py-2">
      {/* Pure GPU-accelerated HUD Core (click only interrupts speaking) */}
      <div
        onClick={() => {
          if (aiState === 'SPEAKING') onStopSpeaking();
        }}
        className={`relative flex items-center justify-center w-[280px] h-[280px] sm:w-[340px] sm:h-[340px] xl:w-[400px] xl:h-[400px] rounded-full ${
          aiState === 'SPEAKING' ? 'cursor-pointer' : ''
        }`}
      >
        <svg
          viewBox="0 0 400 400"
          className="absolute inset-0 w-full h-full pointer-events-none arise-spin"
          style={{ animationDuration: outerDur }}
        >
          <circle
            cx="200"
            cy="200"
            r="190"
            fill="none"
            stroke="rgba(0, 229, 255, 0.2)"
            strokeWidth="1"
            strokeDasharray="6 6"
          />
          {OUTER_TICKS.map((t, i) => (
            <line
              key={i}
              x1={t.x1}
              y1={t.y1}
              x2={t.x2}
              y2={t.y2}
              stroke={t.major ? 'rgba(0, 229, 255, 0.72)' : 'rgba(0, 229, 255, 0.26)'}
              strokeWidth={t.major ? 1.8 : 1}
            />
          ))}
          <path d="M 55 120 A 165 165 0 0 1 120 55" fill="none" stroke="#00E5FF" strokeWidth="2.5" strokeLinecap="round" opacity="0.72" />
          <path d="M 345 280 A 165 165 0 0 1 280 345" fill="none" stroke="#00E5FF" strokeWidth="2.5" strokeLinecap="round" opacity="0.72" />
        </svg>

        <svg
          viewBox="0 0 400 400"
          className="absolute inset-0 w-full h-full pointer-events-none arise-spin-reverse"
          style={{ animationDuration: innerDur }}
        >
          <path
            d="M 42 155 A 162 162 0 0 0 42 245"
            fill="none"
            stroke="#F59E0B"
            strokeWidth="3.2"
            strokeLinecap="round"
            opacity={aiState === 'THINKING' || aiState === 'SPEAKING' ? 0.95 : 0.65}
          />
          <path
            d="M 358 155 A 162 162 0 0 1 358 245"
            fill="none"
            stroke="#FBBF24"
            strokeWidth="3.2"
            strokeLinecap="round"
            opacity={aiState === 'THINKING' || aiState === 'SPEAKING' ? 0.95 : 0.65}
          />
          <circle cx="200" cy="200" r="142" fill="none" stroke={meta.ringColor} strokeWidth="1.2" strokeDasharray="24 12 6 12" opacity="0.6" />
          <circle cx="200" cy="200" r="128" fill="none" stroke="rgba(0, 229, 255, 0.32)" strokeWidth="1" strokeDasharray="2 8" />
        </svg>

        <canvas ref={canvasRef} className="relative z-10 w-full h-full pointer-events-none" />
      </div>

      {/* Clean State Badge & Hands-Free Wake Status (No Activation Button) */}
      <div className="mt-2 flex flex-col items-center text-center px-4 max-w-md">
        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-2 px-3.5 py-1 rounded-full border text-xs font-display tracking-[0.2em] uppercase transition-colors ${meta.badgeBg}`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                aiState === 'THINKING'
                  ? 'bg-amber-400 animate-ping'
                  : aiState === 'SPEAKING' || aiState === 'LISTENING'
                  ? 'bg-cyan-300 animate-pulse'
                  : isMuted || micPermission === 'denied'
                  ? 'bg-rose-400'
                  : 'bg-emerald-400'
              }`}
            />
            {meta.label}
          </span>

          {aiState === 'SPEAKING' && (
            <button
              type="button"
              onClick={onStopSpeaking}
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full border border-rose-400/60 bg-rose-950/60 text-rose-200 hover:bg-rose-900/70 text-xs font-display tracking-wider transition"
            >
              <Square className="w-3 h-3 fill-current" />
              STOP
            </button>
          )}
        </div>

        <p className="mt-2 text-sm sm:text-base font-hud tracking-wide text-cyan-100/85 min-h-[1.5rem]">
          {liveTranscript ? (
            <span className="text-cyan-200 font-medium">“{liveTranscript}”</span>
          ) : isMuted ? (
            'Microphone muted — unmute in top bar'
          ) : micPermission === 'denied' ? (
            'Allow microphone access in browser settings'
          ) : (
            meta.subtitle
          )}
        </p>
      </div>
    </div>
  );
};

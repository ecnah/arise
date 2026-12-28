import React from 'react';
import { Mic, Settings, ShieldCheck, Volume2, X } from 'lucide-react';
import type { HealthInfo, UserPreferences } from '../types/arise';

interface SettingsModalProps {
  open: boolean;
  onClose: () => void;
  preferences: UserPreferences;
  health: HealthInfo | null;
  availableVoices: SpeechSynthesisVoice[];
  selectedVoiceURI: string;
  onSelectVoiceURI: (uri: string) => void;
  onUpdatePrefs: (updates: Partial<UserPreferences>) => Promise<void>;
  onTestVoice: () => void;
}

export const SettingsModal: React.FC<SettingsModalProps> = ({
  open,
  onClose,
  preferences,
  health,
  availableVoices,
  selectedVoiceURI,
  onSelectVoiceURI,
  onUpdatePrefs,
  onTestVoice,
}) => {
  if (!open) return null;

  const enVoices = availableVoices.filter((v) => v.lang.toLowerCase().startsWith('en'));
  const voiceList = enVoices.length ? enVoices : availableVoices;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-3">
      <div className="hud-panel hud-corner-brackets w-full max-w-2xl max-h-[88vh] flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-cyan-500/20">
          <div className="flex items-center gap-2.5">
            <Settings className="w-5 h-5 text-cyan-400" />
            <h2 className="font-display text-sm sm:text-base tracking-[0.2em] uppercase text-white">
              Voice, Wake-Word & Privacy Controls
            </h2>
          </div>
          <button onClick={onClose} className="p-1.5 rounded hover:bg-cyan-900/50 text-cyan-300">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-5">
          {/* Identity & Voice Synthesis */}
          <div className="space-y-3 bg-slate-950/55 border border-cyan-500/20 rounded-lg p-4">
            <h3 className="font-display text-xs tracking-wider uppercase text-cyan-300 flex items-center gap-2">
              <Volume2 className="w-4 h-4" /> Voice Profile
            </h3>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block font-mono text-[10px] text-cyan-300 uppercase mb-1">Preferred Name</label>
                <input
                  value={preferences.preferred_name}
                  onChange={(e) => onUpdatePrefs({ preferred_name: e.target.value })}
                  placeholder="How should ARISE address you?"
                  className="w-full px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
                />
              </div>
              <div>
                <label className="block font-mono text-[10px] text-cyan-300 uppercase mb-1">Voice Gender</label>
                <div className="grid grid-cols-2 gap-2">
                  {(['male', 'female'] as const).map((g) => (
                    <button
                      key={g}
                      type="button"
                      onClick={() => onUpdatePrefs({ voice_gender: g })}
                      className={`py-2 rounded border text-xs font-display tracking-wider uppercase transition ${
                        preferences.voice_gender === g
                          ? 'border-cyan-300 bg-cyan-500/25 text-white'
                          : 'border-cyan-500/25 bg-slate-900 text-slate-400 hover:text-cyan-200'
                      }`}
                    >
                      {g}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {voiceList.length > 0 && (
              <div>
                <label className="block font-mono text-[10px] text-cyan-300 uppercase mb-1">
                  Browser Speech Voice (Fallback / Local)
                </label>
                <select
                  value={selectedVoiceURI}
                  onChange={(e) => onSelectVoiceURI(e.target.value)}
                  className="w-full px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-xs text-white"
                >
                  <option value="">Auto-select best {preferences.voice_gender} voice</option>
                  {voiceList.map((v) => (
                    <option key={v.voiceURI} value={v.voiceURI}>
                      {v.name} ({v.lang})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <div className="flex justify-between font-mono text-[10px] text-cyan-300 uppercase mb-1">
                  <span>Speaking Speed</span>
                  <span>{preferences.speech_rate.toFixed(2)}×</span>
                </div>
                <input
                  type="range"
                  min={0.6}
                  max={1.8}
                  step={0.05}
                  value={preferences.speech_rate}
                  onChange={(e) => onUpdatePrefs({ speech_rate: Number(e.target.value) })}
                  className="w-full accent-cyan-400"
                />
              </div>
              <div>
                <div className="flex justify-between font-mono text-[10px] text-cyan-300 uppercase mb-1">
                  <span>Voice Volume</span>
                  <span>{Math.round(preferences.speech_volume * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={preferences.speech_volume}
                  onChange={(e) => onUpdatePrefs({ speech_volume: Number(e.target.value) })}
                  className="w-full accent-amber-400"
                />
              </div>
            </div>

            <button
              type="button"
              onClick={onTestVoice}
              className="px-4 py-1.5 rounded border border-cyan-400/60 bg-cyan-500/20 hover:bg-cyan-500/35 text-xs font-display tracking-wider uppercase text-white"
            >
              Test Voice Output
            </button>
          </div>

          {/* Wake Word & Behavior */}
          <div className="space-y-3 bg-slate-950/55 border border-cyan-500/20 rounded-lg p-4">
            <h3 className="font-display text-xs tracking-wider uppercase text-amber-300 flex items-center gap-2">
              <Mic className="w-4 h-4" /> Wake Word & Conversation Flow
            </h3>
            <div>
              <label className="block font-mono text-[10px] text-cyan-300 uppercase mb-1">Wake Word</label>
              <input
                value={preferences.wake_word}
                onChange={(e) => onUpdatePrefs({ wake_word: e.target.value.toLowerCase().trim() || 'arise' })}
                className="w-full px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white font-mono"
              />
            </div>

            <ToggleRow
              label="Continuous Conversation Mode"
              desc='Stay listening after each response until you say "Go to sleep".'
              checked={preferences.continuous_mode}
              onChange={(v) => onUpdatePrefs({ continuous_mode: v })}
            />
            <ToggleRow
              label="Allow Interrupt While Speaking"
              desc="Click the core or press Escape anytime to stop ARISE mid-sentence."
              checked={preferences.barge_in_enabled}
              onChange={(v) => onUpdatePrefs({ barge_in_enabled: v })}
            />
          </div>

          {/* Security & Privacy */}
          <div className="space-y-3 bg-slate-950/55 border border-cyan-500/20 rounded-lg p-4">
            <h3 className="font-display text-xs tracking-wider uppercase text-emerald-300 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4" /> Security & Privacy
            </h3>
            <ToggleRow
              label="Persistent Personal Memory"
              desc="Allow ARISE to remember your preferred name, notes, and preferences."
              checked={preferences.memory_enabled}
              onChange={(v) => onUpdatePrefs({ memory_enabled: v })}
            />
            <ToggleRow
              label="Computer & Device Control"
              desc="Permit launching allowlisted apps, folders, and websites. Sensitive actions ALWAYS require confirmation."
              checked={preferences.device_control_enabled}
              onChange={(v) => onUpdatePrefs({ device_control_enabled: v })}
            />
            <div className="pt-2 border-t border-cyan-500/15 font-mono text-[11px] text-slate-300 space-y-1">
              <p>• AI Engine: <span className="text-cyan-300">{health?.gemini_enabled ? `Google Gemini (${health.gemini_model || 'Flash'}) + Tool Calling` : health?.openai_enabled ? 'OpenAI GPT + Tool Calling' : 'Hybrid Local Intelligent Router'}</span></p>
              <p>• Database: <span className="text-cyan-300">{health?.supabase_enabled ? 'Supabase PostgreSQL (RLS)' : 'Local SQLite (arise.db)'}</span></p>
              <p>• Audio Privacy: <span className="text-emerald-300">Wake-word runs locally in-browser. Never secretly records.</span></p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const ToggleRow: React.FC<{
  label: string;
  desc: string;
  checked: boolean;
  onChange: (val: boolean) => void;
}> = ({ label, desc, checked, onChange }) => (
  <div className="flex items-start justify-between gap-4 py-1.5">
    <div>
      <p className="text-sm font-semibold text-white">{label}</p>
      <p className="text-xs text-slate-400">{desc}</p>
    </div>
    <button
      type="button"
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-6 w-11 shrink-0 rounded-full border transition ${
        checked ? 'bg-cyan-500/40 border-cyan-300' : 'bg-slate-800 border-slate-600'
      }`}
    >
      <span
        className={`inline-block h-4 w-4 rounded-full bg-white transform transition mt-0.5 ${
          checked ? 'translate-x-5 shadow-[0_0_8px_#00E5FF]' : 'translate-x-1'
        }`}
      />
    </button>
  </div>
);

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../lib/api';
import type { AIState, MicPermission, UserPreferences } from '../types/arise';

interface SpeechRecognitionInstance {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onstart: (() => void) | null;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  onerror: ((ev: { error: string }) => void) | null;
  onend: (() => void) | null;
}

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<{
    isFinal: boolean;
    [index: number]: { transcript: string; confidence: number };
  }>;
}

declare global {
  interface Window {
    SpeechRecognition?: new () => SpeechRecognitionInstance;
    webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
  }
}

interface UseVoiceEngineOptions {
  preferences: UserPreferences;
  openaiTtsAvailable: boolean;
  onWakeWord: (trailingCommand: string) => void;
  onCommand: (transcript: string) => void;
}

let sharedAudioCtx: AudioContext | null = null;

function playHudChime(type: 'wake' | 'sleep' | 'ack' = 'wake') {
  try {
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    if (!sharedAudioCtx || sharedAudioCtx.state === 'closed') {
      sharedAudioCtx = new AudioCtx();
    }
    if (sharedAudioCtx.state === 'suspended') {
      sharedAudioCtx.resume().catch(() => {});
    }
    const ctx = sharedAudioCtx;
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    if (type === 'wake') {
      osc.frequency.setValueAtTime(520, now);
      osc.frequency.exponentialRampToValueAtTime(980, now + 0.13);
      gain.gain.setValueAtTime(0.001, now);
      gain.gain.exponentialRampToValueAtTime(0.08, now + 0.025);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.22);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 0.24);
    } else if (type === 'sleep') {
      osc.frequency.setValueAtTime(640, now);
      osc.frequency.exponentialRampToValueAtTime(280, now + 0.2);
      gain.gain.setValueAtTime(0.06, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.23);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 0.25);
    } else {
      osc.frequency.setValueAtTime(760, now);
      gain.gain.setValueAtTime(0.04, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.08);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 0.09);
    }
  } catch {
    // ignore autoplay restriction errors
  }
}

function stripMarkdownForSpeech(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, 'Code block provided on screen.')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/[*_#>~-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function pickPreferredVoice(
  voices: SpeechSynthesisVoice[],
  gender: 'male' | 'female',
  selectedVoiceURI: string
): SpeechSynthesisVoice | null {
  if (!voices.length) return null;
  if (selectedVoiceURI) {
    const exact = voices.find((v) => v.voiceURI === selectedVoiceURI);
    if (exact) return exact;
  }
  const en = voices.filter((v) => v.lang.toLowerCase().startsWith('en'));
  const pool = en.length ? en : voices;
  const maleHints = [
    'daniel',
    'david',
    'george',
    'mark',
    'guy',
    'ryan',
    'andrew',
    'christopher',
    'james',
    'male',
    'arthur',
    'oliver',
  ];
  const femaleHints = [
    'aria',
    'jenny',
    'samantha',
    'zira',
    'hazel',
    'sonia',
    'libby',
    'serena',
    'karen',
    'eva',
    'female',
    'susan',
    'natasha',
  ];
  const hints = gender === 'male' ? maleHints : femaleHints;
  const natural = pool.find(
    (v) => /natural|neural|online/i.test(v.name) && hints.some((h) => v.name.toLowerCase().includes(h))
  );
  if (natural) return natural;
  const matched = pool.find((v) => hints.some((h) => v.name.toLowerCase().includes(h)));
  if (matched) return matched;
  return pool[0];
}

export function useVoiceEngine({
  preferences,
  openaiTtsAvailable,
  onWakeWord,
  onCommand,
}: UseVoiceEngineOptions) {
  const [aiState, setAiState] = useState<AIState>('STANDBY');
  const [micPermission, setMicPermission] = useState<MicPermission>('prompt');
  const [isMuted, setIsMuted] = useState(false);
  const [liveTranscript, setLiveTranscript] = useState('');
  const [speechSupported, setSpeechSupported] = useState(true);
  const [availableVoices, setAvailableVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [selectedVoiceURI, setSelectedVoiceURI] = useState('');
  const [voiceError, setVoiceError] = useState<string | null>(null);

  // Zero-re-render refs driving canvas animation smoothly
  const speechActivityRef = useRef<number>(0);
  const aiStateRef = useRef<AIState>('STANDBY');
  const isMutedRef = useRef(false);
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);
  const restartTimerRef = useRef<number | undefined>(undefined);
  const wakeDebounceRef = useRef<number | undefined>(undefined);
  const commandSilenceRef = useRef<number | undefined>(undefined);
  const speechWatchdogRef = useRef<number | undefined>(undefined);
  const lastCommandRef = useRef('');
  const pendingTrailingRef = useRef('');
  const activeWakeCooldownRef = useRef(0);
  const audioElRef = useRef<HTMLAudioElement | null>(null);
  const prefsRef = useRef(preferences);
  const onWakeRef = useRef(onWakeWord);
  const onCommandRef = useRef(onCommand);
  const isUnmountedRef = useRef(false);

  prefsRef.current = preferences;
  onWakeRef.current = onWakeWord;
  onCommandRef.current = onCommand;

  // Synchronous state update so refs never go stale between async voice transitions
  const setStateSync = useCallback((next: AIState) => {
    aiStateRef.current = next;
    setAiState(next);
  }, []);

  const clearTimers = useCallback(() => {
    if (wakeDebounceRef.current) {
      window.clearTimeout(wakeDebounceRef.current);
      wakeDebounceRef.current = undefined;
    }
    if (commandSilenceRef.current) {
      window.clearTimeout(commandSilenceRef.current);
      commandSilenceRef.current = undefined;
    }
    if (speechWatchdogRef.current) {
      window.clearTimeout(speechWatchdogRef.current);
      speechWatchdogRef.current = undefined;
    }
  }, []);

  const buildWakeRegex = useCallback(() => {
    const custom = (prefsRef.current.wake_word || 'arise').trim().toLowerCase();
    const esc = custom.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    if (custom === 'arise') {
      return /\b(?:hey\s+|ok\s+|okay\s+)?(arise|a\s*rise|arises|arized|erise|orise|urise|her\s+eyes|a\s+rice|all\s+rise)\b/i;
    }
    return new RegExp(`\\b(?:hey\\s+|ok\\s+)?(${esc})\\b`, 'i');
  }, []);

  const stopRecognition = useCallback(() => {
    if (restartTimerRef.current) {
      window.clearTimeout(restartTimerRef.current);
      restartTimerRef.current = undefined;
    }
    if (wakeDebounceRef.current) {
      window.clearTimeout(wakeDebounceRef.current);
      wakeDebounceRef.current = undefined;
    }
    if (commandSilenceRef.current) {
      window.clearTimeout(commandSilenceRef.current);
      commandSilenceRef.current = undefined;
    }
    const rec = recognitionRef.current;
    recognitionRef.current = null;
    if (rec) {
      rec.onresult = null;
      rec.onend = null;
      rec.onerror = null;
      try {
        rec.abort();
      } catch {
        // ignore
      }
    }
    speechActivityRef.current = 0;
  }, []);

  const startRecognition = useCallback(() => {
    if (isUnmountedRef.current) return;
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return;
    if (isMutedRef.current) return;
    if (aiStateRef.current === 'SPEAKING' || aiStateRef.current === 'THINKING') return;
    if (recognitionRef.current) return;

    const rec = new SR();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = 'en-US';
    rec.maxAlternatives = 3;

    rec.onstart = () => {
      if (!isUnmountedRef.current) {
        setMicPermission('granted');
        setVoiceError(null);
      }
    };

    rec.onresult = (ev: SpeechRecognitionEventLike) => {
      if (isMutedRef.current || isUnmountedRef.current) return;
      let interim = '';
      let finalChunk = '';

      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const res = ev.results[i];
        const txt = res[0]?.transcript || '';
        if (res.isFinal) finalChunk += ` ${txt}`;
        else interim += ` ${txt}`;
      }

      const combined = `${finalChunk} ${interim}`.replace(/\s+/g, ' ').trim();
      if (!combined) return;

      // Drive smooth canvas reactivity with zero React re-renders
      speechActivityRef.current = Math.min(1, 0.35 + combined.length * 0.02);

      if (aiStateRef.current === 'STANDBY') {
        const wakeRx = buildWakeRegex();
        const match = combined.match(wakeRx);
        if (match && Date.now() - activeWakeCooldownRef.current > 1800) {
          const idx = (match.index ?? 0) + match[0].length;
          const trailing = combined.slice(idx).replace(/^[,.\s?!]+/, '').trim();
          pendingTrailingRef.current = trailing;
          setLiveTranscript(trailing ? `Arise → ${trailing}` : 'Wake word heard: ARISE');

          if (wakeDebounceRef.current) window.clearTimeout(wakeDebounceRef.current);

          const commitWake = () => {
            if (Date.now() - activeWakeCooldownRef.current < 1600) return;
            activeWakeCooldownRef.current = Date.now();
            const cmd = pendingTrailingRef.current;
            pendingTrailingRef.current = '';
            playHudChime('wake');
            stopRecognition();
            setLiveTranscript('');
            onWakeRef.current(cmd);
          };

          if (finalChunk.trim()) {
            commitWake();
          } else {
            // Brief grace window: instant wake if "Arise" alone, captures trailing command if spoken in one breath
            wakeDebounceRef.current = window.setTimeout(commitWake, trailing ? 850 : 380);
          }
        }
      } else if (aiStateRef.current === 'LISTENING') {
        setLiveTranscript(combined);
        lastCommandRef.current = combined;

        if (commandSilenceRef.current) window.clearTimeout(commandSilenceRef.current);

        const commitCommand = (rawCmd: string) => {
          const clean = rawCmd.trim();
          if (clean.length < 2) return;
          lastCommandRef.current = '';
          setLiveTranscript('');
          if (/go to sleep|standby mode|stop listening/i.test(clean)) {
            playHudChime('sleep');
          } else {
            playHudChime('ack');
          }
          stopRecognition();
          onCommandRef.current(clean);
        };

        if (finalChunk.trim().length > 1) {
          commitCommand(finalChunk);
        } else {
          // Commit after 1.1s pause even if Chrome hasn't finalized the phrase yet
          commandSilenceRef.current = window.setTimeout(() => {
            if (aiStateRef.current === 'LISTENING' && lastCommandRef.current.length > 1) {
              commitCommand(lastCommandRef.current);
            }
          }, 1100);
        }
      }
    };

    rec.onerror = (ev: { error: string }) => {
      if (ev.error === 'not-allowed' || ev.error === 'service-not-allowed') {
        setMicPermission('denied');
        setVoiceError('Allow microphone permission in Chrome/Edge to activate hands-free "Arise".');
        stopRecognition();
      } else if (ev.error !== 'no-speech' && ev.error !== 'aborted') {
        setVoiceError(null);
      }
    };

    rec.onend = () => {
      recognitionRef.current = null;
      speechActivityRef.current = 0;
      if (
        !isUnmountedRef.current &&
        !isMutedRef.current &&
        (aiStateRef.current === 'STANDBY' || aiStateRef.current === 'LISTENING')
      ) {
        restartTimerRef.current = window.setTimeout(() => {
          startRecognition();
        }, 180);
      }
    };

    recognitionRef.current = rec;
    try {
      rec.start();
    } catch {
      recognitionRef.current = null;
    }
  }, [buildWakeRegex, stopRecognition]);

  const stopSpeaking = useCallback(
    (nextState: AIState = 'LISTENING') => {
      clearTimers();
      if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
      if (audioElRef.current) {
        audioElRef.current.pause();
        audioElRef.current.src = '';
        audioElRef.current = null;
      }
      setStateSync(nextState);
      if (!isMutedRef.current) {
        window.setTimeout(() => startRecognition(), 140);
      }
    },
    [clearTimers, setStateSync, startRecognition]
  );

  const speak = useCallback(
    async (text: string, opts?: { afterState?: AIState }) => {
      const clean = stripMarkdownForSpeech(text);
      const afterState: AIState =
        opts?.afterState ?? (prefsRef.current.continuous_mode ? 'LISTENING' : 'STANDBY');

      clearTimers();
      stopRecognition();
      if ('speechSynthesis' in window) window.speechSynthesis.cancel();
      if (audioElRef.current) {
        audioElRef.current.pause();
        audioElRef.current = null;
      }

      if (!clean || prefsRef.current.speech_volume <= 0.01) {
        setStateSync(afterState);
        if (!isMutedRef.current) {
          window.setTimeout(() => startRecognition(), 120);
        }
        return;
      }

      setStateSync('SPEAKING');
      let finished = false;

      const finishSpeech = () => {
        if (finished || isUnmountedRef.current) return;
        finished = true;
        if (speechWatchdogRef.current) {
          window.clearTimeout(speechWatchdogRef.current);
          speechWatchdogRef.current = undefined;
        }
        setStateSync(afterState);
        if (afterState === 'STANDBY' || afterState === 'LISTENING') {
          if (!isMutedRef.current) {
            window.setTimeout(() => startRecognition(), 160);
          }
        }
      };

      // OpenAI neural TTS only if explicitly configured
      if (openaiTtsAvailable) {
        const blob = await api.speakOpenAI(
          clean.slice(0, 1200),
          prefsRef.current.voice_gender,
          prefsRef.current.speech_rate
        );
        if (blob) {
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          audio.volume = Math.max(0, Math.min(1, prefsRef.current.speech_volume));
          audioElRef.current = audio;
          audio.onended = () => {
            URL.revokeObjectURL(url);
            audioElRef.current = null;
            finishSpeech();
          };
          audio.onerror = () => {
            URL.revokeObjectURL(url);
            audioElRef.current = null;
            finishSpeech();
          };
          try {
            await audio.play();
            return;
          } catch {
            URL.revokeObjectURL(url);
            audioElRef.current = null;
          }
        }
      }

      if (!('speechSynthesis' in window)) {
        finishSpeech();
        return;
      }

      // Chrome SpeechSynthesis watchdog: never hang forever if onend doesn't fire
      const estMs = Math.min(25000, Math.max(3500, clean.length * 72));
      speechWatchdogRef.current = window.setTimeout(finishSpeech, estMs);

      const utter = new SpeechSynthesisUtterance(clean);
      const voice = pickPreferredVoice(
        availableVoices.length ? availableVoices : window.speechSynthesis.getVoices(),
        prefsRef.current.voice_gender,
        selectedVoiceURI
      );
      if (voice) utter.voice = voice;
      utter.rate = Math.max(0.6, Math.min(2.0, prefsRef.current.speech_rate));
      utter.volume = Math.max(0, Math.min(1, prefsRef.current.speech_volume));
      utter.pitch = prefsRef.current.voice_gender === 'male' ? 0.94 : 1.06;

      utter.onend = finishSpeech;
      utter.onerror = finishSpeech;
      window.speechSynthesis.speak(utter);
    },
    [availableVoices, clearTimers, openaiTtsAvailable, selectedVoiceURI, setStateSync, startRecognition, stopRecognition]
  );

  const toggleMute = useCallback(() => {
    setIsMuted((prev) => {
      const next = !prev;
      isMutedRef.current = next;
      if (next) {
        stopRecognition();
        setLiveTranscript('');
      } else {
        startRecognition();
      }
      return next;
    });
  }, [startRecognition, stopRecognition]);

  const toggleTalkNow = useCallback(() => {
    if (aiStateRef.current === 'SPEAKING') {
      stopSpeaking('LISTENING');
      return;
    }
    if (aiStateRef.current === 'THINKING') return;

    if (aiStateRef.current === 'LISTENING') {
      playHudChime('sleep');
      setLiveTranscript('');
      setStateSync('STANDBY');
      return;
    }

    // STANDBY -> LISTENING (unmute if needed and restart recognition immediately)
    if (isMutedRef.current) {
      isMutedRef.current = false;
      setIsMuted(false);
    }
    playHudChime('wake');
    setLiveTranscript('');
    setStateSync('LISTENING');
    stopRecognition();
    window.setTimeout(() => startRecognition(), 120);
  }, [setStateSync, startRecognition, stopRecognition, stopSpeaking]);

  // Auto-arm hands-free "Arise" wake-word listener on mount (NO activation button!)
  useEffect(() => {
    isUnmountedRef.current = false;
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    setSpeechSupported(Boolean(SR));

    if ('speechSynthesis' in window) {
      const load = () => {
        const list = window.speechSynthesis.getVoices();
        if (list.length) setAvailableVoices(list);
      };
      load();
      window.speechSynthesis.onvoiceschanged = load;
    }

    if (SR) {
      startRecognition();
    }

    // Silent fallback unlock if browser blocks auto-start until first interaction
    const unlock = () => {
      if (!isMutedRef.current && !recognitionRef.current && SR) {
        startRecognition();
      }
      window.removeEventListener('pointerdown', unlock);
      window.removeEventListener('keydown', unlock);
    };
    window.addEventListener('pointerdown', unlock, { passive: true });
    window.addEventListener('keydown', unlock, { passive: true });

    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && aiStateRef.current === 'SPEAKING') {
        stopSpeaking('LISTENING');
      }
    };
    window.addEventListener('keydown', onKey);

    return () => {
      isUnmountedRef.current = true;
      clearTimers();
      stopRecognition();
      window.removeEventListener('pointerdown', unlock);
      window.removeEventListener('keydown', unlock);
      window.removeEventListener('keydown', onKey);
      if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    };
  }, [clearTimers, startRecognition, stopRecognition, stopSpeaking]);

  return {
    aiState,
    setAiState: setStateSync,
    micPermission,
    isMuted,
    liveTranscript,
    setLiveTranscript,
    speechSupported,
    availableVoices,
    selectedVoiceURI,
    setSelectedVoiceURI,
    speechActivityRef,
    voiceError,
    toggleMute,
    toggleTalkNow,
    speak,
    stopSpeaking,
    startRecognition,
    stopRecognition,
  };
}

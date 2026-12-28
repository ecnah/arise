import React, { useCallback, useEffect, useState } from 'react';
import { BellRing, MessageSquare, Activity as ActivityIcon } from 'lucide-react';
import { AgentMissionModal } from './components/AgentMissionModal';
import { AriseCoreOrb } from './components/AriseCoreOrb';
import { AuthModal } from './components/AuthModal';
import { ConversationPanel } from './components/ConversationPanel';
import { DocumentsModal } from './components/DocumentsModal';
import { EvolutionLabModal } from './components/EvolutionLabModal';
import { MemoryVaultModal } from './components/MemoryVaultModal';
import { ScheduleModal } from './components/ScheduleModal';
import { SettingsModal } from './components/SettingsModal';
import { TelemetryPanel } from './components/TelemetryPanel';
import { TopHudBar } from './components/TopHudBar';
import { useAriseSocket } from './hooks/useAriseSocket';
import { useVoiceEngine } from './hooks/useVoiceEngine';
import { api } from './lib/api';
import { supabase } from './lib/supabase';
import type {
  ActivityLogItem,
  AgentTask,
  EvolutionStats,
  HealthInfo,
  MessageItem,
  PendingConfirmation,
  ReminderItem,
  SystemStats,
  UserPreferences,
} from './types/arise';

const DEFAULT_PREFS: UserPreferences = {
  preferred_name: '',
  voice_gender: 'male',
  speech_rate: 1.0,
  speech_volume: 0.9,
  wake_word: 'arise',
  continuous_mode: true,
  device_control_enabled: true,
  memory_enabled: true,
  barge_in_enabled: true,
};

type ModalTab = 'agent' | 'evolve' | 'memory' | 'schedule' | 'documents' | 'settings' | 'auth' | null;

export default function App() {
  const [userId, setUserId] = useState<string | null>(null);
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [stats, setStats] = useState<SystemStats | null>(null);
  const [evoStats, setEvoStats] = useState<EvolutionStats | null>(null);
  const [agentTasks, setAgentTasks] = useState<AgentTask[]>([]);
  const [prefs, setPrefs] = useState<UserPreferences>(DEFAULT_PREFS);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [activity, setActivity] = useState<ActivityLogItem[]>([]);
  const [pendingConfirmations, setPendingConfirmations] = useState<Record<string, PendingConfirmation>>({});
  const [activeModal, setActiveModal] = useState<ModalTab>(null);
  const [isSending, setIsSending] = useState(false);
  const [toast, setToast] = useState<{ title: string; body: string } | null>(null);
  const [mobileTab, setMobileTab] = useState<'core' | 'chat' | 'hud'>('core');

  const sendCommandRef = React.useRef<
    (text: string, source: 'voice' | 'text' | 'wake' | 'quick_action') => Promise<void>
  >(async () => {});

  const voice = useVoiceEngine({
    preferences: prefs,
    openaiTtsAvailable: Boolean(health?.openai_enabled),
    onWakeWord: (trailing) => {
      if (trailing && trailing.length > 2) {
        sendCommandRef.current(trailing, 'voice');
      } else {
        // Instant 0ms local wake greeting + background log to DB
        const greeting = 'At your service. What can I do for you?';
        voice.speak(greeting, { afterState: 'LISTENING' });
        api
          .chat({ message: 'Arise', conversation_id: conversationId, source: 'wake', user_id: userId })
          .then((res) => {
            setConversationId(res.conversation_id);
            setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
          })
          .catch(() => {});
      }
    },
    onCommand: (transcript) => {
      sendCommandRef.current(transcript, 'voice');
    },
  });

  const refreshTelemetry = useCallback(async () => {
    try {
      const [s, a, ev] = await Promise.all([api.stats(), api.listActivity(25, userId), api.getEvolutionStats(userId)]);
      setStats(s);
      setActivity(a);
      setEvoStats(ev);
    } catch {
      // backend may still be starting
    }
  }, [userId]);

  const refreshAgentTasks = useCallback(async () => {
    try {
      const list = await api.listAgentTasks(userId);
      setAgentTasks(list);
    } catch {
      // ignore
    }
  }, [userId]);

  const loadWorkspace = useCallback(async (uid: string | null) => {
    try {
      const [h, p, convs, a, s, ev, tasks] = await Promise.all([
        api.health(),
        api.getPreferences(uid),
        api.listConversations(uid),
        api.listActivity(25, uid),
        api.stats(),
        api.getEvolutionStats(uid),
        api.listAgentTasks(uid),
      ]);
      setHealth(h);
      setPrefs(p);
      setActivity(a);
      setStats(s);
      setEvoStats(ev);
      setAgentTasks(tasks);

      if (convs.length > 0) {
        setConversationId(convs[0].id);
        const msgs = await api.getMessages(convs[0].id, uid);
        setMessages(msgs);
      } else {
        const created = await api.createConversation('ARISE Primary Channel', uid);
        setConversationId(created.id);
        setMessages([]);
      }
    } catch {
      // ignore initial offline error
    }
  }, []);

  // Optional Supabase session restore
  useEffect(() => {
    if (!supabase) {
      loadWorkspace(null);
      return;
    }
    supabase.auth.getSession().then(({ data }) => {
      const u = data.session?.user;
      setUserId(u?.id || null);
      setUserEmail(u?.email || null);
      loadWorkspace(u?.id || null);
    });
  }, [loadWorkspace]);

  // Lightweight telemetry polling every 10s (pauses when tab hidden)
  useEffect(() => {
    const t = window.setInterval(() => {
      if (!document.hidden) refreshTelemetry();
    }, 10000);
    return () => window.clearInterval(t);
  }, [refreshTelemetry]);

  // Real-time WebSocket for proactive reminder announcements & live agent updates
  const { connected: wsConnected } = useAriseSocket({
    onReminderDue: (reminder: ReminderItem, speech: string) => {
      setToast({ title: 'Reminder Due', body: reminder.title });
      voice.speak(speech, { afterState: prefs.continuous_mode ? 'LISTENING' : 'STANDBY' });
      window.setTimeout(() => setToast(null), 9000);
      refreshTelemetry();
    },
    onAgentUpdate: (task: AgentTask, speech?: string) => {
      setAgentTasks((prev) => {
        const exists = prev.some((t) => t.id === task.id);
        return exists ? prev.map((t) => (t.id === task.id ? task : t)) : [task, ...prev];
      });
      if (speech) {
        setToast({ title: 'Agent Mission Update', body: task.goal.slice(0, 72) });
        voice.speak(speech, { afterState: 'STANDBY' });
        window.setTimeout(() => setToast(null), 8000);
      }
      refreshTelemetry();
    },
  });

  const handleAssignAgentTask = useCallback(
    async (goal: string) => {
      const task = await api.createAgentTask(goal, userId);
      setAgentTasks((prev) => [task, ...prev]);
      setActiveModal('agent');
      setToast({ title: 'Agent Deployed', body: goal.slice(0, 70) });
      window.setTimeout(() => setToast(null), 5000);
      refreshTelemetry();
    },
    [refreshTelemetry, userId]
  );

  const handleChatFeedback = useCallback(
    async (msg: MessageItem, rating: 'up' | 'down') => {
      const lesson = await api.submitFeedback(
        { rating, target_text: msg.content, topic: 'chat_response' },
        userId
      );
      setToast({ title: rating === 'up' ? 'Learned Pattern' : 'Adjustment Saved', body: lesson.lesson.slice(0, 90) });
      window.setTimeout(() => setToast(null), 5000);
      refreshTelemetry();
    },
    [refreshTelemetry, userId]
  );

  // Main command executor
  const sendCommand = useCallback(
    async (text: string, source: 'voice' | 'text' | 'wake' | 'quick_action' = 'text') => {
      const trimmed = text.trim();
      if (!trimmed) return;
      setIsSending(true);
      voice.setAiState('THINKING');

      try {
        const res = await api.chat({
          message: trimmed,
          conversation_id: conversationId,
          source,
          user_id: userId,
        });
        setConversationId(res.conversation_id);
        setMessages((prev) => [...prev, res.user_message, res.assistant_message]);

        if (res.pending_confirmation) {
          setPendingConfirmations((prev) => ({
            ...prev,
            [res.pending_confirmation!.id]: res.pending_confirmation!,
          }));
        }

        // Refresh preferences if memory command changed preferred_name
        if (res.tools_used.includes('save_memory')) {
          api.getPreferences(userId).then(setPrefs).catch(() => {});
        }
        refreshTelemetry();

        const afterState = res.should_sleep
          ? 'STANDBY'
          : source === 'voice' || source === 'wake'
          ? prefs.continuous_mode
            ? 'LISTENING'
            : 'STANDBY'
          : 'STANDBY';

        await voice.speak(res.assistant_message.content, { afterState });
      } catch (err) {
        const errMsg = err instanceof Error ? err.message : 'Connection error.';
        setToast({ title: 'ARISE Core Error', body: errMsg });
        window.setTimeout(() => setToast(null), 6000);
        voice.setAiState('STANDBY');
      } finally {
        setIsSending(false);
      }
    },
    [conversationId, prefs.continuous_mode, refreshTelemetry, userId, voice]
  );

  sendCommandRef.current = sendCommand;

  const handleUploadFile = async (file: File) => {
    voice.setAiState('THINKING');
    setIsSending(true);
    try {
      const res = await api.summarizeDocument(file);
      const fakeUser: MessageItem = {
        id: `upload-${Date.now()}`,
        conversation_id: conversationId || 'local',
        role: 'user',
        content: `Summarize uploaded document: \`${file.name}\``,
        metadata: { source: 'upload' },
        created_at: new Date().toISOString(),
      };
      const fakeAsst: MessageItem = {
        id: `summary-${Date.now()}`,
        conversation_id: conversationId || 'local',
        role: 'assistant',
        content: res.summary,
        metadata: { engine: res.engine, tools_used: ['document_summarizer'] },
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, fakeUser, fakeAsst]);
      await voice.speak(res.summary, { afterState: 'STANDBY' });
      refreshTelemetry();
    } catch (e) {
      setToast({ title: 'Document Error', body: e instanceof Error ? e.message : 'Upload failed' });
      voice.setAiState('STANDBY');
    } finally {
      setIsSending(false);
    }
  };

  const handleResolveConfirmation = async (id: string, approved: boolean) => {
    const res = await api.resolveConfirmation(id, approved);
    setPendingConfirmations((prev) => {
      const existing = prev[id];
      if (!existing) return prev;
      return {
        ...prev,
        [id]: { ...existing, status: (res.status as PendingConfirmation['status']) || (approved ? 'executed' : 'denied') },
      };
    });
    const sysMsg: MessageItem = {
      id: `conf-${Date.now()}`,
      conversation_id: conversationId || 'local',
      role: 'assistant',
      content: res.message,
      metadata: { engine: 'protocol', tools_used: ['confirmation_gate'] },
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, sysMsg]);
    voice.speak(res.message, { afterState: 'STANDBY' });
    refreshTelemetry();
  };

  const handleUpdatePrefs = async (updates: Partial<UserPreferences>) => {
    setPrefs((prev) => ({ ...prev, ...updates }));
    const saved = await api.updatePreferences(updates, userId);
    setPrefs(saved);
  };

  const handleNewConversation = async () => {
    const c = await api.createConversation(`Session ${new Date().toLocaleTimeString()}`, userId);
    setConversationId(c.id);
    setMessages([
      {
        id: `init-${Date.now()}`,
        conversation_id: c.id,
        role: 'assistant',
        content: 'New neural channel opened. At your service. What can I do for you?',
        metadata: { engine: 'protocol' },
        created_at: new Date().toISOString(),
      },
    ]);
  };

  return (
    <div className="hud-bg min-h-screen h-screen flex flex-col overflow-hidden relative text-cyan-50">
      <div className="hud-scanlines fixed inset-0 z-10" />

      {/* Top HUD Header */}
      <TopHudBar
        aiState={voice.aiState}
        wsConnected={wsConnected}
        micPermission={voice.micPermission}
        isMuted={voice.isMuted}
        preferredName={prefs.preferred_name}
        activeMissions={evoStats?.missions_active || 0}
        onToggleMute={voice.toggleMute}
        onOpenModal={(m) => setActiveModal(m)}
        authLabel={userEmail ? userEmail.split('@')[0] : 'Local'}
      />

      {/* Toast Notification (Due Reminders / Notices) */}
      {toast && (
        <div className="fixed top-20 right-5 z-50 hud-panel hud-panel-gold px-4 py-3 flex items-start gap-3 max-w-sm">
          <BellRing className="w-5 h-5 text-amber-400 shrink-0 mt-0.5 animate-pulse" />
          <div>
            <p className="font-display text-xs tracking-wider uppercase text-amber-300">{toast.title}</p>
            <p className="text-sm text-white">{toast.body}</p>
          </div>
        </div>
      )}

      {/* Voice Permission / Sensor Error Banner */}
      {voice.voiceError && (
        <div className="relative z-20 mx-4 mt-2 px-3 py-1.5 rounded border border-amber-400/50 bg-amber-950/50 text-xs font-mono text-amber-200 text-center">
          {voice.voiceError}
        </div>
      )}

      {/* Main Responsive 3-Column JARVIS Workspace */}
      <main className="relative z-20 flex-1 min-h-0 p-3 sm:p-4 lg:p-5 overflow-hidden">
        {/* Desktop & Laptop 3-column layout */}
        <div className="hidden lg:grid lg:grid-cols-12 gap-4 h-full min-h-0">
          <div className="col-span-3 h-full min-h-0 overflow-y-auto pr-0.5">
            <TelemetryPanel
              aiState={voice.aiState}
              stats={stats}
              evolutionStats={evoStats}
              activity={activity}
              speechActivityRef={voice.speechActivityRef}
              onQuickAction={(p) => sendCommand(p, 'quick_action')}
              onOpenDocuments={() => setActiveModal('documents')}
              onOpenEvolution={() => setActiveModal('evolve')}
              onOpenAgent={() => setActiveModal('agent')}
            />
          </div>

          <div className="col-span-5 h-full min-h-0 flex flex-col items-center justify-center relative">
            <AriseCoreOrb
              aiState={voice.aiState}
              micPermission={voice.micPermission}
              isMuted={voice.isMuted}
              liveTranscript={voice.liveTranscript}
              speechActivityRef={voice.speechActivityRef}
              onStopSpeaking={() => voice.stopSpeaking('LISTENING')}
            />
            {!voice.speechSupported && (
              <p className="mt-2 font-mono text-[10px] text-amber-300/90 text-center max-w-xs">
                Browser speech recognition unavailable. Use Chrome or Edge for hands-free &ldquo;Arise&rdquo; wake word.
              </p>
            )}
          </div>

          <div className="col-span-4 h-full min-h-0">
            <ConversationPanel
              messages={messages}
              aiState={voice.aiState}
              isMuted={voice.isMuted}
              micPermission={voice.micPermission}
              pendingConfirmations={pendingConfirmations}
              onSendMessage={(t) => sendCommand(t, 'text')}
              onAssignAgentTask={handleAssignAgentTask}
              onFeedback={handleChatFeedback}
              onUploadFile={handleUploadFile}
              onReadAloud={(t) => voice.speak(t, { afterState: 'STANDBY' })}
              onResolveConfirmation={handleResolveConfirmation}
              onMicClick={voice.toggleTalkNow}
              onNewConversation={handleNewConversation}
              isSending={isSending}
            />
          </div>
        </div>

        {/* Tablet & Mobile Tabbed Layout */}
        <div className="lg:hidden flex flex-col h-full min-h-0">
          <div className="flex-1 min-h-0 overflow-y-auto">
            {mobileTab === 'core' && (
              <div className="h-full flex flex-col items-center justify-center">
                <AriseCoreOrb
                  aiState={voice.aiState}
                  micPermission={voice.micPermission}
                  isMuted={voice.isMuted}
                  liveTranscript={voice.liveTranscript}
                  speechActivityRef={voice.speechActivityRef}
                  onStopSpeaking={() => voice.stopSpeaking('LISTENING')}
                />
              </div>
            )}
            {mobileTab === 'chat' && (
              <ConversationPanel
                messages={messages}
                aiState={voice.aiState}
                isMuted={voice.isMuted}
                micPermission={voice.micPermission}
                pendingConfirmations={pendingConfirmations}
                onSendMessage={(t) => sendCommand(t, 'text')}
                onAssignAgentTask={handleAssignAgentTask}
                onFeedback={handleChatFeedback}
                onUploadFile={handleUploadFile}
                onReadAloud={(t) => voice.speak(t, { afterState: 'STANDBY' })}
                onResolveConfirmation={handleResolveConfirmation}
                onMicClick={voice.toggleTalkNow}
                onNewConversation={handleNewConversation}
                isSending={isSending}
              />
            )}
            {mobileTab === 'hud' && (
              <TelemetryPanel
                aiState={voice.aiState}
                stats={stats}
                evolutionStats={evoStats}
                activity={activity}
                speechActivityRef={voice.speechActivityRef}
                onQuickAction={(p) => {
                  sendCommand(p, 'quick_action');
                  setMobileTab('chat');
                }}
                onOpenDocuments={() => setActiveModal('documents')}
                onOpenEvolution={() => setActiveModal('evolve')}
                onOpenAgent={() => setActiveModal('agent')}
              />
            )}
          </div>

          <div className="grid grid-cols-3 gap-2 pt-2.5 border-t border-cyan-500/20">
            {[
              { id: 'core' as const, label: 'Core Orb', icon: ActivityIcon },
              { id: 'chat' as const, label: 'Transcript', icon: MessageSquare },
              { id: 'hud' as const, label: 'Telemetry', icon: BellRing },
            ].map((item) => (
              <button
                key={item.id}
                onClick={() => setMobileTab(item.id)}
                className={`flex items-center justify-center gap-1.5 py-2.5 rounded-lg border text-xs font-display tracking-wider uppercase ${
                  mobileTab === item.id
                    ? 'border-cyan-300 bg-cyan-500/20 text-white'
                    : 'border-cyan-500/20 bg-slate-950/60 text-slate-400'
                }`}
              >
                <item.icon className="w-3.5 h-3.5" />
                {item.label}
              </button>
            ))}
          </div>
        </div>
      </main>

      {/* Modals */}
      <AgentMissionModal
        open={activeModal === 'agent'}
        onClose={() => setActiveModal(null)}
        tasks={agentTasks}
        onRefresh={refreshAgentTasks}
        onReadAloud={(t) => voice.speak(t, { afterState: 'STANDBY' })}
        userId={userId}
      />
      <EvolutionLabModal
        open={activeModal === 'evolve'}
        onClose={() => setActiveModal(null)}
        userId={userId}
        onStatsUpdated={setEvoStats}
      />
      <MemoryVaultModal
        open={activeModal === 'memory'}
        onClose={() => setActiveModal(null)}
        userId={userId}
        onPreferredNameChanged={(name) => setPrefs((p) => ({ ...p, preferred_name: name }))}
      />
      <ScheduleModal open={activeModal === 'schedule'} onClose={() => setActiveModal(null)} userId={userId} />
      <DocumentsModal
        open={activeModal === 'documents'}
        onClose={() => setActiveModal(null)}
        onReadAloud={(text) => voice.speak(text, { afterState: 'STANDBY' })}
      />
      <SettingsModal
        open={activeModal === 'settings'}
        onClose={() => setActiveModal(null)}
        preferences={prefs}
        health={health}
        availableVoices={voice.availableVoices}
        selectedVoiceURI={voice.selectedVoiceURI}
        onSelectVoiceURI={voice.setSelectedVoiceURI}
        onUpdatePrefs={handleUpdatePrefs}
        onTestVoice={() =>
          voice.speak(
            `At your service${prefs.preferred_name ? `, ${prefs.preferred_name}` : ''}. ARISE voice calibration is online.`,
            { afterState: 'STANDBY' }
          )
        }
      />
      <AuthModal
        open={activeModal === 'auth'}
        onClose={() => setActiveModal(null)}
        userEmail={userEmail}
        health={health}
        onAuthChange={(uid, email) => {
          setUserId(uid);
          setUserEmail(email);
          loadWorkspace(uid);
        }}
      />
    </div>
  );
}

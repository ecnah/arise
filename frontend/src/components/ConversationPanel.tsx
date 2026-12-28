import React, { useEffect, useRef, useState } from 'react';
import {
  Bot,
  Copy,
  Check,
  Download,
  Mic,
  MicOff,
  Paperclip,
  Send,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  Volume2,
} from 'lucide-react';
import type { AIState, GeneratedReport, MessageItem, PendingConfirmation } from '../types/arise';
import { ConfirmationCard } from './ConfirmationCard';

interface ConversationPanelProps {
  messages: MessageItem[];
  aiState: AIState;
  isMuted?: boolean;
  micPermission?: 'prompt' | 'granted' | 'denied';
  pendingConfirmations: Record<string, PendingConfirmation>;
  onSendMessage: (text: string) => void;
  onAssignAgentTask?: (goal: string) => void;
  onFeedback?: (message: MessageItem, rating: 'up' | 'down') => void;
  onUploadFile: (file: File) => void;
  onReadAloud: (text: string) => void;
  onResolveConfirmation: (id: string, approved: boolean) => Promise<void>;
  onMicClick: () => void;
  onNewConversation: () => void;
  isSending: boolean;
}

function renderFormattedText(text: string): React.ReactNode {
  const blocks = text.split(/(```[\s\S]*?```)/g);
  return blocks.map((block, idx) => {
    if (block.startsWith('```') && block.endsWith('```')) {
      const inner = block.slice(3, -3).replace(/^[a-zA-Z0-9_-]+\n/, '');
      return (
        <pre
          key={idx}
          className="my-2 p-2.5 rounded-md bg-slate-950/90 border border-cyan-500/25 font-mono text-[11px] text-cyan-200 overflow-x-auto"
        >
          <code>{inner.trim()}</code>
        </pre>
      );
    }
    const lines = block.split('\n');
    return (
      <div key={idx} className="space-y-1">
        {lines.map((line, lIdx) => {
          if (!line.trim()) return <div key={lIdx} className="h-1" />;
          // Parse bold, inline code, and markdown links cleanly without raw HTML injection
          const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))/g);
          return (
            <p key={lIdx} className="leading-relaxed">
              {parts.map((part, pIdx) => {
                if (part.startsWith('**') && part.endsWith('**')) {
                  return (
                    <strong key={pIdx} className="font-semibold text-white">
                      {part.slice(2, -2)}
                    </strong>
                  );
                }
                if (part.startsWith('`') && part.endsWith('`')) {
                  return (
                    <code
                      key={pIdx}
                      className="px-1 py-0.5 rounded bg-cyan-950/80 border border-cyan-500/25 font-mono text-[11px] text-cyan-200"
                    >
                      {part.slice(1, -1)}
                    </code>
                  );
                }
                const linkMatch = part.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/);
                if (linkMatch) {
                  return (
                    <a
                      key={pIdx}
                      href={linkMatch[2]}
                      target="_blank"
                      rel="noreferrer"
                      className="text-cyan-300 underline decoration-cyan-500/60 hover:text-amber-300 transition"
                    >
                      {linkMatch[1]}
                    </a>
                  );
                }
                return <React.Fragment key={pIdx}>{part}</React.Fragment>;
              })}
            </p>
          );
        })}
      </div>
    );
  });
}

export const ConversationPanel: React.FC<ConversationPanelProps> = ({
  messages,
  aiState,
  isMuted = false,
  micPermission = 'prompt',
  pendingConfirmations,
  onSendMessage,
  onAssignAgentTask,
  onFeedback,
  onUploadFile,
  onReadAloud,
  onResolveConfirmation,
  onMicClick,
  onNewConversation,
  isSending,
}) => {
  const [input, setInput] = useState('');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [agentMode, setAgentMode] = useState(false);
  const [rated, setRated] = useState<Record<string, 'up' | 'down'>>({});
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isSending]);

  const submit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isSending) return;
    setInput('');
    if (agentMode && onAssignAgentTask) {
      onAssignAgentTask(trimmed);
    } else {
      onSendMessage(trimmed);
    }
  };

  const handleCopy = (id: string, text: string) => {
    navigator.clipboard.writeText(text).catch(() => {});
    setCopiedId(id);
    window.setTimeout(() => setCopiedId(null), 1500);
  };

  return (
    <section className="hud-panel hud-corner-brackets flex flex-col h-full min-h-[420px] overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-cyan-500/20">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-cyan-400" />
          <h2 className="font-display text-xs tracking-[0.2em] text-cyan-200 uppercase">Neural Transcript</h2>
        </div>
        <button
          type="button"
          onClick={onNewConversation}
          title="Start a new session"
          className="inline-flex items-center gap-1 px-2 py-1 rounded border border-cyan-500/25 bg-slate-950/40 hover:border-cyan-400/60 text-[10px] font-mono text-cyan-300 transition"
        >
          <Trash2 className="w-3 h-3" /> New Session
        </button>
      </div>

      {/* Messages Feed */}
      <div className="flex-1 overflow-y-auto px-3.5 py-3 space-y-3">
        {messages.map((m) => {
          const isUser = m.role === 'user';
          const rawConf = m.metadata?.pending_confirmation as PendingConfirmation | undefined;
          const activeConf = rawConf ? pendingConfirmations[rawConf.id] || rawConf : undefined;
          const report = m.metadata?.generated_report as GeneratedReport | undefined;
          const tools = (m.metadata?.tools_used as string[]) || [];

          return (
            <div key={m.id} className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}>
              <div
                className={`max-w-[92%] rounded-xl px-3.5 py-2.5 text-sm border transition ${
                  isUser
                    ? 'bg-cyan-500/15 border-cyan-400/40 text-cyan-50'
                    : 'bg-slate-950/70 border-cyan-500/20 text-slate-100'
                }`}
              >
                <div className="flex items-center justify-between gap-3 mb-1">
                  <span
                    className={`font-display text-[10px] tracking-[0.16em] uppercase ${
                      isUser ? 'text-cyan-300' : 'text-amber-300'
                    }`}
                  >
                    {isUser ? 'YOU' : 'ARISE'}
                  </span>
                  <span className="font-mono text-[9px] text-slate-400">
                    {new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </span>
                </div>

                <div className="font-hud text-[15px] leading-snug break-words">
                  {renderFormattedText(m.content)}
                </div>

                {/* Inline downloadable report card */}
                {report && (
                  <div className="mt-2.5 flex items-center justify-between gap-2 p-2.5 rounded-lg border border-cyan-400/35 bg-cyan-950/40">
                    <div className="min-w-0">
                      <div className="font-display text-[11px] text-cyan-200 truncate">{report.title}</div>
                      <div className="font-mono text-[10px] text-slate-400">PDF Report Ready</div>
                    </div>
                    <a
                      href={report.download_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded border border-cyan-400/60 bg-cyan-500/20 hover:bg-cyan-500/35 text-xs font-mono text-cyan-100 shrink-0 transition"
                    >
                      <Download className="w-3.5 h-3.5" /> PDF
                    </a>
                  </div>
                )}

                {/* Inline Confirmation Gate */}
                {activeConf && (
                  <ConfirmationCard confirmation={activeConf} onResolve={onResolveConfirmation} />
                )}

                {/* Assistant actions & tool badges */}
                {!isUser && (
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-cyan-500/10">
                    <div className="flex flex-wrap gap-1">
                      {tools.slice(0, 3).map((t) => (
                        <span
                          key={t}
                          className="font-mono text-[9px] px-1.5 py-0.5 rounded bg-cyan-950/80 border border-cyan-500/20 text-cyan-300"
                        >
                          {t}
                        </span>
                      ))}
                      {typeof m.metadata?.latency_ms === 'number' && m.metadata.latency_ms > 0 && (
                        <span className="font-mono text-[9px] text-slate-500">{m.metadata.latency_ms}ms</span>
                      )}
                    </div>
                    <div className="flex items-center gap-1">
                      {onFeedback && (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setRated((p) => ({ ...p, [m.id]: 'up' }));
                              onFeedback(m, 'up');
                            }}
                            title="Helpful — teach ARISE"
                            className={`p-1 rounded hover:bg-emerald-900/40 transition ${
                              rated[m.id] === 'up' ? 'text-emerald-300' : 'text-cyan-300/60 hover:text-emerald-300'
                            }`}
                          >
                            <ThumbsUp className="w-3 h-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setRated((p) => ({ ...p, [m.id]: 'down' }));
                              onFeedback(m, 'down');
                            }}
                            title="Needs improvement — ARISE will learn"
                            className={`p-1 rounded hover:bg-rose-900/40 transition ${
                              rated[m.id] === 'down' ? 'text-rose-300' : 'text-cyan-300/60 hover:text-rose-300'
                            }`}
                          >
                            <ThumbsDown className="w-3 h-3" />
                          </button>
                        </>
                      )}
                      <button
                        type="button"
                        onClick={() => onReadAloud(m.content)}
                        title="Read aloud"
                        className="p-1 rounded hover:bg-cyan-900/50 text-cyan-300/80 hover:text-cyan-200 transition"
                      >
                        <Volume2 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleCopy(m.id, m.content)}
                        title="Copy message"
                        className="p-1 rounded hover:bg-cyan-900/50 text-cyan-300/80 hover:text-cyan-200 transition"
                      >
                        {copiedId === m.id ? (
                          <Check className="w-3.5 h-3.5 text-emerald-400" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {(isSending || aiState === 'THINKING') && (
          <div className="flex items-center gap-2 text-xs font-mono text-amber-300 px-2">
            <span className="h-2 w-2 rounded-full bg-amber-400 animate-ping" />
            ARISE is processing…
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input Bar */}
      <form onSubmit={submit} className="p-3 border-t border-cyan-500/20 bg-slate-950/60">
        <div className="flex items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            accept=".pdf,.docx,.txt,.md,.csv,.json,.py,.ts,.tsx,.js"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onUploadFile(f);
              e.target.value = '';
            }}
          />
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            title="Upload PDF, DOCX, or TXT to summarize"
            className="p-2.5 rounded-lg border border-cyan-500/30 bg-cyan-950/40 text-cyan-300 hover:border-cyan-300 hover:text-white transition"
          >
            <Paperclip className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={() => setAgentMode((v) => !v)}
            title={agentMode ? 'Agent Mode ON (assign autonomous multi-step task)' : 'Switch to Autonomous Agent Mode'}
            className={`p-2.5 rounded-lg border transition ${
              agentMode
                ? 'border-amber-300 bg-amber-500/25 text-amber-100 shadow-gold-glow'
                : 'border-cyan-500/30 bg-cyan-950/40 text-cyan-300 hover:border-cyan-300'
            }`}
          >
            <Bot className="w-4 h-4" />
          </button>

          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={agentMode ? 'Assign autonomous mission to ARISE…' : 'Type command or say "Arise"…'}
            className="flex-1 min-w-0 px-3 py-2.5 rounded-lg bg-slate-900/80 border border-cyan-500/30 focus:border-cyan-300 focus:outline-none text-sm font-hud text-white placeholder:text-slate-400"
          />

          <button
            type="button"
            onClick={onMicClick}
            title={
              aiState === 'LISTENING'
                ? 'Listening — click to stop'
                : aiState === 'SPEAKING'
                ? 'Click to interrupt & speak'
                : isMuted || micPermission === 'denied'
                ? 'Mic muted/blocked — click to speak'
                : 'Talk to ARISE'
            }
            aria-label={aiState === 'LISTENING' ? 'Stop listening' : 'Talk to ARISE'}
            className={`p-2.5 rounded-lg border transition ${
              aiState === 'LISTENING'
                ? 'border-cyan-300 bg-cyan-500/30 text-white shadow-cyan-glow animate-pulse'
                : isMuted || micPermission === 'denied'
                ? 'border-rose-500/50 bg-rose-950/40 text-rose-300 hover:border-rose-300'
                : 'border-cyan-500/35 bg-cyan-950/45 text-cyan-200 hover:border-cyan-300 hover:text-white'
            }`}
          >
            {isMuted || micPermission === 'denied' ? (
              <MicOff className="w-4 h-4" />
            ) : (
              <Mic className="w-4 h-4" />
            )}
          </button>

          <button
            type="submit"
            disabled={!input.trim() || isSending}
            className="p-2.5 rounded-lg border border-cyan-400/70 bg-cyan-500/25 text-white hover:bg-cyan-500/40 disabled:opacity-40 transition"
            aria-label="Send message"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </form>
    </section>
  );
};

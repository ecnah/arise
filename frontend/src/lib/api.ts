import type {
  ActivityLogItem,
  AgentDirective,
  AgentTask,
  CalendarEventItem,
  ChatResponse,
  ConversationSummary,
  CustomSkill,
  DocumentSummaryResult,
  EvolutionAuditResult,
  EvolutionStats,
  GeneratedReport,
  HealthInfo,
  LearnedLesson,
  MemoryCategory,
  MemoryItem,
  MessageItem,
  ProjectItem,
  ReminderItem,
  SystemStats,
  UserPreferences,
} from '../types/arise';

import { supabase } from './supabase';

async function getAuthHeader(): Promise<Record<string, string>> {
  if (!supabase) return {};
  try {
    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;
    return token ? { Authorization: `Bearer ${token}` } : {};
  } catch {
    return {};
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const authHdr = await getAuthHeader();
  const res = await fetch(url, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...authHdr,
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) detail = String(data.detail);
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

const uidParam = (userId?: string | null) => (userId ? `user_id=${encodeURIComponent(userId)}` : '');
const appendQuery = (base: string, params: string[]) => {
  const clean = params.filter(Boolean);
  return clean.length ? `${base}?${clean.join('&')}` : base;
};

export const api = {
  health: () => request<HealthInfo>('/api/health'),
  stats: () => request<SystemStats>('/api/system/stats'),

  chat: (payload: {
    message: string;
    conversation_id?: string | null;
    source: 'voice' | 'text' | 'wake' | 'quick_action';
    user_id?: string | null;
  }) =>
    request<ChatResponse>('/api/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listConversations: (userId?: string | null) =>
    request<ConversationSummary[]>(appendQuery('/api/conversations', [uidParam(userId)])),
  createConversation: (title: string, userId?: string | null) =>
    request<ConversationSummary>('/api/conversations', {
      method: 'POST',
      body: JSON.stringify({ title, user_id: userId || undefined }),
    }),
  getMessages: (conversationId: string, userId?: string | null) =>
    request<MessageItem[]>(
      appendQuery(`/api/conversations/${conversationId}/messages`, ['limit=150', uidParam(userId)])
    ),
  deleteConversation: (conversationId: string, userId?: string | null) =>
    request<{ deleted: boolean }>(
      appendQuery(`/api/conversations/${conversationId}`, [uidParam(userId)]),
      { method: 'DELETE' }
    ),

  // Memories
  listMemories: (opts?: { category?: string; q?: string; userId?: string | null }) =>
    request<MemoryItem[]>(
      appendQuery('/api/memories', [
        opts?.category ? `category=${encodeURIComponent(opts.category)}` : '',
        opts?.q ? `q=${encodeURIComponent(opts.q)}` : '',
        uidParam(opts?.userId),
      ])
    ),
  createMemory: (
    payload: { category: MemoryCategory; title: string; content: string; tags?: string[] },
    userId?: string | null
  ) =>
    request<MemoryItem>(appendQuery('/api/memories', [uidParam(userId)]), {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateMemory: (
    id: string,
    payload: Partial<{ category: MemoryCategory; title: string; content: string; tags: string[] }>,
    userId?: string | null
  ) =>
    request<MemoryItem>(appendQuery(`/api/memories/${id}`, [uidParam(userId)]), {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteMemory: (id: string, userId?: string | null) =>
    request<{ deleted: boolean }>(appendQuery(`/api/memories/${id}`, [uidParam(userId)]), {
      method: 'DELETE',
    }),

  // Reminders
  listReminders: (userId?: string | null) =>
    request<ReminderItem[]>(appendQuery('/api/reminders', [uidParam(userId)])),
  createReminder: (
    payload: { title: string; due_at: string; notes?: string; priority?: 'low' | 'normal' | 'high' | 'critical' },
    userId?: string | null
  ) =>
    request<ReminderItem>(appendQuery('/api/reminders', [uidParam(userId)]), {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateReminder: (id: string, payload: Partial<ReminderItem>, userId?: string | null) =>
    request<ReminderItem>(appendQuery(`/api/reminders/${id}`, [uidParam(userId)]), {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteReminder: (id: string, userId?: string | null) =>
    request<{ deleted: boolean }>(appendQuery(`/api/reminders/${id}`, [uidParam(userId)]), {
      method: 'DELETE',
    }),

  // Calendar
  listEvents: (userId?: string | null) =>
    request<CalendarEventItem[]>(appendQuery('/api/calendar', [uidParam(userId)])),
  createEvent: (
    payload: { title: string; start_at: string; end_at: string; description?: string; location?: string },
    userId?: string | null
  ) =>
    request<CalendarEventItem>(appendQuery('/api/calendar', [uidParam(userId)]), {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteEvent: (id: string, userId?: string | null) =>
    request<{ deleted: boolean }>(appendQuery(`/api/calendar/${id}`, [uidParam(userId)]), {
      method: 'DELETE',
    }),

  // Projects
  listProjects: (userId?: string | null) =>
    request<ProjectItem[]>(appendQuery('/api/projects', [uidParam(userId)])),
  createProject: (
    payload: {
      name: string;
      description?: string;
      status?: 'planning' | 'active' | 'paused' | 'completed';
      progress?: number;
      next_step?: string;
    },
    userId?: string | null
  ) =>
    request<ProjectItem>(appendQuery('/api/projects', [uidParam(userId)]), {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateProject: (id: string, payload: Partial<ProjectItem>, userId?: string | null) =>
    request<ProjectItem>(appendQuery(`/api/projects/${id}`, [uidParam(userId)]), {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteProject: (id: string, userId?: string | null) =>
    request<{ deleted: boolean }>(appendQuery(`/api/projects/${id}`, [uidParam(userId)]), {
      method: 'DELETE',
    }),

  // Preferences & Activity
  getPreferences: (userId?: string | null) =>
    request<UserPreferences>(appendQuery('/api/preferences', [uidParam(userId)])),
  updatePreferences: (payload: Partial<UserPreferences>, userId?: string | null) =>
    request<UserPreferences>(appendQuery('/api/preferences', [uidParam(userId)]), {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  listActivity: (limit = 30, userId?: string | null) =>
    request<ActivityLogItem[]>(appendQuery('/api/activity', [`limit=${limit}`, uidParam(userId)])),

  // Confirmations
  resolveConfirmation: (confirmationId: string, approved: boolean) =>
    request<{
      found: boolean;
      status: string;
      ok?: boolean;
      message: string;
    }>(`/api/confirmations/${confirmationId}`, {
      method: 'POST',
      body: JSON.stringify({ approved }),
    }),

  // Documents & Reports
  summarizeDocument: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<DocumentSummaryResult>('/api/documents/summarize', {
      method: 'POST',
      body: fd,
    });
  },
  generateReport: (payload: {
    title: string;
    topic: string;
    audience?: string;
    include_action_items?: boolean;
  }) =>
    request<GeneratedReport>('/api/reports/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Optional OpenAI TTS audio blob
  speakOpenAI: async (text: string, voiceGender: 'male' | 'female', speed: number): Promise<Blob | null> => {
    try {
      const res = await fetch('/api/voice/speak', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, voice_gender: voiceGender, speed }),
      });
      if (!res.ok) return null;
      return await res.blob();
    } catch {
      return null;
    }
  },

  // Autonomous Agent Missions
  createAgentTask: (goal: string, userId?: string | null) =>
    request<AgentTask>('/api/agent/tasks', {
      method: 'POST',
      body: JSON.stringify({ goal, auto_reflect: true, user_id: userId || undefined }),
    }),
  listAgentTasks: (userId?: string | null) =>
    request<AgentTask[]>(appendQuery('/api/agent/tasks', ['limit=30', uidParam(userId)])),
  cancelAgentTask: (id: string, userId?: string | null) =>
    request<AgentTask>(appendQuery(`/api/agent/tasks/${id}/cancel`, [uidParam(userId)]), { method: 'POST' }),
  deleteAgentTask: (id: string, userId?: string | null) =>
    request<{ deleted: boolean }>(appendQuery(`/api/agent/tasks/${id}`, [uidParam(userId)]), { method: 'DELETE' }),
  submitTaskFeedback: (
    id: string,
    payload: { rating: 'up' | 'down'; correction?: string; target_text?: string; topic?: string },
    userId?: string | null
  ) =>
    request<{ task: AgentTask; lesson: LearnedLesson }>(
      appendQuery(`/api/agent/tasks/${id}/feedback`, [uidParam(userId)]),
      { method: 'POST', body: JSON.stringify(payload) }
    ),

  // Self-Learning, Skills & Evolution
  getEvolutionStats: (userId?: string | null) =>
    request<EvolutionStats>(appendQuery('/api/learning/stats', [uidParam(userId)])),
  listLessons: (q?: string, userId?: string | null) =>
    request<LearnedLesson[]>(
      appendQuery('/api/learning/lessons', [q ? `q=${encodeURIComponent(q)}` : '', uidParam(userId)])
    ),
  createLesson: (
    payload: { topic: string; lesson: string; source?: 'user_taught' | 'feedback' | 'reflection' | 'self_audit' },
    userId?: string | null
  ) =>
    request<LearnedLesson>(appendQuery('/api/learning/lessons', [uidParam(userId)]), {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteLesson: (id: string, userId?: string | null) =>
    request<{ deleted: boolean }>(appendQuery(`/api/learning/lessons/${id}`, [uidParam(userId)]), {
      method: 'DELETE',
    }),
  submitFeedback: (
    payload: { rating: 'up' | 'down'; target_text: string; correction?: string; topic?: string },
    userId?: string | null
  ) =>
    request<LearnedLesson>(appendQuery('/api/learning/feedback', [uidParam(userId)]), {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listSkills: (userId?: string | null) =>
    request<CustomSkill[]>(appendQuery('/api/skills', [uidParam(userId)])),
  forgeSkill: (
    payload: { description: string; skill_type?: 'python' | 'workflow'; preferred_name?: string },
    userId?: string | null
  ) =>
    request<{ skill: CustomSkill; test: { ok: boolean; status: string; output: string } }>(
      appendQuery('/api/skills/forge', [uidParam(userId)]),
      { method: 'POST', body: JSON.stringify(payload) }
    ),
  runSkill: (id: string, params: Record<string, unknown>, userId?: string | null) =>
    request<{ ok: boolean; summary: string; result?: unknown }>(
      appendQuery(`/api/skills/${id}/run`, [uidParam(userId)]),
      { method: 'POST', body: JSON.stringify({ params }) }
    ),
  updateSkill: (id: string, payload: { enabled?: boolean; description?: string }, userId?: string | null) =>
    request<CustomSkill>(appendQuery(`/api/skills/${id}`, [uidParam(userId)]), {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteSkill: (id: string, userId?: string | null) =>
    request<{ deleted: boolean }>(appendQuery(`/api/skills/${id}`, [uidParam(userId)]), {
      method: 'DELETE',
    }),

  listDirectives: (userId?: string | null) =>
    request<AgentDirective[]>(appendQuery('/api/directives', [uidParam(userId)])),
  createDirective: (payload: { title: string; directive: string; active?: boolean }, userId?: string | null) =>
    request<AgentDirective>(appendQuery('/api/directives', [uidParam(userId)]), {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateDirective: (id: string, payload: Partial<AgentDirective>, userId?: string | null) =>
    request<AgentDirective>(appendQuery(`/api/directives/${id}`, [uidParam(userId)]), {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteDirective: (id: string, userId?: string | null) =>
    request<{ deleted: boolean }>(appendQuery(`/api/directives/${id}`, [uidParam(userId)]), {
      method: 'DELETE',
    }),

  runEvolutionAudit: (userId?: string | null) =>
    request<EvolutionAuditResult>(appendQuery('/api/evolution/audit', [uidParam(userId)]), {
      method: 'POST',
    }),
};

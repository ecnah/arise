export type AIState = 'STANDBY' | 'LISTENING' | 'THINKING' | 'SPEAKING';

export type MicPermission = 'prompt' | 'granted' | 'denied';

export interface PendingConfirmation {
  id: string;
  action_type: 'delete_file' | 'run_command' | 'send_email' | 'system_power';
  risk_level: 'medium' | 'high' | 'critical';
  title: string;
  description: string;
  payload: Record<string, unknown>;
  status: 'pending' | 'approved' | 'denied' | 'executed' | 'failed' | 'expired';
  created_at: string;
}

export interface GeneratedReport {
  title: string;
  filename: string;
  download_url: string;
  markdown: string;
  created_at: string;
  engine: string;
}

export interface MessageItem {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  metadata: {
    engine?: string;
    source?: string;
    tools_used?: string[];
    latency_ms?: number;
    should_sleep?: boolean;
    pending_confirmation?: PendingConfirmation;
    generated_report?: GeneratedReport;
    [key: string]: unknown;
  };
  created_at: string;
}

export interface ChatResponse {
  conversation_id: string;
  user_message: MessageItem;
  assistant_message: MessageItem;
  ai_state: AIState;
  should_sleep: boolean;
  engine: 'gemini' | 'openai' | 'hybrid_local' | 'protocol';
  tools_used: string[];
  pending_confirmation: PendingConfirmation | null;
  generated_report: GeneratedReport | null;
  latency_ms: number;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count?: number;
}

export type MemoryCategory = 'name' | 'preference' | 'project' | 'note' | 'instruction' | 'fact';

export interface MemoryItem {
  id: string;
  category: MemoryCategory;
  title: string;
  content: string;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface ReminderItem {
  id: string;
  title: string;
  notes: string;
  due_at: string;
  priority: 'low' | 'normal' | 'high' | 'critical';
  completed: boolean;
  notified: boolean;
  created_at: string;
  updated_at: string;
}

export interface CalendarEventItem {
  id: string;
  title: string;
  description: string;
  location: string;
  start_at: string;
  end_at: string;
  created_at: string;
  updated_at: string;
}

export interface ProjectItem {
  id: string;
  name: string;
  description: string;
  status: 'planning' | 'active' | 'paused' | 'completed';
  progress: number;
  next_step: string;
  created_at: string;
  updated_at: string;
}

export interface UserPreferences {
  id?: string;
  user_id?: string;
  preferred_name: string;
  voice_gender: 'male' | 'female';
  speech_rate: number;
  speech_volume: number;
  wake_word: string;
  continuous_mode: boolean;
  device_control_enabled: boolean;
  memory_enabled: boolean;
  barge_in_enabled: boolean;
  updated_at?: string;
}

export interface SystemStats {
  cpu_percent: number;
  memory_percent: number;
  memory_used_gb: number;
  memory_total_gb: number;
  disk_percent: number;
  disk_used_gb: number;
  disk_total_gb: number;
  uptime_seconds: number;
  os: string;
  python_version: string;
  engine_mode: string;
  db_mode: string;
  active_connections: number;
}

export interface ActivityLogItem {
  id: string;
  event_type: string;
  summary: string;
  status: 'info' | 'success' | 'warning' | 'error' | 'pending';
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface HealthInfo {
  status: string;
  system: string;
  engine_mode: string;
  db_mode: string;
  gemini_enabled?: boolean;
  gemini_model?: string;
  openai_enabled: boolean;
  supabase_enabled: boolean;
  supabase_connected?: boolean;
  supabase_schema_ready?: boolean;
  supabase_url?: string;
  supabase_jwks_configured?: boolean;
  wake_word_config: {
    wake_word: string;
    activation_response: string;
    sleep_phrase: string;
    sleep_response: string;
    variants: string[];
    engine: string;
    openai_stt_available: boolean;
    openai_tts_available: boolean;
    privacy: string;
  };
}

export interface DocumentSummaryResult {
  filename: string;
  word_count: number;
  summary: string;
  key_points: string[];
  top_keywords?: string[];
  engine: string;
}

// ==========================================
// Autonomous Agent, Self-Learning & Skill Forge
// ==========================================
export type AgentTaskStatus =
  | 'queued'
  | 'planning'
  | 'running'
  | 'awaiting_confirmation'
  | 'completed'
  | 'failed'
  | 'cancelled';

export interface AgentStep {
  step_num: number;
  title: string;
  tool: string;
  args?: Record<string, unknown>;
  status: string;
  output: string;
  timestamp: string;
}

export interface AgentArtifact {
  type: 'file' | 'report' | 'confirmation';
  title: string;
  filename?: string;
  url?: string;
  confirmation_id?: string;
}

export interface AgentTask {
  id: string;
  goal: string;
  status: AgentTaskStatus;
  plan: string[];
  steps: AgentStep[];
  artifacts: AgentArtifact[];
  final_result: string;
  reflection: string;
  feedback: 'up' | 'down' | null;
  created_at: string;
  updated_at: string;
}

export interface LearnedLesson {
  id: string;
  topic: string;
  lesson: string;
  source: 'feedback' | 'reflection' | 'user_taught' | 'self_audit';
  confidence: number;
  times_applied: number;
  created_at: string;
  updated_at: string;
}

export interface CustomSkill {
  id: string;
  name: string;
  description: string;
  skill_type: 'python' | 'workflow';
  parameters: Record<string, string>;
  code_or_prompt: string;
  test_status: 'verified' | 'failed' | 'untested';
  test_output: string;
  times_used: number;
  enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentDirective {
  id: string;
  title: string;
  directive: string;
  active: boolean;
  created_at: string;
  updated_at: string;
}

export interface EvolutionStats {
  level: number;
  xp: number;
  next_level_xp: number;
  missions_total: number;
  missions_completed: number;
  missions_active: number;
  lessons_count: number;
  skills_total: number;
  skills_verified: number;
  directives_active: number;
  approval_rate: number;
}

export interface EvolutionAuditResult {
  stats: EvolutionStats;
  assessment: string;
  proposed_skills: Array<{ name: string; description: string }>;
  proposed_directives: Array<{ title: string; directive: string }>;
}

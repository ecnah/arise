-- ============================================================
-- ARISE AI – Complete One-Click Supabase SQL Setup
-- Paste this entire file into your Supabase SQL Editor and click RUN.
-- Creates all 12 tables, indexes, updated_at triggers, explicit
-- Data API grants, and strict Row-Level Security (RLS) policies.
-- ============================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Safe updated_at trigger function (SECURITY INVOKER + fixed search_path)
CREATE OR REPLACE FUNCTION public.handle_updated_at()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
BEGIN
  NEW.updated_at = timezone('utc', now());
  RETURN NEW;
END;
$$;

-- 1. User Profiles & Voice/Privacy Preferences
CREATE TABLE IF NOT EXISTS public.user_profiles (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  preferred_name text NOT NULL DEFAULT '',
  voice_gender text NOT NULL DEFAULT 'male' CHECK (voice_gender IN ('male', 'female')),
  speech_rate real NOT NULL DEFAULT 1.0 CHECK (speech_rate >= 0.5 AND speech_rate <= 2.0),
  speech_volume real NOT NULL DEFAULT 0.9 CHECK (speech_volume >= 0.0 AND speech_volume <= 1.0),
  wake_word text NOT NULL DEFAULT 'arise',
  continuous_mode boolean NOT NULL DEFAULT true,
  device_control_enabled boolean NOT NULL DEFAULT true,
  memory_enabled boolean NOT NULL DEFAULT true,
  barge_in_enabled boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  CONSTRAINT user_profiles_user_id_key UNIQUE (user_id)
);

-- 2. Conversations
CREATE TABLE IF NOT EXISTS public.conversations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  title text NOT NULL DEFAULT 'Primary Session',
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 3. Messages
CREATE TABLE IF NOT EXISTS public.messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  conversation_id uuid NOT NULL REFERENCES public.conversations(id) ON DELETE CASCADE,
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  role text NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
  content text NOT NULL,
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 4. AI Memories
CREATE TABLE IF NOT EXISTS public.memories (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  category text NOT NULL DEFAULT 'note' CHECK (category IN ('name', 'preference', 'project', 'note', 'instruction', 'fact')),
  title text NOT NULL,
  content text NOT NULL,
  tags text[] NOT NULL DEFAULT '{}'::text[],
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 5. Reminders
CREATE TABLE IF NOT EXISTS public.reminders (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  title text NOT NULL,
  notes text NOT NULL DEFAULT '',
  due_at timestamptz NOT NULL,
  priority text NOT NULL DEFAULT 'normal' CHECK (priority IN ('low', 'normal', 'high', 'critical')),
  completed boolean NOT NULL DEFAULT false,
  notified boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 6. Calendar Events
CREATE TABLE IF NOT EXISTS public.calendar_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  title text NOT NULL,
  description text NOT NULL DEFAULT '',
  location text NOT NULL DEFAULT '',
  start_at timestamptz NOT NULL,
  end_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  CONSTRAINT calendar_events_valid_range CHECK (end_at >= start_at)
);

-- 7. Personal Projects
CREATE TABLE IF NOT EXISTS public.projects (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  name text NOT NULL,
  description text NOT NULL DEFAULT '',
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('planning', 'active', 'paused', 'completed')),
  progress integer NOT NULL DEFAULT 0 CHECK (progress >= 0 AND progress <= 100),
  next_step text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 8. AI Activity Monitor Logs
CREATE TABLE IF NOT EXISTS public.activity_logs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  event_type text NOT NULL,
  summary text NOT NULL,
  status text NOT NULL DEFAULT 'info' CHECK (status IN ('info', 'success', 'warning', 'error', 'pending')),
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 9. Autonomous Agent Tasks
CREATE TABLE IF NOT EXISTS public.agent_tasks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  goal text NOT NULL,
  status text NOT NULL DEFAULT 'queued' CHECK (
    status IN ('queued', 'planning', 'running', 'awaiting_confirmation', 'completed', 'failed', 'cancelled')
  ),
  plan_json jsonb NOT NULL DEFAULT '[]'::jsonb,
  steps_json jsonb NOT NULL DEFAULT '[]'::jsonb,
  artifacts_json jsonb NOT NULL DEFAULT '[]'::jsonb,
  final_result text NOT NULL DEFAULT '',
  reflection text NOT NULL DEFAULT '',
  feedback text CHECK (feedback IN ('up', 'down') OR feedback IS NULL),
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 10. Learned Lessons (Self-Learning)
CREATE TABLE IF NOT EXISTS public.learned_lessons (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  topic text NOT NULL,
  lesson text NOT NULL,
  source text NOT NULL DEFAULT 'reflection' CHECK (source IN ('feedback', 'reflection', 'user_taught', 'self_audit')),
  confidence real NOT NULL DEFAULT 0.8 CHECK (confidence >= 0.0 AND confidence <= 1.0),
  times_applied integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 11. Custom Skills (Self-Development Skill Forge)
CREATE TABLE IF NOT EXISTS public.custom_skills (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  name text NOT NULL,
  description text NOT NULL,
  skill_type text NOT NULL DEFAULT 'python' CHECK (skill_type IN ('python', 'workflow')),
  parameters_json jsonb NOT NULL DEFAULT '{}'::jsonb,
  code_or_prompt text NOT NULL,
  test_status text NOT NULL DEFAULT 'untested' CHECK (test_status IN ('verified', 'failed', 'untested')),
  test_output text NOT NULL DEFAULT '',
  times_used integer NOT NULL DEFAULT 0,
  enabled boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  CONSTRAINT custom_skills_user_name_key UNIQUE (user_id, name)
);

-- 12. Agent Directives (Self-Evolving Rules)
CREATE TABLE IF NOT EXISTS public.agent_directives (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  title text NOT NULL,
  directive text NOT NULL,
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_user_profiles_user_id ON public.user_profiles(user_id);
CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON public.conversations(user_id);
CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON public.messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_messages_user_id ON public.messages(user_id);
CREATE INDEX IF NOT EXISTS idx_memories_user_id ON public.memories(user_id);
CREATE INDEX IF NOT EXISTS idx_reminders_user_id ON public.reminders(user_id);
CREATE INDEX IF NOT EXISTS idx_reminders_due_at ON public.reminders(due_at) WHERE completed = false;
CREATE INDEX IF NOT EXISTS idx_calendar_events_user_id ON public.calendar_events(user_id);
CREATE INDEX IF NOT EXISTS idx_projects_user_id ON public.projects(user_id);
CREATE INDEX IF NOT EXISTS idx_activity_logs_user_id ON public.activity_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_agent_tasks_user_id ON public.agent_tasks(user_id);
CREATE INDEX IF NOT EXISTS idx_learned_lessons_user_id ON public.learned_lessons(user_id);
CREATE INDEX IF NOT EXISTS idx_custom_skills_user_id ON public.custom_skills(user_id);
CREATE INDEX IF NOT EXISTS idx_agent_directives_user_id ON public.agent_directives(user_id);

-- Explicit Data API grants (RLS still strictly enforces row ownership)
GRANT USAGE ON SCHEMA public TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO authenticated;

-- updated_at triggers
DO $$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY[
    'user_profiles', 'conversations', 'memories', 'reminders',
    'calendar_events', 'projects', 'agent_tasks', 'learned_lessons',
    'custom_skills', 'agent_directives'
  ]
  LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS set_%I_updated_at ON public.%I;', tbl, tbl);
    EXECUTE format(
      'CREATE TRIGGER set_%I_updated_at BEFORE UPDATE ON public.%I FOR EACH ROW EXECUTE FUNCTION public.handle_updated_at();',
      tbl, tbl
    );
  END LOOP;
END;
$$;

-- Enable RLS & enforce strict per-user ownership policies on every table
DO $$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY[
    'user_profiles', 'conversations', 'messages', 'memories',
    'reminders', 'calendar_events', 'projects', 'activity_logs',
    'agent_tasks', 'learned_lessons', 'custom_skills', 'agent_directives'
  ]
  LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY;', tbl);

    EXECUTE format('DROP POLICY IF EXISTS "%s_select_own" ON public.%I;', tbl, tbl);
    EXECUTE format(
      'CREATE POLICY "%s_select_own" ON public.%I FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);',
      tbl, tbl
    );

    EXECUTE format('DROP POLICY IF EXISTS "%s_insert_own" ON public.%I;', tbl, tbl);
    EXECUTE format(
      'CREATE POLICY "%s_insert_own" ON public.%I FOR INSERT TO authenticated WITH CHECK ((select auth.uid()) = user_id);',
      tbl, tbl
    );

    IF tbl NOT IN ('messages', 'activity_logs') THEN
      EXECUTE format('DROP POLICY IF EXISTS "%s_update_own" ON public.%I;', tbl, tbl);
      EXECUTE format(
        'CREATE POLICY "%s_update_own" ON public.%I FOR UPDATE TO authenticated USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);',
        tbl, tbl
      );
    END IF;

    EXECUTE format('DROP POLICY IF EXISTS "%s_delete_own" ON public.%I;', tbl, tbl);
    EXECUTE format(
      'CREATE POLICY "%s_delete_own" ON public.%I FOR DELETE TO authenticated USING ((select auth.uid()) = user_id);',
      tbl, tbl
    );
  END LOOP;
END;
$$;

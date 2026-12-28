-- ============================================================
-- ARISE AI – Autonomous Agent, Self-Learning & Skill Forge
-- Migration 002 (RLS enabled on every table)
-- ============================================================

-- 1. Autonomous Agent Missions / Tasks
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

CREATE INDEX IF NOT EXISTS idx_agent_tasks_user_id ON public.agent_tasks(user_id);
CREATE INDEX IF NOT EXISTS idx_agent_tasks_status ON public.agent_tasks(user_id, status);
CREATE INDEX IF NOT EXISTS idx_agent_tasks_created_at ON public.agent_tasks(created_at DESC);

-- 2. Self-Learning Lessons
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

CREATE INDEX IF NOT EXISTS idx_learned_lessons_user_id ON public.learned_lessons(user_id);
CREATE INDEX IF NOT EXISTS idx_learned_lessons_topic ON public.learned_lessons(user_id, topic);

-- 3. Self-Developed Custom Skills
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

CREATE INDEX IF NOT EXISTS idx_custom_skills_user_id ON public.custom_skills(user_id);
CREATE INDEX IF NOT EXISTS idx_custom_skills_enabled ON public.custom_skills(user_id, enabled);

-- 4. Self-Evolving Agent Directives
CREATE TABLE IF NOT EXISTS public.agent_directives (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  title text NOT NULL,
  directive text NOT NULL,
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_agent_directives_user_id ON public.agent_directives(user_id);

-- updated_at triggers
DO $$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY['agent_tasks', 'learned_lessons', 'custom_skills', 'agent_directives']
  LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS set_%I_updated_at ON public.%I;', tbl, tbl);
    EXECUTE format(
      'CREATE TRIGGER set_%I_updated_at BEFORE UPDATE ON public.%I FOR EACH ROW EXECUTE FUNCTION public.handle_updated_at();',
      tbl, tbl
    );
  END LOOP;
END;
$$;

-- Strict RLS policies on every table
ALTER TABLE public.agent_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learned_lessons ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.custom_skills ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_directives ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY['agent_tasks', 'learned_lessons', 'custom_skills', 'agent_directives']
  LOOP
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

    EXECUTE format('DROP POLICY IF EXISTS "%s_update_own" ON public.%I;', tbl, tbl);
    EXECUTE format(
      'CREATE POLICY "%s_update_own" ON public.%I FOR UPDATE TO authenticated USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);',
      tbl, tbl
    );

    EXECUTE format('DROP POLICY IF EXISTS "%s_delete_own" ON public.%I;', tbl, tbl);
    EXECUTE format(
      'CREATE POLICY "%s_delete_own" ON public.%I FOR DELETE TO authenticated USING ((select auth.uid()) = user_id);',
      tbl, tbl
    );
  END LOOP;
END;
$$;

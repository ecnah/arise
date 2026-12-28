from __future__ import annotations

from typing import Any
from backend.config import settings
from backend.db.sqlite_store import SQLiteStore
from backend.db.supabase_store import SupabaseRestStore


class UnifiedStore:
    """
    Unified repository facade.
    Uses Supabase PostgREST when SUPABASE_URL & SUPABASE_SERVICE_ROLE_KEY are set
    and reachable; otherwise runs seamlessly against local SQLite storage.
    """

    def __init__(self) -> None:
        self.sqlite = SQLiteStore(settings.resolved_sqlite_path, settings.default_user_id)
        self.supabase: SupabaseRestStore | None = (
            SupabaseRestStore(settings.supabase_url, settings.effective_supabase_secret)
            if settings.supabase_enabled
            else None
        )
        self.supabase_connected: bool = False
        self.supabase_schema_ready: bool = False
        self.backend_mode: str = "sqlite_local"

    async def initialize(self) -> None:
        if not settings.supabase_enabled:
            self.supabase = None
            self.supabase_connected = False
            self.supabase_schema_ready = False
            self.backend_mode = "sqlite_local"
            return

        if not self.supabase:
            self.supabase = SupabaseRestStore(settings.supabase_url, settings.effective_supabase_secret)

        status = await self.supabase.check_status()
        if status == "ready":
            self.supabase_connected = True
            self.supabase_schema_ready = True
            self.backend_mode = "supabase_postgres"
        elif status == "needs_migration":
            self.supabase_connected = True
            self.supabase_schema_ready = False
            self.backend_mode = "supabase_pending_migration"
        else:
            self.supabase_connected = False
            self.supabase_schema_ready = False
            self.backend_mode = "sqlite_local"

    def _use_supabase_for(self, user_id: str | None) -> bool:
        uid = self._uid(user_id)
        return (
            self.supabase is not None
            and self.supabase_schema_ready
            and uid != settings.default_user_id
        )

    def close(self) -> None:
        self.sqlite.close()

    def _uid(self, user_id: str | None) -> str:
        return user_id or settings.default_user_id

    # Preferences
    async def get_preferences(self, user_id: str | None = None) -> dict[str, Any]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                row = await self.supabase.get_preferences(uid)
                if row:
                    return row
            except Exception:
                pass
        return self.sqlite.get_preferences(uid)

    async def update_preferences(self, updates: dict[str, Any], user_id: str | None = None) -> dict[str, Any]:
        uid = self._uid(user_id)
        clean = {k: v for k, v in updates.items() if v is not None}
        if self.supabase and clean:
            try:
                return await self.supabase.upsert_preferences(uid, clean)
            except Exception:
                pass
        return self.sqlite.update_preferences(uid, clean)

    # Conversations & Messages
    async def list_conversations(self, user_id: str | None = None) -> list[dict[str, Any]]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.list_rows("conversations", uid, order="updated_at.desc")
            except Exception:
                pass
        return self.sqlite.list_conversations(uid)

    async def create_conversation(self, title: str = "New Session", user_id: str | None = None) -> dict[str, Any]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.insert_row("conversations", {"user_id": uid, "title": title})
            except Exception:
                pass
        return self.sqlite.create_conversation(uid, title)

    async def get_or_create_conversation(
        self, conversation_id: str | None = None, user_id: str | None = None
    ) -> str:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                convs = await self.supabase.list_rows("conversations", uid, order="updated_at.desc")
                if conversation_id and any(c["id"] == conversation_id for c in convs):
                    return conversation_id
                if convs:
                    return convs[0]["id"]
                created = await self.supabase.insert_row(
                    "conversations", {"user_id": uid, "title": "ARISE Primary Channel"}
                )
                return created["id"]
            except Exception:
                pass
        return self.sqlite.get_or_create_conversation(uid, conversation_id)

    async def get_messages(
        self, conversation_id: str, limit: int = 100, user_id: str | None = None
    ) -> list[dict[str, Any]]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.list_rows(
                    "messages",
                    uid,
                    order="created_at.asc",
                    extra_params={"conversation_id": f"eq.{conversation_id}", "limit": str(limit)},
                )
            except Exception:
                pass
        return self.sqlite.get_messages(uid, conversation_id, limit)

    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.insert_row(
                    "messages",
                    {
                        "conversation_id": conversation_id,
                        "user_id": uid,
                        "role": role,
                        "content": content,
                        "metadata": metadata or {},
                    },
                )
            except Exception:
                pass
        return self.sqlite.add_message(uid, conversation_id, role, content, metadata)

    async def delete_conversation(self, conversation_id: str, user_id: str | None = None) -> bool:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.delete_row("conversations", uid, conversation_id)
            except Exception:
                pass
        return self.sqlite.delete_conversation(uid, conversation_id)

    # Memories
    async def list_memories(
        self, category: str | None = None, query: str | None = None, user_id: str | None = None
    ) -> list[dict[str, Any]]:
        uid = self._uid(user_id)
        if self.supabase and not query:
            try:
                extra = {"category": f"eq.{category}"} if category else None
                return await self.supabase.list_rows("memories", uid, order="updated_at.desc", extra_params=extra)
            except Exception:
                pass
        return self.sqlite.list_memories(uid, category, query)

    async def create_memory(
        self, category: str, title: str, content: str, tags: list[str] | None = None, user_id: str | None = None
    ) -> dict[str, Any]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.insert_row(
                    "memories",
                    {
                        "user_id": uid,
                        "category": category,
                        "title": title,
                        "content": content,
                        "tags": tags or [],
                    },
                )
            except Exception:
                pass
        return self.sqlite.create_memory(uid, category, title, content, tags)

    async def update_memory(
        self, memory_id: str, updates: dict[str, Any], user_id: str | None = None
    ) -> dict[str, Any] | None:
        uid = self._uid(user_id)
        clean = {k: v for k, v in updates.items() if v is not None}
        if self.supabase:
            try:
                return await self.supabase.update_row("memories", uid, memory_id, clean)
            except Exception:
                pass
        return self.sqlite.update_memory(uid, memory_id, clean)

    async def delete_memory(self, memory_id: str, user_id: str | None = None) -> bool:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.delete_row("memories", uid, memory_id)
            except Exception:
                pass
        return self.sqlite.delete_memory(uid, memory_id)

    # Reminders
    async def list_reminders(
        self, include_completed: bool = True, user_id: str | None = None
    ) -> list[dict[str, Any]]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                extra = None if include_completed else {"completed": "eq.false"}
                return await self.supabase.list_rows("reminders", uid, order="due_at.asc", extra_params=extra)
            except Exception:
                pass
        return self.sqlite.list_reminders(uid, include_completed)

    def get_due_unnotified_reminders(self, now_iso: str) -> list[dict[str, Any]]:
        return self.sqlite.get_due_unnotified_reminders(now_iso)

    def mark_reminder_notified(self, reminder_id: str) -> None:
        self.sqlite.mark_reminder_notified(reminder_id)

    async def create_reminder(
        self, title: str, due_at: str, notes: str = "", priority: str = "normal", user_id: str | None = None
    ) -> dict[str, Any]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.insert_row(
                    "reminders",
                    {
                        "user_id": uid,
                        "title": title,
                        "due_at": due_at,
                        "notes": notes,
                        "priority": priority,
                    },
                )
            except Exception:
                pass
        return self.sqlite.create_reminder(uid, title, due_at, notes, priority)

    async def update_reminder(
        self, reminder_id: str, updates: dict[str, Any], user_id: str | None = None
    ) -> dict[str, Any] | None:
        uid = self._uid(user_id)
        clean = {k: v for k, v in updates.items() if v is not None}
        if self.supabase:
            try:
                return await self.supabase.update_row("reminders", uid, reminder_id, clean)
            except Exception:
                pass
        return self.sqlite.update_reminder(uid, reminder_id, clean)

    async def delete_reminder(self, reminder_id: str, user_id: str | None = None) -> bool:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.delete_row("reminders", uid, reminder_id)
            except Exception:
                pass
        return self.sqlite.delete_reminder(uid, reminder_id)

    # Calendar Events
    async def list_events(self, user_id: str | None = None) -> list[dict[str, Any]]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.list_rows("calendar_events", uid, order="start_at.asc")
            except Exception:
                pass
        return self.sqlite.list_events(uid)

    async def create_event(
        self,
        title: str,
        start_at: str,
        end_at: str,
        description: str = "",
        location: str = "",
        user_id: str | None = None,
    ) -> dict[str, Any]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.insert_row(
                    "calendar_events",
                    {
                        "user_id": uid,
                        "title": title,
                        "start_at": start_at,
                        "end_at": end_at,
                        "description": description,
                        "location": location,
                    },
                )
            except Exception:
                pass
        return self.sqlite.create_event(uid, title, start_at, end_at, description, location)

    async def delete_event(self, event_id: str, user_id: str | None = None) -> bool:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.delete_row("calendar_events", uid, event_id)
            except Exception:
                pass
        return self.sqlite.delete_event(uid, event_id)

    # Projects
    async def list_projects(self, user_id: str | None = None) -> list[dict[str, Any]]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.list_rows("projects", uid, order="updated_at.desc")
            except Exception:
                pass
        return self.sqlite.list_projects(uid)

    async def create_project(
        self,
        name: str,
        description: str = "",
        status: str = "active",
        progress: int = 0,
        next_step: str = "",
        user_id: str | None = None,
    ) -> dict[str, Any]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.insert_row(
                    "projects",
                    {
                        "user_id": uid,
                        "name": name,
                        "description": description,
                        "status": status,
                        "progress": progress,
                        "next_step": next_step,
                    },
                )
            except Exception:
                pass
        return self.sqlite.create_project(uid, name, description, status, progress, next_step)

    async def update_project(
        self, project_id: str, updates: dict[str, Any], user_id: str | None = None
    ) -> dict[str, Any] | None:
        uid = self._uid(user_id)
        clean = {k: v for k, v in updates.items() if v is not None}
        if self.supabase:
            try:
                return await self.supabase.update_row("projects", uid, project_id, clean)
            except Exception:
                pass
        return self.sqlite.update_project(uid, project_id, clean)

    async def delete_project(self, project_id: str, user_id: str | None = None) -> bool:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.delete_row("projects", uid, project_id)
            except Exception:
                pass
        return self.sqlite.delete_project(uid, project_id)

    # Activity Logs
    async def log_activity(
        self,
        event_type: str,
        summary: str,
        status: str = "info",
        metadata: dict[str, Any] | None = None,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.insert_row(
                    "activity_logs",
                    {
                        "user_id": uid,
                        "event_type": event_type,
                        "summary": summary,
                        "status": status,
                        "metadata": metadata or {},
                    },
                )
            except Exception:
                pass
        return self.sqlite.log_activity(uid, event_type, summary, status, metadata)

    async def list_activity(self, limit: int = 40, user_id: str | None = None) -> list[dict[str, Any]]:
        uid = self._uid(user_id)
        if self.supabase:
            try:
                return await self.supabase.list_rows(
                    "activity_logs", uid, order="created_at.desc", extra_params={"limit": str(limit)}
                )
            except Exception:
                pass
        return self.sqlite.list_activity(uid, limit)

    # ---------- Autonomous Agent Tasks ----------
    async def create_agent_task(self, goal: str, user_id: str | None = None) -> dict[str, Any]:
        uid = self._uid(user_id)
        if self._use_supabase_for(uid):
            try:
                row = await self.supabase.insert_row("agent_tasks", {"user_id": uid, "goal": goal})  # type: ignore[union-attr]
                return self._normalize_sb_task(row)
            except Exception:
                pass
        return self.sqlite.create_agent_task(uid, goal)

    def _normalize_sb_task(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "goal": row["goal"],
            "status": row.get("status", "queued"),
            "plan": row.get("plan_json") or [],
            "steps": row.get("steps_json") or [],
            "artifacts": row.get("artifacts_json") or [],
            "final_result": row.get("final_result") or "",
            "reflection": row.get("reflection") or "",
            "feedback": row.get("feedback"),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    async def get_agent_task(self, task_id: str, user_id: str | None = None) -> dict[str, Any] | None:
        uid = self._uid(user_id)
        if self._use_supabase_for(uid):
            try:
                rows = await self.supabase.list_rows("agent_tasks", uid, extra_params={"id": f"eq.{task_id}", "limit": "1"})  # type: ignore[union-attr]
                if rows:
                    return self._normalize_sb_task(rows[0])
            except Exception:
                pass
        return self.sqlite.get_agent_task(uid, task_id)

    async def list_agent_tasks(self, limit: int = 30, user_id: str | None = None) -> list[dict[str, Any]]:
        uid = self._uid(user_id)
        if self._use_supabase_for(uid):
            try:
                rows = await self.supabase.list_rows("agent_tasks", uid, order="created_at.desc", extra_params={"limit": str(limit)})  # type: ignore[union-attr]
                return [self._normalize_sb_task(r) for r in rows]
            except Exception:
                pass
        return self.sqlite.list_agent_tasks(uid, limit)

    async def update_agent_task(
        self, task_id: str, updates: dict[str, Any], user_id: str | None = None
    ) -> dict[str, Any] | None:
        uid = self._uid(user_id)
        if self._use_supabase_for(uid):
            try:
                sb_upd: dict[str, Any] = {}
                key_map = {"plan": "plan_json", "steps": "steps_json", "artifacts": "artifacts_json"}
                for k, v in updates.items():
                    sb_upd[key_map.get(k, k)] = v
                row = await self.supabase.update_row("agent_tasks", uid, task_id, sb_upd)  # type: ignore[union-attr]
                if row:
                    return self._normalize_sb_task(row)
            except Exception:
                pass
        return self.sqlite.update_agent_task(uid, task_id, updates)

    async def delete_agent_task(self, task_id: str, user_id: str | None = None) -> bool:
        uid = self._uid(user_id)
        if self._use_supabase_for(uid):
            try:
                return await self.supabase.delete_row("agent_tasks", uid, task_id)  # type: ignore[union-attr]
            except Exception:
                pass
        return self.sqlite.delete_agent_task(uid, task_id)

    # ---------- Learned Lessons ----------
    async def list_lessons(
        self, query: str | None = None, limit: int = 50, user_id: str | None = None
    ) -> list[dict[str, Any]]:
        return self.sqlite.list_lessons(self._uid(user_id), query, limit)

    async def create_lesson(
        self,
        topic: str,
        lesson: str,
        source: str = "reflection",
        confidence: float = 0.85,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        return self.sqlite.create_lesson(self._uid(user_id), topic, lesson, source, confidence)

    async def increment_lesson_applied(self, lesson_ids: list[str]) -> None:
        self.sqlite.increment_lesson_applied(lesson_ids)

    async def delete_lesson(self, lesson_id: str, user_id: str | None = None) -> bool:
        return self.sqlite.delete_lesson(self._uid(user_id), lesson_id)

    # ---------- Custom Skills ----------
    async def list_skills(self, enabled_only: bool = False, user_id: str | None = None) -> list[dict[str, Any]]:
        return self.sqlite.list_skills(self._uid(user_id), enabled_only)

    async def get_skill_by_id(self, skill_id: str, user_id: str | None = None) -> dict[str, Any] | None:
        return self.sqlite.get_skill_by_id(self._uid(user_id), skill_id)

    async def get_skill_by_name(self, name: str, user_id: str | None = None) -> dict[str, Any] | None:
        return self.sqlite.get_skill_by_name(self._uid(user_id), name)

    async def upsert_skill(
        self,
        name: str,
        description: str,
        skill_type: str,
        parameters: dict[str, Any],
        code_or_prompt: str,
        test_status: str = "untested",
        test_output: str = "",
        enabled: bool = True,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        return self.sqlite.upsert_skill(
            self._uid(user_id),
            name,
            description,
            skill_type,
            parameters,
            code_or_prompt,
            test_status,
            test_output,
            enabled,
        )

    async def update_skill(
        self, skill_id: str, updates: dict[str, Any], user_id: str | None = None
    ) -> dict[str, Any] | None:
        return self.sqlite.update_skill(self._uid(user_id), skill_id, updates)

    async def increment_skill_used(self, skill_id: str) -> None:
        self.sqlite.increment_skill_used(skill_id)

    async def delete_skill(self, skill_id: str, user_id: str | None = None) -> bool:
        return self.sqlite.delete_skill(self._uid(user_id), skill_id)

    # ---------- Agent Directives ----------
    async def list_directives(self, active_only: bool = False, user_id: str | None = None) -> list[dict[str, Any]]:
        return self.sqlite.list_directives(self._uid(user_id), active_only)

    async def create_directive(
        self, title: str, directive: str, active: bool = True, user_id: str | None = None
    ) -> dict[str, Any]:
        return self.sqlite.create_directive(self._uid(user_id), title, directive, active)

    async def update_directive(
        self, directive_id: str, updates: dict[str, Any], user_id: str | None = None
    ) -> dict[str, Any] | None:
        return self.sqlite.update_directive(self._uid(user_id), directive_id, updates)

    async def delete_directive(self, directive_id: str, user_id: str | None = None) -> bool:
        return self.sqlite.delete_directive(self._uid(user_id), directive_id)

    async def get_evolution_stats(self, user_id: str | None = None) -> dict[str, Any]:
        return self.sqlite.get_evolution_stats(self._uid(user_id))

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _uid() -> str:
    return str(uuid.uuid4())


class SQLiteStore:
    """Thread-safe zero-config local SQLite store mirroring the Supabase schema."""

    def __init__(self, db_path: Path, default_user_id: str) -> None:
        self.db_path = db_path
        self.default_user_id = default_user_id
        self._lock = threading.RLock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._init_schema()
        self._ensure_defaults(self.default_user_id)

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS user_profiles (
                    id TEXT PRIMARY KEY,
                    user_id TEXT UNIQUE NOT NULL,
                    preferred_name TEXT NOT NULL DEFAULT '',
                    voice_gender TEXT NOT NULL DEFAULT 'male',
                    speech_rate REAL NOT NULL DEFAULT 1.0,
                    speech_volume REAL NOT NULL DEFAULT 0.9,
                    wake_word TEXT NOT NULL DEFAULT 'arise',
                    continuous_mode INTEGER NOT NULL DEFAULT 1,
                    device_control_enabled INTEGER NOT NULL DEFAULT 1,
                    memory_enabled INTEGER NOT NULL DEFAULT 1,
                    barge_in_enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT 'Primary Session',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'note',
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reminders (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    due_at TEXT NOT NULL,
                    priority TEXT NOT NULL DEFAULT 'normal',
                    completed INTEGER NOT NULL DEFAULT 0,
                    notified INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS calendar_events (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    location TEXT NOT NULL DEFAULT '',
                    start_at TEXT NOT NULL,
                    end_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    progress INTEGER NOT NULL DEFAULT 0,
                    next_step TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS activity_logs (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'info',
                    metadata TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agent_tasks (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    goal TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    plan_json TEXT NOT NULL DEFAULT '[]',
                    steps_json TEXT NOT NULL DEFAULT '[]',
                    artifacts_json TEXT NOT NULL DEFAULT '[]',
                    final_result TEXT NOT NULL DEFAULT '',
                    reflection TEXT NOT NULL DEFAULT '',
                    feedback TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS learned_lessons (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    lesson TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'reflection',
                    confidence REAL NOT NULL DEFAULT 0.8,
                    times_applied INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS custom_skills (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    skill_type TEXT NOT NULL DEFAULT 'python',
                    parameters_json TEXT NOT NULL DEFAULT '{}',
                    code_or_prompt TEXT NOT NULL,
                    test_status TEXT NOT NULL DEFAULT 'untested',
                    test_output TEXT NOT NULL DEFAULT '',
                    times_used INTEGER NOT NULL DEFAULT 0,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(user_id, name)
                );

                CREATE TABLE IF NOT EXISTS agent_directives (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    directive TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_memories_user ON memories(user_id, category);
                CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(due_at, completed);
                CREATE INDEX IF NOT EXISTS idx_calendar_start ON calendar_events(start_at);
                CREATE INDEX IF NOT EXISTS idx_activity_created ON activity_logs(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_agent_tasks_user ON agent_tasks(user_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_learned_lessons_user ON learned_lessons(user_id, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_custom_skills_user ON custom_skills(user_id, enabled);
                CREATE INDEX IF NOT EXISTS idx_agent_directives_user ON agent_directives(user_id, active);
                """
            )
            self._conn.commit()

    def _ensure_defaults(self, user_id: str) -> None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id FROM user_profiles WHERE user_id = ?", (user_id,)
            ).fetchone()
            if not row:
                now = _now()
                self._conn.execute(
                    """
                    INSERT INTO user_profiles (
                        id, user_id, preferred_name, voice_gender, speech_rate, speech_volume,
                        wake_word, continuous_mode, device_control_enabled, memory_enabled,
                        barge_in_enabled, created_at, updated_at
                    ) VALUES (?, ?, '', 'male', 1.0, 0.9, 'arise', 1, 1, 1, 1, ?, ?)
                    """,
                    (_uid(), user_id, now, now),
                )
            conv = self._conn.execute(
                "SELECT id FROM conversations WHERE user_id = ? LIMIT 1", (user_id,)
            ).fetchone()
            if not conv:
                now = _now()
                cid = _uid()
                self._conn.execute(
                    "INSERT INTO conversations (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                    (cid, user_id, "ARISE Primary Channel", now, now),
                )
                self._conn.execute(
                    """
                    INSERT INTO messages (id, conversation_id, user_id, role, content, metadata, created_at)
                    VALUES (?, ?, ?, 'assistant', ?, ?, ?)
                    """,
                    (
                        _uid(),
                        cid,
                        user_id,
                        "ARISE AI neural core initialized and standing by. Say \"Arise\" or click the core to engage voice command.",
                        json.dumps({"engine": "protocol", "system_boot": True}),
                        now,
                    ),
                )
                # Seed helpful initial memory & project only on brand new DB
                self._conn.execute(
                    """
                    INSERT INTO activity_logs (id, user_id, event_type, summary, status, metadata, created_at)
                    VALUES (?, ?, 'system_boot', 'ARISE AI core initialized in local persistent mode.', 'success', '{}', ?)
                    """,
                    (_uid(), user_id, now),
                )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ---------- Preferences ----------
    def _row_to_prefs(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "user_id": row["user_id"],
            "preferred_name": row["preferred_name"],
            "voice_gender": row["voice_gender"],
            "speech_rate": float(row["speech_rate"]),
            "speech_volume": float(row["speech_volume"]),
            "wake_word": row["wake_word"],
            "continuous_mode": bool(row["continuous_mode"]),
            "device_control_enabled": bool(row["device_control_enabled"]),
            "memory_enabled": bool(row["memory_enabled"]),
            "barge_in_enabled": bool(row["barge_in_enabled"]),
            "updated_at": row["updated_at"],
        }

    def get_preferences(self, user_id: str) -> dict[str, Any]:
        self._ensure_defaults(user_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM user_profiles WHERE user_id = ?", (user_id,)
            ).fetchone()
            return self._row_to_prefs(row)

    def update_preferences(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        self._ensure_defaults(user_id)
        allowed = {
            "preferred_name",
            "voice_gender",
            "speech_rate",
            "speech_volume",
            "wake_word",
            "continuous_mode",
            "device_control_enabled",
            "memory_enabled",
            "barge_in_enabled",
        }
        fields: list[str] = []
        values: list[Any] = []
        for k, v in updates.items():
            if k not in allowed or v is None:
                continue
            fields.append(f"{k} = ?")
            values.append(int(v) if isinstance(v, bool) else v)
        if fields:
            fields.append("updated_at = ?")
            values.append(_now())
            values.append(user_id)
            with self._lock:
                self._conn.execute(
                    f"UPDATE user_profiles SET {', '.join(fields)} WHERE user_id = ?",
                    values,
                )
                self._conn.commit()
        return self.get_preferences(user_id)

    # ---------- Conversations & Messages ----------
    def list_conversations(self, user_id: str) -> list[dict[str, Any]]:
        self._ensure_defaults(user_id)
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
                FROM conversations c
                WHERE c.user_id = ?
                ORDER BY c.updated_at DESC
                """,
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def create_conversation(self, user_id: str, title: str = "New Session") -> dict[str, Any]:
        now = _now()
        cid = _uid()
        with self._lock:
            self._conn.execute(
                "INSERT INTO conversations (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (cid, user_id, title, now, now),
            )
            self._conn.commit()
        return {"id": cid, "user_id": user_id, "title": title, "created_at": now, "updated_at": now, "message_count": 0}

    def get_or_create_conversation(self, user_id: str, conversation_id: str | None) -> str:
        self._ensure_defaults(user_id)
        with self._lock:
            if conversation_id:
                row = self._conn.execute(
                    "SELECT id FROM conversations WHERE id = ? AND user_id = ?",
                    (conversation_id, user_id),
                ).fetchone()
                if row:
                    return row["id"]
            row = self._conn.execute(
                "SELECT id FROM conversations WHERE user_id = ? ORDER BY updated_at DESC LIMIT 1",
                (user_id,),
            ).fetchone()
            if row:
                return row["id"]
        return self.create_conversation(user_id, "ARISE Primary Channel")["id"]

    def get_messages(self, user_id: str, conversation_id: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, conversation_id, role, content, metadata, created_at
                FROM messages
                WHERE user_id = ? AND conversation_id = ?
                ORDER BY created_at ASC
                LIMIT ?
                """,
                (user_id, conversation_id, limit),
            ).fetchall()
            result = []
            for r in rows:
                try:
                    meta = json.loads(r["metadata"] or "{}")
                except json.JSONDecodeError:
                    meta = {}
                result.append(
                    {
                        "id": r["id"],
                        "conversation_id": r["conversation_id"],
                        "role": r["role"],
                        "content": r["content"],
                        "metadata": meta,
                        "created_at": r["created_at"],
                    }
                )
            return result

    def add_message(
        self,
        user_id: str,
        conversation_id: str,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        mid = _uid()
        now = _now()
        meta = metadata or {}
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO messages (id, conversation_id, user_id, role, content, metadata, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (mid, conversation_id, user_id, role, content, json.dumps(meta), now),
            )
            self._conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
            self._conn.commit()
        return {
            "id": mid,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "metadata": meta,
            "created_at": now,
        }

    def delete_conversation(self, user_id: str, conversation_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM conversations WHERE id = ? AND user_id = ?",
                (conversation_id, user_id),
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ---------- Memories ----------
    def _row_to_memory(self, row: sqlite3.Row) -> dict[str, Any]:
        try:
            tags = json.loads(row["tags"] or "[]")
        except json.JSONDecodeError:
            tags = []
        return {
            "id": row["id"],
            "category": row["category"],
            "title": row["title"],
            "content": row["content"],
            "tags": tags,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_memories(self, user_id: str, category: str | None = None, query: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM memories WHERE user_id = ?"
        params: list[Any] = [user_id]
        if category:
            sql += " AND category = ?"
            params.append(category)
        if query:
            sql += " AND (LOWER(title) LIKE ? OR LOWER(content) LIKE ? OR LOWER(tags) LIKE ?)"
            q = f"%{query.lower()}%"
            params.extend([q, q, q])
        sql += " ORDER BY updated_at DESC"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [self._row_to_memory(r) for r in rows]

    def create_memory(
        self, user_id: str, category: str, title: str, content: str, tags: list[str] | None = None
    ) -> dict[str, Any]:
        mid = _uid()
        now = _now()
        tags_list = tags or []
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO memories (id, user_id, category, title, content, tags, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (mid, user_id, category, title, content, json.dumps(tags_list), now, now),
            )
            self._conn.commit()
        return {
            "id": mid,
            "category": category,
            "title": title,
            "content": content,
            "tags": tags_list,
            "created_at": now,
            "updated_at": now,
        }

    def update_memory(self, user_id: str, memory_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        fields = []
        values: list[Any] = []
        for k in ("category", "title", "content"):
            if k in updates and updates[k] is not None:
                fields.append(f"{k} = ?")
                values.append(str(updates[k]))
        if "tags" in updates and updates["tags"] is not None:
            fields.append("tags = ?")
            values.append(json.dumps(updates["tags"]))
        if not fields:
            with self._lock:
                row = self._conn.execute(
                    "SELECT * FROM memories WHERE id = ? AND user_id = ?", (memory_id, user_id)
                ).fetchone()
                return self._row_to_memory(row) if row else None
        fields.append("updated_at = ?")
        values.append(_now())
        values.extend([memory_id, user_id])
        with self._lock:
            self._conn.execute(
                f"UPDATE memories SET {', '.join(fields)} WHERE id = ? AND user_id = ?", values
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM memories WHERE id = ? AND user_id = ?", (memory_id, user_id)
            ).fetchone()
            return self._row_to_memory(row) if row else None

    def delete_memory(self, user_id: str, memory_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM memories WHERE id = ? AND user_id = ?", (memory_id, user_id)
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ---------- Reminders ----------
    def _row_to_reminder(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "notes": row["notes"],
            "due_at": row["due_at"],
            "priority": row["priority"],
            "completed": bool(row["completed"]),
            "notified": bool(row["notified"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_reminders(self, user_id: str, include_completed: bool = True) -> list[dict[str, Any]]:
        sql = "SELECT * FROM reminders WHERE user_id = ?"
        params: list[Any] = [user_id]
        if not include_completed:
            sql += " AND completed = 0"
        sql += " ORDER BY completed ASC, due_at ASC"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [self._row_to_reminder(r) for r in rows]

    def get_due_unnotified_reminders(self, now_iso: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM reminders WHERE completed = 0 AND notified = 0 AND due_at <= ?",
                (now_iso,),
            ).fetchall()
            items = []
            for r in rows:
                d = self._row_to_reminder(r)
                d["user_id"] = r["user_id"]
                items.append(d)
            return items

    def mark_reminder_notified(self, reminder_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE reminders SET notified = 1, updated_at = ? WHERE id = ?",
                (_now(), reminder_id),
            )
            self._conn.commit()

    def create_reminder(
        self, user_id: str, title: str, due_at: str, notes: str = "", priority: str = "normal"
    ) -> dict[str, Any]:
        rid = _uid()
        now = _now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO reminders (id, user_id, title, notes, due_at, priority, completed, notified, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                """,
                (rid, user_id, title, notes, due_at, priority, now, now),
            )
            self._conn.commit()
        return {
            "id": rid,
            "title": title,
            "notes": notes,
            "due_at": due_at,
            "priority": priority,
            "completed": False,
            "notified": False,
            "created_at": now,
            "updated_at": now,
        }

    def update_reminder(self, user_id: str, reminder_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        fields = []
        values: list[Any] = []
        for k in ("title", "notes", "due_at", "priority", "completed", "notified"):
            if k in updates and updates[k] is not None:
                fields.append(f"{k} = ?")
                v = updates[k]
                values.append(int(v) if isinstance(v, bool) else v)
        if fields:
            fields.append("updated_at = ?")
            values.append(_now())
            values.extend([reminder_id, user_id])
            with self._lock:
                self._conn.execute(
                    f"UPDATE reminders SET {', '.join(fields)} WHERE id = ? AND user_id = ?", values
                )
                self._conn.commit()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM reminders WHERE id = ? AND user_id = ?", (reminder_id, user_id)
            ).fetchone()
            return self._row_to_reminder(row) if row else None

    def delete_reminder(self, user_id: str, reminder_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM reminders WHERE id = ? AND user_id = ?", (reminder_id, user_id)
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ---------- Calendar Events ----------
    def list_events(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM calendar_events WHERE user_id = ? ORDER BY start_at ASC",
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def create_event(
        self,
        user_id: str,
        title: str,
        start_at: str,
        end_at: str,
        description: str = "",
        location: str = "",
    ) -> dict[str, Any]:
        eid = _uid()
        now = _now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO calendar_events (id, user_id, title, description, location, start_at, end_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (eid, user_id, title, description, location, start_at, end_at, now, now),
            )
            self._conn.commit()
        return {
            "id": eid,
            "title": title,
            "description": description,
            "location": location,
            "start_at": start_at,
            "end_at": end_at,
            "created_at": now,
            "updated_at": now,
        }

    def delete_event(self, user_id: str, event_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM calendar_events WHERE id = ? AND user_id = ?", (event_id, user_id)
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ---------- Projects ----------
    def list_projects(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM projects WHERE user_id = ? ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def create_project(
        self,
        user_id: str,
        name: str,
        description: str = "",
        status: str = "active",
        progress: int = 0,
        next_step: str = "",
    ) -> dict[str, Any]:
        pid = _uid()
        now = _now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO projects (id, user_id, name, description, status, progress, next_step, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (pid, user_id, name, description, status, progress, next_step, now, now),
            )
            self._conn.commit()
        return {
            "id": pid,
            "name": name,
            "description": description,
            "status": status,
            "progress": progress,
            "next_step": next_step,
            "created_at": now,
            "updated_at": now,
        }

    def update_project(self, user_id: str, project_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        fields = []
        values: list[Any] = []
        for k in ("name", "description", "status", "progress", "next_step"):
            if k in updates and updates[k] is not None:
                fields.append(f"{k} = ?")
                values.append(updates[k])
        if fields:
            fields.append("updated_at = ?")
            values.append(_now())
            values.extend([project_id, user_id])
            with self._lock:
                self._conn.execute(
                    f"UPDATE projects SET {', '.join(fields)} WHERE id = ? AND user_id = ?", values
                )
                self._conn.commit()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM projects WHERE id = ? AND user_id = ?", (project_id, user_id)
            ).fetchone()
            return dict(row) if row else None

    def delete_project(self, user_id: str, project_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM projects WHERE id = ? AND user_id = ?", (project_id, user_id)
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ---------- Activity Logs ----------
    def log_activity(
        self,
        user_id: str,
        event_type: str,
        summary: str,
        status: str = "info",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        aid = _uid()
        now = _now()
        meta = metadata or {}
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO activity_logs (id, user_id, event_type, summary, status, metadata, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (aid, user_id, event_type, summary, status, json.dumps(meta), now),
            )
            self._conn.commit()
        return {
            "id": aid,
            "event_type": event_type,
            "summary": summary,
            "status": status,
            "metadata": meta,
            "created_at": now,
        }

    def list_activity(self, user_id: str, limit: int = 40) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, event_type, summary, status, metadata, created_at
                FROM activity_logs
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
            out = []
            for r in rows:
                try:
                    meta = json.loads(r["metadata"] or "{}")
                except json.JSONDecodeError:
                    meta = {}
                out.append(
                    {
                        "id": r["id"],
                        "event_type": r["event_type"],
                        "summary": r["summary"],
                        "status": r["status"],
                        "metadata": meta,
                        "created_at": r["created_at"],
                    }
                )
            return out

    # ---------- Autonomous Agent Tasks ----------
    def _row_to_task(self, row: sqlite3.Row) -> dict[str, Any]:
        def _jl(val: str | None, fallback: Any) -> Any:
            try:
                return json.loads(val) if val else fallback
            except json.JSONDecodeError:
                return fallback

        return {
            "id": row["id"],
            "goal": row["goal"],
            "status": row["status"],
            "plan": _jl(row["plan_json"], []),
            "steps": _jl(row["steps_json"], []),
            "artifacts": _jl(row["artifacts_json"], []),
            "final_result": row["final_result"],
            "reflection": row["reflection"],
            "feedback": row["feedback"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def create_agent_task(self, user_id: str, goal: str) -> dict[str, Any]:
        tid = _uid()
        now = _now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO agent_tasks (id, user_id, goal, status, plan_json, steps_json, artifacts_json, final_result, reflection, created_at, updated_at)
                VALUES (?, ?, ?, 'queued', '[]', '[]', '[]', '', '', ?, ?)
                """,
                (tid, user_id, goal, now, now),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM agent_tasks WHERE id = ?", (tid,)).fetchone()
            return self._row_to_task(row)

    def get_agent_task(self, user_id: str, task_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM agent_tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
            ).fetchone()
            return self._row_to_task(row) if row else None

    def list_agent_tasks(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM agent_tasks WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
            return [self._row_to_task(r) for r in rows]

    def update_agent_task(self, user_id: str, task_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        fields: list[str] = []
        values: list[Any] = []
        mapping = {
            "status": ("status", False),
            "plan": ("plan_json", True),
            "steps": ("steps_json", True),
            "artifacts": ("artifacts_json", True),
            "final_result": ("final_result", False),
            "reflection": ("reflection", False),
            "feedback": ("feedback", False),
        }
        for key, (col, is_json) in mapping.items():
            if key in updates:
                fields.append(f"{col} = ?")
                values.append(json.dumps(updates[key]) if is_json else updates[key])
        if fields:
            fields.append("updated_at = ?")
            values.append(_now())
            values.extend([task_id, user_id])
            with self._lock:
                self._conn.execute(
                    f"UPDATE agent_tasks SET {', '.join(fields)} WHERE id = ? AND user_id = ?",
                    values,
                )
                self._conn.commit()
        return self.get_agent_task(user_id, task_id)

    def delete_agent_task(self, user_id: str, task_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM agent_tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ---------- Learned Lessons ----------
    def list_lessons(self, user_id: str, query: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        sql = "SELECT * FROM learned_lessons WHERE user_id = ?"
        params: list[Any] = [user_id]
        if query:
            sql += " AND (LOWER(topic) LIKE ? OR LOWER(lesson) LIKE ?)"
            q = f"%{query.lower()}%"
            params.extend([q, q])
        sql += " ORDER BY times_applied DESC, updated_at DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def create_lesson(
        self,
        user_id: str,
        topic: str,
        lesson: str,
        source: str = "reflection",
        confidence: float = 0.85,
    ) -> dict[str, Any]:
        lid = _uid()
        now = _now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO learned_lessons (id, user_id, topic, lesson, source, confidence, times_applied, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (lid, user_id, topic.strip()[:120], lesson.strip()[:2000], source, float(confidence), now, now),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM learned_lessons WHERE id = ?", (lid,)).fetchone()
            return dict(row)

    def increment_lesson_applied(self, lesson_ids: list[str]) -> None:
        if not lesson_ids:
            return
        now = _now()
        with self._lock:
            for lid in lesson_ids:
                self._conn.execute(
                    "UPDATE learned_lessons SET times_applied = times_applied + 1, updated_at = ? WHERE id = ?",
                    (now, lid),
                )
            self._conn.commit()

    def delete_lesson(self, user_id: str, lesson_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM learned_lessons WHERE id = ? AND user_id = ?", (lesson_id, user_id)
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ---------- Custom Skills ----------
    def _row_to_skill(self, row: sqlite3.Row) -> dict[str, Any]:
        try:
            params = json.loads(row["parameters_json"] or "{}")
        except json.JSONDecodeError:
            params = {}
        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "skill_type": row["skill_type"],
            "parameters": params,
            "code_or_prompt": row["code_or_prompt"],
            "test_status": row["test_status"],
            "test_output": row["test_output"],
            "times_used": int(row["times_used"]),
            "enabled": bool(row["enabled"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_skills(self, user_id: str, enabled_only: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM custom_skills WHERE user_id = ?"
        params: list[Any] = [user_id]
        if enabled_only:
            sql += " AND enabled = 1"
        sql += " ORDER BY updated_at DESC"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [self._row_to_skill(r) for r in rows]

    def get_skill_by_id(self, user_id: str, skill_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM custom_skills WHERE id = ? AND user_id = ?", (skill_id, user_id)
            ).fetchone()
            return self._row_to_skill(row) if row else None

    def get_skill_by_name(self, user_id: str, name: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM custom_skills WHERE LOWER(name) = LOWER(?) AND user_id = ?",
                (name.strip(), user_id),
            ).fetchone()
            return self._row_to_skill(row) if row else None

    def upsert_skill(
        self,
        user_id: str,
        name: str,
        description: str,
        skill_type: str,
        parameters: dict[str, Any],
        code_or_prompt: str,
        test_status: str = "untested",
        test_output: str = "",
        enabled: bool = True,
    ) -> dict[str, Any]:
        existing = self.get_skill_by_name(user_id, name)
        now = _now()
        with self._lock:
            if existing:
                self._conn.execute(
                    """
                    UPDATE custom_skills
                    SET description = ?, skill_type = ?, parameters_json = ?, code_or_prompt = ?,
                        test_status = ?, test_output = ?, enabled = ?, updated_at = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (
                        description,
                        skill_type,
                        json.dumps(parameters),
                        code_or_prompt,
                        test_status,
                        test_output,
                        int(enabled),
                        now,
                        existing["id"],
                        user_id,
                    ),
                )
                self._conn.commit()
                return self.get_skill_by_id(user_id, existing["id"])  # type: ignore[return-value]
            sid = _uid()
            self._conn.execute(
                """
                INSERT INTO custom_skills (
                    id, user_id, name, description, skill_type, parameters_json,
                    code_or_prompt, test_status, test_output, times_used, enabled, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    sid,
                    user_id,
                    name,
                    description,
                    skill_type,
                    json.dumps(parameters),
                    code_or_prompt,
                    test_status,
                    test_output,
                    int(enabled),
                    now,
                    now,
                ),
            )
            self._conn.commit()
            return self.get_skill_by_id(user_id, sid)  # type: ignore[return-value]

    def update_skill(self, user_id: str, skill_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        fields: list[str] = []
        values: list[Any] = []
        for k in ("description", "test_status", "test_output", "enabled"):
            if k in updates and updates[k] is not None:
                fields.append(f"{k} = ?")
                v = updates[k]
                values.append(int(v) if isinstance(v, bool) else v)
        if fields:
            fields.append("updated_at = ?")
            values.append(_now())
            values.extend([skill_id, user_id])
            with self._lock:
                self._conn.execute(
                    f"UPDATE custom_skills SET {', '.join(fields)} WHERE id = ? AND user_id = ?",
                    values,
                )
                self._conn.commit()
        return self.get_skill_by_id(user_id, skill_id)

    def increment_skill_used(self, skill_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE custom_skills SET times_used = times_used + 1, updated_at = ? WHERE id = ?",
                (_now(), skill_id),
            )
            self._conn.commit()

    def delete_skill(self, user_id: str, skill_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM custom_skills WHERE id = ? AND user_id = ?", (skill_id, user_id)
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ---------- Agent Directives ----------
    def list_directives(self, user_id: str, active_only: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM agent_directives WHERE user_id = ?"
        params: list[Any] = [user_id]
        if active_only:
            sql += " AND active = 1"
        sql += " ORDER BY updated_at DESC"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["active"] = bool(d["active"])
                out.append(d)
            return out

    def create_directive(self, user_id: str, title: str, directive: str, active: bool = True) -> dict[str, Any]:
        did = _uid()
        now = _now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO agent_directives (id, user_id, title, directive, active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (did, user_id, title.strip()[:160], directive.strip()[:2000], int(active), now, now),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM agent_directives WHERE id = ?", (did,)).fetchone()
            d = dict(row)
            d["active"] = bool(d["active"])
            return d

    def update_directive(self, user_id: str, directive_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        fields: list[str] = []
        values: list[Any] = []
        for k in ("title", "directive", "active"):
            if k in updates and updates[k] is not None:
                fields.append(f"{k} = ?")
                v = updates[k]
                values.append(int(v) if isinstance(v, bool) else v)
        if fields:
            fields.append("updated_at = ?")
            values.append(_now())
            values.extend([directive_id, user_id])
            with self._lock:
                self._conn.execute(
                    f"UPDATE agent_directives SET {', '.join(fields)} WHERE id = ? AND user_id = ?",
                    values,
                )
                self._conn.commit()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM agent_directives WHERE id = ? AND user_id = ?", (directive_id, user_id)
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["active"] = bool(d["active"])
            return d

    def delete_directive(self, user_id: str, directive_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM agent_directives WHERE id = ? AND user_id = ?", (directive_id, user_id)
            )
            self._conn.commit()
            return cur.rowcount > 0

    def get_evolution_stats(self, user_id: str) -> dict[str, Any]:
        with self._lock:
            missions_total = self._conn.execute(
                "SELECT COUNT(*) FROM agent_tasks WHERE user_id = ?", (user_id,)
            ).fetchone()[0]
            missions_completed = self._conn.execute(
                "SELECT COUNT(*) FROM agent_tasks WHERE user_id = ? AND status = 'completed'", (user_id,)
            ).fetchone()[0]
            missions_active = self._conn.execute(
                "SELECT COUNT(*) FROM agent_tasks WHERE user_id = ? AND status IN ('queued','planning','running','awaiting_confirmation')",
                (user_id,),
            ).fetchone()[0]
            fb_up = self._conn.execute(
                "SELECT COUNT(*) FROM agent_tasks WHERE user_id = ? AND feedback = 'up'", (user_id,)
            ).fetchone()[0]
            fb_down = self._conn.execute(
                "SELECT COUNT(*) FROM agent_tasks WHERE user_id = ? AND feedback = 'down'", (user_id,)
            ).fetchone()[0]
            lessons_count = self._conn.execute(
                "SELECT COUNT(*) FROM learned_lessons WHERE user_id = ?", (user_id,)
            ).fetchone()[0]
            skills_total = self._conn.execute(
                "SELECT COUNT(*) FROM custom_skills WHERE user_id = ?", (user_id,)
            ).fetchone()[0]
            skills_verified = self._conn.execute(
                "SELECT COUNT(*) FROM custom_skills WHERE user_id = ? AND test_status = 'verified' AND enabled = 1",
                (user_id,),
            ).fetchone()[0]
            directives_active = self._conn.execute(
                "SELECT COUNT(*) FROM agent_directives WHERE user_id = ? AND active = 1", (user_id,)
            ).fetchone()[0]

            xp = (missions_completed * 25) + (lessons_count * 15) + (skills_verified * 40) + (directives_active * 10)
            level = max(1, 1 + xp // 100)
            approval_rate = round((fb_up / (fb_up + fb_down)) * 100.0, 1) if (fb_up + fb_down) > 0 else 100.0
            return {
                "level": level,
                "xp": xp,
                "next_level_xp": level * 100,
                "missions_total": missions_total,
                "missions_completed": missions_completed,
                "missions_active": missions_active,
                "lessons_count": lessons_count,
                "skills_total": skills_total,
                "skills_verified": skills_verified,
                "directives_active": directives_active,
                "approval_rate": approval_rate,
            }

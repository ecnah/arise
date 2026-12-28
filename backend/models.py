from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AIState(str, Enum):
    STANDBY = "STANDBY"
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    SPEAKING = "SPEAKING"


class PendingConfirmation(BaseModel):
    id: str
    action_type: Literal["delete_file", "run_command", "send_email", "system_power"]
    risk_level: Literal["medium", "high", "critical"] = "high"
    title: str
    description: str
    payload: dict[str, Any] = Field(default_factory=dict)
    status: Literal["pending", "approved", "denied", "executed", "failed", "expired"] = "pending"
    created_at: str = Field(default_factory=utc_now_iso)


class ConfirmationDecision(BaseModel):
    approved: bool


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=12000)
    conversation_id: str | None = None
    source: Literal["voice", "text", "wake", "quick_action"] = "text"
    user_id: str | None = None


class MessageItem(BaseModel):
    id: str
    conversation_id: str
    role: Literal["user", "assistant", "system"]
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class ChatResponse(BaseModel):
    conversation_id: str
    user_message: MessageItem
    assistant_message: MessageItem
    ai_state: AIState = AIState.SPEAKING
    should_sleep: bool = False
    engine: Literal["gemini", "openai", "hybrid_local", "protocol"] = "hybrid_local"
    tools_used: list[str] = Field(default_factory=list)
    pending_confirmation: PendingConfirmation | None = None
    generated_report: dict[str, Any] | None = None
    latency_ms: int = 0


class MemoryCategory(str, Enum):
    name = "name"
    preference = "preference"
    project = "project"
    note = "note"
    instruction = "instruction"
    fact = "fact"


class MemoryCreate(BaseModel):
    category: MemoryCategory = MemoryCategory.note
    title: str = Field(..., min_length=1, max_length=160)
    content: str = Field(..., min_length=1, max_length=4000)
    tags: list[str] = Field(default_factory=list)


class MemoryUpdate(BaseModel):
    category: MemoryCategory | None = None
    title: str | None = Field(default=None, min_length=1, max_length=160)
    content: str | None = Field(default=None, min_length=1, max_length=4000)
    tags: list[str] | None = None


class MemoryItem(BaseModel):
    id: str
    category: str
    title: str
    content: str
    tags: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class ReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    notes: str = ""
    due_at: str
    priority: Literal["low", "normal", "high", "critical"] = "normal"


class ReminderUpdate(BaseModel):
    title: str | None = None
    notes: str | None = None
    due_at: str | None = None
    priority: Literal["low", "normal", "high", "critical"] | None = None
    completed: bool | None = None


class CalendarEventCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    location: str = ""
    start_at: str
    end_at: str


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: str = ""
    status: Literal["planning", "active", "paused", "completed"] = "active"
    progress: int = Field(default=0, ge=0, le=100)
    next_step: str = ""


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    status: Literal["planning", "active", "paused", "completed"] | None = None
    progress: int | None = Field(default=None, ge=0, le=100)
    next_step: str | None = None


class PreferencesUpdate(BaseModel):
    preferred_name: str | None = None
    voice_gender: Literal["male", "female"] | None = None
    speech_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    speech_volume: float | None = Field(default=None, ge=0.0, le=1.0)
    wake_word: str | None = None
    continuous_mode: bool | None = None
    device_control_enabled: bool | None = None
    memory_enabled: bool | None = None
    barge_in_enabled: bool | None = None


class ReportRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    topic: str = Field(..., min_length=1, max_length=4000)
    audience: str = "Executive / Personal Brief"
    include_action_items: bool = True


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4096)
    voice_gender: Literal["male", "female"] = "male"
    speed: float = Field(default=1.0, ge=0.5, le=2.0)


class ActivityLogItem(BaseModel):
    id: str
    event_type: str
    summary: str
    status: Literal["info", "success", "warning", "error", "pending"] = "info"
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


# ==========================================
# Autonomous Agent, Self-Learning & Skill Forge
# ==========================================
class AgentTaskCreate(BaseModel):
    goal: str = Field(..., min_length=3, max_length=4000)
    auto_reflect: bool = True
    user_id: str | None = None


class FeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    target_text: str = ""
    correction: str = ""
    topic: str = "general"


class LessonCreate(BaseModel):
    topic: str = Field(..., min_length=1, max_length=120)
    lesson: str = Field(..., min_length=3, max_length=2000)
    source: Literal["feedback", "reflection", "user_taught", "self_audit"] = "user_taught"
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)


class SkillForgeRequest(BaseModel):
    description: str = Field(..., min_length=5, max_length=2000)
    skill_type: Literal["python", "workflow"] = "python"
    preferred_name: str | None = None


class SkillToggleUpdate(BaseModel):
    enabled: bool | None = None
    description: str | None = None


class SkillRunRequest(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)


class DirectiveCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    directive: str = Field(..., min_length=5, max_length=2000)
    active: bool = True


class DirectiveUpdate(BaseModel):
    title: str | None = None
    directive: str | None = None
    active: bool | None = None


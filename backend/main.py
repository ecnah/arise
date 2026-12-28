from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from backend.config import settings
from backend.db.store import UnifiedStore
from backend.models import (
    AIState,
    AgentTaskCreate,
    CalendarEventCreate,
    ChatRequest,
    ChatResponse,
    ConfirmationDecision,
    DirectiveCreate,
    DirectiveUpdate,
    FeedbackRequest,
    LessonCreate,
    MemoryCreate,
    MemoryUpdate,
    MessageItem,
    PreferencesUpdate,
    ProjectCreate,
    ProjectUpdate,
    ReminderCreate,
    ReminderUpdate,
    ReportRequest,
    SkillForgeRequest,
    SkillRunRequest,
    SkillToggleUpdate,
    SpeakRequest,
)
from backend.services.agent_runner import AgentRunner
from backend.services.agent_tools import list_workspace_files, resolve_workspace_file
from backend.services.ai_engine import AriseAIEngine
from backend.services.auth import verify_supabase_token
from backend.services.computer_control import computer_control
from backend.services.documents import generate_report, resolve_report_path, summarize_document
from backend.services.scheduler import ReminderScheduler
from backend.services.self_dev import (
    execute_custom_skill,
    forge_skill,
    record_feedback,
    run_self_improvement_audit,
    test_python_skill,
)
from backend.services.telemetry import get_system_stats
from backend.services.voice import get_wake_word_config, synthesize_speech, transcribe_audio


class ConnectionManager:
    def __init__(self) -> None:
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        for ws in self.active:
            try:
                await ws.send_text(json.dumps(payload))
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)


store = UnifiedStore()
ai_engine = AriseAIEngine(store)
ws_manager = ConnectionManager()
agent_runner = AgentRunner(store, ai_engine, ws_manager.broadcast)
scheduler = ReminderScheduler(store, ws_manager.broadcast)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await store.initialize()
    scheduler.start()
    yield
    await scheduler.stop()


app = FastAPI(
    title="ARISE AI Backend",
    description="Full-stack futuristic personal voice assistant backend API & WebSocket engine.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def attach_verified_supabase_user(request: Request, call_next):
    auth_header = request.headers.get("authorization")
    request.state.supabase_user_id = await verify_supabase_token(auth_header) if auth_header else None
    return await call_next(request)


# ==========================================
# Health & System Telemetry
# ==========================================
@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "online",
        "system": "ARISE AI",
        "engine_mode": settings.active_engine_mode,
        "db_mode": store.backend_mode,
        "gemini_enabled": settings.gemini_enabled,
        "gemini_model": settings.gemini_model,
        "openai_enabled": settings.openai_enabled,
        "supabase_enabled": store.supabase_schema_ready,
        "supabase_connected": store.supabase_connected,
        "supabase_schema_ready": store.supabase_schema_ready,
        "supabase_url": settings.supabase_url,
        "supabase_jwks_configured": bool(settings.effective_supabase_jwks_url),
        "wake_word_config": get_wake_word_config(),
    }


@app.get("/api/system/stats")
async def system_stats() -> dict[str, Any]:
    return get_system_stats(settings.active_engine_mode, store.backend_mode, active_ws=len(ws_manager.active))


# ==========================================
# Core Chat Execution
# ==========================================
async def _handle_chat(req: ChatRequest) -> ChatResponse:
    conv_id = await store.get_or_create_conversation(req.conversation_id, req.user_id)
    user_msg = await store.add_message(
        conv_id,
        "user",
        req.message,
        metadata={"source": req.source},
        user_id=req.user_id,
    )

    result = await ai_engine.process(
        user_text=req.message,
        conversation_id=conv_id,
        source=req.source,
        user_id=req.user_id,
    )

    assistant_meta: dict[str, Any] = {
        "engine": result["engine"],
        "tools_used": result["tools_used"],
        "latency_ms": result["latency_ms"],
        "should_sleep": result["should_sleep"],
    }
    if result.get("pending_confirmation"):
        assistant_meta["pending_confirmation"] = result["pending_confirmation"].model_dump()
    if result.get("generated_report"):
        assistant_meta["generated_report"] = result["generated_report"]

    assistant_msg = await store.add_message(
        conv_id,
        "assistant",
        result["reply"],
        metadata=assistant_meta,
        user_id=req.user_id,
    )

    await store.log_activity(
        event_type="command_processed" if not result["pending_confirmation"] else "confirmation_requested",
        summary=f"[{req.source.upper()}] {req.message[:80]}",
        status="pending" if result["pending_confirmation"] else "success",
        metadata={"tools": result["tools_used"], "engine": result["engine"], "latency_ms": result["latency_ms"]},
        user_id=req.user_id,
    )

    return ChatResponse(
        conversation_id=conv_id,
        user_message=MessageItem(**user_msg),
        assistant_message=MessageItem(**assistant_msg),
        ai_state=result["ai_state"],
        should_sleep=result["should_sleep"],
        engine=result["engine"],
        tools_used=result["tools_used"],
        pending_confirmation=result.get("pending_confirmation"),
        generated_report=result.get("generated_report"),
        latency_ms=result["latency_ms"],
    )


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    return await _handle_chat(req)


# ==========================================
# Conversations & History
# ==========================================
@app.get("/api/conversations")
async def list_conversations(user_id: str | None = None) -> list[dict[str, Any]]:
    return await store.list_conversations(user_id)


@app.post("/api/conversations")
async def create_conversation(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    title = (payload or {}).get("title") or "New Session"
    uid = (payload or {}).get("user_id")
    return await store.create_conversation(title, uid)


@app.get("/api/conversations/{conversation_id}/messages")
async def get_conversation_messages(
    conversation_id: str, limit: int = Query(default=100, ge=1, le=500), user_id: str | None = None
) -> list[dict[str, Any]]:
    return await store.get_messages(conversation_id, limit=limit, user_id=user_id)


@app.delete("/api/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, user_id: str | None = None) -> dict[str, bool]:
    return {"deleted": await store.delete_conversation(conversation_id, user_id)}


# ==========================================
# Memory Vault CRUD
# ==========================================
@app.get("/api/memories")
async def list_memories(
    category: str | None = None, q: str | None = None, user_id: str | None = None
) -> list[dict[str, Any]]:
    return await store.list_memories(category=category, query=q, user_id=user_id)


@app.post("/api/memories")
async def create_memory(item: MemoryCreate, user_id: str | None = None) -> dict[str, Any]:
    mem = await store.create_memory(item.category.value, item.title, item.content, item.tags, user_id)
    if item.category.value == "name":
        await store.update_preferences({"preferred_name": item.content}, user_id)
    await store.log_activity("memory_created", f"Saved memory: {item.title}", status="info", user_id=user_id)
    return mem


@app.put("/api/memories/{memory_id}")
async def update_memory(memory_id: str, item: MemoryUpdate, user_id: str | None = None) -> dict[str, Any]:
    updates = item.model_dump(exclude_none=True)
    if "category" in updates and hasattr(updates["category"], "value"):
        updates["category"] = updates["category"].value
    updated = await store.update_memory(memory_id, updates, user_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Memory not found")
    return updated


@app.delete("/api/memories/{memory_id}")
async def delete_memory(memory_id: str, user_id: str | None = None) -> dict[str, bool]:
    ok = await store.delete_memory(memory_id, user_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"deleted": True}


# ==========================================
# Reminders, Calendar & Projects
# ==========================================
@app.get("/api/reminders")
async def list_reminders(include_completed: bool = True, user_id: str | None = None) -> list[dict[str, Any]]:
    return await store.list_reminders(include_completed, user_id)


@app.post("/api/reminders")
async def create_reminder(item: ReminderCreate, user_id: str | None = None) -> dict[str, Any]:
    rem = await store.create_reminder(item.title, item.due_at, item.notes, item.priority, user_id)
    await store.log_activity("reminder_created", f"Reminder set: {item.title}", status="info", user_id=user_id)
    return rem


@app.put("/api/reminders/{reminder_id}")
async def update_reminder(reminder_id: str, item: ReminderUpdate, user_id: str | None = None) -> dict[str, Any]:
    updated = await store.update_reminder(reminder_id, item.model_dump(exclude_none=True), user_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return updated


@app.delete("/api/reminders/{reminder_id}")
async def delete_reminder(reminder_id: str, user_id: str | None = None) -> dict[str, bool]:
    return {"deleted": await store.delete_reminder(reminder_id, user_id)}


@app.get("/api/calendar")
async def list_events(user_id: str | None = None) -> list[dict[str, Any]]:
    return await store.list_events(user_id)


@app.post("/api/calendar")
async def create_event(item: CalendarEventCreate, user_id: str | None = None) -> dict[str, Any]:
    return await store.create_event(item.title, item.start_at, item.end_at, item.description, item.location, user_id)


@app.delete("/api/calendar/{event_id}")
async def delete_event(event_id: str, user_id: str | None = None) -> dict[str, bool]:
    return {"deleted": await store.delete_event(event_id, user_id)}


@app.get("/api/projects")
async def list_projects(user_id: str | None = None) -> list[dict[str, Any]]:
    return await store.list_projects(user_id)


@app.post("/api/projects")
async def create_project(item: ProjectCreate, user_id: str | None = None) -> dict[str, Any]:
    return await store.create_project(item.name, item.description, item.status, item.progress, item.next_step, user_id)


@app.put("/api/projects/{project_id}")
async def update_project(project_id: str, item: ProjectUpdate, user_id: str | None = None) -> dict[str, Any]:
    updated = await store.update_project(project_id, item.model_dump(exclude_none=True), user_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Project not found")
    return updated


@app.delete("/api/projects/{project_id}")
async def delete_project(project_id: str, user_id: str | None = None) -> dict[str, bool]:
    return {"deleted": await store.delete_project(project_id, user_id)}


# ==========================================
# Preferences & Activity Monitor
# ==========================================
@app.get("/api/preferences")
async def get_preferences(user_id: str | None = None) -> dict[str, Any]:
    return await store.get_preferences(user_id)


@app.put("/api/preferences")
async def update_preferences(item: PreferencesUpdate, user_id: str | None = None) -> dict[str, Any]:
    return await store.update_preferences(item.model_dump(exclude_none=True), user_id)


@app.get("/api/activity")
async def list_activity(limit: int = Query(default=40, ge=1, le=200), user_id: str | None = None) -> list[dict[str, Any]]:
    return await store.list_activity(limit, user_id)


# ==========================================
# Computer Control Confirmation Gate
# ==========================================
@app.get("/api/confirmations")
async def list_confirmations() -> list[dict[str, Any]]:
    return [c.model_dump() for c in computer_control.list_pending()]


@app.post("/api/confirmations/{confirmation_id}")
async def resolve_confirmation(confirmation_id: str, decision: ConfirmationDecision) -> dict[str, Any]:
    res = computer_control.resolve_confirmation(confirmation_id, decision.approved)
    if not res.get("found"):
        raise HTTPException(status_code=404, detail=res.get("message", "Not found"))
    await store.log_activity(
        event_type="confirmation_resolved",
        summary=res.get("message", ""),
        status="success" if res.get("ok") or not decision.approved else "error",
        metadata={"confirmation_id": confirmation_id, "approved": decision.approved},
    )
    return res


# ==========================================
# Documents & Reports
# ==========================================
@app.post("/api/documents/summarize")
async def api_summarize_document(file: UploadFile = File(...)) -> dict[str, Any]:
    content = await file.read()
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds 15 MB limit.")
    result = await summarize_document(file.filename or "document.txt", content)
    await store.log_activity(
        "document_summarized",
        f"Summarized document: {result['filename']} ({result['word_count']} words)",
        status="success",
    )
    return result


@app.post("/api/reports/generate")
async def api_generate_report(req: ReportRequest) -> dict[str, Any]:
    report = await generate_report(req.title, req.topic, req.audience, req.include_action_items)
    await store.log_activity(
        "report_generated",
        f"Generated PDF report: {report['title']}",
        status="success",
        metadata={"filename": report["filename"]},
    )
    return report


@app.get("/api/reports/{filename}")
async def api_download_report(filename: str):
    path = resolve_report_path(filename)
    if not path:
        raise HTTPException(status_code=404, detail="Report not found")
    return FileResponse(str(path), media_type="application/pdf", filename=path.name)


# ==========================================
# Voice Proxy (OpenAI Whisper & TTS + Fallback)
# ==========================================
@app.get("/api/voice/config")
async def voice_config(user_id: str | None = None) -> dict[str, Any]:
    prefs = await store.get_preferences(user_id)
    return get_wake_word_config(prefs.get("wake_word", "arise"))


@app.post("/api/voice/transcribe")
async def api_transcribe(file: UploadFile = File(...)):
    data = await file.read()
    res = await transcribe_audio(data, file.filename or "speech.webm", file.content_type)
    if not res.get("available"):
        return JSONResponse(status_code=503, content=res)
    return res


@app.post("/api/voice/speak")
async def api_speak(req: SpeakRequest):
    audio = await synthesize_speech(req.text, req.voice_gender, req.speed)
    if audio is None:
        return JSONResponse(
            status_code=503,
            content={"available": False, "fallback": "browser_speech_synthesis"},
        )
    return Response(content=audio, media_type="audio/mpeg")


# ==========================================
# Autonomous Agent Missions & Workspace Artifacts
# ==========================================
@app.post("/api/agent/tasks")
async def create_agent_task(req: AgentTaskCreate) -> dict[str, Any]:
    task = await store.create_agent_task(req.goal, req.user_id)
    await store.log_activity(
        "agent_mission_started",
        f"Assigned mission: {req.goal[:70]}",
        status="info",
        metadata={"task_id": task["id"]},
        user_id=req.user_id,
    )
    agent_runner.start_mission(task["id"], req.goal, req.user_id, auto_reflect=req.auto_reflect)
    return task


@app.get("/api/agent/tasks")
async def list_agent_tasks(limit: int = Query(default=30, ge=1, le=100), user_id: str | None = None) -> list[dict[str, Any]]:
    return await store.list_agent_tasks(limit=limit, user_id=user_id)


@app.get("/api/agent/tasks/{task_id}")
async def get_agent_task(task_id: str, user_id: str | None = None) -> dict[str, Any]:
    task = await store.get_agent_task(task_id, user_id=user_id)
    if not task:
        raise HTTPException(status_code=404, detail="Agent task not found")
    return task


@app.post("/api/agent/tasks/{task_id}/cancel")
async def cancel_agent_task(task_id: str, user_id: str | None = None) -> dict[str, Any]:
    updated = await agent_runner.cancel_mission(task_id, user_id=user_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Agent task not found")
    return updated


@app.post("/api/agent/tasks/{task_id}/feedback")
async def submit_agent_task_feedback(task_id: str, fb: FeedbackRequest, user_id: str | None = None) -> dict[str, Any]:
    task = await store.update_agent_task(task_id, {"feedback": fb.rating}, user_id=user_id)
    if not task:
        raise HTTPException(status_code=404, detail="Agent task not found")
    lesson = await record_feedback(
        store,
        target_text=fb.target_text or task["final_result"] or task["goal"],
        rating=fb.rating,
        correction=fb.correction,
        topic=fb.topic or task["goal"][:40],
        user_id=user_id,
    )
    return {"task": task, "lesson": lesson}


@app.delete("/api/agent/tasks/{task_id}")
async def delete_agent_task(task_id: str, user_id: str | None = None) -> dict[str, bool]:
    return {"deleted": await store.delete_agent_task(task_id, user_id=user_id)}


@app.get("/api/workspace/files")
async def api_list_workspace_files() -> dict[str, Any]:
    return list_workspace_files()


@app.get("/api/workspace/files/{filename:path}")
async def api_download_workspace_file(filename: str):
    path = resolve_workspace_file(filename)
    if not path:
        raise HTTPException(status_code=404, detail="Workspace file not found")
    return FileResponse(str(path), filename=path.name)


# ==========================================
# Self-Learning, Custom Skills, Directives & Evolution Audit
# ==========================================
@app.get("/api/learning/stats")
async def api_evolution_stats(user_id: str | None = None) -> dict[str, Any]:
    return await store.get_evolution_stats(user_id=user_id)


@app.get("/api/learning/lessons")
async def api_list_lessons(q: str | None = None, user_id: str | None = None) -> list[dict[str, Any]]:
    return await store.list_lessons(query=q, user_id=user_id)


@app.post("/api/learning/lessons")
async def api_create_lesson(item: LessonCreate, user_id: str | None = None) -> dict[str, Any]:
    lesson = await store.create_lesson(item.topic, item.lesson, item.source, item.confidence, user_id=user_id)
    await store.log_activity("lesson_learned", f"Taught lesson: {item.topic}", status="success", user_id=user_id)
    return lesson


@app.delete("/api/learning/lessons/{lesson_id}")
async def api_delete_lesson(lesson_id: str, user_id: str | None = None) -> dict[str, bool]:
    return {"deleted": await store.delete_lesson(lesson_id, user_id=user_id)}


@app.post("/api/learning/feedback")
async def api_chat_feedback(fb: FeedbackRequest, user_id: str | None = None) -> dict[str, Any]:
    return await record_feedback(
        store,
        target_text=fb.target_text,
        rating=fb.rating,
        correction=fb.correction,
        topic=fb.topic,
        user_id=user_id,
    )


@app.get("/api/skills")
async def api_list_skills(user_id: str | None = None) -> list[dict[str, Any]]:
    return await store.list_skills(user_id=user_id)


@app.post("/api/skills/forge")
async def api_forge_skill(req: SkillForgeRequest, user_id: str | None = None) -> dict[str, Any]:
    return await forge_skill(store, req.description, req.skill_type, req.preferred_name, user_id=user_id)


@app.post("/api/skills/{skill_id}/test")
async def api_test_skill(skill_id: str, req: SkillRunRequest, user_id: str | None = None) -> dict[str, Any]:
    skill = await store.get_skill_by_id(skill_id, user_id=user_id)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    if skill["skill_type"] == "python":
        res = test_python_skill(skill["code_or_prompt"], req.params)
        await store.update_skill(skill_id, {"test_status": res["status"], "test_output": res["output"]}, user_id=user_id)
        return res
    return {"ok": True, "status": "verified", "output": "Workflow skill verified."}


@app.post("/api/skills/{skill_id}/run")
async def api_run_skill(skill_id: str, req: SkillRunRequest, user_id: str | None = None) -> dict[str, Any]:
    skill = await store.get_skill_by_id(skill_id, user_id=user_id)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    return await execute_custom_skill(store, skill["name"], req.params, user_id=user_id)


@app.patch("/api/skills/{skill_id}")
async def api_update_skill(skill_id: str, req: SkillToggleUpdate, user_id: str | None = None) -> dict[str, Any]:
    updated = await store.update_skill(skill_id, req.model_dump(exclude_none=True), user_id=user_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Skill not found")
    return updated


@app.delete("/api/skills/{skill_id}")
async def api_delete_skill(skill_id: str, user_id: str | None = None) -> dict[str, bool]:
    return {"deleted": await store.delete_skill(skill_id, user_id=user_id)}


@app.get("/api/directives")
async def api_list_directives(user_id: str | None = None) -> list[dict[str, Any]]:
    return await store.list_directives(user_id=user_id)


@app.post("/api/directives")
async def api_create_directive(item: DirectiveCreate, user_id: str | None = None) -> dict[str, Any]:
    d = await store.create_directive(item.title, item.directive, item.active, user_id=user_id)
    await store.log_activity("directive_added", f"New directive: {item.title}", status="info", user_id=user_id)
    return d


@app.patch("/api/directives/{directive_id}")
async def api_update_directive(directive_id: str, item: DirectiveUpdate, user_id: str | None = None) -> dict[str, Any]:
    updated = await store.update_directive(directive_id, item.model_dump(exclude_none=True), user_id=user_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Directive not found")
    return updated


@app.delete("/api/directives/{directive_id}")
async def api_delete_directive(directive_id: str, user_id: str | None = None) -> dict[str, bool]:
    return {"deleted": await store.delete_directive(directive_id, user_id=user_id)}


@app.post("/api/evolution/audit")
async def api_evolution_audit(user_id: str | None = None) -> dict[str, Any]:
    return await run_self_improvement_audit(store, user_id=user_id)


# ==========================================
# Real-time WebSocket Channel
# ==========================================
@app.websocket("/ws/assistant")
async def websocket_assistant(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        await ws.send_text(
            json.dumps(
                {
                    "type": "connected",
                    "state": AIState.STANDBY.value,
                    "engine_mode": settings.active_engine_mode,
                    "db_mode": store.backend_mode,
                }
            )
        )
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await ws.send_text(json.dumps({"type": "error", "message": "Invalid JSON payload."}))
                continue

            mtype = msg.get("type")
            if mtype == "ping":
                await ws.send_text(json.dumps({"type": "pong"}))
            elif mtype == "chat":
                await ws.send_text(json.dumps({"type": "state", "state": AIState.THINKING.value}))
                req = ChatRequest(
                    message=str(msg.get("message", "")),
                    conversation_id=msg.get("conversation_id"),
                    source=msg.get("source", "voice"),
                    user_id=msg.get("user_id"),
                )
                resp = await _handle_chat(req)
                await ws.send_text(json.dumps({"type": "chat_response", "payload": resp.model_dump()}))
            elif mtype == "confirm_action":
                cid = str(msg.get("confirmation_id", ""))
                approved = bool(msg.get("approved", False))
                res = computer_control.resolve_confirmation(cid, approved)
                await ws.send_text(json.dumps({"type": "confirmation_result", "payload": res}))
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
    except Exception:
        ws_manager.disconnect(ws)

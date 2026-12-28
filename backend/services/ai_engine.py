from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from backend.config import settings
from backend.db.store import UnifiedStore
from backend.models import AIState, PendingConfirmation
from backend.services.agent_tools import (
    fetch_webpage,
    list_workspace_files,
    read_workspace_file,
    run_python_sandbox,
    write_workspace_file,
)
from backend.services.computer_control import computer_control
from backend.services.documents import generate_report
from backend.services.self_dev import (
    build_learning_context,
    execute_custom_skill,
    forge_skill,
)
from backend.services.tools import (
    build_daily_schedule,
    calculate,
    draft_email,
    get_news,
    get_weather,
    translate_text,
    web_search,
)


ACTIVATION_REPLY = "At your service. What can I do for you?"
SLEEP_REPLY = "Going into standby mode. Call me whenever you need me."
IDENTITY_REPLY = "I am ARISE, your personal intelligent assistant. I am here to make your life easier."
HELP_REPLY = "Certainly. Tell me what you need, and I'll help you get it done."


_OPENAI_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the internet for up-to-date information or research topics.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get live weather conditions for a city.",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_news",
            "description": "Fetch latest world or technology news headlines.",
            "parameters": {
                "type": "object",
                "properties": {"category": {"type": "string", "enum": ["world", "tech"]}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "Evaluate a mathematical expression or percentage.",
            "parameters": {
                "type": "object",
                "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "translate_text",
            "description": "Translate text into another language.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "target_language": {"type": "string"},
                },
                "required": ["text", "target_language"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_memory",
            "description": "Save a fact, preference, user name, project detail, note, or instruction to persistent memory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "enum": ["name", "preference", "project", "note", "instruction", "fact"]},
                    "title": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["category", "title", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_memories",
            "description": "Retrieve saved user memories matching a query.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_reminder",
            "description": "Create a reminder with a title and due ISO timestamp (or relative minutes).",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "due_at_iso": {"type": "string"},
                    "priority": {"type": "string", "enum": ["low", "normal", "high", "critical"]},
                },
                "required": ["title", "due_at_iso"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_daily_schedule",
            "description": "Get today's calendar events, pending reminders, and active projects.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_calendar_event",
            "description": "Create a calendar event.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "start_at_iso": {"type": "string"},
                    "end_at_iso": {"type": "string"},
                    "location": {"type": "string"},
                },
                "required": ["title", "start_at_iso", "end_at_iso"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_project",
            "description": "Create a personal project to track.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "next_step": {"type": "string"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "draft_email",
            "description": "Draft a professional email.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string"},
                    "subject": {"type": "string"},
                    "key_points": {"type": "string"},
                },
                "required": ["to", "subject", "key_points"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_report",
            "description": "Generate a polished Markdown + downloadable PDF report.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "topic": {"type": "string"},
                },
                "required": ["title", "topic"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_website",
            "description": "Open a website URL in the user's browser.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_application",
            "description": "Open an allowlisted desktop application (notepad, calculator, chrome, edge, vscode, explorer, terminal, settings, paint, taskmgr).",
            "parameters": {
                "type": "object",
                "properties": {"app_name": {"type": "string"}},
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_folder",
            "description": "Open a folder such as desktop, downloads, documents, pictures, or workspace.",
            "parameters": {
                "type": "object",
                "properties": {"folder_name": {"type": "string"}},
                "required": ["folder_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files inside a folder.",
            "parameters": {
                "type": "object",
                "properties": {"folder_name": {"type": "string"}},
                "required": ["folder_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "request_sensitive_action",
            "description": "Queue a sensitive action (delete_file, run_command, send_email, system_power) for explicit user confirmation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action_type": {"type": "string", "enum": ["delete_file", "run_command", "send_email", "system_power"]},
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "payload": {"type": "object"},
                },
                "required": ["action_type", "title", "description", "payload"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_webpage",
            "description": "Fetch and extract readable text from a URL for research and summarization.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_workspace_file",
            "description": "Write or update a file (code, markdown, json, csv, html, notes) in the ARISE agent workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["filename", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_workspace_file",
            "description": "Read a file stored inside the ARISE agent workspace.",
            "parameters": {
                "type": "object",
                "properties": {"filename": {"type": "string"}},
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_workspace_files",
            "description": "List all files currently in the ARISE agent workspace.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python_sandbox",
            "description": "Run safe, AST-validated Python code inside the sandboxed workspace for calculations, data processing, or testing scripts.",
            "parameters": {
                "type": "object",
                "properties": {"code": {"type": "string"}},
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "forge_new_skill",
            "description": "Self-development: write, AST-validate, test, and register a brand new reusable Python or workflow skill.",
            "parameters": {
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "skill_type": {"type": "string", "enum": ["python", "workflow"]},
                    "preferred_name": {"type": "string"},
                },
                "required": ["description"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_custom_skill",
            "description": "Execute one of ARISE's self-developed custom skills by name. Pass parameters as a JSON string.",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {"type": "string"},
                    "params_json": {"type": "string", "description": "JSON object string of arguments for the skill."},
                },
                "required": ["skill_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "learn_lesson",
            "description": "Persist a reusable lesson, preference pattern, or user-taught rule to ARISE's self-learning memory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string"},
                    "lesson": {"type": "string"},
                },
                "required": ["topic", "lesson"],
            },
        },
    },
]


def _to_gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    type_map = {
        "object": "OBJECT",
        "string": "STRING",
        "integer": "INTEGER",
        "number": "NUMBER",
        "boolean": "BOOLEAN",
        "array": "ARRAY",
    }
    out: dict[str, Any] = {}
    if "type" in schema:
        raw_t = str(schema["type"]).lower()
        out["type"] = type_map.get(raw_t, raw_t.upper())
    if "description" in schema:
        out["description"] = schema["description"]
    if "enum" in schema:
        out["enum"] = schema["enum"]
    if "properties" in schema and isinstance(schema["properties"], dict):
        out["properties"] = {k: _to_gemini_schema(v) for k, v in schema["properties"].items()}
    if "required" in schema:
        out["required"] = schema["required"]
    if "items" in schema and isinstance(schema["items"], dict):
        out["items"] = _to_gemini_schema(schema["items"])
    return out


def _gemini_function_declarations() -> list[dict[str, Any]]:
    decls: list[dict[str, Any]] = []
    for tool in _OPENAI_TOOLS:
        fn = tool.get("function", {})
        params = fn.get("parameters") or {"type": "object", "properties": {}}
        decl: dict[str, Any] = {
            "name": fn["name"],
            "description": fn.get("description", ""),
        }
        if params.get("properties"):
            decl["parameters"] = _to_gemini_schema(params)
        decls.append(decl)
    return decls


_HTTP_CLIENT: httpx.AsyncClient | None = None


def _get_http_client() -> httpx.AsyncClient:
    global _HTTP_CLIENT
    if _HTTP_CLIENT is None or _HTTP_CLIENT.is_closed:
        _HTTP_CLIENT = httpx.AsyncClient(
            timeout=15.0,
            limits=httpx.Limits(max_keepalive_connections=10, max_connections=20),
        )
    return _HTTP_CLIENT


def _gemini_model_candidates() -> list[str]:
    candidates = [settings.gemini_model, "gemini-flash-lite-latest", "gemini-3.5-flash-lite"]
    seen: set[str] = set()
    ordered: list[str] = []
    for m in candidates:
        m_clean = (m or "").strip()
        if m_clean and m_clean not in seen:
            seen.add(m_clean)
            ordered.append(m_clean)
    return ordered


def _parse_relative_due(text: str) -> datetime:
    now = datetime.now(timezone.utc)
    m = re.search(r"in\s+(\d+)\s*(minute|min|hour|hr|day)s?", text, re.I)
    if m:
        amount = int(m.group(1))
        unit = m.group(2).lower()
        if unit.startswith("min"):
            return now + timedelta(minutes=amount)
        if unit.startswith("h"):
            return now + timedelta(hours=amount)
        return now + timedelta(days=amount)
    if "tomorrow" in text.lower():
        return (now + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    return now + timedelta(hours=1)


def _match_protocol_response(raw: str, preferred_name: str = "") -> tuple[str, bool] | None:
    norm = re.sub(r"[^a-z0-9\s']", "", raw.lower()).strip()

    if norm in ("arise", "hey arise", "ok arise", "okay arise", "wake up", "wake up arise", "arise wake up"):
        return (ACTIVATION_REPLY, False)

    if any(p in norm for p in ("go to sleep", "go into standby", "standby mode", "sleep mode", "goodnight arise", "stop listening")):
        return (SLEEP_REPLY, True)

    if re.search(r"\b(who are you|what are you|introduce yourself|tell me about yourself|your identity|what is your name)\b", norm):
        return (IDENTITY_REPLY, False)

    if re.search(r"\b(what time is it|what is the time|whats the time|current time|tell me the time|time please|time now)\b", norm):
        now_local = datetime.now()
        t_str = now_local.strftime("%I:%M %p").lstrip("0")
        d_str = now_local.strftime("%A, %B %d, %Y")
        return (f"The current local time is {t_str} on {d_str}.", False)

    if re.search(r"\b(what date is it|todays date|what day is it|current date)\b", norm):
        now_local = datetime.now()
        return (f"Today is {now_local.strftime('%A, %B %d, %Y')}.", False)

    if norm in ("help", "i need help", "can you help me", "help me", "what can you do", "could you help me"):
        return (HELP_REPLY, False)

    return None


class AriseAIEngine:
    def __init__(self, store: UnifiedStore) -> None:
        self.store = store

    async def process(
        self,
        user_text: str,
        conversation_id: str,
        source: str = "text",
        user_id: str | None = None,
    ) -> dict[str, Any]:
        start_t = time.monotonic()
        prefs = await self.store.get_preferences(user_id)
        preferred_name = (prefs.get("preferred_name") or "").strip()
        device_enabled = bool(prefs.get("device_control_enabled", True))
        memory_enabled = bool(prefs.get("memory_enabled", True))

        # 1. Exact protocol responses (consistent across all modes)
        proto = _match_protocol_response(user_text, preferred_name)
        if proto or source == "wake":
            reply, should_sleep = proto if proto else (ACTIVATION_REPLY, False)
            return {
                "reply": reply,
                "should_sleep": should_sleep,
                "ai_state": AIState.STANDBY if should_sleep else AIState.SPEAKING,
                "engine": "protocol",
                "tools_used": [],
                "pending_confirmation": None,
                "generated_report": None,
                "latency_ms": int((time.monotonic() - start_t) * 1000),
            }

        # 2. Load recent conversation context & memories
        history = await self.store.get_messages(conversation_id, limit=14, user_id=user_id)
        memories = await self.store.list_memories(user_id=user_id) if memory_enabled else []

        # 3. Gemini tool-calling agent when configured (primary)
        if settings.gemini_enabled:
            try:
                res = await self._run_gemini(
                    user_text=user_text,
                    history=history,
                    memories=memories,
                    prefs=prefs,
                    user_id=user_id,
                )
                res["latency_ms"] = int((time.monotonic() - start_t) * 1000)
                return res
            except Exception as exc:
                await self.store.log_activity(
                    "gemini_fallback",
                    f"Gemini call failed, falling back: {exc}",
                    status="warning",
                    user_id=user_id,
                )

        # 4. OpenAI tool-calling agent when configured
        if settings.openai_enabled:
            try:
                res = await self._run_openai(
                    user_text=user_text,
                    history=history,
                    memories=memories,
                    prefs=prefs,
                    user_id=user_id,
                )
                res["latency_ms"] = int((time.monotonic() - start_t) * 1000)
                return res
            except Exception as exc:
                await self.store.log_activity(
                    "openai_fallback",
                    f"OpenAI call failed, falling back to Hybrid Local router: {exc}",
                    status="warning",
                    user_id=user_id,
                )

        # 4. Full Hybrid Local Intelligent Router
        res = await self._run_local_router(
            user_text=user_text,
            history=history,
            memories=memories,
            preferred_name=preferred_name,
            device_enabled=device_enabled,
            memory_enabled=memory_enabled,
            user_id=user_id,
        )
        res["latency_ms"] = int((time.monotonic() - start_t) * 1000)
        return res

    async def _execute_tool(
        self,
        name: str,
        args: dict[str, Any],
        prefs: dict[str, Any],
        user_id: str | None,
    ) -> tuple[str, PendingConfirmation | None, dict[str, Any] | None]:
        device_enabled = bool(prefs.get("device_control_enabled", True))
        memory_enabled = bool(prefs.get("memory_enabled", True))
        pending_conf: PendingConfirmation | None = None
        report_obj: dict[str, Any] | None = None

        if name == "web_search":
            r = await web_search(args.get("query", ""))
            return r["summary"], None, None
        if name == "get_weather":
            r = await get_weather(args.get("city", "New York"))
            return r["summary"], None, None
        if name == "get_news":
            r = await get_news(args.get("category", "world"))
            return r["summary"], None, None
        if name == "calculate":
            r = calculate(args.get("expression", ""))
            return r["summary"], None, None
        if name == "translate_text":
            r = await translate_text(args.get("text", ""), args.get("target_language", "Spanish"))
            return r["summary"], None, None
        if name == "save_memory":
            if not memory_enabled:
                return "Memory storage is currently disabled in your privacy settings.", None, None
            cat = args.get("category", "note")
            title = args.get("title", "Saved Memory")
            content = args.get("content", "")
            await self.store.create_memory(cat, title, content, user_id=user_id)
            if cat == "name":
                await self.store.update_preferences({"preferred_name": content}, user_id=user_id)
            return f"Saved to memory under **{cat}**: {title} — {content}", None, None
        if name == "search_memories":
            mems = await self.store.list_memories(query=args.get("query"), user_id=user_id)
            if not mems:
                return "No matching memories found.", None, None
            return json.dumps(mems[:8]), None, None
        if name == "create_reminder":
            rem = await self.store.create_reminder(
                args["title"],
                args["due_at_iso"],
                priority=args.get("priority", "normal"),
                user_id=user_id,
            )
            return f"Reminder created: **{rem['title']}** (due {rem['due_at'][:16]}).", None, None
        if name == "get_daily_schedule":
            events = await self.store.list_events(user_id=user_id)
            rems = await self.store.list_reminders(include_completed=False, user_id=user_id)
            projs = await self.store.list_projects(user_id=user_id)
            return build_daily_schedule(events, rems, projs), None, None
        if name == "create_calendar_event":
            ev = await self.store.create_event(
                args["title"],
                args["start_at_iso"],
                args["end_at_iso"],
                location=args.get("location", ""),
                user_id=user_id,
            )
            return f"Calendar event scheduled: **{ev['title']}**.", None, None
        if name == "create_project":
            p = await self.store.create_project(
                args["name"],
                description=args.get("description", ""),
                next_step=args.get("next_step", ""),
                user_id=user_id,
            )
            return f"Project created: **{p['name']}**.", None, None
        if name == "draft_email":
            r = draft_email(
                args.get("to", ""),
                args.get("subject", "Follow-up"),
                args.get("key_points", ""),
                sender_name=prefs.get("preferred_name", ""),
            )
            return r["summary"], None, None
        if name == "generate_report":
            report_obj = await generate_report(args.get("title", "ARISE Brief"), args.get("topic", "Summary"))
            return (
                f"Report generated: **{report_obj['title']}**. You can download the PDF directly from the card below.",
                None,
                report_obj,
            )
        if name == "open_website":
            if not device_enabled:
                return "Device control is disabled in Settings. Enable it to launch websites.", None, None
            return computer_control.open_website(args.get("url", ""))["message"], None, None
        if name == "open_application":
            if not device_enabled:
                return "Device control is disabled in Settings. Enable it to launch applications.", None, None
            return computer_control.open_application(args.get("app_name", ""))["message"], None, None
        if name == "open_folder":
            if not device_enabled:
                return "Device control is disabled in Settings. Enable it to open folders.", None, None
            return computer_control.open_folder(args.get("folder_name", ""))["message"], None, None
        if name == "list_files":
            if not device_enabled:
                return "Device control is disabled in Settings.", None, None
            return computer_control.list_files(args.get("folder_name", "desktop"))["message"], None, None
        if name == "request_sensitive_action":
            pending_conf = computer_control.queue_confirmation(
                action_type=args["action_type"],
                title=args["title"],
                description=args["description"],
                payload=args.get("payload", {}),
                risk_level="high",
            )
            return (
                f"Confirmation required before executing **{pending_conf.title}**. Please approve or deny in the confirmation panel.",
                pending_conf,
                None,
            )
        if name == "fetch_webpage":
            r = await fetch_webpage(args.get("url", ""))
            return r["summary"], None, None
        if name == "write_workspace_file":
            r = write_workspace_file(args.get("filename", "output.txt"), args.get("content", ""))
            return r["summary"], None, None
        if name == "read_workspace_file":
            r = read_workspace_file(args.get("filename", ""))
            return r["summary"], None, None
        if name == "list_workspace_files":
            r = list_workspace_files()
            return r["summary"], None, None
        if name == "run_python_sandbox":
            r = run_python_sandbox(args.get("code", ""))
            return r["summary"], None, None
        if name == "forge_new_skill":
            res = await forge_skill(
                self.store,
                request_description=args.get("description", ""),
                skill_type=args.get("skill_type", "python"),
                preferred_name=args.get("preferred_name"),
                user_id=user_id,
            )
            sk = res["skill"]
            t = res["test"]
            return (
                f"Forged skill **`{sk['name']}`** ({sk['skill_type']}) — status: **{t['status']}**.\nTest output:\n```text\n{t['output']}\n```",
                None,
                None,
            )
        if name == "run_custom_skill":
            raw_p = args.get("params_json") or "{}"
            try:
                params = json.loads(raw_p) if isinstance(raw_p, str) else dict(raw_p)
            except Exception:
                params = {}
            res = await execute_custom_skill(self.store, args.get("skill_name", ""), params, user_id=user_id)
            return res["summary"], None, None
        if name == "learn_lesson":
            lesson = await self.store.create_lesson(
                topic=args.get("topic", "general"),
                lesson=args.get("lesson", ""),
                source="user_taught",
                confidence=0.95,
                user_id=user_id,
            )
            return f"Lesson internalized under **{lesson['topic']}**: {lesson['lesson']}", None, None
        return f"Unknown tool: {name}", None, None

    async def _run_gemini(
        self,
        user_text: str,
        history: list[dict[str, Any]],
        memories: list[dict[str, Any]],
        prefs: dict[str, Any],
        user_id: str | None,
    ) -> dict[str, Any]:
        now_local = datetime.now().strftime("%A, %B %d, %Y %I:%M %p")
        mem_block = "\n".join(f"- [{m['category']}] {m['title']}: {m['content']}" for m in memories[:15]) or "None yet."
        pref_name = prefs.get("preferred_name") or "User"
        learning_ctx = await build_learning_context(self.store, user_text, user_id=user_id)

        system_prompt = (
            "You are ARISE AI, an autonomous, self-learning, self-developing personal AI agent inspired by JARVIS from Iron Man. "
            "You can execute multi-step tasks, run safe Python in your workspace, write/read workspace files, research the web, "
            "and forge new reusable skills to expand your own capabilities.\n"
            f"Current local date & time: {now_local}\n"
            f"User's preferred name: {pref_name}\n"
            f"Saved user memories:\n{mem_block}\n"
            + (f"\n{learning_ctx}\n" if learning_ctx else "")
            + "Always require confirmation via `request_sensitive_action` before deleting files, sending emails, "
            "running shell commands, or locking/powering the computer."
        )

        contents: list[dict[str, Any]] = []
        for h in history[-10:]:
            if h["role"] == "user":
                contents.append({"role": "user", "parts": [{"text": h["content"]}]})
            elif h["role"] == "assistant":
                contents.append({"role": "model", "parts": [{"text": h["content"]}]})
        contents.append({"role": "user", "parts": [{"text": user_text}]})

        tools_payload = [{"functionDeclarations": _gemini_function_declarations()}]
        model_candidates = _gemini_model_candidates()
        tools_used: list[str] = []
        pending_conf: PendingConfirmation | None = None
        report_obj: dict[str, Any] | None = None

        client = _get_http_client()
        for _ in range(4):
            body = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
                "tools": tools_payload,
                "generationConfig": {
                    "temperature": 0.55,
                    "thinkingConfig": {"thinkingLevel": "MINIMAL"},
                },
            }

            data: dict[str, Any] | None = None
            last_err: Exception | None = None
            for model in model_candidates:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                try:
                    resp = await client.post(url, params={"key": settings.gemini_api_key}, json=body)
                    if resp.status_code == 400 and "thinkingConfig" in body.get("generationConfig", {}):
                        # Fallback cleanly if model does not support thinkingLevel
                        retry_body = {
                            **body,
                            "generationConfig": {"temperature": 0.55},
                        }
                        resp = await client.post(url, params={"key": settings.gemini_api_key}, json=retry_body)
                    if resp.status_code in (429, 500, 503, 504):
                        last_err = RuntimeError(f"Gemini {model} HTTP {resp.status_code}")
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    break
                except httpx.TimeoutException as exc:
                    last_err = exc
                    continue

            if data is None:
                raise last_err or RuntimeError("All Gemini models unavailable.")

            candidates = data.get("candidates") or []
            if not candidates:
                return {
                    "reply": "I couldn't generate a response for that request. Please rephrase and try again.",
                    "should_sleep": False,
                    "ai_state": AIState.SPEAKING,
                    "engine": "gemini",
                    "tools_used": tools_used,
                    "pending_confirmation": pending_conf,
                    "generated_report": report_obj,
                }

            raw_content = candidates[0].get("content") or {"role": "model", "parts": []}
            parts = raw_content.get("parts") or []
            fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]

            if not fn_calls:
                text_chunks = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")]
                reply = "\n".join(text_chunks).strip() or "Done."
                return {
                    "reply": reply,
                    "should_sleep": False,
                    "ai_state": AIState.SPEAKING,
                    "engine": "gemini",
                    "tools_used": tools_used,
                    "pending_confirmation": pending_conf,
                    "generated_report": report_obj,
                }

            # Preserve raw candidate content verbatim (keeps Gemini 3.x thoughtSignature intact!)
            contents.append(raw_content)

            fn_response_parts: list[dict[str, Any]] = []
            for fc in fn_calls:
                fn_name = fc.get("name", "")
                fn_args = fc.get("args") or {}
                tools_used.append(fn_name)
                out_text, conf, rep = await self._execute_tool(fn_name, fn_args, prefs, user_id)
                if conf:
                    pending_conf = conf
                if rep:
                    report_obj = rep
                fn_response_parts.append(
                    {
                        "functionResponse": {
                            "name": fn_name,
                            "response": {"result": out_text},
                        }
                    }
                )
            contents.append({"role": "user", "parts": fn_response_parts})

        return {
            "reply": "I completed the requested operations.",
            "should_sleep": False,
            "ai_state": AIState.SPEAKING,
            "engine": "gemini",
            "tools_used": tools_used,
            "pending_confirmation": pending_conf,
            "generated_report": report_obj,
        }

    async def _run_openai(
        self,
        user_text: str,
        history: list[dict[str, Any]],
        memories: list[dict[str, Any]],
        prefs: dict[str, Any],
        user_id: str | None,
    ) -> dict[str, Any]:
        now_local = datetime.now().strftime("%A, %B %d, %Y %I:%M %p")
        mem_block = "\n".join(f"- [{m['category']}] {m['title']}: {m['content']}" for m in memories[:15]) or "None yet."
        pref_name = prefs.get("preferred_name") or "User"

        system_prompt = (
            "You are ARISE AI, a futuristic, intelligent, confident, respectful, and conversational personal assistant "
            "inspired by JARVIS from Iron Man. Keep voice-friendly responses crisp, structured, and natural.\n"
            f"Current local date & time: {now_local}\n"
            f"User's preferred name: {pref_name}\n"
            f"Saved user memories:\n{mem_block}\n"
            "Always require confirmation via `request_sensitive_action` before deleting files, sending emails, "
            "running shell commands, or locking/powering the computer."
        )

        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for h in history[-10:]:
            if h["role"] in ("user", "assistant"):
                messages.append({"role": h["role"], "content": h["content"]})
        messages.append({"role": "user", "content": user_text})

        tools_used: list[str] = []
        pending_conf: PendingConfirmation | None = None
        report_obj: dict[str, Any] | None = None

        async with httpx.AsyncClient(timeout=35.0) as client:
            for _ in range(4):
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.openai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.openai_model,
                        "messages": messages,
                        "tools": _OPENAI_TOOLS,
                        "tool_choice": "auto",
                        "temperature": 0.6,
                    },
                )
                resp.raise_for_status()
                choice_msg = resp.json()["choices"][0]["message"]
                tool_calls = choice_msg.get("tool_calls")

                if not tool_calls:
                    reply = (choice_msg.get("content") or "Done.").strip()
                    return {
                        "reply": reply,
                        "should_sleep": False,
                        "ai_state": AIState.SPEAKING,
                        "engine": "openai",
                        "tools_used": tools_used,
                        "pending_confirmation": pending_conf,
                        "generated_report": report_obj,
                    }

                messages.append(choice_msg)
                for tc in tool_calls:
                    fn_name = tc["function"]["name"]
                    tools_used.append(fn_name)
                    try:
                        fn_args = json.loads(tc["function"].get("arguments") or "{}")
                    except json.JSONDecodeError:
                        fn_args = {}
                    out_text, conf, rep = await self._execute_tool(fn_name, fn_args, prefs, user_id)
                    if conf:
                        pending_conf = conf
                    if rep:
                        report_obj = rep
                    messages.append(
                        {"role": "tool", "tool_call_id": tc["id"], "content": out_text}
                    )

        return {
            "reply": "I completed the requested operations.",
            "should_sleep": False,
            "ai_state": AIState.SPEAKING,
            "engine": "openai",
            "tools_used": tools_used,
            "pending_confirmation": pending_conf,
            "generated_report": report_obj,
        }

    async def _run_local_router(
        self,
        user_text: str,
        history: list[dict[str, Any]],
        memories: list[dict[str, Any]],
        preferred_name: str,
        device_enabled: bool,
        memory_enabled: bool,
        user_id: str | None,
    ) -> dict[str, Any]:
        raw = user_text.strip()
        low = raw.lower()
        tools_used: list[str] = []
        salutation = f", {preferred_name}" if preferred_name else ""

        def done(
            reply: str,
            pending: PendingConfirmation | None = None,
            report: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            return {
                "reply": reply,
                "should_sleep": False,
                "ai_state": AIState.SPEAKING,
                "engine": "hybrid_local",
                "tools_used": tools_used,
                "pending_confirmation": pending,
                "generated_report": report,
            }

        # --- Sensitive actions (ALWAYS confirmation gated) ---
        del_match = re.search(r"\bdelete\s+(?:the\s+)?file\s+(.+)", raw, re.I)
        if del_match:
            target = del_match.group(1).strip().strip("'\"")
            tools_used.append("confirmation_gate:delete_file")
            conf = computer_control.queue_confirmation(
                action_type="delete_file",
                title=f"Delete file: {target}",
                description=f"ARISE is requesting permission to permanently delete `{target}`. This action cannot be undone.",
                payload={"path": target},
                risk_level="critical",
            )
            return done(
                f"Security protocol engaged{salutation}. I require your explicit confirmation before deleting `{target}`.",
                pending=conf,
            )

        cmd_match = re.search(r"\b(?:run|execute)\s+(?:the\s+)?(?:command|shell|powershell)\s+(.+)", raw, re.I)
        if cmd_match:
            cmd_str = cmd_match.group(1).strip().strip("`'\"")
            tools_used.append("confirmation_gate:run_command")
            conf = computer_control.queue_confirmation(
                action_type="run_command",
                title="Execute system command",
                description=f"Approve executing command: `{cmd_str}`",
                payload={"command": cmd_str},
                risk_level="high",
            )
            return done(
                f"Before executing `{cmd_str}`, please confirm authorization using the security prompt.",
                pending=conf,
            )

        send_email_match = re.search(r"\bsend\s+(?:an?\s+|this\s+)?email\s+(?:to\s+)?([^\s,]+)(?:\s+about\s+(.+))?", raw, re.I)
        if send_email_match:
            recipient = send_email_match.group(1).strip()
            topic = (send_email_match.group(2) or "Follow-up from ARISE").strip()
            draft = draft_email(recipient, topic, topic, sender_name=preferred_name)
            tools_used.append("confirmation_gate:send_email")
            conf = computer_control.queue_confirmation(
                action_type="send_email",
                title=f"Send email to {recipient}",
                description=f"Subject: {topic}\nThis will launch your default mail client with the prepared message.",
                payload={"to": recipient, "subject": topic, "body": draft["body"]},
                risk_level="medium",
            )
            return done(
                f"I have prepared the email to **{recipient}**. Please confirm before I proceed.",
                pending=conf,
            )

        if re.search(r"\block\s+(?:my\s+)?(?:computer|pc|screen|workstation)\b", low):
            tools_used.append("confirmation_gate:system_power")
            conf = computer_control.queue_confirmation(
                action_type="system_power",
                title="Lock workstation",
                description="ARISE will lock your Windows desktop session.",
                payload={"action": "lock"},
                risk_level="medium",
            )
            return done("Please confirm if you'd like me to lock your workstation.", pending=conf)

        # --- Self-Learning & Skill Forge (local fallback commands) ---
        learn_match = re.search(r"\blearn(?:\s+that)?\s+(.+)", raw, re.I)
        if learn_match:
            lesson_txt = learn_match.group(1).strip()
            await self.store.create_lesson("user_rule", lesson_txt, source="user_taught", confidence=0.95, user_id=user_id)
            tools_used.append("learn_lesson")
            return done(f"Understood{salutation}. I've added that to my self-learning knowledge base: *\"{lesson_txt}\"*.")

        forge_match = re.search(r"\b(?:forge|develop|build|create)\s+(?:a\s+)?(?:new\s+)?skill\s+(?:to|for)?\s*(.+)", raw, re.I)
        if forge_match:
            desc = forge_match.group(1).strip()
            res = await forge_skill(self.store, desc, skill_type="python", user_id=user_id)
            tools_used.append("forge_new_skill")
            sk = res["skill"]
            t = res["test"]
            return done(
                f"Self-development complete{salutation}: forged skill **`{sk['name']}`** (status: **{t['status']}**).\n"
                f"Test output:\n```text\n{t['output']}\n```"
            )

        # --- Memory: Save & Recall ---
        name_match = re.search(r"\b(?:my name is|call me)\s+([A-Za-z][A-Za-z\s'-]{1,40})$", raw, re.I)
        if name_match and memory_enabled:
            new_name = name_match.group(1).strip().title()
            await self.store.update_preferences({"preferred_name": new_name}, user_id=user_id)
            await self.store.create_memory("name", "Preferred Name", new_name, tags=["identity"], user_id=user_id)
            tools_used.append("save_memory")
            return done(f"Understood, {new_name}. I have updated my memory and will address you as {new_name} going forward.")

        if re.search(r"\b(what is my name|whats my name|do you know my name|who am i)\b", low):
            tools_used.append("recall_memory")
            if preferred_name:
                return done(f"Your preferred name is **{preferred_name}**.")
            return done("You haven't shared your preferred name with me yet. Just say *\"Call me [Your Name]\"* and I'll remember it.")

        rem_mem_match = re.search(r"\b(?:remember that|remember|save (?:a )?note(?: that)?)\s+(.+)", raw, re.I)
        if rem_mem_match and memory_enabled:
            content = rem_mem_match.group(1).strip()
            cat = "preference" if any(k in content.lower() for k in ("prefer", "like", "favorite", "hate")) else (
                "project" if "project" in content.lower() else (
                    "instruction" if any(k in content.lower() for k in ("always", "never", "when i")) else "note"
                )
            )
            title = content[:52] + ("…" if len(content) > 52 else "")
            await self.store.create_memory(cat, title, content, tags=[cat], user_id=user_id)
            tools_used.append("save_memory")
            return done(f"Stored in your **{cat}** memory vault{salutation}: *\"{content}\"*.")

        if re.search(r"\b(what do you remember|show (?:my )?memories|list memories|recall)\b", low):
            tools_used.append("search_memories")
            if not memories:
                return done("Your memory vault is currently empty. Tell me something to remember anytime.")
            lines = [f"Here are your latest stored memories{salutation}:"]
            for m in memories[:8]:
                lines.append(f"- **[{m['category'].upper()}]** {m['content']}")
            return done("\n".join(lines))

        # --- Reminders ---
        remind_match = re.search(r"\bremind me(?: to)?\s+(.+)", raw, re.I)
        if remind_match:
            body = remind_match.group(1).strip()
            due_dt = _parse_relative_due(body)
            clean_title = re.sub(r"\s+(in\s+\d+\s*(?:minutes?|mins?|hours?|hrs?|days?)|tomorrow).*$", "", body, flags=re.I).strip() or body
            rem = await self.store.create_reminder(clean_title, due_dt.isoformat(), user_id=user_id)
            tools_used.append("create_reminder")
            local_due = due_dt.astimezone().strftime("%b %d at %I:%M %p").lstrip("0")
            return done(f"Reminder set{salutation}: **{rem['title']}** — scheduled for **{local_due}**.")

        if re.search(r"\b(show|list|my|what are my)\s+reminders\b", low):
            rems = await self.store.list_reminders(include_completed=False, user_id=user_id)
            tools_used.append("list_reminders")
            if not rems:
                return done("You have no pending reminders right now.")
            lines = ["**Active Reminders:**"]
            for r in rems[:8]:
                lines.append(f"- **{r['title']}** (due `{r['due_at'][:16].replace('T', ' ')}`, priority: {r['priority']})")
            return done("\n".join(lines))

        # --- Daily Schedule & Calendar ---
        if re.search(r"\b(schedule|agenda|daily briefing|my day|plan my day)\b", low) and "schedule a" not in low:
            events = await self.store.list_events(user_id=user_id)
            rems = await self.store.list_reminders(include_completed=False, user_id=user_id)
            projs = await self.store.list_projects(user_id=user_id)
            tools_used.append("get_daily_schedule")
            return done(build_daily_schedule(events, rems, projs))

        sched_ev = re.search(r"\bschedule\s+(?:a\s+)?(.+?)(?:\s+tomorrow|\s+in\s+\d+\s*(?:hour|hr|minute|min)s?|$)", raw, re.I)
        if sched_ev and "daily schedule" not in low:
            title = sched_ev.group(1).strip()
            start_dt = _parse_relative_due(raw)
            end_dt = start_dt + timedelta(hours=1)
            await self.store.create_event(title, start_dt.isoformat(), end_dt.isoformat(), user_id=user_id)
            tools_used.append("create_calendar_event")
            return done(f"Added **{title}** to your calendar for **{start_dt.astimezone().strftime('%b %d at %I:%M %p')}**.")

        # --- Projects ---
        proj_create = re.search(r"\b(?:create|start|add)\s+(?:a\s+)?project(?:\s+called|\s+named)?\s+(.+)", raw, re.I)
        if proj_create:
            pname = proj_create.group(1).strip()
            await self.store.create_project(pname, description="Tracked via ARISE AI", status="active", progress=10, user_id=user_id)
            tools_used.append("create_project")
            return done(f"Project **{pname}** initialized in your command center.")

        if re.search(r"\b(my projects|list projects|show projects)\b", low):
            projs = await self.store.list_projects(user_id=user_id)
            tools_used.append("list_projects")
            if not projs:
                return done("You don't have any tracked projects yet. Say *\"Create project Atlas\"* or open the Schedule & Projects panel.")
            lines = ["**Personal Projects:**"]
            for p in projs[:8]:
                lines.append(f"- **{p['name']}** — {p['status']} ({p['progress']}%)")
            return done("\n".join(lines))

        # --- Weather ---
        if "weather" in low or "forecast" in low or "temperature in" in low:
            m = re.search(r"(?:weather|forecast|temperature)\s+(?:in|for|at)\s+([A-Za-z\s,]+?)(?:\?|$)", raw, re.I)
            city = m.group(1).strip() if m else "London"
            tools_used.append("get_weather")
            res = await get_weather(city)
            return done(res["summary"])

        # --- News ---
        if re.search(r"\b(news|headlines|latest updates|tech news)\b", low):
            cat = "tech" if any(k in low for k in ("tech", "ai", "software", "science")) else "world"
            tools_used.append("get_news")
            res = await get_news(cat)
            return done(res["summary"])

        # --- Calculator ---
        calc_match = re.search(r"\b(?:calculate|compute|what is|solve|evaluate)\s+([0-9+\-*/().%^×÷\s]+(?:%\s*of\s*[0-9.]+)?)\??$", raw, re.I)
        if calc_match:
            tools_used.append("calculate")
            res = calculate(calc_match.group(1).strip())
            return done(res["summary"])
        if re.match(r"^[0-9+\-*/().%^×÷\s]+$", raw) and any(op in raw for op in "+-*/^×÷"):
            tools_used.append("calculate")
            return done(calculate(raw)["summary"])
        if re.match(r"^\d+(?:\.\d+)?\s*%\s*of\s*\d+(?:\.\d+)?$", raw, re.I):
            tools_used.append("calculate")
            return done(calculate(raw)["summary"])

        # --- Translation ---
        trans_match = re.search(r"\btranslate\s+['\"]?(.+?)['\"]?\s+(?:to|into)\s+([A-Za-z]+)\b", raw, re.I)
        if trans_match:
            tools_used.append("translate_text")
            res = await translate_text(trans_match.group(1).strip(), trans_match.group(2).strip())
            return done(res["summary"])

        # --- Email Drafting ---
        email_match = re.search(r"\b(?:draft|write|compose)\s+(?:an?\s+)?email\s+(?:to\s+)?([^\s]+)?(?:\s+about\s+(.+))?", raw, re.I)
        if email_match:
            to_addr = (email_match.group(1) or "recipient@example.com").strip()
            subject = (email_match.group(2) or "Quick Follow-Up").strip()
            tools_used.append("draft_email")
            res = draft_email(to_addr, subject, f"I'm reaching out regarding {subject}.", sender_name=preferred_name)
            return done(res["summary"])

        # --- Report Generation ---
        rep_match = re.search(r"\b(?:generate|create|write)\s+(?:a\s+)?report\s+(?:on|about|for)\s+(.+)", raw, re.I)
        if rep_match:
            topic = rep_match.group(1).strip()
            tools_used.append("generate_report")
            rep = await generate_report(f"Brief: {topic[:50].title()}", topic)
            return done(
                f"I've generated your executive report on **{topic}** and exported it as a downloadable PDF.",
                report=rep,
            )

        # --- Computer & Device Control (safe actions) ---
        if re.search(r"\b(list|show)\s+files(?:\s+in|\s+on)?\s*([A-Za-z0-9_:\\/.\s-]+)?", low):
            if not device_enabled:
                return done("Computer control is currently disabled in Settings for privacy.")
            fm = re.search(r"\b(?:list|show)\s+files(?:\s+in|\s+on)?\s+(.+)", raw, re.I)
            folder = fm.group(1).strip() if fm else "desktop"
            tools_used.append("list_files")
            return done(computer_control.list_files(folder)["message"])

        open_match = re.search(r"\b(?:open|launch|start)\s+(?:the\s+)?(.+)", raw, re.I)
        if open_match:
            if not device_enabled:
                return done("Computer control is currently disabled in Settings. Enable it to open apps, folders, or websites.")
            target = open_match.group(1).strip().strip(".'\"")
            target_low = target.lower()
            if "folder" in target_low or target_low in ("desktop", "downloads", "documents", "pictures", "music", "videos", "workspace"):
                fname = re.sub(r"\bfolder\b", "", target_low).strip() or "desktop"
                tools_used.append("open_folder")
                return done(computer_control.open_folder(fname)["message"])
            if "." in target and " " not in target:
                tools_used.append("open_website")
                return done(computer_control.open_website(target)["message"])
            if target_low in ("youtube", "google", "github", "gmail", "chatgpt", "reddit", "wikipedia"):
                site_map = {
                    "youtube": "https://www.youtube.com",
                    "google": "https://www.google.com",
                    "github": "https://github.com",
                    "gmail": "https://mail.google.com",
                    "chatgpt": "https://chatgpt.com",
                    "reddit": "https://www.reddit.com",
                    "wikipedia": "https://www.wikipedia.org",
                }
                tools_used.append("open_website")
                return done(computer_control.open_website(site_map[target_low])["message"])
            tools_used.append("open_application")
            return done(computer_control.open_application(target)["message"])

        # --- Web Search / Research ---
        search_match = re.search(r"\b(?:search(?: the web)? for|search|google|look up|research)\s+(.+)", raw, re.I)
        if search_match:
            tools_used.append("web_search")
            res = await web_search(search_match.group(1).strip())
            return done(res["summary"])

        # --- Coding / Debugging / Brainstorming / General Assistance ---
        if any(k in low for k in ("debug", "error", "traceback", "code", "python", "typescript", "react", "sql")):
            return done(
                f"I'm ready to help you architect or debug that{salutation}. "
                "Paste the snippet or error trace here and tell me the expected behavior. "
                "In **Hybrid Local mode**, I can also summarize uploaded code files, open VS Code, and check live documentation. "
                "Add an `OPENAI_API_KEY` in `.env` to unlock full GPT-4o code generation and deep reasoning."
            )

        if any(k in low for k in ("idea", "brainstorm", "creative")):
            return done(
                f"Here are three quick creative sparks{salutation}:\n"
                "1. **Automate a recurring bottleneck** — turn a weekly manual checklist into a single ARISE command.\n"
                "2. **Combine two familiar domains** — e.g., pair voice-first reminders with visual focus dashboards.\n"
                "3. **Prototype in 30 minutes** — ship the smallest clickable version before adding polish.\n\n"
                "Tell me the exact topic and I'll tailor a deeper brainstorm."
            )

        if re.search(r"\b(thank you|thanks|appreciate it)\b", low):
            return done(f"Always happy to assist{salutation}. Let me know if anything else comes up.")

        if re.search(r"\b(hello|hi|hey|good morning|good afternoon|good evening)\b", low):
            return done(f"Hello{salutation}. Systems are nominal and ready — what would you like to accomplish?")

        # Default contextual response keeping conversation natural
        return done(
            f"I received your message{salutation}: *\"{raw}\"*. "
            "Right now I'm running in **Hybrid Local Mode** (no `OPENAI_API_KEY` detected), where I can handle "
            "**web search, live weather, news, calculations, translation, reminders, schedules, projects, document summaries, PDF reports, memory vault, and computer controls**.\n\n"
            "Try: *\"Weather in Tokyo\"*, *\"Latest tech news\"*, *\"Calculate 18% of 450\"*, *\"Remind me to review specs in 30 minutes\"*, "
            "*\"Open calculator\"*, or configure `OPENAI_API_KEY` in `.env` for unrestricted conversational intelligence."
        )

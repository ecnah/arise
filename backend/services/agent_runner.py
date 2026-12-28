from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

import httpx

from backend.config import settings
from backend.db.store import UnifiedStore
from backend.services.ai_engine import AriseAIEngine, _gemini_function_declarations, _gemini_model_candidates
from backend.services.agent_tools import (
    fetch_webpage,
    list_workspace_files,
    read_workspace_file,
    run_python_sandbox,
    write_workspace_file,
)
from backend.services.self_dev import (
    _extract_json_object,
    build_learning_context,
    call_llm_json_or_text,
    reflect_on_mission,
)


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


class AgentRunner:
    """Autonomous multi-step AI agent runner with live WebSocket progress streaming & self-reflection."""

    def __init__(
        self,
        store: UnifiedStore,
        ai_engine: AriseAIEngine,
        broadcast_cb: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        self.store = store
        self.ai_engine = ai_engine
        self.broadcast_cb = broadcast_cb
        self._active_tasks: dict[str, asyncio.Task[None]] = {}
        self._cancelled: set[str] = set()

    async def _emit(self, task: dict[str, Any], event_type: str = "agent_update", speech: str | None = None) -> None:
        payload: dict[str, Any] = {"type": event_type, "task": task}
        if speech:
            payload["speech"] = speech
        await self.broadcast_cb(payload)

    def start_mission(self, task_id: str, goal: str, user_id: str | None = None, auto_reflect: bool = True) -> None:
        t = asyncio.create_task(self._run_mission(task_id, goal, user_id, auto_reflect))
        self._active_tasks[task_id] = t
        t.add_done_callback(lambda _: self._active_tasks.pop(task_id, None))

    async def cancel_mission(self, task_id: str, user_id: str | None = None) -> dict[str, Any] | None:
        self._cancelled.add(task_id)
        bg = self._active_tasks.get(task_id)
        if bg and not bg.done():
            bg.cancel()
        updated = await self.store.update_agent_task(task_id, {"status": "cancelled"}, user_id=user_id)
        if updated:
            await self._emit(updated)
        return updated

    async def _create_plan(self, goal: str, learning_ctx: str) -> list[str]:
        raw = await call_llm_json_or_text(
            "You are ARISE AI's Autonomous Mission Planner. Break the goal into 3-6 concise, actionable execution steps.\n"
            'Return ONLY valid JSON: {"steps":["Step 1...","Step 2..."]}',
            f"Goal: {goal}\n\n{learning_ctx}",
            temperature=0.25,
        )
        parsed = _extract_json_object(raw) if raw else None
        if parsed and isinstance(parsed.get("steps"), list) and parsed["steps"]:
            return [str(s)[:140] for s in parsed["steps"][:7]]
        return [
            f"Analyze mission objective: {goal[:70]}",
            "Gather required context, data, or workspace inputs",
            "Execute tools and verify intermediate results",
            "Synthesize deliverable and record lessons learned",
        ]

    async def _run_mission(self, task_id: str, goal: str, user_id: str | None, auto_reflect: bool) -> None:
        steps: list[dict[str, Any]] = []
        artifacts: list[dict[str, Any]] = []
        prefs = await self.store.get_preferences(user_id=user_id)

        try:
            # Phase 1: Planning
            task = await self.store.update_agent_task(task_id, {"status": "planning"}, user_id=user_id)
            if task:
                await self._emit(task)

            learning_ctx = await build_learning_context(self.store, goal, user_id=user_id)
            plan = await self._create_plan(goal, learning_ctx)

            if task_id in self._cancelled:
                return

            task = await self.store.update_agent_task(
                task_id, {"status": "running", "plan": plan, "steps": steps}, user_id=user_id
            )
            if task:
                await self._emit(task)

            final_result = ""
            awaiting_conf = False

            # Phase 2: Autonomous Execution Loop
            if settings.gemini_enabled:
                final_result, awaiting_conf = await self._execute_gemini_agent_loop(
                    task_id=task_id,
                    goal=goal,
                    plan=plan,
                    learning_ctx=learning_ctx,
                    prefs=prefs,
                    steps=steps,
                    artifacts=artifacts,
                    user_id=user_id,
                )
            else:
                # Deterministic local autonomous fallback so missions still run offline
                res = await self.ai_engine._run_local_router(
                    user_text=goal,
                    history=[],
                    memories=await self.store.list_memories(user_id=user_id),
                    preferred_name=prefs.get("preferred_name", ""),
                    device_enabled=bool(prefs.get("device_control_enabled", True)),
                    memory_enabled=bool(prefs.get("memory_enabled", True)),
                    user_id=user_id,
                )
                steps.append(
                    {
                        "step_num": 1,
                        "title": "Executed via Hybrid Local Agent",
                        "tool": ", ".join(res.get("tools_used") or ["local_router"]),
                        "status": "done",
                        "output": res["reply"][:600],
                        "timestamp": _ts(),
                    }
                )
                if res.get("generated_report"):
                    rep = res["generated_report"]
                    artifacts.append(
                        {"type": "report", "title": rep["title"], "url": rep["download_url"], "filename": rep["filename"]}
                    )
                if res.get("pending_confirmation"):
                    awaiting_conf = True
                final_result = res["reply"]

            if task_id in self._cancelled:
                return

            # Phase 3: Save Deliverable & Self-Reflect
            reflection = ""
            final_status = "awaiting_confirmation" if awaiting_conf else "completed"
            if auto_reflect and final_status == "completed":
                reflection = await reflect_on_mission(self.store, goal, steps, final_result, user_id=user_id)

            updated = await self.store.update_agent_task(
                task_id,
                {
                    "status": final_status,
                    "steps": steps,
                    "artifacts": artifacts,
                    "final_result": final_result,
                    "reflection": reflection,
                },
                user_id=user_id,
            )
            await self.store.log_activity(
                "agent_mission_completed",
                f"Mission {final_status}: {goal[:60]}",
                status="warning" if awaiting_conf else "success",
                metadata={"task_id": task_id, "steps": len(steps), "artifacts": len(artifacts)},
                user_id=user_id,
            )
            if updated:
                speech = (
                    f"Mission complete: {goal[:60]}."
                    if final_status == "completed"
                    else f"Mission paused awaiting your confirmation for {goal[:50]}."
                )
                await self._emit(updated, speech=speech)

        except asyncio.CancelledError:
            updated = await self.store.update_agent_task(task_id, {"status": "cancelled", "steps": steps}, user_id=user_id)
            if updated:
                await self._emit(updated)
        except Exception as exc:
            steps.append(
                {
                    "step_num": len(steps) + 1,
                    "title": "Mission Error",
                    "tool": "system",
                    "status": "error",
                    "output": str(exc),
                    "timestamp": _ts(),
                }
            )
            updated = await self.store.update_agent_task(
                task_id,
                {"status": "failed", "steps": steps, "final_result": f"Mission failed: {exc}"},
                user_id=user_id,
            )
            await self.store.log_activity("agent_mission_failed", f"Mission failed: {exc}", status="error", user_id=user_id)
            if updated:
                await self._emit(updated)
        finally:
            self._cancelled.discard(task_id)

    async def _execute_gemini_agent_loop(
        self,
        task_id: str,
        goal: str,
        plan: list[str],
        learning_ctx: str,
        prefs: dict[str, Any],
        steps: list[dict[str, Any]],
        artifacts: list[dict[str, Any]],
        user_id: str | None,
    ) -> tuple[str, bool]:
        now_local = datetime.now().strftime("%A, %B %d, %Y %I:%M %p")
        system_prompt = (
            "You are ARISE AI operating in AUTONOMOUS AGENT MODE.\n"
            f"Current local time: {now_local}\n"
            "Your objective is to fully complete the assigned mission step-by-step using your available tools.\n"
            "You can search the web, fetch webpages, write/read workspace files, run safe Python in the sandbox, "
            "create reminders/calendar events/projects, generate PDF reports, save memories, forge NEW reusable skills, "
            "and invoke custom skills.\n"
            "Work thoroughly, verify your outputs, and when done provide a crisp executive final deliverable summarizing what you accomplished and any files created.\n"
            "For any destructive or sensitive action (delete file, shell command, send email, lock workstation), ALWAYS call `request_sensitive_action`.\n"
            + (f"\n{learning_ctx}" if learning_ctx else "")
        )

        contents: list[dict[str, Any]] = [
            {
                "role": "user",
                "parts": [
                    {
                        "text": f"ASSIGNED MISSION GOAL:\n{goal}\n\nINITIAL PLAN:\n"
                        + "\n".join(f"{i+1}. {p}" for i, p in enumerate(plan))
                        + "\n\nExecute this mission now."
                    }
                ],
            }
        ]
        tools_payload = [{"functionDeclarations": _gemini_function_declarations()}]
        candidates_models = _gemini_model_candidates()
        awaiting_conf = False

        async with httpx.AsyncClient(timeout=35.0) as client:
            for iteration in range(10):
                if task_id in self._cancelled:
                    raise asyncio.CancelledError()

                body = {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": contents,
                    "tools": tools_payload,
                    "generationConfig": {"temperature": 0.35},
                }

                data: dict[str, Any] | None = None
                last_err: Exception | None = None
                for model in candidates_models:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                    try:
                        resp = await client.post(url, params={"key": settings.gemini_api_key}, json=body)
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
                    raise last_err or RuntimeError("All Gemini models temporarily unavailable.")

                cands = data.get("candidates") or []
                if not cands:
                    return ("Mission ended without model output.", awaiting_conf)

                raw_content = cands[0].get("content") or {"role": "model", "parts": []}
                parts = raw_content.get("parts") or []
                fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]

                if not fn_calls:
                    reply = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")).strip()
                    return (reply or "Mission completed.", awaiting_conf)

                # Preserve raw candidate content verbatim (thoughtSignature support)
                contents.append(raw_content)

                fn_response_parts: list[dict[str, Any]] = []
                for fc in fn_calls:
                    fn_name = fc.get("name", "")
                    fn_args = fc.get("args") or {}

                    out_text, conf, rep = await self.ai_engine._execute_tool(fn_name, fn_args, prefs, user_id)

                    if fn_name == "write_workspace_file" and fn_args.get("filename"):
                        fname = str(fn_args["filename"]).strip().replace("\\", "/").lstrip("/")
                        artifacts.append(
                            {
                                "type": "file",
                                "title": fname,
                                "filename": fname,
                                "url": f"/api/workspace/files/{fname}",
                            }
                        )
                    if rep:
                        artifacts.append(
                            {
                                "type": "report",
                                "title": rep["title"],
                                "filename": rep["filename"],
                                "url": rep["download_url"],
                            }
                        )
                    if conf:
                        awaiting_conf = True
                        artifacts.append(
                            {
                                "type": "confirmation",
                                "title": conf.title,
                                "confirmation_id": conf.id,
                            }
                        )

                    steps.append(
                        {
                            "step_num": len(steps) + 1,
                            "title": f"Executed {fn_name}",
                            "tool": fn_name,
                            "args": fn_args,
                            "status": "pending" if conf else "done",
                            "output": out_text[:900],
                            "timestamp": _ts(),
                        }
                    )

                    task = await self.store.update_agent_task(
                        task_id, {"steps": steps, "artifacts": artifacts}, user_id=user_id
                    )
                    if task:
                        await self._emit(task)

                    fn_response_parts.append(
                        {
                            "functionResponse": {
                                "name": fn_name,
                                "response": {"result": out_text},
                            }
                        }
                    )

                contents.append({"role": "user", "parts": fn_response_parts})

                if awaiting_conf:
                    return (
                        "Mission paused because a sensitive action requires your explicit approval in the Confirmation panel.",
                        True,
                    )

        return (
            f"Completed {len(steps)} autonomous steps toward your goal. Review the execution log and artifacts for details.",
            awaiting_conf,
        )

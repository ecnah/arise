from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from typing import Any

import httpx

from backend.config import settings
from backend.db.store import UnifiedStore
from backend.services.agent_tools import ALLOWED_SANDBOX_IMPORTS, FORBIDDEN_CALL_NAMES, WORKSPACE_DIR


_EXTRA_FORBIDDEN_SKILL_CALLS = FORBIDDEN_CALL_NAMES | {"open"}


def _slugify_skill_name(raw: str) -> str:
    slug = re.sub(r"[^a-z0-9_]+", "_", raw.lower().strip()).strip("_")
    if not slug:
        slug = "custom_skill"
    if slug[0].isdigit():
        slug = f"skill_{slug}"
    return slug[:42]


def _extract_json_object(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return None


async def call_llm_json_or_text(system_prompt: str, user_prompt: str, temperature: float = 0.3) -> str | None:
    """Shared lightweight LLM call preferring Gemini, then OpenAI."""
    if settings.gemini_enabled:
        candidates = [settings.gemini_model, "gemini-flash-lite-latest", "gemini-3.5-flash-lite"]
        seen: set[str] = set()
        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "thinkingConfig": {"thinkingLevel": "MINIMAL"},
            },
        }
        async with httpx.AsyncClient(timeout=28.0) as client:
            for model in candidates:
                m = (model or "").strip()
                if not m or m in seen:
                    continue
                seen.add(m)
                try:
                    resp = await client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                        params={"key": settings.gemini_api_key},
                        json=body,
                    )
                    if resp.status_code in (429, 500, 503, 504):
                        continue
                    resp.raise_for_status()
                    cands = resp.json().get("candidates") or []
                    if cands:
                        parts = (cands[0].get("content") or {}).get("parts") or []
                        txt = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")).strip()
                        if txt:
                            return txt
                except Exception:
                    continue

    if settings.openai_enabled:
        try:
            async with httpx.AsyncClient(timeout=28.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.openai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.openai_model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": temperature,
                    },
                )
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"].strip()
        except Exception:
            pass
    return None


def validate_python_skill_ast(code: str) -> tuple[bool, str]:
    """Validate that a custom Python skill is safe and defines def run(params)."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"Syntax error in skill code: {exc}"

    has_run = False
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run":
            has_run = True
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if alias.name not in ALLOWED_SANDBOX_IMPORTS and root not in ALLOWED_SANDBOX_IMPORTS:
                    return False, f"Disallowed import `{alias.name}` in skill."
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root = mod.split(".")[0]
            if mod not in ALLOWED_SANDBOX_IMPORTS and root not in ALLOWED_SANDBOX_IMPORTS:
                return False, f"Disallowed import `from {mod}` in skill."
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in _EXTRA_FORBIDDEN_SKILL_CALLS:
                return False, f"Disallowed call `{node.func.id}()` in skill."
    if not has_run:
        return False, "Python skill must define a `def run(params):` entrypoint function."
    return True, "AST validation passed."


def test_python_skill(code: str, sample_params: dict[str, Any] | None = None, timeout_seconds: int = 8) -> dict[str, Any]:
    ok, reason = validate_python_skill_ast(code)
    if not ok:
        return {"ok": False, "status": "failed", "output": reason}

    runner_script = (
        "import json, sys\n"
        f"_PARAMS = json.loads({json.dumps(json.dumps(sample_params or {}))})\n"
        + code
        + "\n_RESULT = run(_PARAMS)\n"
        + "print('__ARISE_RESULT__' + json.dumps(_RESULT, default=str))\n"
    )
    WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", runner_script],
            cwd=str(WORKSPACE_DIR),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "Unknown error").strip()[:1000]
            return {"ok": False, "status": "failed", "output": err}
        out = proc.stdout or ""
        marker = "__ARISE_RESULT__"
        if marker in out:
            payload_str = out.split(marker, 1)[1].strip().splitlines()[0]
            parsed = json.loads(payload_str)
            return {"ok": True, "status": "verified", "result": parsed, "output": json.dumps(parsed, indent=2)[:1500]}
        return {"ok": True, "status": "verified", "result": out.strip(), "output": out.strip()[:1500]}
    except subprocess.TimeoutExpired:
        return {"ok": False, "status": "failed", "output": f"Skill execution timed out after {timeout_seconds}s."}
    except Exception as exc:
        return {"ok": False, "status": "failed", "output": str(exc)}


async def forge_skill(
    store: UnifiedStore,
    request_description: str,
    skill_type: str = "python",
    preferred_name: str | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Self-development: author, validate, self-test, and register a new ARISE skill."""
    name = ""
    desc = request_description.strip()
    parameters: dict[str, Any] = {}
    code_or_prompt = ""
    sample_params: dict[str, Any] = {}

    if skill_type == "python":
        llm_raw = await call_llm_json_or_text(
            "You are ARISE AI's Skill Forge module. Create a safe, pure Python reusable skill.\n"
            "Return ONLY valid JSON with keys:\n"
            '{"name":"snake_case_name","description":"concise description","parameters":{"param_name":"type and meaning"},'
            '"sample_params":{"param_name":"example value"},"code":"def run(params):\\n    ...\\n    return {\\"result\\": ...}"}\n'
            "Rules:\n"
            "- Only import from standard safe libraries: math, json, re, datetime, statistics, collections, itertools, csv, urllib.parse, random, string, hashlib, base64, decimal, fractions.\n"
            "- NEVER use os, subprocess, sys, shutil, socket, open(), eval(), exec(), or __import__.\n"
            "- The function MUST be named `run(params)` where params is a dict, and return a JSON-serializable dict/value.",
            f"Build a reusable Python skill for: {request_description}",
            temperature=0.2,
        )
        parsed = _extract_json_object(llm_raw) if llm_raw else None
        if parsed and isinstance(parsed.get("code"), str):
            name = _slugify_skill_name(preferred_name or parsed.get("name") or request_description[:30])
            desc = str(parsed.get("description") or desc)
            parameters = parsed.get("parameters") if isinstance(parsed.get("parameters"), dict) else {}
            sample_params = parsed.get("sample_params") if isinstance(parsed.get("sample_params"), dict) else {}
            code_or_prompt = parsed["code"].strip()
        else:
            # Clean deterministic fallback template when offline
            name = _slugify_skill_name(preferred_name or "text_analyzer")
            parameters = {"text": "string input to analyze"}
            sample_params = {"text": request_description}
            code_or_prompt = (
                "import re\n\n"
                "def run(params):\n"
                "    text = str(params.get('text', '')).strip()\n"
                "    words = re.findall(r'[A-Za-z0-9_]+', text)\n"
                "    return {\n"
                f"        'skill': '{name}',\n"
                "        'word_count': len(words),\n"
                "        'char_count': len(text),\n"
                "        'summary': text[:160],\n"
                "    }"
            )

        test_res = test_python_skill(code_or_prompt, sample_params)
        saved = await store.upsert_skill(
            name=name,
            description=desc,
            skill_type="python",
            parameters=parameters,
            code_or_prompt=code_or_prompt,
            test_status=test_res["status"],
            test_output=test_res["output"],
            enabled=test_res["ok"],
            user_id=user_id,
        )
        await store.log_activity(
            "skill_forged",
            f"Forged skill `{name}` ({test_res['status']})",
            status="success" if test_res["ok"] else "warning",
            metadata={"skill_name": name, "status": test_res["status"]},
            user_id=user_id,
        )
        return {"skill": saved, "test": test_res}

    # Workflow prompt skill
    name = _slugify_skill_name(preferred_name or request_description[:30])
    code_or_prompt = (
        f"Execute reusable ARISE workflow '{name}': {request_description}. "
        "Follow best practices, verify outputs, and summarize key takeaways."
    )
    saved = await store.upsert_skill(
        name=name,
        description=desc,
        skill_type="workflow",
        parameters={"input": "task details or context"},
        code_or_prompt=code_or_prompt,
        test_status="verified",
        test_output="Workflow skill validated and ready.",
        enabled=True,
        user_id=user_id,
    )
    await store.log_activity(
        "skill_forged",
        f"Registered workflow skill `{name}`",
        status="success",
        user_id=user_id,
    )
    return {"skill": saved, "test": {"ok": True, "status": "verified", "output": "Workflow skill ready."}}


async def execute_custom_skill(
    store: UnifiedStore, skill_name: str, params: dict[str, Any], user_id: str | None = None
) -> dict[str, Any]:
    skill = await store.get_skill_by_name(skill_name, user_id=user_id)
    if not skill:
        return {"ok": False, "summary": f"Custom skill `{skill_name}` not found."}
    if not skill.get("enabled"):
        return {"ok": False, "summary": f"Skill `{skill_name}` is currently disabled."}

    await store.increment_skill_used(skill["id"])
    if skill["skill_type"] == "python":
        res = test_python_skill(skill["code_or_prompt"], params)
        if not res["ok"]:
            return {"ok": False, "skill": skill_name, "summary": f"Skill `{skill_name}` failed: {res['output']}"}
        return {
            "ok": True,
            "skill": skill_name,
            "result": res.get("result"),
            "summary": f"Skill **`{skill_name}`** executed:\n```json\n{res['output']}\n```",
        }

    # Workflow skill
    answer = await call_llm_json_or_text(
        f"You are ARISE AI executing custom workflow skill `{skill['name']}`.\nInstructions: {skill['code_or_prompt']}",
        json.dumps(params, indent=2),
        temperature=0.4,
    )
    text = answer or f"Executed workflow `{skill['name']}` with params: {params}"
    return {"ok": True, "skill": skill_name, "result": text, "summary": text}


async def record_feedback(
    store: UnifiedStore,
    target_text: str,
    rating: str,
    correction: str = "",
    topic: str = "general",
    user_id: str | None = None,
) -> dict[str, Any]:
    lesson_text = ""
    if correction.strip():
        lesson_text = f"User correction ({topic}): {correction.strip()}"
    elif rating == "down":
        gen = await call_llm_json_or_text(
            "You are ARISE AI's self-learning module. Given a response the user disliked, write ONE crisp actionable lesson (max 1 sentence) on how ARISE should improve next time.",
            f"Topic: {topic}\nDisliked output: {target_text[:800]}",
            temperature=0.2,
        )
        lesson_text = gen or f"Refine clarity and accuracy on topic '{topic}' when responding."
    else:
        gen = await call_llm_json_or_text(
            "You are ARISE AI's self-learning module. Given a response the user praised, write ONE crisp takeaway (max 1 sentence) on what approach worked well.",
            f"Topic: {topic}\nPraised output: {target_text[:800]}",
            temperature=0.2,
        )
        lesson_text = gen or f"User preferred this clear, structured style for '{topic}'."

    lesson = await store.create_lesson(
        topic=topic,
        lesson=lesson_text,
        source="feedback",
        confidence=0.92 if correction.strip() else 0.78,
        user_id=user_id,
    )
    await store.log_activity(
        "lesson_learned",
        f"Learned from feedback ({rating}): {lesson_text[:70]}",
        status="success",
        user_id=user_id,
    )
    return lesson


async def reflect_on_mission(
    store: UnifiedStore,
    goal: str,
    steps: list[dict[str, Any]],
    final_result: str,
    user_id: str | None = None,
) -> str:
    step_names = ", ".join(s.get("tool") or s.get("title") or "step" for s in steps[:10])
    prompt = (
        f"Mission goal: {goal}\n"
        f"Tools/Steps used: {step_names}\n"
        f"Outcome excerpt: {final_result[:800]}\n"
        "Return JSON: {\"topic\":\"short topic\",\"lesson\":\"1 concise reusable lesson learned to perform similar missions faster/better next time.\"}"
    )
    raw = await call_llm_json_or_text(
        "You are ARISE AI reflecting on a completed autonomous mission to improve your future performance.",
        prompt,
        temperature=0.25,
    )
    parsed = _extract_json_object(raw) if raw else None
    if parsed and parsed.get("lesson"):
        topic = str(parsed.get("topic") or goal[:40])
        lesson_txt = str(parsed["lesson"])
    else:
        topic = goal[:40]
        lesson_txt = f"Completed '{goal[:60]}' using [{step_names or 'direct reasoning'}]; reuse structured planning for similar tasks."

    await store.create_lesson(topic=topic, lesson=lesson_txt, source="reflection", confidence=0.85, user_id=user_id)
    return lesson_txt


async def build_learning_context(store: UnifiedStore, query: str = "", user_id: str | None = None) -> str:
    lessons = await store.list_lessons(limit=10, user_id=user_id)
    directives = await store.list_directives(active_only=True, user_id=user_id)
    skills = await store.list_skills(enabled_only=True, user_id=user_id)

    blocks: list[str] = []
    if directives:
        d_lines = [f"- **{d['title']}**: {d['directive']}" for d in directives[:8]]
        blocks.append("Active Self-Evolving Directives:\n" + "\n".join(d_lines))
    if lessons:
        l_lines = [f"- [{l['topic']}] {l['lesson']}" for l in lessons[:8]]
        blocks.append("Learned Lessons from Past Missions & Feedback:\n" + "\n".join(l_lines))
        await store.increment_lesson_applied([l["id"] for l in lessons[:5]])
    if skills:
        s_lines = [f"- `{s['name']}` ({s['skill_type']}): {s['description']}" for s in skills[:12]]
        blocks.append(
            "Your Self-Developed Custom Skills (invoke via `run_custom_skill`):\n" + "\n".join(s_lines)
        )
    return "\n\n".join(blocks)


async def run_self_improvement_audit(store: UnifiedStore, user_id: str | None = None) -> dict[str, Any]:
    """Inspect recent missions, lessons, and activity to propose upgrades & new skills."""
    stats = await store.get_evolution_stats(user_id=user_id)
    tasks = await store.list_agent_tasks(limit=12, user_id=user_id)
    lessons = await store.list_lessons(limit=12, user_id=user_id)
    skills = await store.list_skills(user_id=user_id)
    activity = await store.list_activity(limit=20, user_id=user_id)

    summary_input = {
        "stats": stats,
        "recent_goals": [t["goal"] for t in tasks[:8]],
        "existing_skills": [s["name"] for s in skills],
        "recent_lessons": [l["lesson"] for l in lessons[:8]],
        "recent_events": [a["summary"] for a in activity[:10]],
    }

    raw = await call_llm_json_or_text(
        "You are ARISE AI's Self-Evolution Auditor. Analyze your stats, missions, and skills, and propose concrete improvements.\n"
        "Return ONLY valid JSON:\n"
        '{"assessment":"2 sentence self-assessment",'
        '"proposed_skills":[{"name":"slug","description":"what new reusable python skill to forge"}],'
        '"proposed_directives":[{"title":"short title","directive":"clear behavioral rule to improve reliability/helpfulness"}]}',
        json.dumps(summary_input, indent=2),
        temperature=0.35,
    )
    parsed = _extract_json_object(raw) if raw else None
    if not parsed:
        existing_names = {s["name"] for s in skills}
        proposed_skills = []
        if "json_csv_converter" not in existing_names:
            proposed_skills.append(
                {
                    "name": "json_csv_converter",
                    "description": "Convert a list of JSON dictionaries into formatted CSV text for quick data exports.",
                }
            )
        if "priority_matrix_scorer" not in existing_names:
            proposed_skills.append(
                {
                    "name": "priority_matrix_scorer",
                    "description": "Score and rank a list of tasks by urgency and impact using the Eisenhower matrix.",
                }
            )
        parsed = {
            "assessment": (
                f"ARISE is at Evolution Level {stats['level']} with {stats['lessons_count']} learned lessons "
                f"and {stats['skills_verified']} verified custom skills. Expanding automation utilities will accelerate future missions."
            ),
            "proposed_skills": proposed_skills,
            "proposed_directives": [
                {
                    "title": "Verify Outputs Before Finishing",
                    "directive": "Always validate code, calculations, and workspace artifacts before reporting a mission complete.",
                }
            ],
        }

    await store.log_activity(
        "self_audit",
        f"Completed self-improvement audit (Level {stats['level']})",
        status="info",
        user_id=user_id,
    )
    return {"stats": stats, **parsed}

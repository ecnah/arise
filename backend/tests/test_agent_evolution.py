from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_TMP_DIR = tempfile.mkdtemp(prefix="arise_agent_test_")
os.environ["SQLITE_PATH"] = str(Path(_TMP_DIR) / "test_agent.db")
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_SECRET_KEY"] = ""
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""

from backend.main import app  # noqa: E402
from backend.services.agent_tools import (  # noqa: E402
    read_workspace_file,
    run_python_sandbox,
    write_workspace_file,
)
from backend.services.self_dev import validate_python_skill_ast  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_python_sandbox_security_and_execution():
    # Allowed safe code
    ok_res = run_python_sandbox("import math\nprint(int(math.sqrt(144)) * 3)")
    assert ok_res["ok"] is True
    assert "36" in ok_res["stdout"]

    # Blocked dangerous imports & builtins
    blocked_os = run_python_sandbox("import os\nprint(os.listdir('.'))")
    assert blocked_os["ok"] is False
    assert "blocked" in blocked_os["summary"].lower()

    blocked_sub = run_python_sandbox("import subprocess\nsubprocess.run(['dir'])")
    assert blocked_sub["ok"] is False

    blocked_eval = run_python_sandbox("print(eval('2+2'))")
    assert blocked_eval["ok"] is False


def test_workspace_file_tools():
    wr = write_workspace_file("unit_test_note.txt", "ARISE workspace artifact check")
    assert wr["ok"] is True
    rd = read_workspace_file("unit_test_note.txt")
    assert rd["ok"] is True
    assert "ARISE workspace artifact check" in rd["content"]

    # Path traversal blocked
    bad = write_workspace_file("../escape.txt", "nope")
    assert bad["ok"] is False


def test_skill_ast_and_forge_lifecycle(client: TestClient):
    # AST blocks unsafe skill
    safe_ok, _ = validate_python_skill_ast("def run(params):\n    return {'x': 1}")
    assert safe_ok is True
    unsafe_ok, _ = validate_python_skill_ast("import os\ndef run(params):\n    return {}")
    assert unsafe_ok is False

    # Forge offline fallback skill -> auto-tested & registered
    forged = client.post(
        "/api/skills/forge",
        json={"description": "Analyze text words and character counts", "skill_type": "python", "preferred_name": "test_word_stats"},
    )
    assert forged.status_code == 200
    data = forged.json()
    assert data["skill"]["name"] == "test_word_stats"
    assert data["skill"]["test_status"] == "verified"

    sid = data["skill"]["id"]
    run_resp = client.post(f"/api/skills/{sid}/run", json={"params": {"text": "Arise agent evolving now"}})
    assert run_resp.status_code == 200
    assert run_resp.json()["ok"] is True
    assert run_resp.json()["result"]["word_count"] == 4

    # Cleanup
    assert client.delete(f"/api/skills/{sid}").json()["deleted"] is True


def test_learning_directives_and_audit(client: TestClient):
    lesson = client.post(
        "/api/learning/lessons",
        json={"topic": "responses", "lesson": "Always summarize action items at the end.", "source": "user_taught"},
    ).json()
    assert lesson["id"]

    directive = client.post(
        "/api/directives",
        json={"title": "Be Proactive", "directive": "Suggest next logical step after finishing any task."},
    ).json()
    assert directive["active"] is True

    audit = client.post("/api/evolution/audit").json()
    assert "assessment" in audit
    assert "proposed_skills" in audit
    assert "stats" in audit

    stats = client.get("/api/learning/stats").json()
    assert stats["lessons_count"] >= 1
    assert stats["directives_active"] >= 1
    assert stats["level"] >= 1

    assert client.delete(f"/api/learning/lessons/{lesson['id']}").json()["deleted"] is True
    assert client.delete(f"/api/directives/{directive['id']}").json()["deleted"] is True


def test_autonomous_agent_mission_lifecycle(client: TestClient):
    resp = client.post("/api/agent/tasks", json={"goal": "Calculate 25% of 400"})
    assert resp.status_code == 200
    tid = resp.json()["id"]

    # Wait briefly for background mission to finish
    final_task = None
    for _ in range(30):
        t = client.get(f"/api/agent/tasks/{tid}").json()
        if t["status"] in ("completed", "failed", "cancelled", "awaiting_confirmation"):
            final_task = t
            break
        time.sleep(0.15)

    assert final_task is not None
    assert final_task["status"] == "completed"
    assert len(final_task["steps"]) >= 1
    assert "100" in final_task["final_result"]
    assert final_task["reflection"]

    fb = client.post(
        f"/api/agent/tasks/{tid}/feedback",
        json={"rating": "up", "correction": "Great crisp output!"},
    )
    assert fb.status_code == 200
    assert fb.json()["task"]["feedback"] == "up"
    assert client.delete(f"/api/agent/tasks/{tid}").json()["deleted"] is True

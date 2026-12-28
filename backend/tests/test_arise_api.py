from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Use isolated temp SQLite database for tests so real user data stays clean
_TMP_DIR = tempfile.mkdtemp(prefix="arise_test_")
os.environ["SQLITE_PATH"] = str(Path(_TMP_DIR) / "test_arise.db")
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_SECRET_KEY"] = ""
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""

from backend.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_and_telemetry(client: TestClient):
    h = client.get("/api/health")
    assert h.status_code == 200
    data = h.json()
    assert data["status"] == "online"
    assert data["system"] == "ARISE AI"
    assert data["engine_mode"] == "hybrid_local"
    assert data["wake_word_config"]["wake_word"] == "arise"

    s = client.get("/api/system/stats")
    assert s.status_code == 200
    stats = s.json()
    assert "cpu_percent" in stats
    assert "memory_percent" in stats
    assert "disk_percent" in stats


def test_exact_personality_responses(client: TestClient):
    r1 = client.post("/api/chat", json={"message": "Arise", "source": "wake"}).json()
    assert r1["assistant_message"]["content"] == "At your service. What can I do for you?"
    assert r1["should_sleep"] is False

    r2 = client.post("/api/chat", json={"message": "Go to sleep", "source": "voice"}).json()
    assert r2["assistant_message"]["content"] == "Going into standby mode. Call me whenever you need me."
    assert r2["should_sleep"] is True

    r3 = client.post("/api/chat", json={"message": "Who are you?", "source": "text"}).json()
    assert r3["assistant_message"]["content"] == "I am ARISE, your personal intelligent assistant. I am here to make your life easier."

    r4 = client.post("/api/chat", json={"message": "What time is it?", "source": "text"}).json()
    assert "current local time is" in r4["assistant_message"]["content"].lower()

    r5 = client.post("/api/chat", json={"message": "Help", "source": "text"}).json()
    assert r5["assistant_message"]["content"] == "Certainly. Tell me what you need, and I'll help you get it done."


def test_calculator_and_memory_nl(client: TestClient):
    rc = client.post("/api/chat", json={"message": "Calculate 15% of 200", "source": "text"}).json()
    assert "30" in rc["assistant_message"]["content"]

    rn = client.post("/api/chat", json={"message": "My name is Alex", "source": "text"}).json()
    assert "Alex" in rn["assistant_message"]["content"]

    rr = client.post("/api/chat", json={"message": "What is my name?", "source": "text"}).json()
    assert "Alex" in rr["assistant_message"]["content"]


def test_memory_crud(client: TestClient):
    created = client.post(
        "/api/memories",
        json={"category": "preference", "title": "Theme", "content": "Electric cyan HUD", "tags": ["ui"]},
    )
    assert created.status_code == 200
    mid = created.json()["id"]

    listing = client.get("/api/memories?category=preference").json()
    assert any(m["id"] == mid for m in listing)

    updated = client.put(f"/api/memories/{mid}", json={"content": "Cyan and Amber HUD"}).json()
    assert updated["content"] == "Cyan and Amber HUD"

    deleted = client.delete(f"/api/memories/{mid}").json()
    assert deleted["deleted"] is True


def test_reminders_calendar_and_projects(client: TestClient):
    rem = client.post(
        "/api/reminders",
        json={"title": "Review architecture", "due_at": "2030-01-01T10:00:00Z", "priority": "high"},
    ).json()
    assert rem["completed"] is False

    rem_upd = client.put(f"/api/reminders/{rem['id']}", json={"completed": True}).json()
    assert rem_upd["completed"] is True
    assert client.delete(f"/api/reminders/{rem['id']}").json()["deleted"] is True

    ev = client.post(
        "/api/calendar",
        json={
            "title": "Design Sync",
            "start_at": "2030-01-02T14:00:00Z",
            "end_at": "2030-01-02T15:00:00Z",
        },
    ).json()
    assert client.delete(f"/api/calendar/{ev['id']}").json()["deleted"] is True

    proj = client.post("/api/projects", json={"name": "ARISE Mobile", "progress": 25}).json()
    assert proj["progress"] == 25
    assert client.delete(f"/api/projects/{proj['id']}").json()["deleted"] is True


def test_sensitive_action_confirmation_gate(client: TestClient):
    resp = client.post("/api/chat", json={"message": "Delete file nonexistent_demo_file.tmp", "source": "text"}).json()
    conf = resp["pending_confirmation"]
    assert conf is not None
    assert conf["action_type"] == "delete_file"
    assert conf["status"] == "pending"

    # Deny cleans it up without executing
    deny = client.post(f"/api/confirmations/{conf['id']}", json={"approved": False}).json()
    assert deny["status"] == "denied"

    # Command confirmation gate: approve & execute harmless echo
    cmd_resp = client.post("/api/chat", json={"message": "run command Write-Output ARISE_OK", "source": "text"}).json()
    cconf = cmd_resp["pending_confirmation"]
    assert cconf is not None
    approve = client.post(f"/api/confirmations/{cconf['id']}", json={"approved": True}).json()
    assert approve["status"] == "executed"
    assert "ARISE_OK" in approve["message"]


def test_document_summary_and_pdf_report(client: TestClient):
    sample_txt = (
        b"ARISE AI is a personal intelligent voice assistant inspired by futuristic HUD systems. "
        b"It supports hands-free wake word activation, persistent memory, scheduling, and document summarization. "
        b"Privacy and explicit confirmation for sensitive actions are core design pillars."
    )
    sum_resp = client.post(
        "/api/documents/summarize",
        files={"file": ("overview.txt", io.BytesIO(sample_txt), "text/plain")},
    )
    assert sum_resp.status_code == 200
    assert sum_resp.json()["word_count"] > 20

    rep_resp = client.post(
        "/api/reports/generate",
        json={"title": "Test Executive Brief", "topic": "Voice Assistant Architecture"},
    )
    assert rep_resp.status_code == 200
    dl_url = rep_resp.json()["download_url"]
    pdf = client.get(dl_url)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")


def test_websocket_roundtrip(client: TestClient):
    with client.websocket_connect("/ws/assistant") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "connected"
        assert hello["state"] == "STANDBY"

        ws.send_json({"type": "chat", "message": "Arise", "source": "wake"})
        thinking = ws.receive_json()
        assert thinking["type"] == "state"
        assert thinking["state"] == "THINKING"

        reply = ws.receive_json()
        assert reply["type"] == "chat_response"
        assert reply["payload"]["assistant_message"]["content"] == "At your service. What can I do for you?"


def test_voice_transcribe_offline_fallback(client: TestClient):
    fake_audio = b"RIFF" + b"\x00" * 400
    r = client.post(
        "/api/voice/transcribe",
        files={"file": ("cmd.wav", io.BytesIO(fake_audio), "audio/wav")},
    )
    assert r.status_code == 503
    assert r.json()["fallback"] == "browser_speech_recognition"

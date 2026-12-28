# ARISE AI — Personal Intelligent Voice Assistant

A full-stack, futuristic, JARVIS-inspired personal AI assistant with hands-free **"ARISE"** wake-word activation, continuous voice conversations, natural male/female voice synthesis, real-time WebSocket telemetry, personal memory vault, scheduling & project management, PDF/DOCX summarization, ReportLab PDF report generation, permission-gated Windows computer control, and optional OpenAI + Supabase PostgreSQL integration.

## Features

- **Hands-Free Wake Word ("ARISE"):** Local browser-based continuous listening for `"Arise"`, responding with `"At your service. What can I do for you?"`, staying in continuous conversation until `"Go to sleep"`, plus manual orb activation and mute controls.
- **4 Core AI States:** Animated dual-tone cyan & amber-gold circular HUD core (`STANDBY`, `LISTENING`, `THINKING`, `SPEAKING`) with a 3D rotating particle sphere and real-time voice waveform.
- **Natural Voice Interaction:** Male & female voice options, adjustable speed and volume, interrupt/barge-in while speaking (`Esc` or click core), and Read Aloud for messages, summaries, and reports. Uses OpenAI Whisper/TTS automatically when `OPENAI_API_KEY` is configured, falling back seamlessly to browser Web Speech APIs.
- **Personal Assistant Capabilities:**
  - Live web search (DuckDuckGo)
  - Live weather (Open-Meteo, no key required)
  - Global & Tech news headlines (RSS)
  - Safe AST calculator & percentages
  - Language translation (MyMemory / OpenAI)
  - Email drafting helper
  - Reminders (with proactive WebSocket announcements), Calendar Events, Daily Briefing & Projects
  - Document summarization (PDF, DOCX, TXT, MD, code) & downloadable PDF report generation
- **Computer Control & Safety Gate:** Launch allowlisted Windows apps (`notepad`, `calculator`, `chrome`, `edge`, `vscode`, `explorer`, `terminal`, `settings`), open websites & folders, and list files. Sensitive actions (`delete_file`, `run_command`, `send_email`, `lock workstation`) **always** require explicit user approval in the HUD confirmation card.
- **Persistent AI Memory Vault:** View, search, add, edit, and delete memories (preferred name, preferences, projects, notes, instructions).
- **Zero-Config Local Mode + Cloud Upgrade:** Works out of the box with local SQLite (`backend/data/arise.db`) and Hybrid Local NLP router. Add `OPENAI_API_KEY` and Supabase credentials to `.env` to upgrade to GPT-4o tool calling, Whisper/TTS, and multi-device Supabase Auth + PostgreSQL (with strict RLS policies).

## Quick Start

From the project root (`c:\Users\ADMIN\Desktop\ai`):

```powershell
# Run both backend and frontend together
npm.cmd run dev
# (or: .\start-arise.ps1)
```

Or launch manually in two terminals:

```powershell
# Terminal 1 — Backend (FastAPI + WebSocket)
npm.cmd run dev:backend

# Terminal 2 — Frontend (React + Vite + Tailwind + Framer Motion)
npm.cmd run dev:frontend
```

> **Note:** On PowerShell systems where `.ps1` script execution is restricted, use `npm.cmd` instead of `npm`.

Open **http://localhost:5173** (use **Google Chrome** or **Microsoft Edge** for best hands-free Web Speech API wake-word support).

## Optional Configuration (`.env`)

Copy `.env.example` to `.env` in the repo root:

- `OPENAI_API_KEY` — backend-only secret for GPT-4o tool calling, Whisper STT, and OpenAI TTS.
- `SUPABASE_URL` & `SUPABASE_SERVICE_ROLE_KEY` — backend-only PostgreSQL persistence (apply `supabase/migrations/001_arise_schema.sql` first).
- `VITE_SUPABASE_URL` & `VITE_SUPABASE_ANON_KEY` — safe public frontend Auth keys for optional Sign-In / Sign-Up.

> **Security:** Never place `OPENAI_API_KEY` or `SUPABASE_SERVICE_ROLE_KEY` inside `frontend/` or any `VITE_*` variable.

## Exact Protocol Responses

| Prompt | Response |
| --- | --- |
| `Arise` | `"At your service. What can I do for you?"` |
| `Go to sleep` | `"Going into standby mode. Call me whenever you need me."` |
| `Who are you?` | `"I am ARISE, your personal intelligent assistant. I am here to make your life easier."` |
| `What time is it?` | Current local time & date |
| `Help` | `"Certainly. Tell me what you need, and I'll help you get it done."` |

## Testing

```powershell
# Backend test suite
python -m pytest backend/tests/test_arise_api.py -v

# Frontend typecheck & production build
cd frontend; npm.cmd run build
```

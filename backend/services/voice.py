from __future__ import annotations

import base64
from typing import Any
import httpx

from backend.config import settings


def get_wake_word_config(wake_word: str = "arise") -> dict[str, Any]:
    word = wake_word.strip().lower() or "arise"
    return {
        "wake_word": word,
        "activation_response": "At your service. What can I do for you?",
        "sleep_phrase": "go to sleep",
        "sleep_response": "Going into standby mode. Call me whenever you need me.",
        "variants": [word, "a rise", "arises", "erise", "orise", "iris", "rise"],
        "engine": "dual_web_speech_and_gemini_audio",
        "gemini_stt_available": settings.gemini_enabled,
        "openai_stt_available": settings.openai_enabled,
        "openai_tts_available": settings.openai_enabled,
        "privacy": "Wake-word matching runs locally in your browser. Recorded audio is only sent for transcription when you speak in Gemini Mic mode.",
    }


def _normalize_audio_mime(content_type: str | None, filename: str | None) -> str:
    raw = (content_type or "").split(";", 1)[0].strip().lower()
    if raw in ("audio/webm", "audio/wav", "audio/x-wav", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/mp3", "audio/aac", "audio/flac"):
        return "audio/wav" if raw == "audio/x-wav" else ("audio/mp3" if raw == "audio/mpeg" else raw)
    fname = (filename or "").lower()
    if fname.endswith(".wav"):
        return "audio/wav"
    if fname.endswith(".ogg"):
        return "audio/ogg"
    if fname.endswith(".mp4") or fname.endswith(".m4a"):
        return "audio/mp4"
    if fname.endswith(".mp3"):
        return "audio/mp3"
    return "audio/webm"


async def transcribe_audio(file_bytes: bytes, filename: str, content_type: str | None = None) -> dict[str, Any]:
    if not file_bytes or len(file_bytes) < 200:
        return {"available": True, "text": "", "engine": "empty_clip"}

    # Primary: Google Gemini inline audio transcription (works in ALL browsers when Web Speech fails!)
    if settings.gemini_enabled:
        mime = _normalize_audio_mime(content_type, filename)
        b64 = base64.b64encode(file_bytes).decode("ascii")
        candidates = [settings.gemini_model, "gemini-flash-lite-latest", "gemini-3.5-flash-lite"]
        seen: set[str] = set()
        body = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                "You are a strict speech-to-text transcriber. Transcribe ONLY the exact words "
                                "spoken by the human in this audio clip with no commentary, quotes, or filler. "
                                "If the audio contains only silence, static, or unintelligible noise with no human speech, "
                                "output exactly: [SILENCE]"
                            )
                        },
                        {"inlineData": {"mimeType": mime, "data": b64}},
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "thinkingConfig": {"thinkingLevel": "MINIMAL"},
            },
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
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
                    if resp.status_code == 400 and "thinkingConfig" in body["generationConfig"]:
                        retry = {**body, "generationConfig": {"temperature": 0.0}}
                        resp = await client.post(
                            f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                            params={"key": settings.gemini_api_key},
                            json=retry,
                        )
                    if resp.status_code in (429, 500, 503, 504):
                        continue
                    resp.raise_for_status()
                    cands = resp.json().get("candidates") or []
                    if cands:
                        parts = (cands[0].get("content") or {}).get("parts") or []
                        raw_txt = " ".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")).strip()
                        cleaned_txt = raw_txt.strip(".\"' ")
                        if (
                            not cleaned_txt
                            or "[SILENCE]" in raw_txt.upper()
                            or all(ch in "0123456789:.- " for ch in cleaned_txt)
                        ):
                            return {"available": True, "text": "", "engine": "gemini_audio"}
                        return {"available": True, "text": raw_txt.strip(), "engine": "gemini_audio"}
                except Exception:
                    continue

    # Secondary: OpenAI Whisper STT
    if settings.openai_enabled:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                data={"model": settings.openai_stt_model},
                files={"file": (filename or "audio.webm", file_bytes, content_type or "audio/webm")},
            )
            resp.raise_for_status()
            text = resp.json().get("text", "").strip()
            return {"available": True, "text": text, "engine": "openai_whisper"}

    return {
        "available": False,
        "fallback": "browser_speech_recognition",
        "message": "No backend STT API key configured; using local browser speech recognition.",
    }


async def synthesize_speech(text: str, voice_gender: str = "male", speed: float = 1.0) -> bytes | None:
    if not settings.openai_enabled:
        return None
    voice = "onyx" if voice_gender == "male" else "nova"
    clamped_speed = max(0.5, min(2.0, float(speed)))
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            "https://api.openai.com/v1/audio/speech",
            headers={
                "Authorization": f"Bearer {settings.openai_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.openai_tts_model,
                "voice": voice,
                "input": text[:4096],
                "speed": clamped_speed,
                "response_format": "mp3",
            },
        )
        resp.raise_for_status()
        return resp.content

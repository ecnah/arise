from __future__ import annotations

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
        "variants": [word, "a rise", "arises", "erise", "orise"],
        "engine": "local_browser_stream",
        "openai_stt_available": settings.openai_enabled,
        "openai_tts_available": settings.openai_enabled,
        "privacy": "Wake-word matching runs locally in your browser. Audio is never recorded or uploaded in standby mode.",
    }


async def transcribe_audio(file_bytes: bytes, filename: str, content_type: str | None = None) -> dict[str, Any]:
    if not settings.openai_enabled:
        return {
            "available": False,
            "fallback": "browser_speech_recognition",
            "message": "OpenAI Whisper API key is not configured; using local browser speech recognition.",
        }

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

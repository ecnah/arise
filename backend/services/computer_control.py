from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.parse
import uuid
import webbrowser
from pathlib import Path
from typing import Any

from backend.models import PendingConfirmation, utc_now_iso


# Strict allowlist of desktop applications (no shell=True)
_APP_ALLOWLIST: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "calc": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "file explorer": ["explorer.exe"],
    "paint": ["mspaint.exe"],
    "task manager": ["taskmgr.exe"],
    "taskmgr": ["taskmgr.exe"],
    "terminal": ["wt.exe"],
    "windows terminal": ["wt.exe"],
    "cmd": ["cmd.exe"],
    "command prompt": ["cmd.exe"],
    "powershell": ["powershell.exe"],
    "vscode": ["cmd.exe", "/c", "code"],
    "vs code": ["cmd.exe", "/c", "code"],
    "code": ["cmd.exe", "/c", "code"],
    "chrome": ["cmd.exe", "/c", "start", "", "chrome"],
    "google chrome": ["cmd.exe", "/c", "start", "", "chrome"],
    "edge": ["cmd.exe", "/c", "start", "", "msedge"],
    "microsoft edge": ["cmd.exe", "/c", "start", "", "msedge"],
    "browser": ["cmd.exe", "/c", "start", "", "https://www.google.com"],
    "settings": ["cmd.exe", "/c", "start", "", "ms-settings:"],
}

_TTL_SECONDS = 300


def _resolve_folder(folder_name: str) -> Path | None:
    home = Path.home()
    key = folder_name.strip().lower().strip("'\"")
    shortcuts = {
        "desktop": home / "Desktop",
        "downloads": home / "Downloads",
        "download": home / "Downloads",
        "documents": home / "Documents",
        "docs": home / "Documents",
        "pictures": home / "Pictures",
        "music": home / "Music",
        "videos": home / "Videos",
        "home": home,
        "workspace": Path(__file__).resolve().parent.parent.parent,
        "project": Path(__file__).resolve().parent.parent.parent,
    }
    if key in shortcuts:
        return shortcuts[key]
    p = Path(folder_name.strip("'\""))
    if p.exists() and p.is_dir():
        return p
    return None


class ComputerControlService:
    """Permission-gated computer control with mandatory confirmation for sensitive actions."""

    def __init__(self) -> None:
        self._pending: dict[str, tuple[PendingConfirmation, float]] = {}

    def _cleanup_expired(self) -> None:
        now = time.monotonic()
        expired = [k for k, (_, ts) in self._pending.items() if now - ts > _TTL_SECONDS]
        for k in expired:
            del self._pending[k]

    def queue_confirmation(
        self,
        action_type: str,
        title: str,
        description: str,
        payload: dict[str, Any],
        risk_level: str = "high",
    ) -> PendingConfirmation:
        self._cleanup_expired()
        cid = str(uuid.uuid4())
        conf = PendingConfirmation(
            id=cid,
            action_type=action_type,  # type: ignore[arg-type]
            risk_level=risk_level,  # type: ignore[arg-type]
            title=title,
            description=description,
            payload=payload,
            status="pending",
            created_at=utc_now_iso(),
        )
        self._pending[cid] = (conf, time.monotonic())
        return conf

    def list_pending(self) -> list[PendingConfirmation]:
        self._cleanup_expired()
        return [c for c, _ in self._pending.values() if c.status == "pending"]

    def resolve_confirmation(self, confirmation_id: str, approved: bool) -> dict[str, Any]:
        self._cleanup_expired()
        entry = self._pending.get(confirmation_id)
        if not entry:
            return {"found": False, "status": "expired", "message": "Confirmation request not found or expired."}
        conf, _ = entry
        if conf.status != "pending":
            return {"found": True, "confirmation": conf.model_dump(), "status": conf.status, "message": "Request was already processed."}

        if not approved:
            conf.status = "denied"
            del self._pending[confirmation_id]
            return {
                "found": True,
                "confirmation": conf.model_dump(),
                "status": "denied",
                "message": f"Understood. Cancelled **{conf.title}**. No changes were made.",
            }

        conf.status = "approved"
        result = self._execute_sensitive(conf)
        conf.status = "executed" if result.get("ok") else "failed"
        del self._pending[confirmation_id]
        return {
            "found": True,
            "confirmation": conf.model_dump(),
            "status": conf.status,
            "ok": result.get("ok", False),
            "message": result.get("message", ""),
        }

    def _execute_sensitive(self, conf: PendingConfirmation) -> dict[str, Any]:
        atype = conf.action_type
        payload = conf.payload

        if atype == "delete_file":
            raw_path = str(payload.get("path", "")).strip()
            target = Path(raw_path)
            if not target.is_absolute():
                target = Path.home() / "Desktop" / raw_path
            if not target.exists():
                return {"ok": False, "message": f"File not found: `{target}`."}
            if target.is_dir():
                return {"ok": False, "message": f"For safety, recursive folder deletion is blocked (`{target}`)."}
            try:
                target.unlink()
                return {"ok": True, "message": f"Deleted file `{target.name}` as confirmed."}
            except Exception as exc:
                return {"ok": False, "message": f"Failed to delete `{target.name}`: {exc}"}

        if atype == "run_command":
            command = str(payload.get("command", "")).strip()
            if not command:
                return {"ok": False, "message": "Empty command cannot be executed."}
            try:
                shell_bin = ["powershell.exe", "-NoProfile", "-Command", command] if sys.platform == "win32" else ["sh", "-c", command]
                proc = subprocess.run(shell_bin, capture_output=True, text=True, timeout=15)
                out = (proc.stdout or proc.stderr or "").strip()[:1200]
                return {
                    "ok": proc.returncode == 0,
                    "message": f"Executed approved command (exit {proc.returncode}):\n```text\n{out or '(no output)'}\n```",
                }
            except Exception as exc:
                return {"ok": False, "message": f"Command execution failed: {exc}"}

        if atype == "send_email":
            to = str(payload.get("to", ""))
            subject = str(payload.get("subject", "Message from ARISE"))
            body = str(payload.get("body", ""))
            mailto = f"mailto:{urllib.parse.quote(to)}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"
            try:
                webbrowser.open(mailto)
                return {
                    "ok": True,
                    "message": f"Opened your default mail client with the draft addressed to **{to}** so you can verify and hit Send.",
                }
            except Exception as exc:
                return {"ok": False, "message": f"Could not launch mail client: {exc}"}

        if atype == "system_power":
            action = str(payload.get("action", "lock")).lower()
            if sys.platform == "win32" and action == "lock":
                subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
                return {"ok": True, "message": "Workstation locked."}
            return {"ok": False, "message": f"Power action `{action}` is not supported on this host."}

        return {"ok": False, "message": f"Unknown sensitive action type: {atype}"}

    # ---------- Safe Permission-Checked Controls ----------
    def open_website(self, url: str) -> dict[str, Any]:
        target = url.strip()
        if not target.startswith(("http://", "https://")):
            target = "https://" + target
        parsed = urllib.parse.urlparse(target)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return {"ok": False, "message": f"Invalid website URL: `{url}`."}
        try:
            webbrowser.open(target)
            return {"ok": True, "url": target, "message": f"Opening **{parsed.netloc}** in your browser."}
        except Exception as exc:
            return {"ok": False, "message": f"Could not open website: {exc}"}

    def open_application(self, app_name: str) -> dict[str, Any]:
        key = app_name.strip().lower()
        cmd = _APP_ALLOWLIST.get(key)
        if not cmd:
            supported = ", ".join(sorted({"notepad", "calculator", "explorer", "chrome", "edge", "vscode", "terminal", "paint", "taskmgr", "settings"}))
            return {
                "ok": False,
                "message": f"`{app_name}` is not in the approved application allowlist. Supported apps: {supported}.",
            }
        try:
            if sys.platform == "win32":
                subprocess.Popen(cmd, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
            else:
                subprocess.Popen(cmd)
            return {"ok": True, "app": app_name, "message": f"Launching **{app_name.title()}** for you."}
        except Exception as exc:
            return {"ok": False, "message": f"Failed to launch {app_name}: {exc}"}

    def open_folder(self, folder_name: str) -> dict[str, Any]:
        folder = _resolve_folder(folder_name)
        if not folder or not folder.exists():
            return {"ok": False, "message": f"Could not locate folder `{folder_name}`."}
        try:
            if sys.platform == "win32":
                os.startfile(str(folder))
            else:
                subprocess.Popen(["xdg-open", str(folder)])
            return {"ok": True, "path": str(folder), "message": f"Opened folder **`{folder.name}`** (`{folder}`)."}
        except Exception as exc:
            return {"ok": False, "message": f"Could not open folder: {exc}"}

    def list_files(self, folder_name: str = "desktop", limit: int = 20) -> dict[str, Any]:
        folder = _resolve_folder(folder_name)
        if not folder or not folder.exists():
            return {"ok": False, "files": [], "message": f"Folder `{folder_name}` does not exist."}
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:limit]
            items = [{"name": e.name, "is_dir": e.is_dir()} for e in entries]
            if not items:
                return {"ok": True, "files": [], "message": f"`{folder}` is currently empty."}
            lines = [f"**Contents of `{folder}`** (showing {len(items)} items):"]
            for it in items:
                icon = "📁" if it["is_dir"] else "📄"
                lines.append(f"- {icon} {it['name']}")
            return {"ok": True, "files": items, "message": "\n".join(lines)}
        except Exception as exc:
            return {"ok": False, "files": [], "message": f"Could not read folder `{folder_name}`: {exc}"}


computer_control = ComputerControlService()

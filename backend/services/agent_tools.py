from __future__ import annotations

import ast
import html
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx

from backend.config import BACKEND_DIR


WORKSPACE_DIR = (
    Path("/tmp/arise_data/workspace").resolve()
    if os.environ.get("VERCEL")
    else (BACKEND_DIR / "data" / "workspace").resolve()
)
WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_SANDBOX_IMPORTS = {
    "math",
    "json",
    "re",
    "datetime",
    "statistics",
    "collections",
    "itertools",
    "csv",
    "urllib",
    "urllib.parse",
    "random",
    "string",
    "hashlib",
    "base64",
    "decimal",
    "fractions",
    "functools",
    "textwrap",
    "pathlib",
}

FORBIDDEN_CALL_NAMES = {"eval", "exec", "compile", "__import__", "input"}


def _safe_workspace_path(filename: str) -> Path | None:
    clean = filename.strip().replace("\\", "/").lstrip("/")
    if not clean or ".." in clean.split("/"):
        return None
    target = (WORKSPACE_DIR / clean).resolve()
    if target == WORKSPACE_DIR or WORKSPACE_DIR not in target.parents:
        return None
    return target


def validate_python_code(code: str) -> tuple[bool, str]:
    """Static AST security guard before executing agent Python snippets."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"Syntax error: {exc}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if alias.name not in ALLOWED_SANDBOX_IMPORTS and root_mod not in ALLOWED_SANDBOX_IMPORTS:
                    return False, f"Import blocked by sandbox security policy: `{alias.name}`"
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root_mod = mod.split(".")[0]
            if mod not in ALLOWED_SANDBOX_IMPORTS and root_mod not in ALLOWED_SANDBOX_IMPORTS:
                return False, f"Import blocked by sandbox security policy: `from {mod}`"
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALL_NAMES:
                return False, f"Call blocked by sandbox security policy: `{node.func.id}()`"
    return True, "ok"


async def fetch_webpage(url: str, max_chars: int = 8000) -> dict[str, Any]:
    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = "https://" + target
    try:
        async with httpx.AsyncClient(
            timeout=12.0,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 ARISE-AI-Agent/2.0"},
        ) as client:
            resp = await client.get(target)
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "")
            raw = resp.text
            if "html" in ctype.lower():
                raw = re.sub(r"(?is)<(script|style|noscript|svg).*?>.*?</\1>", " ", raw)
                raw = re.sub(r"(?s)<[^>]+>", " ", raw)
                raw = html.unescape(raw)
            text = re.sub(r"\s+", " ", raw).strip()[:max_chars]
            return {
                "ok": True,
                "url": str(resp.url),
                "chars": len(text),
                "text": text,
                "summary": f"Fetched **{len(text)}** characters from {resp.url}:\n\n{text[:1800]}",
            }
    except Exception as exc:
        return {"ok": False, "url": target, "error": str(exc), "summary": f"Could not fetch `{target}`: {exc}"}


def write_workspace_file(filename: str, content: str) -> dict[str, Any]:
    path = _safe_workspace_path(filename)
    if not path:
        return {"ok": False, "summary": f"Invalid workspace filename: `{filename}`."}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    rel = path.relative_to(WORKSPACE_DIR).as_posix()
    return {
        "ok": True,
        "filename": rel,
        "size": len(content.encode("utf-8")),
        "download_url": f"/api/workspace/files/{rel}",
        "summary": f"Saved workspace artifact **`{rel}`** ({len(content)} chars).",
    }


def read_workspace_file(filename: str) -> dict[str, Any]:
    path = _safe_workspace_path(filename)
    if not path or not path.exists() or not path.is_file():
        return {"ok": False, "summary": f"Workspace file `{filename}` not found."}
    content = path.read_text(encoding="utf-8", errors="replace")[:12000]
    rel = path.relative_to(WORKSPACE_DIR).as_posix()
    return {
        "ok": True,
        "filename": rel,
        "content": content,
        "summary": f"Contents of **`{rel}`**:\n```text\n{content[:3000]}\n```",
    }


def list_workspace_files() -> dict[str, Any]:
    WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    files: list[dict[str, Any]] = []
    for p in sorted(WORKSPACE_DIR.rglob("*")):
        if p.is_file():
            rel = p.relative_to(WORKSPACE_DIR).as_posix()
            st = p.stat()
            files.append(
                {
                    "filename": rel,
                    "size": st.st_size,
                    "download_url": f"/api/workspace/files/{rel}",
                }
            )
    if not files:
        return {"ok": True, "files": [], "summary": "Agent workspace is currently empty."}
    lines = ["**Agent Workspace Files:**"]
    for f in files[:30]:
        lines.append(f"- `{f['filename']}` ({f['size']} bytes)")
    return {"ok": True, "files": files, "summary": "\n".join(lines)}


def resolve_workspace_file(filename: str) -> Path | None:
    path = _safe_workspace_path(filename)
    if not path or not path.exists() or not path.is_file():
        return None
    return path


def run_python_sandbox(code: str, timeout_seconds: int = 12) -> dict[str, Any]:
    ok, reason = validate_python_code(code)
    if not ok:
        return {"ok": False, "error": reason, "summary": f"Sandbox blocked execution: {reason}"}
    WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", code],
            cwd=str(WORKSPACE_DIR),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            encoding="utf-8",
            errors="replace",
        )
        stdout = (proc.stdout or "").strip()[:4000]
        stderr = (proc.stderr or "").strip()[:2000]
        if proc.returncode != 0:
            return {
                "ok": False,
                "stdout": stdout,
                "stderr": stderr,
                "exit_code": proc.returncode,
                "summary": f"Python sandbox exited with code {proc.returncode}:\n```text\n{stderr or stdout}\n```",
            }
        return {
            "ok": True,
            "stdout": stdout,
            "stderr": stderr,
            "exit_code": 0,
            "summary": f"Python sandbox result:\n```text\n{stdout or '(completed with no printed output)'}\n```",
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout", "summary": f"Python sandbox timed out after {timeout_seconds}s."}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "summary": f"Python sandbox error: {exc}"}

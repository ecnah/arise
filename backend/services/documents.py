from __future__ import annotations

import io
import re
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from docx import Document as DocxDocument
from pypdf import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, HRFlowable

from backend.config import settings


_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "your", "have", "are", "was", "were",
    "will", "been", "being", "into", "than", "then", "also", "more", "some", "such", "only",
    "very", "just", "over", "about", "after", "before", "between", "through", "during", "while",
    "where", "which", "their", "there", "these", "those", "could", "would", "should", "can",
    "not", "but", "all", "any", "each", "other", "our", "out", "has", "had", "its", "may",
}


def extract_text_from_upload(filename: str, content: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(p.strip() for p in pages if p.strip())
    if ext == ".docx":
        doc = DocxDocument(io.BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    # Default: UTF-8 text / markdown / json / csv / code
    return content.decode("utf-8", errors="replace")


def _extractive_summarize(text: str, max_sentences: int = 5) -> dict[str, Any]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    words = re.findall(r"[A-Za-z0-9']+", cleaned)
    word_count = len(words)
    if not cleaned:
        return {"summary": "The document appears to be empty or contains no readable text.", "key_points": [], "word_count": 0}

    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    sentences = [s.strip() for s in sentences if len(s.strip()) > 20]
    if not sentences:
        return {"summary": cleaned[:400], "key_points": [cleaned[:220]], "word_count": word_count}

    freq = Counter(w.lower() for w in words if len(w) > 3 and w.lower() not in _STOPWORDS)
    scored: list[tuple[float, int, str]] = []
    for idx, sent in enumerate(sentences):
        s_words = re.findall(r"[A-Za-z0-9']+", sent.lower())
        if not s_words:
            continue
        score = sum(freq.get(w, 0) for w in s_words) / (len(s_words) ** 0.5)
        if idx == 0:
            score *= 1.18
        scored.append((score, idx, sent))

    top = sorted(scored, key=lambda x: x[0], reverse=True)[:max_sentences]
    top_ordered = sorted(top, key=lambda x: x[1])
    key_points = [s for _, _, s in top_ordered]
    summary = " ".join(key_points[:3])
    return {
        "summary": summary,
        "key_points": key_points,
        "word_count": word_count,
        "top_keywords": [w for w, _ in freq.most_common(6)],
    }


async def _call_gemini_text(system_prompt: str, user_prompt: str, temperature: float = 0.35) -> str | None:
    if not settings.gemini_enabled:
        return None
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
    return None


async def summarize_document(filename: str, content: bytes) -> dict[str, Any]:
    text = extract_text_from_upload(filename, content)
    if not text.strip():
        return {
            "filename": filename,
            "word_count": 0,
            "summary": "No extractable text was found in this file (it may be a scanned image PDF).",
            "key_points": [],
            "engine": "hybrid_local",
        }

    stats = _extractive_summarize(text)
    if settings.gemini_enabled:
        ai_summary = await _call_gemini_text(
            "You are ARISE AI. Summarize documents concisely with an executive overview and 4-6 bulleted key takeaways.",
            f"Document filename: {filename}\n\nContent:\n{text[:24000]}",
            temperature=0.3,
        )
        if ai_summary:
            return {
                "filename": filename,
                "word_count": stats["word_count"],
                "summary": ai_summary,
                "key_points": stats["key_points"],
                "top_keywords": stats.get("top_keywords", []),
                "engine": "gemini",
            }

    if settings.openai_enabled:
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.openai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.openai_model,
                        "messages": [
                            {
                                "role": "system",
                                "content": "You are ARISE AI. Summarize documents concisely with an executive overview and 4-6 bulleted key takeaways.",
                            },
                            {
                                "role": "user",
                                "content": f"Document filename: {filename}\n\nContent:\n{text[:18000]}",
                            },
                        ],
                        "temperature": 0.3,
                    },
                )
                resp.raise_for_status()
                ai_summary = resp.json()["choices"][0]["message"]["content"].strip()
                return {
                    "filename": filename,
                    "word_count": stats["word_count"],
                    "summary": ai_summary,
                    "key_points": stats["key_points"],
                    "top_keywords": stats.get("top_keywords", []),
                    "engine": "openai",
                }
        except Exception:
            pass

    formatted = (
        f"**Executive Summary — `{filename}`** ({stats['word_count']} words)\n\n"
        f"{stats['summary']}\n\n"
        f"**Key Takeaways:**\n"
        + "\n".join(f"- {pt}" for pt in stats["key_points"])
    )
    return {
        "filename": filename,
        "word_count": stats["word_count"],
        "summary": formatted,
        "key_points": stats["key_points"],
        "top_keywords": stats.get("top_keywords", []),
        "engine": "hybrid_local",
    }


async def generate_report(
    title: str,
    topic: str,
    audience: str = "Executive / Personal Brief",
    include_action_items: bool = True,
) -> dict[str, Any]:
    now_str = datetime.now().strftime("%B %d, %Y at %I:%M %p")
    markdown_body = ""
    engine = "hybrid_local"

    if settings.gemini_enabled:
        g_md = await _call_gemini_text(
            "You are ARISE AI generating polished, structured executive reports in clean Markdown.",
            (
                f"Write a structured report titled '{title}' for audience '{audience}'.\n"
                f"Topic / Context: {topic}\n"
                f"Include Executive Summary, Key Analysis, Strategic Recommendations"
                f"{', and Action Items' if include_action_items else ''}."
            ),
            temperature=0.4,
        )
        if g_md:
            markdown_body = g_md
            engine = "gemini"

    if not markdown_body and settings.openai_enabled:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.openai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.openai_model,
                        "messages": [
                            {
                                "role": "system",
                                "content": "You are ARISE AI generating polished, structured executive reports in clean Markdown.",
                            },
                            {
                                "role": "user",
                                "content": (
                                    f"Write a structured report titled '{title}' for audience '{audience}'.\n"
                                    f"Topic / Context: {topic}\n"
                                    f"Include Executive Summary, Key Analysis, Strategic Recommendations"
                                    f"{', and Action Items' if include_action_items else ''}."
                                ),
                            },
                        ],
                        "temperature": 0.4,
                    },
                )
                resp.raise_for_status()
                markdown_body = resp.json()["choices"][0]["message"]["content"].strip()
                engine = "openai"
        except Exception:
            pass

    if not markdown_body:
        sections = [
            f"# {title}",
            f"*Prepared by ARISE AI · {now_str} · Audience: {audience}*",
            "",
            "## 1. Executive Summary",
            f"This brief synthesizes the core objectives, risks, and operational recommendations regarding **{topic}**. "
            "It is structured for rapid decision-making and immediate execution.",
            "",
            "## 2. Key Analysis & Observations",
            f"- **Primary Focus:** {topic}",
            "- **Current Opportunity:** Clear opportunity to streamline execution by breaking deliverables into measurable milestones.",
            "- **Risk Considerations:** Mitigate scope creep, dependency delays, and data privacy gaps early in the workflow.",
            "- **Efficiency Leverage:** Automate repetitive tracking, summaries, and status checkpoints using ARISE workflows.",
            "",
            "## 3. Strategic Recommendations",
            "1. Establish a clear success metric and baseline before initiating execution.",
            "2. Prioritize high-impact deliverables in the first 48–72 hours.",
            "3. Review progress weekly and adjust priorities based on measurable outcomes.",
        ]
        if include_action_items:
            sections.extend(
                [
                    "",
                    "## 4. Recommended Action Items",
                    "- [ ] Confirm scope, stakeholders, and deadline.",
                    "- [ ] Create trackable reminders and project milestones inside ARISE.",
                    "- [ ] Schedule a follow-up review briefing.",
                ]
            )
        markdown_body = "\n".join(sections)

    # Render polished PDF via ReportLab
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", title.lower()).strip("_")[:40] or "arise_report"
    filename = f"{safe_slug}_{uuid.uuid4().hex[:8]}.pdf"
    pdf_path = settings.resolved_reports_dir / filename

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "AriseTitle",
        parent=styles["Title"],
        textColor=colors.HexColor("#0284C7"),
        fontSize=20,
        spaceAfter=6,
    )
    meta_style = ParagraphStyle(
        "AriseMeta",
        parent=styles["Normal"],
        textColor=colors.HexColor("#64748B"),
        fontSize=9,
        spaceAfter=14,
    )
    h2_style = ParagraphStyle(
        "AriseH2",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#0F172A"),
        fontSize=13,
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "AriseBody",
        parent=styles["Normal"],
        textColor=colors.HexColor("#1E293B"),
        fontSize=10.5,
        leading=15,
        spaceAfter=6,
    )

    story: list[Any] = [
        Paragraph(f"ARISE AI  //  {title}", title_style),
        Paragraph(f"Generated {now_str} &bull; Audience: {audience}", meta_style),
        HRFlowable(width="100%", thickness=1, color=colors.HexColor("#00E5FF"), spaceAfter=12),
    ]

    for raw_line in markdown_body.splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 5))
            continue
        escaped = (
            line.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
        if line.startswith("# "):
            continue
        elif line.startswith("## "):
            story.append(Paragraph(escaped[3:], h2_style))
        elif line.startswith("### "):
            story.append(Paragraph(f"<b>{escaped[4:]}</b>", body_style))
        elif line.startswith("- [ ] "):
            story.append(Paragraph(f"&#9744;  {escaped[6:]}", body_style))
        elif line.startswith("- "):
            story.append(Paragraph(f"&bull;  {escaped[2:]}", body_style))
        else:
            story.append(Paragraph(escaped, body_style))

    doc.build(story)

    return {
        "title": title,
        "filename": filename,
        "download_url": f"/api/reports/{filename}",
        "markdown": markdown_body,
        "created_at": now_str,
        "engine": engine,
    }


def resolve_report_path(filename: str) -> Path | None:
    if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".pdf"):
        return None
    target = (settings.resolved_reports_dir / filename).resolve()
    base = settings.resolved_reports_dir.resolve()
    if base not in target.parents or not target.exists():
        return None
    return target

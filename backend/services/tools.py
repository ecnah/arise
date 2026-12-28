from __future__ import annotations

import ast
import html
import math
import operator
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

import httpx


# ==========================================
# Safe AST Calculator
# ==========================================
_ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_ALLOWED_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_ALLOWED_FUNCS = {
    "sqrt": math.sqrt,
    "sin": lambda x: math.sin(math.radians(x)),
    "cos": lambda x: math.cos(math.radians(x)),
    "tan": lambda x: math.tan(math.radians(x)),
    "log": math.log10,
    "ln": math.log,
    "abs": abs,
    "round": round,
    "ceil": math.ceil,
    "floor": math.floor,
    "factorial": math.factorial,
}

_ALLOWED_NAMES = {
    "pi": math.pi,
    "e": math.e,
}


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in _ALLOWED_NAMES:
        return _ALLOWED_NAMES[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARYOPS:
        return _ALLOWED_UNARYOPS[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINOPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent too large.")
        return _ALLOWED_BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _ALLOWED_FUNCS:
        args = [_eval_node(a) for a in node.args]
        return float(_ALLOWED_FUNCS[node.func.id](*args))
    raise ValueError(f"Unsupported expression element: {type(node).__name__}")


def calculate(expression: str) -> dict[str, Any]:
    expr = expression.strip()
    # Handle "X% of Y"
    pct_match = re.match(r"^\s*(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)\s*$", expr, re.I)
    if pct_match:
        pct, base = float(pct_match.group(1)), float(pct_match.group(2))
        val = (pct / 100.0) * base
        formatted = int(val) if val.is_integer() else round(val, 6)
        return {"expression": expr, "result": formatted, "summary": f"{expr} = **{formatted}**"}

    # Normalize common phrasing
    cleaned = (
        expr.lower()
        .replace("^", "**")
        .replace("×", "*")
        .replace("÷", "/")
        .replace("plus", "+")
        .replace("minus", "-")
        .replace("times", "*")
        .replace("multiplied by", "*")
        .replace("divided by", "/")
        .replace("square root of", "sqrt(")
        .replace("percent of", "/100*")
    )
    if "sqrt(" in cleaned and cleaned.count("(") > cleaned.count(")"):
        cleaned += ")" * (cleaned.count("(") - cleaned.count(")"))
    cleaned = re.sub(r"[^0-9a-zA-Z+\-*/().%\s,_]", "", cleaned).strip()
    try:
        tree = ast.parse(cleaned, mode="eval")
        val = _eval_node(tree.body)
        formatted = int(val) if isinstance(val, float) and val.is_integer() else round(val, 6)
        return {"expression": expression, "result": formatted, "summary": f"{expression} = **{formatted}**"}
    except Exception as exc:
        return {"expression": expression, "error": str(exc), "summary": f"I couldn't evaluate `{expression}` ({exc})."}


# ==========================================
# Web Search (DuckDuckGo Instant Answer + HTML fallback)
# ==========================================
async def web_search(query: str, max_results: int = 5) -> dict[str, Any]:
    q = query.strip()
    results: list[dict[str, str]] = []
    abstract = ""

    async with httpx.AsyncClient(
        timeout=10.0,
        headers={"User-Agent": "Mozilla/5.0 ARISE-AI/1.0"},
        follow_redirects=True,
    ) as client:
        # 1. Instant Answer API
        try:
            resp = await client.get(
                "https://api.duckduckgo.com/",
                params={"q": q, "format": "json", "no_html": "1", "skip_disambig": "1"},
            )
            if resp.status_code == 200:
                data = resp.json()
                abstract = (data.get("AbstractText") or "").strip()
                if abstract and data.get("AbstractURL"):
                    results.append(
                        {
                            "title": data.get("Heading") or q,
                            "url": data["AbstractURL"],
                            "snippet": abstract,
                        }
                    )
                for topic in data.get("RelatedTopics", [])[:max_results]:
                    if isinstance(topic, dict) and topic.get("Text") and topic.get("FirstURL"):
                        results.append(
                            {
                                "title": topic["Text"].split(" - ")[0][:80],
                                "url": topic["FirstURL"],
                                "snippet": topic["Text"],
                            }
                        )
        except Exception:
            pass

        # 2. DuckDuckGo HTML fallback when Instant Answer returns few results
        if len(results) < 2:
            try:
                resp = await client.get(
                    "https://html.duckduckgo.com/html/",
                    params={"q": q},
                )
                if resp.status_code == 200:
                    matches = re.findall(
                        r'class="result__a"\s+href="([^"]+)"[^>]*>(.*?)</a>.*?'
                        r'(?:class="result__snippet"[^>]*>(.*?)</(?:a|div)>)?',
                        resp.text,
                        flags=re.S,
                    )
                    for raw_url, raw_title, raw_snippet in matches[:max_results]:
                        title = html.unescape(re.sub(r"<.*?>", "", raw_title)).strip()
                        snippet = html.unescape(re.sub(r"<.*?>", "", raw_snippet or "")).strip()
                        url = html.unescape(raw_url)
                        if "uddg=" in url:
                            parsed = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
                            if "uddg" in parsed:
                                url = parsed["uddg"][0]
                        if title and url:
                            results.append({"title": title, "url": url, "snippet": snippet})
            except Exception:
                pass

    results = results[:max_results]
    if not results:
        return {
            "query": q,
            "results": [],
            "summary": f"I searched for **{q}**, but live search results are temporarily unavailable or restricted. You can ask me to open a browser search directly.",
        }

    lines = [f"Here is what I found for **{q}**:"]
    for i, item in enumerate(results, 1):
        snippet = f" — {item['snippet'][:160]}" if item["snippet"] else ""
        lines.append(f"{i}. [{item['title']}]({item['url']}){snippet}")
    return {"query": q, "results": results, "summary": "\n".join(lines)}


# ==========================================
# Weather (Open-Meteo — free, no API key required)
# ==========================================
_WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Light rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Light snow",
    73: "Moderate snow",
    75: "Heavy snow",
    80: "Rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


async def get_weather(city: str = "New York") -> dict[str, Any]:
    target = city.strip() or "New York"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            geo = await client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": target, "count": 1, "language": "en", "format": "json"},
            )
            geo.raise_for_status()
            places = geo.json().get("results") or []
            if not places:
                return {"city": target, "summary": f"I couldn't locate weather coordinates for **{target}**."}
            place = places[0]
            lat, lon = place["latitude"], place["longitude"]
            display_name = f"{place.get('name', target)}, {place.get('country', '')}".strip(", ")

            wx = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m",
                    "timezone": "auto",
                },
            )
            wx.raise_for_status()
            cur = wx.json().get("current", {})
            temp_c = cur.get("temperature_2m")
            feels_c = cur.get("apparent_temperature")
            humidity = cur.get("relative_humidity_2m")
            wind = cur.get("wind_speed_10m")
            condition = _WMO_CODES.get(cur.get("weather_code", -1), "Conditions nominal")
            summary = (
                f"**Weather in {display_name}:** {condition}, **{temp_c}°C** "
                f"(feels like {feels_c}°C), humidity **{humidity}%**, wind **{wind} km/h**."
            )
            return {
                "city": display_name,
                "condition": condition,
                "temp_c": temp_c,
                "feels_like_c": feels_c,
                "humidity": humidity,
                "wind_kmh": wind,
                "summary": summary,
            }
    except Exception as exc:
        return {"city": target, "error": str(exc), "summary": f"Unable to reach the live weather feed for {target} right now."}


# ==========================================
# News Updates (RSS Feeds — BBC / TechCrunch)
# ==========================================
async def get_news(category: str = "world", limit: int = 5) -> dict[str, Any]:
    cat = category.lower().strip()
    feed_url = (
        "https://feeds.bbci.co.uk/news/technology/rss.xml"
        if any(k in cat for k in ("tech", "ai", "software", "science"))
        else "https://feeds.bbci.co.uk/news/world/rss.xml"
    )
    items: list[dict[str, str]] = []
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            resp = await client.get(feed_url, headers={"User-Agent": "ARISE-AI/1.0"})
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            for item in root.findall(".//item")[:limit]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub = (item.findtext("pubDate") or "").strip()
                if title:
                    items.append({"title": title, "url": link, "published": pub})
    except Exception as exc:
        return {"category": cat, "items": [], "summary": f"Live news feed is temporarily unreachable ({exc})."}

    if not items:
        return {"category": cat, "items": [], "summary": "No recent headlines were returned from the news feed."}

    label = "Technology & AI" if "tech" in feed_url else "Global"
    lines = [f"**Latest {label} Headlines:**"]
    for i, it in enumerate(items, 1):
        lines.append(f"{i}. [{it['title']}]({it['url']})")
    return {"category": label, "items": items, "summary": "\n".join(lines)}


# ==========================================
# Translation (MyMemory free API fallback)
# ==========================================
_LANG_MAP = {
    "english": "en", "spanish": "es", "french": "fr", "german": "de",
    "italian": "it", "portuguese": "pt", "arabic": "ar", "hindi": "hi",
    "japanese": "ja", "korean": "ko", "chinese": "zh", "russian": "ru",
    "swahili": "sw", "dutch": "nl", "turkish": "tr",
}


async def translate_text(text: str, target_language: str, source_language: str = "en") -> dict[str, Any]:
    tgt_code = _LANG_MAP.get(target_language.lower().strip(), target_language.lower().strip()[:2] or "es")
    src_code = _LANG_MAP.get(source_language.lower().strip(), source_language.lower().strip()[:2] or "en")
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://api.mymemory.translated.net/get",
                params={"q": text, "langpair": f"{src_code}|{tgt_code}"},
            )
            resp.raise_for_status()
            data = resp.json()
            translated = (data.get("responseData", {}).get("translatedText") or "").strip()
            if translated:
                return {
                    "original": text,
                    "translated": translated,
                    "target_language": target_language,
                    "summary": f"**Translation ({target_language.title()}):** {translated}",
                }
    except Exception:
        pass
    return {
        "original": text,
        "translated": "",
        "target_language": target_language,
        "summary": f"Translation service is temporarily unreachable. Configure `OPENAI_API_KEY` for offline-resilient neural translation.",
    }


# ==========================================
# Email Drafting Helper
# ==========================================
def draft_email(to: str, subject: str, key_points: str, sender_name: str = "") -> dict[str, Any]:
    recipient_name = to.split("@")[0].replace(".", " ").title() if "@" in to else (to or "there")
    signoff = sender_name or "[Your Name]"
    body = (
        f"Hi {recipient_name},\n\n"
        f"I hope you're doing well. I'm writing regarding {subject}.\n\n"
        f"{key_points.strip().capitalize()}.\n\n"
        f"Please let me know your thoughts or if you'd like to discuss further.\n\n"
        f"Best regards,\n{signoff}"
    )
    mailto = f"mailto:{urllib.parse.quote(to)}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"
    summary = (
        f"**Email Draft Prepared**\n"
        f"- **To:** {to or 'Unspecified'}\n"
        f"- **Subject:** {subject}\n\n"
        f"```text\n{body}\n```\n"
        f"Say *\"send this email to {to}\"* if you'd like me to queue a confirmation request."
    )
    return {"to": to, "subject": subject, "body": body, "mailto": mailto, "summary": summary}


# ==========================================
# Daily Schedule Builder
# ==========================================
def build_daily_schedule(
    events: list[dict[str, Any]],
    reminders: list[dict[str, Any]],
    projects: list[dict[str, Any]],
) -> str:
    now = datetime.now()
    header = f"**Daily Briefing & Schedule — {now.strftime('%A, %B %d, %Y')}**"
    parts = [header]

    if events:
        parts.append("\n**Calendar Events:**")
        for ev in events[:8]:
            parts.append(f"- **{ev['title']}** ({ev['start_at'][:16].replace('T', ' ')})")
    else:
        parts.append("\n**Calendar Events:** Clear — no scheduled meetings yet.")

    active_rem = [r for r in reminders if not r.get("completed")]
    if active_rem:
        parts.append("\n**Pending Reminders:**")
        for r in active_rem[:8]:
            pri = r.get("priority", "normal").upper()
            parts.append(f"- [{pri}] {r['title']} — due {r['due_at'][:16].replace('T', ' ')}")
    else:
        parts.append("\n**Pending Reminders:** All caught up.")

    active_proj = [p for p in projects if p.get("status") == "active"]
    if active_proj:
        parts.append("\n**Active Projects:**")
        for p in active_proj[:5]:
            nxt = f" | Next: {p['next_step']}" if p.get("next_step") else ""
            parts.append(f"- **{p['name']}** ({p.get('progress', 0)}% complete){nxt}")

    parts.append(
        "\n**Suggested Focus Rhythm:**\n"
        "- **Morning:** Tackle your highest-priority project milestone.\n"
        "- **Midday:** Clear pending reminders and communications.\n"
        "- **Afternoon:** Deep work block & progress review."
    )
    return "\n".join(parts)

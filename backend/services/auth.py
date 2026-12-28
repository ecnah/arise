from __future__ import annotations

import time
from typing import Any

import httpx
from jose import jwk, jwt
from jose.exceptions import JOSEError

from backend.config import settings


_JWKS_CACHE: dict[str, Any] = {"keys": [], "fetched_at": 0.0}
_JWKS_TTL_SECONDS = 3600


async def fetch_jwks(force_refresh: bool = False) -> list[dict[str, Any]]:
    jwks_url = settings.effective_supabase_jwks_url
    if not jwks_url:
        return []
    now = time.monotonic()
    if not force_refresh and _JWKS_CACHE["keys"] and (now - _JWKS_CACHE["fetched_at"] < _JWKS_TTL_SECONDS):
        return _JWKS_CACHE["keys"]
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(jwks_url)
            resp.raise_for_status()
            keys = resp.json().get("keys") or []
            _JWKS_CACHE["keys"] = keys
            _JWKS_CACHE["fetched_at"] = now
            return keys
    except Exception:
        return _JWKS_CACHE["keys"]


async def verify_supabase_token(auth_header: str | None) -> str | None:
    """Verify a Supabase Auth Bearer JWT against SUPABASE_JWKS_URL and return `sub` (user_id)."""
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    if not token or token.startswith("sb_"):
        return None

    try:
        header = jwt.get_unverified_header(token)
    except JOSEError:
        return None

    kid = header.get("kid")
    alg = header.get("alg", "ES256")
    keys = await fetch_jwks()
    jwk_dict = next((k for k in keys if not kid or k.get("kid") == kid), None)
    if not jwk_dict:
        # Try refreshing once in case of key rotation
        keys = await fetch_jwks(force_refresh=True)
        jwk_dict = next((k for k in keys if not kid or k.get("kid") == kid), None)
    if not jwk_dict:
        return None

    try:
        key = jwk.construct(jwk_dict, algorithm=alg)
        claims = jwt.decode(
            token,
            key.to_pem().decode("utf-8"),
            algorithms=[alg],
            options={"verify_aud": False},
        )
        sub = claims.get("sub")
        return str(sub) if sub else None
    except Exception:
        return None

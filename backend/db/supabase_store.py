from __future__ import annotations

from typing import Any
import httpx


class SupabaseRestStore:
    """Async Supabase PostgREST client (uses backend-only sb_secret_ or legacy service_role key)."""

    def __init__(self, url: str, secret_key: str) -> None:
        self.base_url = url.rstrip("/") + "/rest/v1"
        self.headers = {
            "apikey": secret_key,
            "Authorization": f"Bearer {secret_key}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }

    async def _request(
        self,
        method: str,
        table: str,
        params: dict[str, str] | None = None,
        json_body: Any = None,
    ) -> Any:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.request(
                method,
                f"{self.base_url}/{table}",
                headers=self.headers,
                params=params,
                json=json_body,
            )
            resp.raise_for_status()
            if resp.status_code == 204 or not resp.text:
                return None
            return resp.json()

    async def check_status(self) -> str:
        """Return 'ready' | 'needs_migration' | 'offline'."""
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                root = await client.get(f"{self.base_url}/", headers=self.headers)
                if root.status_code != 200:
                    return "offline"
                tbl = await client.get(
                    f"{self.base_url}/user_profiles",
                    headers=self.headers,
                    params={"select": "id", "limit": "1"},
                )
                if tbl.status_code == 200:
                    return "ready"
                if tbl.status_code == 404 or "PGRST205" in tbl.text:
                    return "needs_migration"
                return "offline"
        except Exception:
            return "offline"

    async def ping(self) -> bool:
        return (await self.check_status()) == "ready"

    async def get_preferences(self, user_id: str) -> dict[str, Any] | None:
        rows = await self._request(
            "GET", "user_profiles", params={"user_id": f"eq.{user_id}", "limit": "1"}
        )
        return rows[0] if rows else None

    async def upsert_preferences(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        payload = {"user_id": user_id, **updates}
        rows = await self._request(
            "POST",
            "user_profiles",
            params={"on_conflict": "user_id"},
            json_body=payload,
        )
        return rows[0]

    async def list_rows(
        self,
        table: str,
        user_id: str,
        order: str = "created_at.desc",
        extra_params: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        params = {"user_id": f"eq.{user_id}", "order": order}
        if extra_params:
            params.update(extra_params)
        return await self._request("GET", table, params=params)

    async def insert_row(self, table: str, payload: dict[str, Any]) -> dict[str, Any]:
        rows = await self._request("POST", table, json_body=payload)
        return rows[0] if isinstance(rows, list) and rows else payload

    async def update_row(
        self, table: str, user_id: str, row_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        rows = await self._request(
            "PATCH",
            table,
            params={"id": f"eq.{row_id}", "user_id": f"eq.{user_id}"},
            json_body=updates,
        )
        return rows[0] if isinstance(rows, list) and rows else None

    async def delete_row(self, table: str, user_id: str, row_id: str) -> bool:
        rows = await self._request(
            "DELETE",
            table,
            params={"id": f"eq.{row_id}", "user_id": f"eq.{user_id}"},
        )
        return bool(rows)

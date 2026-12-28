from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from backend.db.store import UnifiedStore


class ReminderScheduler:
    """Lightweight background loop broadcasting due reminders over WebSocket."""

    def __init__(
        self,
        store: UnifiedStore,
        broadcast_cb: Callable[[dict[str, Any]], Awaitable[None]],
        interval_seconds: int = 15,
    ) -> None:
        self.store = store
        self.broadcast_cb = broadcast_cb
        self.interval = interval_seconds
        self._task: asyncio.Task[None] | None = None
        self._running = False

    def start(self) -> None:
        if self._task is None:
            self._running = True
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        while self._running:
            try:
                now_iso = datetime.now(timezone.utc).isoformat()
                due_items = self.store.get_due_unnotified_reminders(now_iso)
                for rem in due_items:
                    self.store.mark_reminder_notified(rem["id"])
                    await self.store.log_activity(
                        "reminder_due",
                        f"Reminder triggered: {rem['title']}",
                        status="warning",
                        metadata={"reminder_id": rem["id"]},
                    )
                    await self.broadcast_cb(
                        {
                            "type": "reminder_due",
                            "reminder": rem,
                            "speech": f"Reminder: {rem['title']}.",
                        }
                    )
            except Exception:
                pass
            await asyncio.sleep(self.interval)

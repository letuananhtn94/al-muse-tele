"""Received-task store + loop guards for direct bot-to-bot delivery.

Each Muse saves every task it receives, the moment it receives it, in
``data/tasks_received.json``. A task is identified by BOTH its task id
and the Telegram message id that carried it. A repeat of either is a
duplicate: it is dropped silently (no second run, no second reply —
replying to a duplicate is itself a loop risk).

Loop guards, in order, before a task is accepted:
  1. Sender must be allowlisted (human Le, or a bot in
     ALLOWED_BOT_USERNAMES). Everyone else is dropped.
  2. Only the leader may originate a task. A task whose ``from`` is a
     worker is dropped — workers never assign work to each other.
  3. ``hop`` must be 0. A bot never forwards a task, so a card with
     hop > 0 is a loop / replay and is dropped.
  4. The mention (``/task@Bot``) must name this bot, when present.
  5. Duplicate task id or Telegram message id -> dropped.
  6. Rate limit: at most MAX_TASKS_PER_MINUTE new tasks per sender
     bot per minute. Over the limit, the task is dropped and logged.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

MAX_TASKS_PER_MINUTE = 5


class ReceivedTaskStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("[]", encoding="utf-8")

    def _read(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    def _write(self, records: list[dict]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(self.path)

    def has(self, task_id: str, telegram_message_id: int = 0) -> bool:
        for record in self._read():
            if record.get("id") == task_id:
                return True
            if telegram_message_id and record.get("telegram_message_id") == telegram_message_id:
                return True
        return False

    def add(self, task: dict, *, sender_bot: str = "",
            telegram_message_id: int = 0) -> str:
        """Save a received task. Returns 'new' or 'duplicate'."""
        if self.has(task["id"], telegram_message_id):
            return "duplicate"
        record = dict(task)
        record["sender_bot"] = sender_bot
        record["telegram_message_id"] = telegram_message_id
        record["received_at"] = int(time.time())
        record.setdefault("status", "pending")
        records = self._read()
        records.append(record)
        self._write(records)
        return "new"

    def mark(self, task_id: str, status: str) -> None:
        records = self._read()
        for record in records:
            if record.get("id") == task_id:
                record["status"] = status
        self._write(records)

    def all(self) -> list[dict]:
        return self._read()


class RateLimiter:
    """Max N new tasks per sender per 60 seconds, in memory."""

    def __init__(self, max_per_minute: int = MAX_TASKS_PER_MINUTE):
        self.max_per_minute = max_per_minute
        self._hits: dict[str, list[float]] = {}

    def allow(self, sender: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        hits = [t for t in self._hits.get(sender, []) if now - t < 60]
        if len(hits) >= self.max_per_minute:
            self._hits[sender] = hits
            return False
        hits.append(now)
        self._hits[sender] = hits
        return True

"""Task queue: FALLBACK delivery only (v2).

Direct bot-to-bot delivery in the group (Bot-to-Bot Communication Mode,
``/task@bot`` mention) is the primary path now — see protocol.py.
This queue is kept only for when BOT_TO_BOT_ENABLED=false, e.g. local
testing or bots that have not enabled the mode yet:

Telegram group cards are the human-visible record. When bot-to-bot is
off, tasks also go through a queue that every worker polls:

* ``file`` (default): ``data/tasks.json`` on this machine. Works for one
  Muse, for local testing, and when leader and worker share a filesystem.
  It does NOT deliver across different Muse VMs by itself.
* ``http``: ``GET {QUEUE_URL}/tasks.json`` returns a JSON list of tasks.
  The leader (or its Space) publishes that file. Workers poll it and
  claim tasks locally so the same task is not run twice on one machine.
  The Space built from ``al-muse-tele/SKILL.md`` must provide this
  endpoint, or the deployer must point QUEUE_URL at a shared store
  they control. Never put BOT_TOKEN in a queued task.

A task is a dict: ``id, to, from, title, body, priority, deadline,
status, created_at``. Status moves pending -> claimed -> done/failed.
"""

from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path


def new_task_record(*, task_id: str, to: str, from_muse: str, title: str,
                    body: str, priority: str = "normal",
                    deadline: str = "") -> dict:
    return {
        "id": task_id, "to": to, "from": from_muse, "title": title,
        "body": body, "priority": priority, "deadline": deadline,
        "status": "pending", "created_at": int(time.time()),
    }


class FileQueue:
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

    def _write(self, tasks: list[dict]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(tasks, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(self.path)

    def add(self, task: dict) -> None:
        tasks = self._read()
        if any(t.get("id") == task["id"] for t in tasks):
            return  # dedup by id: adding twice is a no-op
        tasks.append(task)
        self._write(tasks)

    def open_for(self, muse_id: str) -> list[dict]:
        return [t for t in self._read()
                if t.get("to") == muse_id and t.get("status") == "pending"]

    def claim(self, task_id: str) -> dict | None:
        tasks = self._read()
        for task in tasks:
            if task.get("id") == task_id and task.get("status") == "pending":
                task["status"] = "claimed"
                self._write(tasks)
                return task
        return None

    def finish(self, task_id: str, status: str) -> None:
        if status not in ("done", "failed"):
            raise ValueError(status)
        tasks = self._read()
        for task in tasks:
            if task.get("id") == task_id:
                task["status"] = status
        self._write(tasks)


class HttpQueue:
    """Read-only poll of a shared tasks.json; claims are kept locally."""

    def __init__(self, url: str, claim_file: str | Path):
        self.url = url.rstrip("/")
        self.claims = FileQueue(claim_file)

    def open_for(self, muse_id: str) -> list[dict]:
        try:
            with urllib.request.urlopen(
                    f"{self.url}/tasks.json", timeout=15) as resp:
                tasks = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return []
        if not isinstance(tasks, list):
            return []
        claimed = {t["id"] for t in self.claims._read()}
        return [t for t in tasks
                if t.get("to") == muse_id
                and t.get("status") == "pending"
                and t.get("id") not in claimed]

    def claim(self, task_id: str) -> dict | None:
        # Record the claim locally; the publisher marks it done/failed.
        self.claims.add({"id": task_id, "to": "", "from": "",
                         "title": "", "body": "", "status": "claimed"})
        return {"id": task_id, "status": "claimed"}


def make_queue(backend: str, data_dir: str | Path, queue_url: str = ""):
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    if backend == "http":
        if not queue_url:
            raise ValueError("QUEUE_BACKEND=http thi phai co QUEUE_URL.")
        return HttpQueue(queue_url, data_dir / "claims.json")
    if backend != "file":
        raise ValueError(f"QUEUE_BACKEND khong hop le: {backend!r}")
    return FileQueue(data_dir / "tasks.json")

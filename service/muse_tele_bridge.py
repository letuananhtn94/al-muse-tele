#!/usr/bin/env python3
"""AL Muse Tele bridge — one Muse, one Telegram bot.

Run on each Muse's own machine::

    python3 muse_tele_bridge.py            # poll forever
    python3 muse_tele_bridge.py --once     # one poll + one queue check
    python3 muse_tele_bridge.py --self-test  # no network: config + protocol

What it does:
  1. Long-polls ONLY this Muse's own bot (getUpdates). It never polls
     another Muse's bot, and it never assumes it can see another bot's
     group messages (Telegram does not deliver bot-to-bot messages).
  2. Accepts a task card addressed to this Muse when a human forwards it
     to this bot (DM or group mention), or when /assign comes from an
     allowed leader Telegram user id.
  3. Polls the task queue for tasks addressed to this Muse, claims one,
     and appends it to the local inbox (data/inbox.jsonl) for the Muse
     itself to pick up and work on. This service does NOT do the work —
     the Muse does. The service is the mailbox + doorbell.
  4. Posts status / result cards to the group through this Muse's bot,
     from the outbox (data/outbox.jsonl), so humans see progress.

Config: service/.env (see .env.example) or environment variables.
State: data/state.json, data/health.json — the Space dashboard and
ensure_running.sh read health.json to decide if this service is alive.
Only the Python standard library is used, so there is nothing to pip-install.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from config import load_config, mask_token  # noqa: E402
from protocol import (  # noqa: E402
    format_result, format_status, new_task_id, parse_task, validate_muse_id,
)
from queue import make_queue, new_task_record  # noqa: E402

API = "https://api.telegram.org/bot"


class TelegramClient:
    def __init__(self, token: str):
        self.base = f"{API}{token}/"

    def _call(self, method: str, payload: dict) -> dict:
        data = urllib.parse.urlencode(payload).encode()
        req = urllib.request.Request(self.base + method, data=data, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=40) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Telegram {method} HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Telegram {method} khong ket noi duoc: {exc}") from exc

    def get_updates(self, offset: int, timeout: int) -> list[dict]:
        result = self._call("getUpdates", {
            "offset": offset, "timeout": timeout,
            "allowed_updates": ["message"],
        })
        if not result.get("ok"):
            raise RuntimeError(f"getUpdates that bai: {result}")
        return result.get("result", [])

    def send_message(self, chat_id: str, text: str) -> dict:
        return self._call("sendMessage", {
            "chat_id": chat_id, "text": text,
            "disable_web_page_preview": True,
        })


class Bridge:
    def __init__(self, env_path: str = ""):
        self.config = load_config(env_path)
        self.data_dir = Path(self.config.data_dir or HERE / "data")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.client = TelegramClient(self.config.bot_token)
        self.queue = make_queue(self.config.queue_backend,
                                self.data_dir, self.config.queue_url)
        self.state_path = self.data_dir / "state.json"
        self.health_path = self.data_dir / "health.json"
        self.state = self._load_state()

    def _load_state(self) -> dict:
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {"last_update_id": 0, "seen_task_ids": []}

    def _save_state(self) -> None:
        self.state_path.write_text(json.dumps(self.state, ensure_ascii=False),
                                   encoding="utf-8")

    def _log(self, message: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
        print(line, flush=True)
        with open(self.data_dir / "bridge.log", "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def _write_health(self, status: str, detail: str = "") -> None:
        self.health_path.write_text(json.dumps({
            "muse_id": self.config.muse_id, "role": self.config.role,
            "status": status, "detail": detail,
            "last_update_id": self.state["last_update_id"],
            "checked_at": int(time.time()),
        }, ensure_ascii=False), encoding="utf-8")

    def _append_jsonl(self, name: str, record: dict) -> None:
        with open(self.data_dir / name, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _seen(self, task_id: str) -> bool:
        return task_id in self.state["seen_task_ids"]

    def _mark_seen(self, task_id: str) -> None:
        self.state["seen_task_ids"] = (self.state["seen_task_ids"] + [task_id])[-500:]

    # -- inbound ---------------------------------------------------------
    def handle_text(self, text: str, chat_id: str, sender_id: int) -> str | None:
        """Return a reply to send, or None. Pure logic, no network."""
        text = (text or "").strip()
        if text in ("/start", "/help"):
            return (
                f"Toi la {self.config.muse_name} ({self.config.muse_id}, "
                f"vai tro {self.config.role}).\n"
                "Lenh: /ping /status /whoami\n"
                "Leader giao viec bang: /assign <muse_id> <tieu de> | <noi dung>\n"
                "Nhan viec qua the [MUSE-TASK] duoc chuyen tiep, hoac qua queue."
            )
        if text == "/ping":
            return "pong"
        if text == "/whoami":
            return f"{self.config.muse_id} ({self.config.role})"
        if text == "/status":
            return format_status(from_muse=self.config.muse_id,
                                 status="online",
                                 detail="Bridge dang chay, dang poll bot + queue.")
        task = parse_task(text)
        if task and task["to"] == self.config.muse_id and not self._seen(task["id"]):
            self._mark_seen(task["id"])
            record = new_task_record(task_id=task["id"], to=task["to"],
                                     from_muse=task["from"], title=task["title"],
                                     body=task["body"], priority=task["priority"],
                                     deadline=task["deadline"])
            self._append_jsonl("inbox.jsonl", record)
            return f"Da nhan viec {task['id']}: {task['title']}"
        if text.startswith("/assign "):
            return self._handle_assign(text, sender_id)
        return None

    def _handle_assign(self, text: str, sender_id: int) -> str:
        if not self.config.is_leader:
            return "Chi leader moi giao viec duoc. Toi la worker."
        if not self.config.leader_telegram_user_ids:
            return ("Chua cau hinh LEADER_TELEGRAM_USER_IDS nen khong giao "
                    "viec qua Telegram duoc. Giao viec tu Space cua leader.")
        if sender_id not in self.config.leader_telegram_user_ids:
            return "Ban khong co quyen giao viec."
        rest = text[len("/assign "):].strip()
        try:
            target, _, payload = rest.partition(" ")
            target = validate_muse_id(target)
            title, _, body = payload.partition("|")
            title, body = title.strip(), body.strip()
            if not title or not body:
                raise ValueError("thieu tieu de hoac noi dung")
        except ValueError as exc:
            return f"Cu phap sai: /assign <muse_id> <tieu de> | <noi dung> ({exc})"
        task = new_task_record(task_id=new_task_id(), to=target,
                               from_muse=self.config.muse_id,
                               title=title, body=body)
        if hasattr(self.queue, "add"):
            self.queue.add(task)
        self._append_jsonl("outbox.jsonl", {"kind": "task", **task})
        return f"Da giao viec {task['id']} cho {target}: {title}"

    # -- outbound --------------------------------------------------------
    def flush_outbox(self) -> None:
        path = self.data_dir / "outbox.jsonl"
        if not path.exists():
            return
        lines = path.read_text(encoding="utf-8").splitlines()
        remaining: list[str] = []
        for line in lines:
            try:
                item = json.loads(line)
                from protocol import format_task
                text = format_task(task_id=item["id"], to=item["to"],
                                   from_muse=item["from"], title=item["title"],
                                   body=item["body"],
                                   priority=item.get("priority", "normal"),
                                   deadline=item.get("deadline", ""))
                self.client.send_message(self.config.group_chat_id, text)
            except Exception as exc:  # keep it for the next flush, log it
                self._log(f"outbox loi, giu lai de gui sau: {exc}")
                remaining.append(line)
        path.write_text("\n".join(remaining) + ("\n" if remaining else ""),
                        encoding="utf-8")

    # -- one cycle -------------------------------------------------------
    def run_once(self) -> None:
        updates = self.client.get_updates(
            self.state["last_update_id"] + 1, self.config.poll_seconds)
        for update in updates:
            self.state["last_update_id"] = max(
                self.state["last_update_id"], update.get("update_id", 0))
            message = update.get("message") or {}
            text = message.get("text", "")
            chat_id = str((message.get("chat") or {}).get("id", ""))
            sender_id = (message.get("from") or {}).get("id", 0)
            reply = self.handle_text(text, chat_id, sender_id)
            if reply and chat_id:
                try:
                    self.client.send_message(chat_id, reply)
                except Exception as exc:
                    self._log(f"gui reply loi: {exc}")
        self._save_state()
        for task in self.queue.open_for(self.config.muse_id):
            claimed = self.queue.claim(task["id"])
            if claimed:
                self._append_jsonl("inbox.jsonl", task)
                self._log(f"nhan viec tu queue: {task['id']} {task.get('title')}")
        self.flush_outbox()
        self._write_health("online")

    def post_result(self, task_id: str, status: str, summary: str) -> None:
        text = format_result(task_id=task_id, from_muse=self.config.muse_id,
                             status=status, summary=summary)
        self.client.send_message(self.config.group_chat_id, text)

    def run_forever(self) -> None:
        self._log(f"bridge bat dau: {self.config.muse_id} "
                  f"({self.config.role}), bot {mask_token(self.config.bot_token)}, "
                  f"group {self.config.group_chat_id}, "
                  f"queue {self.config.queue_backend}")
        self._write_health("online", "vua khoi dong")
        while True:
            try:
                self.run_once()
            except Exception as exc:
                self._log(f"loi vong poll: {exc}")
                self._write_health("error", str(exc))
                time.sleep(5)


def self_test() -> int:
    """No-network check: config validation, protocol round-trip, queue."""
    import tempfile
    from protocol import format_task, parse_task
    text = format_task(task_id="9f2c1a7b", to="worker-01",
                       from_muse="leader-01", title="Cat video meo",
                       body="Cat clip 2.")
    parsed = parse_task(text)
    assert parsed and parsed["id"] == "9f2c1a7b" and parsed["to"] == "worker-01", parsed
    assert parse_task("hello") is None
    with tempfile.TemporaryDirectory() as tmp:
        queue = make_queue("file", tmp)
        task = new_task_record(task_id="a1", to="worker-01",
                               from_muse="leader-01", title="T", body="B")
        queue.add(task)
        assert len(queue.open_for("worker-01")) == 1
        assert queue.claim("a1") is not None
        assert queue.open_for("worker-01") == []
    print("self-test OK: protocol + queue + stdlib only")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AL Muse Tele bridge")
    parser.add_argument("--env", default=str(HERE / ".env"))
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--post-result", nargs=3, metavar=("TASK_ID", "STATUS", "SUMMARY"))
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    bridge = Bridge(args.env)
    if args.post_result:
        task_id, status, summary = args.post_result
        bridge.post_result(task_id, status, summary)
        print(f"da gui ket qua {task_id} ({status}) len group")
        return 0
    if args.once:
        bridge.run_once()
        return 0
    bridge.run_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

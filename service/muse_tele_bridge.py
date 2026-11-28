#!/usr/bin/env python3
"""AL Muse Tele bridge — one Muse, one Telegram bot.

Run on each Muse's own machine::

    python3 muse_tele_bridge.py            # poll forever
    python3 muse_tele_bridge.py --once     # one poll + one queue check
    python3 muse_tele_bridge.py --self-test  # no network: config + protocol

What it does:
  1. Long-polls ONLY this Muse's own bot (getUpdates). With Telegram's
     Bot-to-Bot Communication Mode enabled in @BotFather for every bot
     (plus admin + privacy off in the group), this bot DOES receive
     another bot's group message when it mentions it (``/task@ThisBot``)
     or replies to it — that is the direct delivery path. No queue
     needed for that path.
  2. Accepts a task card addressed to this Muse from (a) the leader bot
     or another allowlisted bot in the group, (b) a human (Le) DMing
     this bot or posting in the group, or (c) /assign from an allowed
     leader Telegram user id. Every accepted task is saved immediately
     in data/tasks_received.json (dedup by task id + Telegram message
     id) and appended to data/inbox.jsonl for the Muse itself to pick
     up and work on. This service does NOT do the work — the Muse does.
     The service is the mailbox + doorbell.
  3. The task queue (queue.py) is only a fallback when
     BOT_TO_BOT_ENABLED=false. It is not the delivery path anymore.
  4. Posts status / result cards to the group through this Muse's bot,
     from the outbox (data/outbox.jsonl), so humans see progress.
     Workers never re-post a task they received — that is the loop guard.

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
    MAX_HOPS, format_result, format_status, new_task_id, parse_task,
    validate_muse_id,
)
from queue import make_queue, new_task_record  # noqa: E402
from received import RateLimiter, ReceivedTaskStore  # noqa: E402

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
        self.received = ReceivedTaskStore(self.data_dir / "tasks_received.json")
        self.rate_limiter = RateLimiter(self.config.max_tasks_per_minute)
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
        # Write each line EXACTLY ONCE. The old version printed to stdout
        # (redirected to bridge.log by nohup) AND appended to the file,
        # so every line appeared twice and one real event looked like two.
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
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
    def handle_text(self, text: str, chat_id: str, sender_id: int,
                    *, sender_is_bot: bool = False,
                    sender_bot_username: str = "",
                    telegram_message_id: int = 0,
                    is_private: bool = False) -> str | None:
        """Return a reply to send, or None. Pure logic, no network.

        Loop guards for bot senders, in order: bot-to-bot must be enabled,
        sender bot must be allowlisted, sender must not be this bot itself,
        mention (when present) must name this bot, hop must be 0, the task
        must come from the leader or from a muse_id in
        ALLOWED_ASSIGNER_MUSE_IDS (worker-to-worker), it must not be
        self-assignment, and the task must not be a duplicate.
        Any failure drops the message silently — replying to a bad task
        card is itself a loop risk.

        Talking without assigning: plain text in a private DM gets a short
        help reply. Plain text in the group gets no reply, so the group
        is never spammed and no reply loop can start.
        """
        text = (text or "").strip()
        # Telegram group syntax: a command may carry this bot's mention,
        # either as a leading "@bot" ("@alleader01_bot /status") or as a
        # "/cmd@bot" suffix ("/status@alleader01_bot"). Both must work —
        # matching only the bare "/status" silently ignored every command
        # Le actually sent in the group. A command addressed to a
        # DIFFERENT bot is not ours: drop it.
        text = self._normalize_command(text)
        if text.startswith("/"):
            # Log only the command word, never the arguments (a task card
            # may carry real work content). This is what makes "the bot
            # got my message but did nothing" diagnosable afterwards.
            self._log(f"lenh {text.split(None, 1)[0]} tu {sender_id} chat {chat_id}")
        if text in ("/start", "/help"):
            return (
                f"Toi la {self.config.muse_name} ({self.config.muse_id}, "
                f"vai tro {self.config.role}).\n"
                "Lenh: /ping /status /whoami\n"
                "Giao viec bang: /assign <muse_id> <tieu de> | <noi dung>\n"
                "Nhan viec truc tiep bot-to-bot trong group (/task@bot), "
                "hoac DM thang cho bot nay.\n"
                "Noi chuyen khong giao viec: cu nhan tin thuong cho toi "
                "trong DM, toi tra loi huong dan. Trong group thi toi chi "
                "tra loi lenh va the task."
            )
        if text == "/ping":
            return "pong"
        if text == "/whoami":
            return f"{self.config.muse_id} ({self.config.role})"
        if text == "/status":
            return format_status(from_muse=self.config.muse_id,
                                 status="online",
                                 detail="Bridge dang chay, dang poll bot.")
        task = parse_task(text)
        if task and task["to"] == self.config.muse_id:
            if sender_is_bot:
                sender_bot = (sender_bot_username or "").lstrip("@").lower()
                if not self.config.bot_to_bot_enabled:
                    self._log(f"bo task {task['id']}: bot-to-bot dang tat")
                    return None
                if sender_bot not in self.config.allowed_bot_usernames:
                    self._log(f"bo task {task['id']}: bot {sender_bot} khong co trong allowlist")
                    return None
                if sender_bot == self.config.bot_username.lower():
                    return None  # tin cua chinh minh
                if task["mention_target"] and task["mention_target"].lower() != self.config.bot_username.lower():
                    return None  # mention goi bot khac, khong phai minh
                if task["hop"] > MAX_HOPS:
                    self._log(f"bo task {task['id']}: hop={task['hop']} > {MAX_HOPS}")
                    return None
                if task["from"] == self.config.muse_id:
                    self._log(f"bo task {task['id']}: tu giao cho chinh minh")
                    return None
                if not self.config.can_assign_from(task["from"]):
                    self._log(f"bo task {task['id']}: from={task['from']} khong co trong danh sach duoc giao viec")
                    return None
                if not self.rate_limiter.allow(f"bot:{sender_bot}"):
                    self._log(f"bo task {task['id']}: qua gioi han toc do tu {sender_bot}")
                    return None
            # Self-assignment is banned only for BOTS (loop prevention).
            # A human (Le) may assign work to ANY bot, including the bot
            # he is talking to — e.g. /assign leader01 sent to the leader
            # bot itself. The sender_is_bot flag decides.
            if task["from"] == self.config.muse_id and sender_is_bot:
                return None  # bot tu giao cho chinh minh
            record = new_task_record(task_id=task["id"], to=task["to"],
                                     from_muse=task["from"], title=task["title"],
                                     body=task["body"], priority=task["priority"],
                                     deadline=task["deadline"])
            saved = self.received.add(record, sender_bot=sender_bot_username,
                                      telegram_message_id=telegram_message_id)
            if saved == "duplicate":
                return None
            self._mark_seen(task["id"])
            self._append_jsonl("inbox.jsonl", record)
            return f"Da nhan viec {task['id']}: {task['title']}"
        if text.startswith("/assign "):
            return self._handle_assign(text, sender_id, sender_is_bot)
        if is_private and not sender_is_bot and text and not text.startswith("/"):
            # Talk without assigning: only in a private DM, never in the
            # group — otherwise every group message would get a reply.
            return (
                f"Toi la {self.config.muse_name} ({self.config.muse_id}, "
                f"vai tro {self.config.role}). Toi khong tro chuyen tu do "
                "duoc — toi chi nhan lenh va the task.\n"
                "Thu: /ping (kiem tra bot song khong), /status (xem bridge), "
                "/whoami (xem toi la ai).\n"
                "Muon giao viec: /assign <muse_id> <tieu de> | <noi dung>, "
                "hoac noi voi Muse cua toi trong khung chat."
            )
        return None

    # Commands the bridge answers. Anything else starting with "/" —
    # notably "/task@..." cards — is left untouched so parse_task still
    # sees the mention line and the card format byte-for-byte.
    _KNOWN_COMMANDS = ("/start", "/help", "/ping", "/status", "/whoami",
                       "/assign")

    def _normalize_command(self, text: str) -> str:
        """Strip this bot's mention from a command, return "" if the
        command is addressed to a different bot."""
        own = (self.config.bot_username or "").lower()
        if own and text.lower().startswith("@" + own):
            text = text[len(own) + 1:].strip()
        if text.startswith("/"):
            parts = text.split(None, 1)
            cmd, rest = parts[0], (parts[1] if len(parts) > 1 else "")
            if "@" in cmd:
                name, _, target = cmd[1:].partition("@")
                if "/" + name in self._KNOWN_COMMANDS:
                    if not target or target.lower() == own:
                        text = "/" + name + (" " + rest if rest else "")
                    else:
                        return ""  # lenh cho bot khac, khong phai minh
        return text

    def _send_reply(self, chat_id: str, text: str) -> bool:
        """Send a reply exactly ONCE — never retry a send.

        The link from this VM to Telegram often drops the RESPONSE
        ("Remote end closed connection without response") AFTER Telegram
        already delivered the message. Retrying then sends a DUPLICATE:
        that is exactly how /status and /ping got answered twice on
        2026-11-29 (first attempt "failed" in the log, but its message
        had arrived; the retry delivered a second copy). Telegram's
        sendMessage has no idempotency key, so a lost response cannot
        be told apart from a lost request — and a duplicate reply is
        worse than a rare missing one, which the user can simply
        re-trigger by sending the command again.
        """
        try:
            self.client.send_message(chat_id, text)
            return True
        except Exception as exc:
            self._log(f"gui reply loi (chi gui 1 lan, khong thu lai): {exc}")
            return False

    def _handle_assign(self, text: str, sender_id: int,
                       sender_is_bot: bool = False) -> str:
        # /assign may be issued by the human operator (Le) to ANY bot —
        # leader or worker, INCLUDING the bot he is talking to (e.g.
        # /assign leader01 sent to the leader bot). Whether the target
        # bot actually accepts the task is decided by THAT bot's
        # ALLOWED_ASSIGNER_MUSE_IDS, not here. Only a BOT is barred from
        # assigning to itself — that is the loop guard, and it must not
        # block the human operator.
        if not self.config.leader_telegram_user_ids:
            return ("Chua cau hinh LEADER_TELEGRAM_USER_IDS nen khong giao "
                    "viec qua Telegram duoc. Giao viec tu Space.")
        if sender_id not in self.config.leader_telegram_user_ids:
            return "Ban khong co quyen giao viec."
        rest = text[len("/assign "):].strip()
        try:
            target, _, payload = rest.partition(" ")
            target = validate_muse_id(target)
            if target == self.config.muse_id and sender_is_bot:
                return "Khong tu giao viec cho chinh minh."
            title, _, body = payload.partition("|")
            title, body = title.strip(), body.strip()
            if not title or not body:
                raise ValueError("thieu tieu de hoac noi dung")
        except ValueError as exc:
            return f"Cu phap sai: /assign <muse_id> <tieu de> | <noi dung> ({exc})"
        task = new_task_record(task_id=new_task_id(), to=target,
                               from_muse=self.config.muse_id,
                               title=title, body=body)
        # Direct delivery: mention the target bot in the group card.
        # Without a bot username there is no mention, so the target bot
        # may never receive the card — refuse clearly instead of
        # silently creating an undeliverable task.
        task["target_bot_username"] = self.config.bot_username_for(target)
        if self.config.bot_to_bot_enabled and not task["target_bot_username"]:
            return (f"Chua co bot username cho {target} — them peer "
                    f"{target} (kem bot username) truoc roi giao lai.")
        # The queue add below is only the fallback record.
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
                                   deadline=item.get("deadline", ""),
                                   target_bot_username=item.get("target_bot_username", ""),
                                   hop=0)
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
            sender = message.get("from") or {}
            sender_id = sender.get("id", 0)
            reply = self.handle_text(
                text, chat_id, sender_id,
                sender_is_bot=bool(sender.get("is_bot")),
                sender_bot_username=sender.get("username", ""),
                telegram_message_id=message.get("message_id", 0),
                is_private=(message.get("chat") or {}).get("type") == "private")
            if reply and chat_id:
                self._send_reply(chat_id, reply)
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
    """No-network check: protocol v2, received dedup, queue fallback."""
    import tempfile
    from protocol import format_task, parse_task
    from received import ReceivedTaskStore
    text = format_task(task_id="9f2c1a7b", to="worker-01",
                       from_muse="leader-01", title="Cat video meo",
                       body="Cat clip 2.",
                       target_bot_username="worker01_bot", hop=0)
    assert text.startswith("/task@worker01_bot"), text
    parsed = parse_task(text)
    assert parsed and parsed["id"] == "9f2c1a7b" and parsed["to"] == "worker-01", parsed
    assert parsed["mention_target"] == "worker01_bot" and parsed["hop"] == 0
    assert parse_task("hello") is None
    with tempfile.TemporaryDirectory() as tmp:
        store = ReceivedTaskStore(Path(tmp) / "tasks_received.json")
        task = new_task_record(task_id="a1", to="worker-01",
                               from_muse="leader-01", title="T", body="B")
        assert store.add(task, telegram_message_id=11) == "new"
        assert store.add(task, telegram_message_id=11) == "duplicate"
        assert store.add(task, telegram_message_id=12) == "duplicate"
        queue = make_queue("file", tmp)
        queue.add(task)
        assert len(queue.open_for("worker-01")) == 1
        assert queue.claim("a1") is not None
        assert queue.open_for("worker-01") == []
    print("self-test OK: protocol v2 + received dedup + queue fallback")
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

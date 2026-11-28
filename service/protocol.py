"""Message protocol for AL Muse Tele — direct bot-to-bot, v2.

Every task / result / status that crosses Telegram is plain text, so a human
reading the group can follow it without any tooling. Machines parse the same
text with the functions in this module. Nothing here needs the network.

Bot-to-bot delivery (Telegram Bot API 10.0+, official docs
https://core.telegram.org/api/bots/bot-to-bot):
  * Enable **Bot-to-Bot Communication Mode** in @BotFather for EVERY bot.
  * Disable Group Privacy Mode in @BotFather, and make every bot an admin
    in the group.
  * Then a bot receives another bot's group message if the message
    contains a command mention addressed to it (``/task@TargetBot``) or
    is a direct reply to one of its messages. At least one of the two
    bots must have the mode enabled. A bot with the mode enabled, admin
    in the group and privacy off, can also receive other bots' messages
    without a mention or reply.
  * Outside those contexts bots still do NOT see each other's messages.
    Private bot-to-bot DM via the Bot API is NOT supported — use the
    group, with a mention. That is why every task card below starts
    with a ``/task@<bot_username>`` mention line.
  * The queue (queue.py) is only a fallback now, not the delivery path.

Wire format (one card per Telegram message)::

    /task@worker01_bot
    [MUSE-TASK] id: 9f2c1a7b to: worker-01 from: leader-01 priority: normal hop: 0
    Tieu de: Cat video meo
    Noi dung: Cat clip 2, doi nhan vat cho meo thanh ban.
    Han: 2026-11-28

    [MUSE-RESULT] id: 9f2c1a7b from: worker-01 status: done
    Ket qua: Da cat xong, file o ...

    [MUSE-STATUS] from: worker-01 status: online
    Dang lam: 9f2c1a7b (60%)

Loop prevention (also required by Telegram's own loop-prevention notes):
  * ``hop`` is 0 on the original card and never increases — a bot never
    forwards / re-posts a task it received. Workers only answer with
    [MUSE-RESULT] / [MUSE-STATUS], never with [MUSE-TASK].
  * Only the leader (``from`` == LEADER_MUSE_ID), a human (Le), or a
    Muse in the receiving bot's ALLOWED_ASSIGNER_MUSE_IDS may originate
    a task. A worker that receives a task from a worker NOT in its
    allowlist drops it. A worker in the allowlist may assign work to
    another worker (worker-to-worker); the receiving bot enforces the
    list, the sender does not decide it.
  * Every receiver saves the task id + Telegram message id first
    (see received.py) and drops any repeat. A duplicate never gets a
    second run and never gets a second reply.
"""

from __future__ import annotations

import re
import uuid

TASK_PREFIX = "[MUSE-TASK]"
RESULT_PREFIX = "[MUSE-RESULT]"
STATUS_PREFIX = "[MUSE-STATUS]"
TASK_COMMAND = "/task"
MAX_HOPS = 1

_MUSE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9\-]{0,63}$")
_BOT_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{5,32}$")
_STATUSES = {"pending", "claimed", "progress", "done", "failed"}
_PRIORITIES = {"low", "normal", "high", "urgent"}


def new_task_id() -> str:
    """Short unique task id, e.g. ``9f2c1a7b``."""
    return uuid.uuid4().hex[:8]


def validate_muse_id(muse_id: str) -> str:
    muse_id = (muse_id or "").strip().lower()
    if not _MUSE_ID_RE.match(muse_id):
        raise ValueError(
            "muse_id phai la slug viet thuong, chi gom a-z, 0-9, '-', "
            f"nhan duoc: {muse_id!r}"
        )
    return muse_id


def validate_bot_username(username: str) -> str:
    username = (username or "").strip().lstrip("@")
    if not _BOT_USERNAME_RE.match(username) or not username.lower().endswith("bot"):
        raise ValueError(
            "bot username phai ket thuc bang 'bot' (vd worker01_bot), "
            f"nhan duoc: {username!r}"
        )
    return username


def parse_mention(text: str) -> str:
    """Return the bot username in a ``/task@SomeBot`` line, or ''."""
    match = re.search(r"^/task@([A-Za-z0-9_]{5,32})\s*$",
                      text or "", re.MULTILINE)
    return match.group(1) if match else ""


def format_task(*, task_id: str, to: str, from_muse: str, title: str,
                body: str, priority: str = "normal",
                deadline: str = "", target_bot_username: str = "",
                hop: int = 0) -> str:
    if priority not in _PRIORITIES:
        raise ValueError(f"priority khong hop le: {priority!r}")
    if hop < 0 or hop > MAX_HOPS:
        raise ValueError(f"hop phai 0..{MAX_HOPS}, nhan duoc: {hop}")
    lines: list[str] = []
    if target_bot_username:
        # Mention line first: this is what makes Telegram deliver the
        # card to the target bot under Bot-to-Bot Communication Mode.
        lines.append(f"{TASK_COMMAND}@{validate_bot_username(target_bot_username)}")
    lines.append(
        f"{TASK_PREFIX} id: {task_id} to: {validate_muse_id(to)} "
        f"from: {validate_muse_id(from_muse)} priority: {priority} hop: {hop}"
    )
    lines.append(f"Tieu de: {title.strip()}")
    lines.append(f"Noi dung: {body.strip()}")
    if deadline:
        lines.append(f"Han: {deadline.strip()}")
    return "\n".join(lines)


def format_result(*, task_id: str, from_muse: str, status: str,
                  summary: str) -> str:
    if status not in _STATUSES:
        raise ValueError(f"status khong hop le: {status!r}")
    return (
        f"{RESULT_PREFIX} id: {task_id} from: {validate_muse_id(from_muse)} "
        f"status: {status}\n"
        f"Ket qua: {summary.strip()}"
    )


def format_status(*, from_muse: str, status: str, detail: str = "") -> str:
    text = f"{STATUS_PREFIX} from: {validate_muse_id(from_muse)} status: {status}"
    if detail:
        text += f"\n{detail.strip()}"
    return text


def _header_fields(line: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for match in re.finditer(r"(\w+):\s*([^\s]+)", line):
        fields[match.group(1)] = match.group(2)
    return fields


def _body_field(text: str, label: str) -> str:
    match = re.search(rf"^{label}:\s*(.*)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def parse_task(text: str) -> dict | None:
    """Parse a ``[MUSE-TASK]`` card, or return None if it is not one."""
    if not text or TASK_PREFIX not in text:
        return None
    card_line = next(
        (line for line in text.strip().splitlines() if TASK_PREFIX in line),
        None,
    )
    if card_line is None or not card_line.strip().startswith(TASK_PREFIX):
        return None
    fields = _header_fields(card_line)
    if not {"id", "to", "from"}.issubset(fields):
        return None
    try:
        hop = int(fields.get("hop", "0"))
    except ValueError:
        return None
    return {
        "kind": "task",
        "id": fields["id"],
        "to": fields["to"],
        "from": fields["from"],
        "priority": fields.get("priority", "normal"),
        "hop": hop,
        "mention_target": parse_mention(text),
        "title": _body_field(text, "Tieu de"),
        "body": _body_field(text, "Noi dung"),
        "deadline": _body_field(text, "Han"),
    }


def parse_result(text: str) -> dict | None:
    if not text or RESULT_PREFIX not in text:
        return None
    first_line = text.strip().splitlines()[0]
    if not first_line.startswith(RESULT_PREFIX):
        return None
    fields = _header_fields(first_line)
    if not {"id", "from", "status"}.issubset(fields):
        return None
    return {
        "kind": "result",
        "id": fields["id"],
        "from": fields["from"],
        "status": fields["status"],
        "summary": _body_field(text, "Ket qua"),
    }


def is_addressed_to(text: str, muse_id: str) -> bool:
    task = parse_task(text)
    return task is not None and task["to"] == validate_muse_id(muse_id)

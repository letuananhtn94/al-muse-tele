"""Message protocol for AL Muse Tele.

Every task / result / status that crosses Telegram is plain text, so a human
reading the group can follow it without any tooling. Machines parse the same
text with the functions in this module. Nothing here needs the network.

Wire format (one card per Telegram message)::

    [MUSE-TASK] id: 9f2c1a7b to: worker-01 from: leader-01 priority: normal
    Tieu de: Cat video meo
    Noi dung: Cat clip 2, doi nhan vat cho meo thanh ban.
    Han: 2026-11-28

    [MUSE-RESULT] id: 9f2c1a7b from: worker-01 status: done
    Ket qua: Da cat xong, file o ...

    [MUSE-STATUS] from: worker-01 status: online
    Dang lam: 9f2c1a7b (60%)

Hard rule, learned from the Telegram Bot API: a bot NEVER receives messages
sent by another bot. So a task card posted to the group by the leader's bot
is visible to humans, but it is NOT delivered to a worker's bot. The card
is the human-visible record; reliable delivery uses the task queue
(see queue.py). A worker also accepts a task card that a human forwards to
its bot in a direct message. Never assume bot-to-bot delivery works.
"""

from __future__ import annotations

import re
import uuid

TASK_PREFIX = "[MUSE-TASK]"
RESULT_PREFIX = "[MUSE-RESULT]"
STATUS_PREFIX = "[MUSE-STATUS]"

_MUSE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9\-]{0,63}$")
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


def format_task(*, task_id: str, to: str, from_muse: str, title: str,
                body: str, priority: str = "normal",
                deadline: str = "") -> str:
    if priority not in _PRIORITIES:
        raise ValueError(f"priority khong hop le: {priority!r}")
    lines = [
        f"{TASK_PREFIX} id: {task_id} to: {validate_muse_id(to)} "
        f"from: {validate_muse_id(from_muse)} priority: {priority}",
        f"Tieu de: {title.strip()}",
        f"Noi dung: {body.strip()}",
    ]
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


def _header_fields(first_line: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for match in re.finditer(r"(\w+):\s*([^\s]+)", first_line):
        fields[match.group(1)] = match.group(2)
    return fields


def _body_field(text: str, label: str) -> str:
    match = re.search(rf"^{label}:\s*(.*)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def parse_task(text: str) -> dict | None:
    """Parse a ``[MUSE-TASK]`` card, or return None if it is not one."""
    if not text or TASK_PREFIX not in text:
        return None
    first_line = text.strip().splitlines()[0]
    if not first_line.startswith(TASK_PREFIX):
        return None
    fields = _header_fields(first_line)
    if not {"id", "to", "from"}.issubset(fields):
        return None
    return {
        "kind": "task",
        "id": fields["id"],
        "to": fields["to"],
        "from": fields["from"],
        "priority": fields.get("priority", "normal"),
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

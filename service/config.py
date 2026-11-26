"""Configuration for one Muse's Telegram bridge.

One Muse = one identity, one bot, one role. Tokens are secrets: they live
only in ``service/.env`` (chmod 600, never committed, never pasted into the
Telegram group) or in the Space's own config store. ``.env.example`` shows
every key with a placeholder value.

Required:
    MUSE_ID            slug, e.g. ``leader-01`` or ``worker-01``
    ROLE               ``leader`` or ``worker`` (exactly one leader per group)
    BOT_TOKEN          this Muse's own bot token from @BotFather
    GROUP_CHAT_ID      Telegram group id, e.g. ``-1001234567890``
    LEADER_MUSE_ID     muse_id of the leader, e.g. ``leader-01``

Optional:
    MUSE_NAME          display name shown in status cards
    POLL_SECONDS       long-poll timeout for getUpdates (default 25)
    QUEUE_BACKEND      ``file`` (default) or ``http``
    QUEUE_URL          http queue endpoint, required when QUEUE_BACKEND=http
    DATA_DIR           where state / queue / logs live (default service/data)
    LEADER_TELEGRAM_USER_IDS  comma-separated Telegram user ids allowed
                               to issue /assign to this bot (leader's human
                               operator). Empty = no /assign over Telegram.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class Config:
    muse_id: str
    role: str
    bot_token: str
    group_chat_id: str
    leader_muse_id: str
    muse_name: str = ""
    poll_seconds: int = 25
    queue_backend: str = "file"
    queue_url: str = ""
    data_dir: str = ""
    leader_telegram_user_ids: tuple[int, ...] = ()

    @property
    def is_leader(self) -> bool:
        return self.role == "leader"


def load_dotenv(path: str) -> None:
    """Load KEY=VALUE lines into os.environ without overriding real env."""
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def mask_token(token: str) -> str:
    if len(token) <= 8:
        return "***"
    return token[:4] + "..." + token[-4:]


def load_config(env_path: str = "", data_dir: str = "") -> Config:
    if env_path:
        load_dotenv(env_path)
    muse_id = os.environ.get("MUSE_ID", "").strip().lower()
    role = os.environ.get("ROLE", "").strip().lower()
    bot_token = os.environ.get("BOT_TOKEN", "").strip()
    group_chat_id = os.environ.get("GROUP_CHAT_ID", "").strip()
    leader_muse_id = os.environ.get("LEADER_MUSE_ID", "").strip().lower()
    missing = [
        name for name, value in [
            ("MUSE_ID", muse_id), ("ROLE", role), ("BOT_TOKEN", bot_token),
            ("GROUP_CHAT_ID", group_chat_id),
            ("LEADER_MUSE_ID", leader_muse_id),
        ] if not value
    ]
    if missing:
        raise ValueError(
            "Thieu cau hinh: " + ", ".join(missing) +
            ". Xem service/.env.example roi tao service/.env."
        )
    if role not in ("leader", "worker"):
        raise ValueError(f"ROLE phai la 'leader' hoac 'worker', nhan duoc: {role!r}")
    if role == "leader" and muse_id != leader_muse_id:
        raise ValueError(
            "Muse leader thi MUSE_ID phai bang LEADER_MUSE_ID "
            f"({muse_id!r} != {leader_muse_id!r}). Chi co 1 leader moi group."
        )
    raw_ids = os.environ.get("LEADER_TELEGRAM_USER_IDS", "")
    user_ids = tuple(
        int(part) for part in raw_ids.split(",") if part.strip().isdigit()
    )
    return Config(
        muse_id=muse_id,
        role=role,
        bot_token=bot_token,
        group_chat_id=group_chat_id,
        leader_muse_id=leader_muse_id,
        muse_name=os.environ.get("MUSE_NAME", muse_id).strip(),
        poll_seconds=int(os.environ.get("POLL_SECONDS", "25") or 25),
        queue_backend=os.environ.get("QUEUE_BACKEND", "file").strip().lower(),
        queue_url=os.environ.get("QUEUE_URL", "").strip(),
        data_dir=data_dir or os.environ.get("DATA_DIR", "").strip(),
        leader_telegram_user_ids=user_ids,
    )

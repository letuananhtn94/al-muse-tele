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
    BOT_USERNAME       this bot's username, e.g. ``worker01_bot``.
                       Required when BOT_TO_BOT_ENABLED=true, so the bridge
                       can check a /task@mention names it.
    BOT_TO_BOT_ENABLED ``true`` (default) or ``false``. When false, task
                       cards from other bots are ignored entirely.
    ALLOWED_BOT_USERNAMES  comma-separated bot usernames allowed to send
                       this bot tasks (leader bot first, then workers
                       that may report). Empty = no bot may send tasks;
                       human senders are still accepted.
    ALLOWED_ASSIGNER_MUSE_IDS  comma-separated muse_ids allowed to assign
                       work TO this bot, e.g. ``worker-01,worker-02``.
                       The leader is always allowed, even if not listed.
                       A worker in this list may assign work to this bot
                       (worker-to-worker); a worker NOT in this list has
                       its task cards dropped. Empty = only the leader
                       may assign. This is the per-bot allowlist the
                       receiving bot enforces — the sending side does not
                       decide who may assign.
    PEER_BOT_USERNAMES     comma-separated ``muse_id:bot_username`` pairs,
                       e.g. ``worker-01:worker01_bot,worker-02:worker02_bot``.
                       The leader uses this to mention the right bot when
                       it assigns directly in the group.
    MAX_TASKS_PER_MINUTE   new tasks accepted per sender bot per minute
                       (default 5) — loop guard.
    QUEUE_BACKEND      ``file`` (default) or ``http`` — FALLBACK ONLY now.
                       Direct bot-to-bot delivery is the primary path;
                       the queue is used only when BOT_TO_BOT_ENABLED=false.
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
    bot_username: str = ""
    bot_to_bot_enabled: bool = True
    allowed_bot_usernames: tuple[str, ...] = ()
    allowed_assigner_muse_ids: tuple[str, ...] = ()
    peer_bot_usernames: dict[str, str] = None  # muse_id -> bot username
    max_tasks_per_minute: int = 5
    queue_backend: str = "file"
    queue_url: str = ""
    data_dir: str = ""
    leader_telegram_user_ids: tuple[int, ...] = ()

    def __post_init__(self):
        if self.peer_bot_usernames is None:
            self.peer_bot_usernames = {}

    @property
    def is_leader(self) -> bool:
        return self.role == "leader"

    def can_assign_from(self, muse_id: str) -> bool:
        """May this muse_id originate a task for this bot? Leader always;
        otherwise only muse_ids in ALLOWED_ASSIGNER_MUSE_IDS."""
        muse_id = (muse_id or "").strip().lower()
        return muse_id == self.leader_muse_id or muse_id in self.allowed_assigner_muse_ids

    def bot_username_for(self, muse_id: str) -> str:
        # The bot's OWN username needs no peer entry: a Muse always knows
        # its own bot. Without this, /assign leader01 sent to the leader
        # bot itself was refused with "Chua co bot username cho leader01"
        # even though the username is right there in BOT_USERNAME.
        if muse_id == self.muse_id:
            return self.bot_username
        return self.peer_bot_usernames.get(muse_id, "")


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
    bot_to_bot = os.environ.get("BOT_TO_BOT_ENABLED", "true").strip().lower()
    if bot_to_bot not in ("true", "false", "1", "0", "yes", "no"):
        raise ValueError(f"BOT_TO_BOT_ENABLED phai la true/false, nhan duoc: {bot_to_bot!r}")
    bot_to_bot_enabled = bot_to_bot in ("true", "1", "yes")
    bot_username = os.environ.get("BOT_USERNAME", "").strip().lstrip("@")
    if bot_to_bot_enabled and not bot_username:
        raise ValueError(
            "BOT_TO_BOT_ENABLED=true thi phai co BOT_USERNAME "
            "(vd worker01_bot) de kiem tra mention /task@bot."
        )
    allowed_bots = tuple(
        part.strip().lstrip("@").lower()
        for part in os.environ.get("ALLOWED_BOT_USERNAMES", "").split(",")
        if part.strip()
    )
    allowed_assigners = tuple(
        part.strip().lower()
        for part in os.environ.get("ALLOWED_ASSIGNER_MUSE_IDS", "").split(",")
        if part.strip()
    )
    peers: dict[str, str] = {}
    for part in os.environ.get("PEER_BOT_USERNAMES", "").split(","):
        if ":" in part:
            muse, _, bot = part.partition(":")
            if muse.strip() and bot.strip():
                peers[muse.strip().lower()] = bot.strip().lstrip("@")
    return Config(
        muse_id=muse_id,
        role=role,
        bot_token=bot_token,
        group_chat_id=group_chat_id,
        leader_muse_id=leader_muse_id,
        muse_name=os.environ.get("MUSE_NAME", muse_id).strip(),
        poll_seconds=int(os.environ.get("POLL_SECONDS", "25") or 25),
        bot_username=bot_username,
        bot_to_bot_enabled=bot_to_bot_enabled,
        allowed_bot_usernames=allowed_bots,
        allowed_assigner_muse_ids=allowed_assigners,
        peer_bot_usernames=peers,
        max_tasks_per_minute=int(
            os.environ.get("MAX_TASKS_PER_MINUTE", "5") or 5),
        queue_backend=os.environ.get("QUEUE_BACKEND", "file").strip().lower(),
        queue_url=os.environ.get("QUEUE_URL", "").strip(),
        data_dir=data_dir or os.environ.get("DATA_DIR", "").strip(),
        leader_telegram_user_ids=user_ids,
    )

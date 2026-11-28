"""Offline tests for protocol.py + queue.py + received.py + bridge.
Run: python3 -m unittest -v"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from protocol import (  # noqa: E402
    format_result, format_task, is_addressed_to, parse_mention, parse_result,
    parse_task, validate_bot_username, validate_muse_id,
)
from queue import FileQueue, new_task_record  # noqa: E402
from received import RateLimiter, ReceivedTaskStore  # noqa: E402


class TestProtocol(unittest.TestCase):
    def test_task_round_trip(self):
        text = format_task(task_id="9f2c1a7b", to="worker-01",
                           from_muse="leader-01", title="Cat video",
                           body="Cat clip 2.", priority="high")
        parsed = parse_task(text)
        self.assertEqual(parsed["id"], "9f2c1a7b")
        self.assertEqual(parsed["to"], "worker-01")
        self.assertEqual(parsed["priority"], "high")
        self.assertEqual(parsed["hop"], 0)
        self.assertTrue(is_addressed_to(text, "worker-01"))
        self.assertFalse(is_addressed_to(text, "worker-02"))

    def test_task_with_mention(self):
        text = format_task(task_id="9f2c1a7b", to="worker-01",
                           from_muse="leader-01", title="Cat video",
                           body="Cat clip 2.",
                           target_bot_username="worker01_bot")
        self.assertTrue(text.startswith("/task@worker01_bot\n"))
        self.assertEqual(parse_mention(text), "worker01_bot")
        parsed = parse_task(text)
        self.assertEqual(parsed["mention_target"], "worker01_bot")

    def test_non_task_is_none(self):
        self.assertIsNone(parse_task("hello"))
        self.assertIsNone(parse_task("[MUSE-TASK] khong du field"))

    def test_result_round_trip(self):
        text = format_result(task_id="9f2c1a7b", from_muse="worker-01",
                             status="done", summary="Xong.")
        parsed = parse_result(text)
        self.assertEqual(parsed["status"], "done")

    def test_bad_muse_id(self):
        with self.assertRaises(ValueError):
            validate_muse_id("Worker 01")
        with self.assertRaises(ValueError):
            format_task(task_id="x", to="worker-01", from_muse="leader-01",
                        title="T", body="B", priority="gap")

    def test_bad_bot_username_and_hop(self):
        with self.assertRaises(ValueError):
            validate_bot_username("nota")
        with self.assertRaises(ValueError):
            format_task(task_id="x", to="worker-01", from_muse="leader-01",
                        title="T", body="B", hop=2)

    def test_queue_claim_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = FileQueue(Path(tmp) / "tasks.json")
            task = new_task_record(task_id="a1", to="worker-01",
                                   from_muse="leader-01", title="T", body="B")
            queue.add(task)
            queue.add(task)  # dedup
            self.assertEqual(len(queue.open_for("worker-01")), 1)
            self.assertIsNotNone(queue.claim("a1"))
            self.assertEqual(queue.open_for("worker-01"), [])
            queue.finish("a1", "done")


class TestReceived(unittest.TestCase):
    def test_duplicate_by_task_id_or_message_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ReceivedTaskStore(Path(tmp) / "tasks_received.json")
            task = new_task_record(task_id="a1", to="worker-01",
                                   from_muse="leader-01", title="T", body="B")
            self.assertEqual(store.add(task, telegram_message_id=11), "new")
            self.assertEqual(store.add(task, telegram_message_id=99), "duplicate")
            other = new_task_record(task_id="a2", to="worker-01",
                                    from_muse="leader-01", title="T", body="B")
            self.assertEqual(store.add(other, telegram_message_id=11), "duplicate")
            self.assertEqual(store.add(other, telegram_message_id=12), "new")

    def test_rate_limiter(self):
        limiter = RateLimiter(max_per_minute=2)
        self.assertTrue(limiter.allow("leader01_bot", now=1000.0))
        self.assertTrue(limiter.allow("leader01_bot", now=1001.0))
        self.assertFalse(limiter.allow("leader01_bot", now=1002.0))
        self.assertTrue(limiter.allow("leader01_bot", now=1061.0))


class TestBridgeDirect(unittest.TestCase):
    """Worker-to-worker assignment + DM chat, offline (no network)."""

    def setUp(self):
        self._old_env = dict(os.environ)
        self._tmp = tempfile.TemporaryDirectory()
        os.environ.update({
            "MUSE_ID": "worker-01",
            "MUSE_NAME": "Worker 01",
            "ROLE": "worker",
            "BOT_TOKEN": "dummy:token",
            "BOT_USERNAME": "worker01_bot",
            "GROUP_CHAT_ID": "-100123",
            "LEADER_MUSE_ID": "leader-01",
            "BOT_TO_BOT_ENABLED": "true",
            "ALLOWED_BOT_USERNAMES": "leader01_bot,worker02_bot,worker03_bot",
            "ALLOWED_ASSIGNER_MUSE_IDS": "worker-02",
            "PEER_BOT_USERNAMES": "worker-01:worker01_bot,worker-02:worker02_bot,worker-03:worker03_bot",
            "LEADER_TELEGRAM_USER_IDS": "111",
            "DATA_DIR": self._tmp.name,
        })
        from muse_tele_bridge import Bridge
        self.bridge = Bridge(env_path="/dev/null")

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._old_env)
        self._tmp.cleanup()

    def _card(self, task_id, from_muse, target_bot="worker01_bot"):
        return format_task(task_id=task_id, to="worker-01",
                           from_muse=from_muse, title="Viec",
                           body="Lam gi do.", target_bot_username=target_bot)

    def test_worker_to_worker_allowed(self):
        reply = self.bridge.handle_text(
            self._card("a1b2c3d4", "worker-02"), "-100123", 999,
            sender_is_bot=True, sender_bot_username="worker02_bot",
            telegram_message_id=201)
        self.assertIn("Da nhan viec a1b2c3d4", reply or "")

    def test_worker_to_worker_not_in_assigner_list(self):
        reply = self.bridge.handle_text(
            self._card("a1b2c3d4", "worker-03"), "-100123", 999,
            sender_is_bot=True, sender_bot_username="worker03_bot",
            telegram_message_id=202)
        self.assertIsNone(reply)

    def test_self_assign_dropped(self):
        reply = self.bridge.handle_text(
            self._card("a1b2c3d4", "worker-01"), "-100123", 999,
            sender_is_bot=True, sender_bot_username="worker01_bot",
            telegram_message_id=203)
        self.assertIsNone(reply)

    def test_worker_can_assign_via_slash_assign(self):
        reply = self.bridge.handle_text(
            "/assign worker-02 Cat clip | Cat clip 2.", "-100123", 111)
        self.assertIn("Da giao viec", reply or "")

    def test_assign_from_stranger_rejected(self):
        reply = self.bridge.handle_text(
            "/assign worker-02 Cat clip | Cat clip 2.", "-100123", 999)
        self.assertEqual(reply, "Ban khong co quyen giao viec.")

    def test_assign_to_self_by_human_allowed(self):
        # Le may assign work to ANY bot, including the bot he talks to.
        reply = self.bridge.handle_text(
            "/assign worker-01 Cat clip | Cat clip 2.", "-100123", 111)
        self.assertIn("Da giao viec", reply or "")

    def test_assign_to_self_without_peer_entry(self):
        # Own username needs no peer entry: the bot knows its own bot.
        # (This is the exact failure Le hit: /assign leader01 to the
        # leader bot was refused for "no bot username for leader01".)
        self.bridge.config.peer_bot_usernames = {}
        reply = self.bridge.handle_text(
            "/assign worker-01 Cat clip | Cat clip 2.", "-100123", 111)
        self.assertIn("Da giao viec", reply or "")

    def test_assign_to_self_by_bot_rejected(self):
        # A bot assigning to itself is still barred (loop guard).
        reply = self.bridge.handle_text(
            "/assign worker-01 Cat clip | Cat clip 2.", "-100123", 111,
            sender_is_bot=True, sender_bot_username="worker01_bot")
        self.assertIn("Khong tu giao viec", reply or "")

    def test_plain_dm_gets_help_reply(self):
        reply = self.bridge.handle_text(
            "bot oi, may dang lam gi vay", "-100123", 111, is_private=True)
        self.assertIn("/ping", reply or "")

    def test_plain_group_message_gets_no_reply(self):
        reply = self.bridge.handle_text(
            "bot oi, may dang lam gi vay", "-100123", 111, is_private=False)
        self.assertIsNone(reply)

    def test_command_with_leading_mention(self):
        # "@worker01_bot /status" — the way Le actually sent it.
        reply = self.bridge.handle_text(
            "@worker01_bot /status", "-100123", 111)
        self.assertIn("worker-01", reply or "")
        self.assertEqual(
            self.bridge.handle_text("@worker01_bot /ping", "-100123", 111),
            "pong")

    def test_command_with_at_suffix(self):
        # "/status@worker01_bot" — standard group syntax.
        reply = self.bridge.handle_text(
            "/status@worker01_bot", "-100123", 111)
        self.assertIn("worker-01", reply or "")

    def test_command_for_other_bot_ignored(self):
        reply = self.bridge.handle_text(
            "/status@other_bot", "-100123", 111)
        self.assertIsNone(reply)

    def test_assign_with_leading_mention(self):
        reply = self.bridge.handle_text(
            "@worker01_bot /assign worker-02 Cat clip | Cat clip 2.",
            "-100123", 111)
        self.assertIn("Da giao viec", reply or "")


if __name__ == "__main__":
    unittest.main()

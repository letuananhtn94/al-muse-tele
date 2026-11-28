"""Offline tests for protocol.py + queue.py + received.py.
Run: python3 -m unittest -v"""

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


if __name__ == "__main__":
    unittest.main()

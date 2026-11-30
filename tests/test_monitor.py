import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sentinel  # noqa: E402
from monitor import CREATED, DELETED, MODIFIED, IntegrityMonitor, sha256_of  # noqa: E402


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


class Sha256Tests(unittest.TestCase):
    def test_known_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.txt")
            write(path, "abc")
            self.assertEqual(
                sha256_of(path),
                "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
            )

    def test_missing_file_returns_none(self):
        self.assertIsNone(sha256_of("definitely/not/here.txt"))


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.file = os.path.join(self.dir, "config.txt")
        write(self.file, "original")
        self.monitor = IntegrityMonitor([self.dir])

    def tearDown(self):
        self._tmp.cleanup()

    def test_no_changes(self):
        self.assertEqual(self.monitor.check(), [])
        self.assertEqual(self.monitor.status, "Healthy")

    def test_detects_modification_once(self):
        write(self.file, "tampered")
        events = self.monitor.check()
        self.assertEqual([e.kind for e in events], [MODIFIED])
        self.assertEqual(self.monitor.check(), [])  # reported only once

    def test_alert_persists_until_acknowledged(self):
        write(self.file, "tampered")
        self.monitor.check()
        self.monitor.check()
        self.assertTrue(self.monitor.status.startswith("ALERT"))
        self.monitor.acknowledge()
        self.assertEqual(self.monitor.status, "Healthy")

    def test_detects_deletion_and_creation(self):
        os.remove(self.file)
        new_file = os.path.join(self.dir, "backdoor.sh")
        write(new_file, "evil")
        kinds = sorted(e.kind for e in self.monitor.check())
        self.assertEqual(kinds, sorted([DELETED, CREATED]))

    def test_saved_baseline_round_trip(self):
        baseline = os.path.join(self.dir, "..", "baseline-test.json")
        try:
            self.monitor.save_baseline(baseline)
            write(self.file, "changed while offline")
            fresh = IntegrityMonitor([self.dir])
            fresh.load_baseline(baseline)
            self.assertEqual([e.kind for e in fresh.check()], [MODIFIED])
        finally:
            os.remove(baseline)

    def test_summary_is_json_serialisable(self):
        write(self.file, "tampered")
        self.monitor.check()
        summary = json.loads(json.dumps(self.monitor.summary()))
        self.assertFalse(summary["healthy"])
        self.assertEqual(summary["history"][0]["kind"], MODIFIED)

    def test_requires_a_target(self):
        with self.assertRaises(ValueError):
            IntegrityMonitor([])


class CliTests(unittest.TestCase):
    def test_once_with_baseline_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "watched")
            os.mkdir(target)
            path = os.path.join(target, "a.txt")
            write(path, "v1")
            baseline = os.path.join(tmp, "base.json")
            self.assertEqual(sentinel.main([target, "--save-baseline", baseline, "--once"]), 0)
            self.assertEqual(sentinel.main([target, "--baseline", baseline, "--once"]), 0)
            write(path, "v2")
            self.assertEqual(sentinel.main([target, "--baseline", baseline, "--once"]), 1)

    def test_rejects_bad_interval(self):
        self.assertEqual(sentinel.main(["x", "--interval", "0"]), 2)


try:
    import app as dashboard  # noqa: E402
except ImportError:  # Flask not installed: skip the dashboard tests
    dashboard = None


@unittest.skipIf(dashboard is None, "Flask is not installed")
class DashboardTests(unittest.TestCase):
    def test_status_acknowledge_and_rebaseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.txt")
            write(path, "v1")
            monitor = IntegrityMonitor([tmp])
            client = dashboard.create_app(monitor).test_client()

            self.assertTrue(client.get("/api/status").get_json()["healthy"])
            write(path, "v2")
            monitor.check()
            self.assertFalse(client.get("/api/status").get_json()["healthy"])
            self.assertTrue(client.post("/api/acknowledge").get_json()["healthy"])
            self.assertEqual(client.post("/api/rebaseline").status_code, 200)
            self.assertEqual(client.get("/").status_code, 200)


if __name__ == "__main__":
    unittest.main()

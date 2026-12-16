"""Synthetic repository tests of the local replay boundary."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("replay", Path(__file__).resolve().parents[1] / "scripts/replay_upstream.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "source"
        self.repo.mkdir()
        m.git(self.repo, "init", "-q")
        m.git(self.repo, "config", "user.name", "Test")
        m.git(self.repo, "config", "user.email", "test@example.invalid")
        self.component = self.repo / m.COMPONENT
        self.component.mkdir(parents=True)
        (self.component / "manifest.json").write_text("{}")
        (self.component / "auth.py").write_text("old\n")
        (self.component / "vehicle.py").write_text("original\n")
        self.base = m.commit(self.repo, "base")
        (self.component / "auth.py").write_text("owned\n")
        (self.component / "adapter.py").write_text("adapter\n")
        self.fork = m.commit(self.repo, "fork")
        m.git(self.repo, "checkout", "--detach", "-q", self.base)

    def replay(self, target):
        return m.replay(self.repo, self.base, self.repo, self.fork, target, self.root / "out")

    def test_exact_reproduction(self):
        result = self.replay(self.base)
        self.assertEqual(result["status"], "REPRODUCED")
        self.assertEqual(result["tree"], m.git(self.repo, "rev-parse", f"{self.fork}:{m.COMPONENT}").stdout.decode().strip())

    def test_nonoverlapping_upstream_change_is_preserved(self):
        (self.component / "vehicle.py").write_text("upstream-new\n")
        target = m.commit(self.repo, "new upstream")
        result = self.replay(target)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        output = self.root / "out" / m.COMPONENT
        self.assertEqual((output / "vehicle.py").read_text(), "upstream-new\n")
        self.assertEqual((output / "auth.py").read_text(), "owned\n")
        self.assertEqual((self.component / "auth.py").read_text(), "old\n")
        self.assertEqual(m.git(self.repo, "status", "--porcelain").stdout, b"")

    def test_overlapping_change_blocks_candidate(self):
        (self.component / "auth.py").write_text("upstream-new\n")
        target = m.commit(self.repo, "conflict")
        result = self.replay(target)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn(m.COMPONENT + "/auth.py", result["conflicts"])
        self.assertFalse((self.root / "out" / m.COMPONENT).exists())

    def test_source_output_rejected(self):
        with self.assertRaises(ValueError):
            m.replay(self.repo, self.base, self.repo, self.fork, self.base, self.repo / "out")

    def test_short_sha_rejected(self):
        with self.assertRaises(ValueError):
            m.snapshot(self.repo, self.base[:7])

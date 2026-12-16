"""Review preparation tests using only synthetic local Git history."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import prepare_upstream_pr as m


class DraftTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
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
        (self.repo / "keep.txt").write_text("repository tooling\n")
        self.base = self.commit("base")
        (self.component / "auth.py").write_text("owned\n")
        self.reviewed = self.commit("fork")
        m.git(self.repo, "branch", "reviewed", self.reviewed)
        m.git(self.repo, "checkout", "--detach", self.base)
        (self.component / "vehicle.py").write_text("new upstream\n")
        self.target = self.commit("target")

    def commit(self, msg):
        m.git(self.repo, "add", "-A")
        m.git(self.repo, "commit", "-qm", msg)
        return m.git(self.repo, "rev-parse", "HEAD").stdout.decode().strip()

    def prepare(self, target):
        return m.prepare(self.repo, self.base, self.repo, self.reviewed, target,
                         self.root / "out", "reviewed")

    def test_offline_bundle_parent_and_scope(self):
        refs = m.git(self.repo, "show-ref").stdout
        plan = self.prepare(self.target)
        self.assertFalse(plan["published"])
        self.assertEqual(plan["status"], "REVIEW_REQUIRED")
        clone = self.root / "check"
        import subprocess
        subprocess.run(["git", "clone", "--quiet", str(self.repo), str(clone)], check=True)
        m.git(clone, "fetch", str(self.root / "out" / "candidate.bundle"), plan["head"])
        sha = m.git(clone, "rev-parse", "FETCH_HEAD").stdout.decode().strip()
        self.assertEqual(sha, plan["candidate"])
        self.assertEqual(m.git(clone, "rev-parse", sha + "^").stdout.decode().strip(), self.reviewed)
        self.assertEqual(m.git(clone, "diff", "--name-only", self.reviewed, sha).stdout.decode().strip(),
                         m.COMPONENT + "/vehicle.py")
        self.assertEqual(m.git(self.repo, "show-ref").stdout, refs)
        self.assertEqual(m.git(self.repo, "status", "--porcelain").stdout, b"")

    def test_same_base_rejected(self):
        with self.assertRaises(ValueError):
            self.prepare(self.base)

    def test_conflict_blocks_bundle(self):
        (self.component / "auth.py").write_text("conflicting\n")
        target = self.commit("conflict")
        with self.assertRaises(ValueError):
            self.prepare(target)
        self.assertFalse((self.root / "out" / "candidate.bundle").exists())

"""Exercise the user-facing combined review path against working and exemplar data."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


class SelectedReviewTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()
        for directory in ("tools", "examples", "data", "method", "instances", "corpora"):
            shutil.copytree(ROOT / directory, self.root / directory,
                            ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("PROJECT-STATUS.yaml", "package.json"):
            shutil.copy(ROOT / name, self.root / name)
        self.working = self.root / ".rahp/reviews/selected"

    def cli(self, *args, success=True):
        result = subprocess.run(
            [sys.executable, str(self.root / "tools/review.py"), *args],
            cwd=self.root, capture_output=True, text=True,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, success, output)
        return output

    def selected(self, command, *args, success=True):
        return self.cli(command, "--mode", "combined", "--slug", "selected", *args, success=success)

    def init_git(self):
        self.selected("init", "--title", "Test", "--version", "1", "--force",
                      "--repository", "test/spec", "--commit", "a" * 40)

    def alter(self, filename, edit):
        path = self.working / filename
        data = yaml.safe_load(path.read_text())
        edit(data["review"])
        path.write_text(yaml.safe_dump(data))

    def test_selected_git_review_and_stale_output(self):
        self.init_git()
        self.assertIn("1 review file(s)", self.selected("run"))
        self.assertIn("security-findings.yaml", (self.working / "SECURITY_REVIEW.md").read_text())
        for filename in ("README.md", "SECURITY_REVIEW.md", "COMBINED_REVIEW.md"):
            report = self.working / filename
            original = report.read_text()
            report.write_text("older generated report")
            self.assertIn("STALE", self.selected("validate", success=False))
            report.write_text(original)

    def test_invalid_selected_lenses_do_not_inherit_aggregate_success(self):
        for filename in ("pressure-test.yaml", "security-findings.yaml"):
            with self.subTest(filename=filename):
                self.init_git()
                self.alter(filename, lambda record: record.update(findings=[], status="complete"))
                self.assertIn("must be non-empty", self.selected("run", success=False))
        self.assertIn("5 review file(s)", self.cli("validate", "--mode", "combined"))

    def test_missing_malformed_and_wrong_link(self):
        self.assertIn("found 0", self.selected("run", success=False))
        self.init_git()
        (self.working / "pressure-test.yaml").write_text("[]")
        self.assertIn("nonempty review mapping", self.selected("validate", success=False))
        (self.working / "pressure-test.yaml").unlink()
        self.assertIn("missing selected review file", self.selected("render", success=False))
        self.alter("combined-review.yaml", lambda record: record.update(
            rahp_review="../../../examples/trust-tasks-spec/pressure-test.yaml"))
        self.assertIn("must reference", self.selected("run", success=False))

    def test_mismatched_cross_lens_git_identity_fails(self):
        self.init_git()
        self.alter("security-findings.yaml", lambda record: record["target"].update(
            commit="b" * 40))
        self.assertIn("target.commit differs", self.selected("validate", success=False))

    def test_promotion_rewrites_links_and_refuses_ambiguous_selection(self):
        self.init_git()
        self.selected("run")
        self.selected("promote")
        self.assertIn("found 2", self.selected("validate", success=False))
        self.selected("validate", "--storage", "exemplar")
        self.selected("validate", "--storage", "working")

    def test_symlinked_output_is_rejected_before_write(self):
        self.init_git()
        other = self.root / "elsewhere.md"
        other.write_text("original")
        (self.working / "SECURITY_REVIEW.md").symlink_to(other)
        self.assertIn("symbolic link", self.selected("run", success=False))
        self.assertEqual(other.read_text(), "original")

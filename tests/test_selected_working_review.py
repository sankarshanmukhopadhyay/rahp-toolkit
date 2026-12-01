"""Exercise the user-facing combined review path against working and exemplar data."""
import hashlib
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

    def test_retained_source_and_mismatched_cross_lens_pin(self):
        archive = self.root / "retained.zip"
        archive.write_bytes(b"retained evidence")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        options = ("--title", "Archive", "--version", "retained draft",
                   "--source-uri", "https://example.org/guide",
                   "--source-access", "Available by request",
                   "--publisher-authenticity", "Unverified")
        self.assertIn("64 lowercase", self.selected("init", "--source-sha256", "abc",
                                                   *options, success=False))
        self.selected("init", "--source-sha256", digest, *options)
        self.assertIn("verified against supplied bytes",
                      self.selected("run", "--source-archive", str(archive)))
        for name in ("README.md", "SECURITY_REVIEW.md", "COMBINED_REVIEW.md"):
            rendered = (self.working / name).read_text()
            self.assertIn(digest, rendered)
            self.assertIn("Unverified", rendered)
        self.assertIn("bytes unverified", self.selected("validate"))
        archive.write_bytes(b"unrelated bytes")
        self.assertIn("SHA-256 mismatch",
                      self.selected("validate", "--source-archive", str(archive), success=False))
        self.alter("security-findings.yaml", lambda record: record["target"].update(
            evidence_pin="sha256:" + "b" * 64))
        self.assertIn("target.evidence_pin differs", self.selected("validate", success=False))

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

    def test_documentary_alignment_scope_requires_open_retained_working_case(self):
        self.selected("init", "--title", "Archive", "--version", "draft", "--source-sha256",
                      "a" * 64, "--source-uri", "https://example.org/guide", "--source-access",
                      "Available by request", "--publisher-authenticity", "Unverified")
        source = self.root / "examples/security-hardening/credential-spec/findings.yaml"
        finding = yaml.safe_load(source.read_text())["review"]["findings"][0]
        finding.pop("external_alignment")
        path = self.working / "security-findings.yaml"
        self.alter(path.name, lambda r: r.update(
            findings=[finding], summary={"finding_count": 1, "open_count": 1},
            external_alignment_scope={"status": "not-assessed", "reason": "Outside this documentary scope."},
        ))
        original = path.read_text()
        self.assertIn("External standards alignment not assessed", self.selected("run"))
        self.assertIn("**Not assessed.**", (self.working / "SECURITY_REVIEW.md").read_text())
        combined_path = self.working / "COMBINED_REVIEW.md"
        self.assertIn("External standards alignment not assessed", combined_path.read_text())
        self.assertIn("cannot promote", self.selected("promote", success=False))
        self.alter(path.name, lambda r: r.pop("external_alignment_scope"))
        self.assertIn("external_alignment required", self.selected("promote", success=False))
        self.assertFalse((self.root / "examples/combined/selected").exists())

        changes = (
            (lambda r: r.pop("external_alignment_scope"), "external_alignment required"),
            (lambda r: r["external_alignment_scope"].update(reason="  "), "requires status not-assessed and a reason"),
            (lambda r: r.update(status="complete"), "requires an in-progress retained-document"),
            (lambda r: r["findings"][0].update(status="resolved"), "must remain open"),
            (lambda r: r["findings"][0].update(external_alignment=[]), "conflicts with the review scope"),
            (lambda r: r["findings"][0]["rahp"].update(risks=["EX-RK-UNKNOWN"]), "does not resolve"),
        )
        for change, diagnostic in changes:
            with self.subTest(diagnostic=diagnostic):
                path.write_text(original)
                self.alter(path.name, change)
                self.assertIn(diagnostic, self.selected("run", success=False))

        path.write_text(original)
        self.alter("combined-review.yaml", lambda r: r.update(status="complete"))
        self.assertIn("combined review must remain in-progress", self.selected("run", success=False))
        exemplar = self.root / "examples/security-hardening/selected"
        exemplar.mkdir()
        shutil.copy2(path, exemplar / "findings.yaml")
        self.assertIn("requires an in-progress retained-document", self.cli(
            "run", "--mode", "security", "--slug", "selected", "--storage", "exemplar", success=False))

        self.init_git()
        self.alter(path.name, lambda r: r.update(external_alignment_scope={
            "status": "not-assessed", "reason": "Outside this documentary scope."}))
        self.assertIn("requires an in-progress retained-document", self.selected("run", success=False))

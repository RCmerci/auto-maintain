import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path


LEADER = Path(__file__).resolve().parents[1] / "skills/auto-maintain-mode"
CANDIDATE = LEADER / "scripts/verify-candidate.sh"
INSTALL = (LEADER / "scripts/prepare-worker-skills.sh").read_text()


class MaintenanceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = dict(
            PATH=os.environ["PATH"], HOME=str(self.root), GIT_CONFIG_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="file", GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test",
            GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid",
        )
        self.repo = self.root / "repo"
        self.git(self.root, "init", "-q", self.repo)

    def command(self, cwd, *args, script=None, expected=0, **env):
        result = subprocess.run(
            args, cwd=cwd, input=script, text=True, capture_output=True,
            env={**self.env, **env}, timeout=30,
        )
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        return (result.stderr if expected else result.stdout).strip()

    def git(self, cwd, *args):
        return self.command(cwd, "git", *args)

    def commit(self, repo):
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", "Fixture")
        return self.git(repo, "rev-parse", "HEAD")

    def freeze(self):
        scratch = self.root / "review"
        parent = self.git(self.repo, "rev-parse", "HEAD")
        output = self.command(self.repo, CANDIDATE, "freeze", parent, scratch)
        ids = dict(re.findall(r"^(Candidate|Index) tree ([0-9a-f]+)$", output, re.MULTILINE))
        return dict(
            parent=parent, scratch=str(scratch), pack=str(scratch / "candidate.pack"),
            candidate=ids["Candidate"], frozen_index=ids["Index"],
        )

    def candidate(self, repo, action, snapshot, expected=0, commit=None):
        fields = {
            "materialize": ["parent", "candidate", "pack"],
            "check": ["parent", "candidate"],
            "stage": ["parent", "candidate", "verified", "frozen_index"],
            "confirm": ["parent", "verified", "commit"],
        }
        values = dict(snapshot, commit=commit)
        return self.command(repo, CANDIDATE, action, *(values[k] for k in fields[action]),
                            expected=expected)

    def test_forced_ignored_addition_survives_publication(self):
        repo = self.repo
        (repo / ".gitignore").write_text("*.out\n")
        self.commit(repo)
        (repo / "expected.out").write_text("approved")
        (repo / "other.out").write_text("generated")
        self.git(repo, "add", "-f", "expected.out")
        (repo / "source").write_text("change")
        snap = self.freeze()
        self.assertEqual(self.git(repo, "ls-tree", "--name-only", snap["candidate"]).splitlines(),
                         [".gitignore", "expected.out", "source"])
        verifier = self.root / "verifier"
        self.git(self.root, "clone", "--no-checkout", "-q", repo, verifier)
        self.candidate(verifier, "materialize", snap)
        self.assertEqual((verifier / "expected.out").read_text(), "approved")
        snap["verified"] = self.git(verifier, "write-tree")
        self.candidate(repo, "stage", snap)
        self.git(repo, "commit", "-qm", "publish")
        self.candidate(repo, "confirm", snap, commit=self.git(repo, "rev-parse", "HEAD"))
        self.assertEqual(self.git(repo, "show", "HEAD:expected.out"), "approved")

    def test_freeze_rejects_divergent_staged_content(self):
        path = self.repo / "two versions"
        path.write_text("before")
        parent = self.commit(self.repo)
        path.write_text("staged")
        self.git(self.repo, "add", path)
        path.write_text("working")
        self.command(self.repo, CANDIDATE, "freeze", parent, self.root / "review", expected=1)
        self.assertEqual(self.git(self.repo, "show", ":two versions"), "staged")
        self.assertEqual(path.read_text(), "working")

    def test_rejects_drift_and_preserves_previous_snapshot(self):
        (self.repo / "file").write_text("before")
        self.commit(self.repo)
        (self.repo / "file").write_text("after")
        snapshot = self.freeze()
        self.command(self.repo, CANDIDATE, "freeze", snapshot["parent"],
                     snapshot["scratch"], expected=1)
        verifier = self.root / "fresh"
        self.git(self.root, "clone", "--no-checkout", "-q", self.repo, verifier)
        self.candidate(verifier, "materialize", snapshot)
        (verifier / "extra").touch()
        self.candidate(verifier, "check", snapshot, expected=1)
        (verifier / "extra").unlink()
        (verifier / "file").write_text("changed")
        self.candidate(verifier, "check", snapshot, expected=1)
        (self.repo / "file").write_text("late")
        snapshot["verified"] = snapshot["candidate"]
        self.candidate(self.repo, "stage", snapshot, expected=1)
        self.assertEqual(self.git(self.repo, "write-tree"), snapshot["frozen_index"])

    def test_review_and_verification_see_hidden_changes(self):
        repo = self.repo
        lib = self.root / "library"
        self.git(self.root, "init", "-q", lib)
        (lib / "version").write_text("old")
        old = self.commit(lib)
        (lib / "version").write_text("new")
        new = self.commit(lib)
        self.git(repo, "submodule", "add", "-q", lib.as_uri(), "dep")
        self.git(repo / "dep", "checkout", "-q", old)
        self.git(repo, "config", "-f", ".gitmodules", "submodule.dep.ignore", "all")
        self.git(repo, "config", "diff.summary.textconv", "head -n 1")
        (repo / ".gitattributes").write_text("records diff=summary\n")
        (repo / "records").write_text("header\nold value\n")
        self.commit(repo)
        (repo / "records").write_text("header\nnew value\n")
        self.git(repo / "dep", "checkout", "-q", new)
        snapshot = self.freeze()
        review = (self.root / "review/review.diff").read_text()
        for expected in (old, new, "+new value"):
            self.assertIn(expected, review)

        verifier = self.root / "verifier"
        self.git(self.root, "clone", "--no-checkout", "-q", repo.as_uri(), verifier)
        self.candidate(verifier, "materialize", snapshot)
        self.git(verifier, "submodule", "update", "--init")
        self.candidate(verifier, "check", snapshot)
        self.git(verifier / "dep", "checkout", "-q", old)
        self.candidate(verifier, "check", snapshot, expected=1)

    def test_publisher_preserves_late_staging(self):
        repo = self.repo
        (repo / "notes").write_text("unchanged")
        self.commit(repo)
        (repo / "source").write_text("verified")
        snapshot = self.freeze()
        snapshot["verified"] = snapshot["candidate"]
        (repo / "notes").write_text("staged separately")
        self.git(repo, "add", "notes")
        (repo / "notes").write_text("unchanged")
        error = self.candidate(repo, "stage", snapshot, expected=1)
        self.assertIn("Index changed after freeze", error)
        self.assertEqual(self.git(repo, "show", ":notes"), "staged separately")
        self.git(repo, "restore", "--staged", "notes")
        self.candidate(repo, "stage", snapshot)
        self.git(repo, "commit", "-qm", "Verified")
        commit = self.git(repo, "rev-parse", "HEAD")
        self.candidate(repo, "confirm", snapshot, commit=commit)

    def test_workers_keep_their_pin_across_updates_and_resume(self):
        def install(run, sha, expected=0):
            result = self.command(
                self.root, "sh", "-s", "--", self.root / run, sha,
                script=INSTALL, expected=expected,
            )
            return result if expected else Path(result)

        self.git(
            self.repo, "config", "--global", f"url.{self.repo.as_uri()}.insteadOf",
            "https://github.com/RCmerci/auto-maintain.git",
        )
        skill = Path("skills/auto-maintain-testing-mode/SKILL.md")
        leader = Path("skills/auto-maintain-mode/SKILL.md")
        media = Path("skills/before-after/SKILL.md")
        renderer = Path("skills/before-after/scripts/compare.py")
        for file in (skill, leader, media, renderer):
            (self.repo / file.parent).mkdir(parents=True)
            (self.repo / file).write_text("first")
        first = self.commit(self.repo)
        a = install("run A", first)
        (self.repo / skill).write_text("second")
        second = self.commit(self.repo)
        b = install("run B", second)
        self.assertEqual((b / ".pi" / skill).read_text(), "second")
        self.assertFalse((b / ".pi" / leader).exists())
        self.repo.rename(self.root / "offline")
        self.assertEqual(install("run A", first), a)
        self.assertEqual((a / ".pi" / skill).read_text(), "first")
        install("retry", first, expected=128)
        (self.root / "offline").rename(self.repo)
        self.assertEqual((install("retry", first) / ".pi" / skill).read_text(), "first")
        self.assertEqual((a / ".pi" / media).read_text(), "first")
        self.assertEqual((a / ".pi" / renderer).read_text(), "first")
        (a / ".pi" / renderer).unlink()
        self.assertIn("Modified or missing", install("run A", first, expected=1))
        (b / ".pi" / skill).write_text("local edit")
        self.assertIn("Modified or missing", install("run B", second, expected=1))
        self.assertEqual((b / ".pi" / skill).read_text(), "local edit")

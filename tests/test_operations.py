"""Offline checks for the executable maintenance protocols."""

import datetime
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "skills/auto-maintain-mode/scripts"
BASE = "a" * 40
TREE = "b" * 40
HOST = "github.com"
ORIGIN = "https://github.com/owner/repo.git"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Sandbox(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.bin = self.root / "tools"
        self.bin.mkdir()
        self.env = dict(
            PATH=f"{self.bin}:{os.environ['PATH']}",
            HOME=str(self.root),
            HERDR_ENV="1",
            GIT_CONFIG_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="file",
            GIT_AUTHOR_NAME="Test",
            GIT_COMMITTER_NAME="Test",
            GIT_AUTHOR_EMAIL="a@example.invalid",
            GIT_COMMITTER_EMAIL="a@example.invalid",
        )
        self.env["XDG_STATE_HOME"] = str(self.root / "state")
        self.run = self.root / "state/auto-maintain/runs/demo"
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", ORIGIN)
        (self.repo / "source").write_text("before")
        self.git("add", ".")
        self.git("commit", "-qm", "first")
        self.base = self.git("rev-parse", "HEAD")
        start = datetime.datetime.now(datetime.timezone.utc)
        self.ctx = dict(
            run_id="demo",
            host=HOST,
            repo="owner/repo",
            repo_id=78,
            branch="main",
            base=self.base,
            skills_sha=BASE,
            started_at=start.isoformat(),
            deadline=(start + datetime.timedelta(hours=1)).isoformat(),
            authorization="Decision recorded separately",
        )
        self.cli("leader", "run-manifest", "init", self.run, data=self.ctx)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.repo, *args], env=self.env, text=True).strip()

    def fake(self, name, body):
        f = self.bin / name
        f.write_text(
            "#!/usr/bin/env python3\nimport sys,json,os\nfrom pathlib import Path\n"
            "args=sys.argv[1:]\nroot=Path.home()\n" + body
        )
        f.chmod(0o700)
        return f

    def cli(self, name, *args, data=None, ok=True):
        result = subprocess.run(
            [sys.executable, "-B", TOOLS / (name + ".py"), *args],
            input=json.dumps(data),
            env=self.env,
            text=True,
            cwd=self.root,
            timeout=20,
            capture_output=True,
        )
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return json.loads(result.stdout) if result.stdout.lstrip().startswith(("{", "[")) else None

    def record(self, key, kind, ok=True, **fields):
        return self.cli(
            "leader",
            "run-manifest",
            "record",
            self.run,
            key,
            ok=ok,
            data=dict(kind=kind, cycle="01", **fields),
        )


class Operations(Sandbox):
    def ops(self, action, ok=True, **kw):
        return self.cli("operations", action, data=dict(repo=str(self.repo), **kw), ok=ok)

    def test_journal_location_follows_state_home_and_run_id(self):
        for target in (self.root / "other", self.run.parent / "mismatch"):
            self.cli("leader", "run-manifest", "init", target, data=self.ctx, ok=False)
            self.assertFalse(target.exists())
        for index, value in enumerate(("", "relative")):
            self.env["XDG_STATE_HOME"] = value
            name = f"fallback-{index}"
            target = self.root / ".local/state/auto-maintain/runs" / name
            self.cli("leader", "run-manifest", "init", target, data=dict(self.ctx, run_id=name))
            self.assertTrue((target / "run.json").is_file())
            self.assertEqual(target.stat().st_mode & 0o777, 0o700)

    def test_clock_and_repo_identity(self):
        for bad in ("0h", "-5m", "1hrubbish", "1.5m"):
            self.ops("clock", duration=bad, ok=False)
        clock = self.ops("clock", duration="1h30m", started_at="2026-01-01T00:00:00Z")
        self.assertEqual(clock["wrap_up"], "2026-01-01T01:21:00+00:00")
        self.assertEqual(self.ops("clock", duration="12h")["reserve_seconds"], 1800)
        self.fake(
            "gh",
            """
if 'repos/owner/repo' in args:
    print(json.dumps(dict(id=78,full_name='owner/repo',default_branch='main',permissions={'push':False})))
else:
    assert 'repos/owner/repo/git/ref/heads/main' in args
    print(json.dumps(dict(object=dict(sha="a"*40))))
""",
        )
        resolved = self.ops("target", url="git@github.com:owner/repo.git")
        self.assertEqual((resolved["repo_id"], resolved["base"]), (78, BASE))
        self.assertEqual(self.ops("target")["repo"], "owner/repo")
        self.ops("target", url="garbage", ok=False)
        identity = self.ops("inspect", context=self.ctx)["checkout_identity"]
        self.assertEqual(identity["checkout"], str(self.repo))
        self.assertEqual((identity["device"], identity["inode"]), (self.repo.stat().st_dev, self.repo.stat().st_ino))
        self.git("remote", "set-url", "--add", "--push", "origin", ORIGIN)
        self.git("remote", "set-url", "--add", "--push", "origin", "git@github.com:wrong/repo.git")
        self.ops("inspect", context=self.ctx, ok=False)

    def test_checkout_lock_checkpoint_and_drift(self):
        lock = dict(context=self.ctx, head=self.base, branch="main")
        self.ops("lock", ok=False, **dict(lock, branch="wrong"))
        result = self.ops("lock", **lock)
        self.assertTrue(Path(result["lock"]).exists())
        self.ops("lock", ok=False, **lock)
        request = dict(**lock, cycle="03", output=str(self.root / "snapshot"))
        self.ops("begin", ok=False, **dict(request, branch="wrong"))
        self.ops("begin", **request)
        self.assertEqual(self.git("branch", "--show-current"), "auto-maintain/demo/03")
        self.assertTrue((self.root / "snapshot/head").is_file())
        (self.repo / "source").write_text("after")
        (self.repo / "extra").write_text("untracked")
        checkpoint = self.ops("checkpoint", output=str(self.root / "s2"), include=["extra"])
        self.assertEqual(checkpoint["untracked"], ["extra"])
        self.assertEqual((self.root / "s2/files/extra").read_text(), "untracked")
        self.ops("unlock", **lock, released=True, ok=False)
        self.git("add", ".")
        tree = self.git("write-tree")
        pair = dict(parent=self.base, tree=tree, paths=["source", "extra"])
        audit = self.ops("audit", **pair)
        self.assertEqual(len(audit["digest"]), 64)
        self.ops("audit", **dict(pair, paths=["source"]), ok=False)
        self.ops("audit", **pair, digest="d" * 64, ok=False)
        self.git("commit", "-qm", "approved")
        tip = self.git("rev-parse", "HEAD")
        report = self.ops("upstream", base=self.base, upstream=self.base, tip=tip)
        self.assertEqual(report["merged_tree"], tree)
        self.assertEqual(report["overlap"], [])
        self.assertEqual(report["tip_paths"], ["extra", "source"])
        self.assertEqual(report["upstream_paths"], [])
        self.assertFalse(report["identical_tree"])
        release = dict(run_id="demo", repo_id=78, head=tip, last_event="closed", outstanding=[])
        job = dict(context=self.ctx, head=tip, tree=tree, branch="auto-maintain/demo/03", release=release)
        self.ops("unlock", **dict(job, release=dict(release, outstanding=["task"])), ok=False)
        self.ops("unlock", **dict(job, context=dict(self.ctx, run_id="another")), ok=False)
        self.ops("unlock", **dict(job, tree=BASE), ok=False)
        self.ops("unlock", **job)
        self.assertFalse(Path(result["lock"]).exists())

    def test_closeout_compares_latest_target_without_moving_the_stack(self):
        self.git("checkout", "-qb", "stack")
        (self.repo / "source").write_text("stack")
        self.git("commit", "-qam", "candidate")
        tip = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "main")
        (self.repo / "notes").write_text("unrelated")
        self.git("add", "notes")
        self.git("commit", "-qm", "docs")
        unrelated = self.git("rev-parse", "HEAD")
        (self.repo / "source").write_text("upstream")
        self.git("commit", "-qam", "conflicting change")
        latest = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "stack")

        clean = self.ops("upstream", base=self.base, upstream=unrelated, tip=tip)
        self.assertFalse(clean["conflict"])
        self.assertEqual(self.git("show", clean["merged_tree"] + ":notes"), "unrelated")
        self.assertEqual(self.git("show", clean["merged_tree"] + ":source"), "stack")
        conflict = self.ops("upstream", base=self.base, upstream=latest, tip=tip)
        self.assertTrue(conflict["conflict"])
        self.assertEqual(conflict["overlap"], ["source"])
        self.assertIsNone(conflict["merged_tree"])
        self.assertEqual(self.git("rev-parse", "HEAD"), tip)
        self.assertEqual(self.git("rev-parse", "main"), latest)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_declared_gitlink_ids_and_reviewed_diff(self):
        self.git("update-index", "--add", "--cacheinfo", "160000," + self.base + ",component")
        tree = self.git("write-tree")
        request = dict(parent=self.base, tree=tree, paths=["component"], modes={"component": "160000"})
        self.ops("audit", **request, ok=False)
        self.ops("audit", **request, gitlinks={"component": BASE}, ok=False)
        recorded = self.ops("audit", **request, gitlinks={"component": self.base})
        self.assertEqual(recorded["gitlinks"], {"component": self.base})

    def test_preflight_and_installation(self):
        self.fake("gh", "print('--attach' if args[:2]==['pr','edit'] else 'no attachments')")
        facts = self.ops("probe", commands=["git", "nonexistent_xyz"], paths=[str(self.repo)])
        self.assertIsNone(facts["commands"]["nonexistent_xyz"])
        self.assertTrue(facts["attachments"]["edit"])
        self.assertFalse(facts["attachments"]["create"])
        self.assertGreater(facts["free_bytes"], 0)
        target = self.root / "installed"
        result = self.ops("install", directory=str(target))
        self.assertEqual(result["files"]["vm.py"], sha((TOOLS / "vm.py").read_bytes()))
        self.assertTrue(os.access(target / "verify-candidate.sh", os.X_OK))
        self.ops("inspect-tools", directory=str(target), expected=result["files"])
        (target / "vm.py").write_text("edited")
        self.ops("inspect-tools", directory=str(target), expected=result["files"], ok=False)
        self.ops("install", directory=str(target), ok=False)
        self.assertEqual((target / "vm.py").read_text(), "edited")


class Verification(Sandbox):
    def check(self, action, ok=True, **kw):
        return self.cli("verification", action, data=kw, ok=ok)

    def test_control_evidence_and_inputs(self):
        self.check("compare", expected={"a": [1]}, observed={"a": [1]})
        self.check("compare", expected={"a": [1]}, observed={"a": [True]}, ok=False)
        self.check("compare", expected={"a": [1]}, observed={"a": [1, 1]}, ok=False)
        self.check(
            "control",
            expected_failures=["id"],
            baseline=[],
            mutant=["id"],
            diff="d" * 64,
            expected_diff="d" * 64,
        )
        self.check(
            "control",
            expected_failures=["id"],
            baseline=[],
            mutant=["setup"],
            diff="d" * 64,
            expected_diff="d" * 64,
            ok=False,
        )
        manifest = self.check("files", root=str(self.repo), paths=["source"])
        self.assertEqual(manifest["source"]["sha256"], sha(b"before"))
        self.check("files", root=str(self.repo), paths=["../run/run.json"], ok=False)
        (self.repo / "source").write_text("other")
        self.check("files", root=str(self.repo), paths=["source"], expected=manifest, ok=False)

    def test_measurements_and_scan(self):
        out = self.check("samples", unit="ms", series={"parent": [9, 2, 1], "candidate": [4, 1, 1]}, warmup=1)
        self.assertEqual(out["series"]["parent"]["median"], 1.5)
        self.assertEqual(out["series"]["candidate"]["p95"], 1)
        self.assertIn("plot", out)
        self.check("samples", unit="", series={"a": [1], "b": [2]}, warmup=1, ok=False)
        self.check("trace", required=[["save", "done"]], attempts=[["save", "write", "done"]])
        self.check("trace", required=[["save", "done"]], attempts=[["done", "save"]], ok=False)
        self.check("trace", required=[["save", "done"]], attempts=[["save"], ["done"]], ok=False)
        self.check(
            "scan", root=str(self.repo), paths=["source"], required=["before"], forbidden=["deprecated"]
        )
        self.check("scan", root=str(self.repo), paths=["source"], required=["after"], ok=False)

    def test_trusted_job_retains_failures_without_running_arbitrary_text(self):
        cmd = self.fake("tool", "assert args==['; echo bad']\nprint(json.dumps({'tests':3}))")
        spec = dict(
            argv=[str(cmd), "; echo bad"],
            cwd=str(self.repo),
            output=str(self.root / "results"),
            timeout=5,
            inputs={str(cmd): sha(cmd.read_bytes())},
            counts={"tests": 1},
        )
        self.assertEqual(self.check("run", **spec)["exit"], 0)
        self.check("run", **spec, ok=False)
        self.check("run", **dict(spec, output=str(self.root / "missing"), counts={"tests": 4}), ok=False)
        self.assertTrue((self.root / "missing/result.json").is_file())
        cmd.write_text("#!/bin/sh\nexit 0\n")
        self.check("run", **dict(spec, output=str(self.root / "bad")), ok=False)
        self.assertFalse((self.root / "bad/stdout").exists())
        cmd = self.fake("tool", "import time\ntime.sleep(10)")
        spec.update(
            output=str(self.root / "timeout"),
            timeout=0.1,
            inputs={str(cmd): sha(cmd.read_bytes())},
            counts={},
        )
        self.check("run", **spec, ok=False)
        self.assertTrue(json.loads((self.root / "timeout/result.json").read_text())["timed_out"])

    def test_deploy_with_private_verifiable_bundle(self):
        self.fake(
            "ssh",
            """
import subprocess
assert args[:4]==["-o","BatchMode=yes","--","user@vm"]
sys.exit(subprocess.call(["sh","-c",args[4]]))
""",
        )
        folder = self.root / "remote tools"
        args = dict(vm="user@vm", directory=str(folder))
        result = self.cli("operations", "deploy", data=args)
        self.assertEqual(result["files"]["vm.py"], sha((TOOLS / "vm.py").read_bytes()))
        self.assertTrue(os.access(folder / "vm.py", os.X_OK))
        self.cli("operations", "deploy", data=args, ok=False)
        (folder / "vm.py").write_text("other")
        self.cli("operations", "remote-check", data=args, ok=False)

    def test_explicit_model_result_and_missing_job(self):
        cmd = self.fake("checker", "print(json.dumps(dict(states=3,complete=False,violations=[])))")
        job = dict(
            argv=[str(cmd)],
            cwd=str(self.repo),
            output=str(self.root / "job"),
            timeout=5,
            inputs={str(cmd): sha(cmd.read_bytes())},
            counts={"states": 1},
            expect={"complete": True, "violations": []},
        )
        self.check("run", **job, ok=False)
        failed = json.loads((self.root / "job/result.json").read_text())
        self.assertEqual(failed["mismatches"], ["complete"])
        self.assertEqual(failed["counts"], {"states": 3})
        cmd.chmod(0o600)
        self.check("run", **dict(job, output=str(self.root / "broken")), ok=False)
        self.assertIn("error", json.loads((self.root / "broken/result.json").read_text()))

    def test_declared_links_literals_flags_and_import_edges(self):
        (self.repo / "docs").mkdir()
        (self.repo / "guide.md").write_text("[go](docs/page.md#quick-start)\n`run -q`\n")
        target = self.repo / "docs/page.md"
        target.write_text("# Quick start\n")
        rules = dict(
            root=str(self.repo),
            paths=["guide.md"],
            required=["run -q"],
            links=[dict(source="guide.md", target="docs/page.md#quick-start", anchor="# Quick start")],
        )
        self.assertEqual(self.check("scan", **rules)["links"], ["docs/page.md#quick-start"])
        target.write_text("No matching heading\n")
        self.check("scan", **rules, ok=False)
        target.unlink()
        self.check("scan", **rules, ok=False)
        (self.repo / "help").write_text("    --target-version   Use version\n")
        self.check("scan", root=str(self.repo), paths=["help"], flags=["--target"], ok=False)
        self.check("scan", root=str(self.repo), paths=["help"], flags=["--target-version"])
        self.git("add", "guide.md")
        edges = self.check("scan", root=str(self.repo), globs=["*.md"], required=["docs/page.md"])
        self.assertEqual(edges["hits"]["docs/page.md"], [["guide.md", 1]])

    def test_exact_comparators_and_artifact_inventory(self):
        report = self.check("compare", expected={"a": "1", "b": "2"}, observed={"a": "3", "c": "4"}, ok=False)
        self.assertEqual((report["added"], report["removed"], report["changed"]), (["c"], ["b"], ["a"]))
        self.check("compare", expected={}, observed={}, fields=["fixture"], ok=False)
        self.check("compare", expected={"a": "1"}, observed={"a": "1", "extra": True}, fields=["a"])
        attrs = dict(case="abc", role="verify", attempt=2, parent=self.base, tree=TREE)
        job = dict(root=str(self.repo), paths=["source"], identity=attrs)
        entry = self.check("files", **job)
        self.assertEqual(entry["identity"], attrs)
        self.check("files", **job, expected=entry)
        self.check("files", **dict(job, identity=dict(attrs, attempt=3)), expected=entry, ok=False)
        self.check("files", **dict(job, paths=["source", "source"]), ok=False)

    def test_benchmark_schedule_is_a_fixed_input(self):
        cmd = self.fake("measure", "print(json.dumps(dict(value=int(args[0]),unit='ms')))")
        common = dict(inputs={str(cmd): sha(cmd.read_bytes())}, timeout=5, cwd=str(self.repo))
        spec = dict(
            output=str(self.root / "output"),
            unit="ms",
            warmup=1,
            jobs={
                "parent": dict(common, argv=[str(cmd), "2"]),
                "candidate": dict(common, argv=[str(cmd), "1"]),
            },
            schedule=["parent", "candidate", "candidate", "parent"],
        )
        result = self.check("benchmark", **spec)
        self.assertEqual(result["median_delta"], -1)
        self.assertEqual(result["raw"], {"parent": [2, 2], "candidate": [1, 1]})
        self.assertTrue((self.root / "output/0003-candidate/stdout").is_file())
        self.check("benchmark", **dict(spec, output=str(self.root / "bad"), schedule=["parent"]), ok=False)
        self.assertFalse((self.root / "bad").exists())


class Inputs(Sandbox):
    def test_invalid_json_stops_before_journal_changes(self):
        path = self.run / "run.json"
        initial = path.read_bytes()
        for payload in (
            '{"kind":"phase","cycle":"01","phase":"one","phase":"two"}',
            '{"kind":"phase","cycle":"01","phase":"one","x":NaN}',
            "[]",
            "true",
        ):
            p = subprocess.run(
                [sys.executable, "-B", TOOLS / "leader.py", "run-manifest", "record", self.run, "test"],
                input=payload,
                env=self.env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn("Traceback", p.stderr)
            self.assertEqual(path.read_bytes(), initial)

    def test_unexpected_helper_mode_and_stale_journal(self):
        folder = self.root / "install"
        result = self.cli("operations", "install", data=dict(directory=str(folder)))
        (folder / "vm.py").chmod(0o600)
        self.cli(
            "operations",
            "inspect-tools",
            data=dict(directory=str(folder), expected=result["files"]),
            ok=False,
        )
        path = self.run / "run.json"
        journal = json.loads(path.read_text())
        journal["context"]["repo_id"] = False
        path.write_text(json.dumps(journal))
        self.cli("leader", "plan", self.run, ok=False)

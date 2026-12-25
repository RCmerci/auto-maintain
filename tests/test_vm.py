import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/auto-maintain-mode/scripts"


class VMTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name).resolve()
        self.task = Path(self.vm("scratch-manager", "create", self.run_dir, "01-check"))
        self.clearance = dict(
            task=str(self.task), intent="01-check-cleanup", exit="01-check-exited", services=[], consumers={}
        )
        self.cli = self.run_dir / "fake cli"
        self.cli.write_text("""#!/bin/sh
echo "$HOME"
echo "$LOGSEQ_CLI_ROOT_DIR"
echo "${LOGSEQ_CLI_CONFIG-unset}"
printf '%s\\n' "$@"
""")
        self.cli.chmod(0o700)

    def vm(self, *args, success=True, cwd=None, data=None):
        result = subprocess.run(
            [SCRIPTS / "vm.py", *args],
            text=True,
            capture_output=True,
            cwd=cwd,
            input=json.dumps(data),
            env=dict(os.environ, LOGSEQ_CLI_CONFIG="/real/config", HOME=str(self.run_dir)),
            timeout=15,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout.strip()

    def test_injects_private_paths_and_rejects_overrides(self):
        args = ["run-isolated", self.task, "source", self.cli, "graph", "info"]
        out = self.vm(*args, "--graph", "a b").splitlines()
        self.assertEqual(out[2:], ["unset", "--root-dir", out[1], "graph", "info", "--graph", "a b"])
        for path in out[:2]:
            self.assertIn(self.task / "work", Path(path).parents)
        for option in ["--config", "--root-dir=/real", "--", "--root-dir"]:
            self.vm(*args, option, success=False)
        self.vm("run-isolated", self.run_dir, "src", self.cli, success=False)
        self.vm("run-isolated", self.task, "..", self.cli, success=False)
        Path(out[1]).rmdir()
        Path(out[1]).symlink_to(self.run_dir)
        self.vm(*args, success=False)

    def test_only_empty_server_inventory_allows_cleanup(self):
        args = ["run-isolated", self.task, "test", self.cli, "server", "list", "--output", "json"]
        release = ["scratch-manager", "release", self.task]
        for servers in ([{"pid": 1}], []):
            response = json.dumps({"status": "ok", "data": {"servers": servers}})
            self.cli.write_text(f"#!/bin/sh\necho '{response}'\n")
            self.vm(*args)
            self.vm(*release, success=not servers, data=self.clearance)

    def test_cleanup_keeps_evidence_and_refuses_redirected_work(self):
        evidence = self.task / "evidence/proof"
        evidence.touch()
        release = ["scratch-manager", "release", self.task]
        self.vm(*release, success=False)
        work = self.task / "work"
        work.rename(self.task / "save")
        work.symlink_to(self.run_dir)
        self.vm(*release, data=self.clearance, success=False)
        work.unlink()
        (self.task / "save").rename(work)
        for invalid in (
            dict(task="/other"),
            dict(exit=""),
            dict(services=["running"]),
            dict(consumers={"job": None}),
        ):
            self.vm(*release, data=dict(self.clearance, **invalid), success=False)
            self.assertTrue(work.is_dir())
        self.vm(*release, data=self.clearance)
        self.assertFalse(work.exists())
        self.assertTrue(evidence.exists())
        self.vm("scratch-manager", "create", self.run_dir, "01-check", success=False)

    def test_cache_seed_is_independent_and_checks_contents(self):
        cache = self.run_dir / "cache"
        cache.mkdir()
        (cache / "data").write_text("immutable")
        inputs = dict(source="v1", lock="abc", toolchain="gcc", platform="test", configuration="debug")
        digest = json.loads(self.vm("cache-key", cache, data=inputs))["key"]
        seed = ["scratch-manager", "seed", self.task, cache, digest]
        self.vm(*seed, "build", data=inputs)
        (self.task / "work/build/data").write_text("changed")
        self.assertEqual((cache / "data").read_text(), "immutable")
        self.vm(*seed, "build", success=False, data=inputs)
        (cache / "data").write_text("unexpected")
        self.vm(*seed, "other", success=False, data=inputs)
        (cache / "escape").symlink_to(self.run_dir)
        self.vm("cache-key", cache, success=False, data=inputs)

    def test_verifiers_can_use_private_copies_of_one_frozen_build(self):
        build = self.run_dir / "frozen-build"
        build.mkdir()
        (build / "app").write_bytes(b"candidate")
        inputs = dict(source="a" * 40, lock="packages", toolchain="cc", platform="arm64", configuration="debug")
        key = json.loads(self.vm("cache-key", build, data=inputs))["key"]
        second = Path(self.vm("scratch-manager", "create", self.run_dir, "02-recovery"))
        for field in inputs:
            self.vm("scratch-manager", "seed", second, build, key, "app",
                    data={**inputs, field: "changed"}, success=False)
        for task in (self.task, second):
            self.vm("scratch-manager", "seed", task, build, key, "app", data=inputs)
        (self.task / "work/app/app").write_bytes(b"local changes")
        self.assertEqual((second / "work/app/app").read_bytes(), b"candidate")
        self.assertEqual((build / "app").read_bytes(), b"candidate")

    def test_replays_report_failed_command_and_source_drift(self):
        repo = self.task / "work/checkout"

        def git(*args):
            return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()

        repo.mkdir()
        git("init", "-q")
        (repo / "tracked").touch()
        git("add", ".")
        git("-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-qm", "seed")
        clone = Path(self.vm("scratch-manager", "clone", self.task, repo, git("rev-parse", "HEAD")))
        self.assertTrue((clone / ".git").is_dir())
        self.assertFalse((clone / "tracked").exists())
        self.vm("scratch-manager", "clone", self.task, repo, git("rev-parse", "HEAD"), success=False)
        args = [
            "replay-regressions",
            "--timeout",
            "15",
            self.task,
            git("rev-parse", "HEAD"),
            git("write-tree"),
        ]
        timeout_task = Path(self.vm("scratch-manager", "create", self.run_dir, "02-timeout"))
        isolated = Path(self.vm("scratch-manager", "clone", timeout_task, repo, args[-2]))
        subprocess.run(
            ["git", "-C", isolated, "restore", "--source=HEAD", "--staged", "--worktree", "."], check=True
        )
        slow = self.run_dir / "slow"
        slow.write_text("#!/bin/sh\nsleep 2\n")
        slow.chmod(0o700)
        self.vm(
            "replay-regressions",
            "--timeout",
            "0.5",
            timeout_task,
            args[-2],
            args[-1],
            slow,
            cwd=isolated,
            data={str(slow): hashlib.sha256(slow.read_bytes()).hexdigest()},
            success=False,
        )
        timed = json.loads((timeout_task / "evidence/replay/results.json").read_text())[0]
        self.assertTrue(timed["timed_out"])
        self.assertTrue(timed["intact"])
        recipes = []
        for name, content in [
            ("ok", 'test "$HOME" = "$TASK/work/replay-1/home" && echo passed'),
            ("red", "exit 7"),
            ("drift", "echo change > tracked"),
        ]:
            script = self.run_dir / name
            script.write_text("#!/bin/sh\n" + content + "\n")
            script.chmod(0o700)
            recipes.append(script)
        approved = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in recipes}
        logs = self.task / "evidence/replay"
        self.vm(*args, *recipes, cwd=repo, success=False, data={**approved, str(recipes[-1]): "b" * 64})
        self.assertFalse(logs.exists())
        self.vm(*args, *recipes, cwd=repo, success=False, data=approved)
        report = json.loads((logs / "results.json").read_text())
        self.assertEqual([r["exit"] for r in report], [0, 7, 0])
        self.assertFalse(report[-1]["intact"])
        self.assertIn("passed", (logs / "01.log").read_text())

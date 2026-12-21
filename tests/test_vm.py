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
        self.cli = self.run_dir / "fake cli"
        self.cli.write_text("""#!/bin/sh
echo "$HOME"
echo "$LOGSEQ_CLI_ROOT_DIR"
echo "${LOGSEQ_CLI_CONFIG-unset}"
printf '%s\\n' "$@"
""")
        self.cli.chmod(0o700)

    def vm(self, *args, success=True, cwd=None):
        result = subprocess.run(
            [SCRIPTS / "vm.py", *args], text=True, capture_output=True, cwd=cwd,
            env=dict(os.environ, LOGSEQ_CLI_CONFIG="/real/config", HOME=str(self.run_dir)),
            timeout=15)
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
        release = ["scratch-manager", "release", self.task, "--workers-stopped"]
        for servers in ([{"pid": 1}], []):
            response = json.dumps({"status": "ok", "data": {"servers": servers}})
            self.cli.write_text(f"#!/bin/sh\necho '{response}'\n")
            self.vm(*args)
            self.vm(*release, success=not servers)

    def test_cleanup_keeps_evidence_and_refuses_redirected_work(self):
        evidence = self.task / "evidence/proof"
        evidence.touch()
        release = ["scratch-manager", "release", self.task]
        self.vm(*release, success=False)
        work = self.task / "work"
        work.rename(self.task / "save")
        work.symlink_to(self.run_dir)
        self.vm(*release, "--workers-stopped", success=False)
        work.unlink()
        (self.task / "save").rename(work)
        self.vm(*release, "--workers-stopped")
        self.assertFalse(work.exists())
        self.assertTrue(evidence.exists())
        self.vm("scratch-manager", "create", self.run_dir, "01-check", success=False)

    def test_cache_seed_is_independent_and_checks_contents(self):
        cache = self.run_dir / "cache"
        cache.mkdir()
        (cache / "data").write_text("immutable")
        digest = self.vm("scratch-manager", "cache-id", cache)
        seed = ["scratch-manager", "seed", self.task, cache, digest]
        self.vm(*seed, "build")
        (self.task / "work/build/data").write_text("changed")
        self.assertEqual((cache / "data").read_text(), "immutable")
        self.vm(*seed, "build", success=False)
        (cache / "data").write_text("unexpected")
        self.vm(*seed, "other", success=False)
        (cache / "escape").symlink_to(self.run_dir)
        self.vm("scratch-manager", "cache-id", cache, success=False)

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
        args = ["replay-regressions", self.task, git("rev-parse", "HEAD"), git("write-tree")]
        recipes = []
        for name, content in [("ok", 'test "$HOME" = "$TASK/work/replay-1/home" && echo passed'), ("red", "exit 7"), ("drift", "echo change > tracked")]:
            script = self.run_dir / name
            script.write_text("#!/bin/sh\n" + content + "\n")
            script.chmod(0o700)
            recipes.append(script)
        self.vm(*args, *recipes, cwd=repo, success=False)
        logs = self.task / "evidence/replay"
        report = json.loads((logs / "results.json").read_text())
        self.assertEqual([r["exit"] for r in report], [0, 7, 0])
        self.assertFalse(report[-1]["intact"])
        self.assertIn("passed", (logs / "01.log").read_text())

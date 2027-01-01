"""Exercise the Pi hook with real files and the VM dispatcher with private tasks."""

import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_operations import TOOLS, sha


class Permissions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.task = self.root / "tasks/test"
        subprocess.run([TOOLS / "vm.py", "scratch-manager", "create", self.root, "test"],
                       capture_output=True, check=True)
        self.policy = dict(phase="verify", parent="a" * 40, cycle="01", paths=[], inputs=[],
                           commands=[], recipes={}, task="test", directory=str(self.task),
                           repo=str(self.repo), workspace=str(self.root / "workspace"),
                           poteto=str(self.root / "skills/poteto-mode"), deadline="2100-01-01T01:00:00Z")

    def env(self):
        token = base64.b64encode(json.dumps(self.policy).encode()).decode()
        return dict(PATH=os.environ["PATH"], HOME=str(self.root), AM_WORKER_POLICY=token)

    def check_tools(self, *cases):
        script = """
const hooks = {};
require(process.argv[1])({on: (event, cb) => { hooks[event] = cb; }, setActiveTools() {}});
const [cwd, ...cases] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
let status;
hooks.session_start({}, {cwd, ui: {setStatus: (_k, text) => {status = text;}}});
const allowed = cases.map(([toolName, arg]) => {
    const input = toolName === "bash" ? {command:arg} : {path:arg};
    if (hooks.tool_call({toolName, input})?.block) return false;
    if (toolName === "bash" && !input.command.includes("/tools/vm.py' worker-command "))
        throw new Error("Unmediated shell");
    return true;
});
console.log(JSON.stringify({allowed, status}));
"""
        result = subprocess.check_output(
            ["node", "-e", script, TOOLS / "worker-guard.js"], env=self.env(), text=True,
            input=json.dumps([self.policy["workspace"], *cases], default=str),
        )
        response = json.loads(result)
        self.assertEqual(response["allowed"], [expected for _, _, expected in cases])
        return response.get("status")

    def vm(self, *args, success=False):
        result = subprocess.run([sys.executable, "-B", TOOLS / "vm.py", *args], env=self.env(),
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout

    def test_no_privilege_from_shell_syntax_or_unknown_tool(self):
        self.policy["commands"] = ["test"]
        marker = self.check_tools(
            ("bash", "am-run test", True), ("bash", "am-run test > elsewhere", False),
            ("bash", "am-run test\n", False), ("bash", "am-run test; git push", False),
            ("bash", "am-run $(test)", False), ("bash", "am-run commit", False),
            ("bash", "vm.py scratch-manager release", False), ("mcp", "test", False),
            ("write", self.repo / "code", False), ("read", self.root, False),
            ("ls", self.repo, True), ("write", self.task / "evidence/reports/a", True),
            ("write", self.task / "work/probes/file", True),
            ("write", self.task / "work/repo/source", False),
            ("write", self.task / "evidence/permit.json", False),
            ("write", self.root / "tasks/other/evidence/reports/a", False),
        )
        token = self.env()["AM_WORKER_POLICY"]
        self.assertEqual(marker, "am-" + sha((token + sha((TOOLS / "worker-guard.js").read_bytes())).encode())[:20])
        self.vm("scratch-manager", "create", self.root, "other")
        self.assertFalse((self.root / "tasks/other").exists())

    def test_writer_scope_redirects_and_freeze(self):
        src = self.repo / "src"
        src.mkdir()
        (src / "link").symlink_to(self.root)
        (src / "dangling").symlink_to(self.root / "missing")
        outside = self.root / "outside"
        outside.write_text("untouched")
        os.link(outside, src / "hard")
        self.policy.update(phase="implement", paths=["src"], commands=["freeze"])
        self.check_tools(
            ("write", src / "new", True), ("edit", src / "code", True),
            ("edit", src / "link/file", False), ("write", src / "dangling", False),
            ("edit", src / "hard", False), ("write", src / ".git/config", False),
            ("write", src / "../file", False), ("edit", self.repo / "src2/file", False),
            ("bash", "am-run freeze", True),
        )
        (self.task / "evidence/freeze").mkdir()
        self.check_tools(("edit", src / "code", False))

    def test_recipe_is_bound_to_bytes_task_and_deadline(self):
        recipe = self.root / "recipes/check"
        recipe.parent.mkdir()
        recipe.write_text('#!/bin/sh\necho "$TASK $REPO $PWD"\n')
        recipe.chmod(0o700)
        self.policy.update(commands=["check"], recipes={"check": sha(recipe.read_bytes())})
        self.assertEqual(self.vm("worker-command", "check", success=True).strip(),
                         f"{self.task} {self.repo} {self.task}/work")
        self.vm("worker-command", "check", "extra")
        self.vm("worker-command", "commit")
        recipe.write_text("#!/bin/sh\nexit 0\n")
        self.vm("worker-command", "check")
        self.policy["recipes"]["check"] = sha(recipe.read_bytes())
        self.policy["task"] = "other"
        self.vm("worker-command", "check")
        self.policy.update(task="test", deadline="2020-01-01T00:00:00Z")
        self.vm("worker-command", "check")
        self.assertIsNone(self.check_tools(("bash", "am-run check", False), ("ls", self.repo, False)))

    def test_publisher_cannot_write_a_permit_or_execute_another_action(self):
        self.policy.update(phase="publish", commands=["commit"])
        evidence = self.task / "evidence"
        self.check_tools(
            ("write", evidence / "permit.json", False), ("write", evidence / "receipt.json", False),
            ("write", evidence / "reports/data", False), ("bash", "am-run commit", True),
            ("bash", "am-run commit < other", False), ("bash", "am-run push", False),
        )
        self.vm("worker-command", "commit")
        for action, cycle, repo in [("push", "01", self.repo), ("commit", "02", self.repo),
                                    ("commit", "01", self.root)]:
            ticket = dict(cycle=cycle, parent=self.policy["parent"],
                          request=dict(action=action, location="vm", repo=str(repo)))
            (evidence / "permit.json").write_text(json.dumps(ticket))
            self.vm("worker-command", "commit")
            self.assertFalse((evidence / "receipt.json").exists())

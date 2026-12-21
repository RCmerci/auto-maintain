import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


LEADER = Path(__file__).resolve().parents[1] / "skills/auto-maintain-mode/scripts/leader.py"
BASE, HEAD, TREE = (c * 40 for c in "abc")


class LeaderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.run = self.root / "run"
        self.context = dict(run_id="demo", host="github.com", repo="a/b", repo_id=42,
                            branch="main", base=BASE, skills_sha=BASE,
                            deadline="2026-01-01T12:00:00Z", authorization="VM only")
        self.call("run-manifest", "init", self.run, data=self.context)

    def call(self, *args, data=None, success=True):
        result = subprocess.run(
            [LEADER, *args], input=json.dumps(data), text=True, capture_output=True,
            env=dict(os.environ, PATH=str(self.root) + ":" + os.environ["PATH"]),
            cwd=self.root, timeout=20)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout

    def fake(self, name, body):
        script = self.root / name
        script.write_text("#!/usr/bin/env python3\nimport sys,json\nfrom pathlib import Path\n" + body)
        script.chmod(0o700)

    def record(self, key, kind, success=True, **data):
        self.call("run-manifest", "record", self.run, key,
                  data=dict({"kind": kind, "cycle": "01"}, **data), success=success)

    def test_recovery_is_idempotent_and_cannot_replace_context(self):
        for _ in range(2):
            self.record("start", "task", pane="p1", phase="investigate")
        self.record("start", "task", pane="p2", success=False)
        self.call("run-manifest", "init", self.run, data=self.context, success=False)
        state = json.loads(self.call("run-manifest", "show", self.run))
        self.assertEqual(state["context"], self.context)
        self.assertEqual(list(state["events"]), ["start"])

    def test_cycle_writes_require_ownership_and_readback(self):
        self.record("proof", "note", page="maintain-cycle-0001", title="验收", lines=["检查 #123，完成"])
        self.fake("logseq", """
args = sys.argv[1:]
assert args[args.index("--graph")+1] == "Lambda RTC"
p = Path("page")
root = json.loads(p.read_text())
if args[0] == "show":
    print(json.dumps(dict(status="ok", data=dict(root=root))))
else:
    assert args[:2] == ["upsert", "block"]
    assert not Path("written").exists()
    text = args[args.index("--blocks")+1]
    Path("written").write_text(text)
    heading, body = text.splitlines()
    root["block/children"].append({"block/title":heading[2:],
        "block/children":[{"block/title":body[4:]}]})
    p.write_text(json.dumps(root))
    print(json.dumps(dict(status="ok")))
""")
        def owner(run_id):
            self.root.joinpath("page").write_text(json.dumps({
                "block/name":"maintain-cycle-0001", "db/id":12, "block/children":[
                    {"block/title":"运行上下文", "block/children":[
                        {"block/title":f"run_id {run_id}，github.com"}]}]}))
        args = ["write-cycle", self.run, "proof"]
        owner("demo-other")
        self.call(*args, "--apply", success=False)
        owner("demo")
        self.assertIn("PR 123，", self.call(*args))
        self.assertFalse((self.root / "written").exists())
        self.call(*args, "--apply")
        self.call(*args, "--apply")
        self.assertNotIn("#", self.root.joinpath("written").read_text())

    def test_stack_validation_and_new_review_triage(self):
        self.record("publish", "pr", number=7, base="main", parent=BASE, head=HEAD, tree=TREE)
        self.fake("gh", """
args = sys.argv[1:]
fixture = json.loads(Path("fixture").read_text())
if args[:2] == ["pr", "view"]:
    print(json.dumps(fixture["pr" + args[2]]))
else:
    assert args[0] == "api"
    endpoint = next(a for a in args if a.startswith("repos/"))
    print(json.dumps(fixture[endpoint]))
""")
        pr = dict(number=7, baseRefName="main", baseRefOid=BASE, headRefName="auto-maintain/demo/01",
                  headRefOid=HEAD, state="OPEN", isDraft=False, isCrossRepository=False,
                  mergeable="MERGEABLE", statusCheckRollup=[{"conclusion":"SUCCESS"}])
        fixture = {"pr7":pr, "repos/a/b":{"id":42},
                   "repos/a/b/git/ref/heads/main":{"object":{"sha":BASE}},
                   "repos/a/b/git/commits/"+HEAD:{"tree":{"sha":TREE},"parents":[{"sha":BASE}]},
                   "repos/a/b/pulls/7/comments":[[]], "repos/a/b/issues/7/comments":[[]],
                   "repos/a/b/pulls/7/reviews":[[]]}
        def check(ok):
            (self.root / "fixture").write_text(json.dumps(fixture))
            return json.loads(self.call("check-stack", self.run, success=ok))
        check(True)
        comment = dict(id=1, updated_at="2026-01-01", html_url="https://example.invalid/comment")
        fixture["repos/a/b/pulls/7/comments"].append([comment])
        token = check(False)["prs"][0]["unseen"][0]["token"]
        self.record("review", "triage", token=token, decision="blocking")
        check(False)
        self.record("fixed", "triage", token=token, decision="addressed")
        check(True)
        comment["updated_at"] = "2026-01-02"
        check(False)
        fixture["repos/a/b/pulls/7/comments"] = [[]]
        pr["statusCheckRollup"] = [{"conclusion":"FAILURE"}]
        check(False)
        pr["statusCheckRollup"] = [{"status":"IN_PROGRESS"}]
        self.assertEqual(check(True)["prs"][0]["checks"], ["IN_PROGRESS"])
        pr["headRefOid"] = BASE
        self.assertEqual(check(False)["prs"][0]["errors"][0]["field"], "PR head")
        pr["headRefOid"] = HEAD
        fixture["repos/a/b/git/commits/"+HEAD]["parents"] = [{"sha":TREE}]
        check(False)
        fixture["repos/a/b/git/commits/"+HEAD]["parents"] = [{"sha":BASE}]
        pr["state"] = "MERGED"
        self.assertIn("merged tip needs reconciliation", check(False)["blocking"])
        self.record("resume", "resume", number=7, base=HEAD, evidence="included",
                    authorization="explicit continuation")
        self.assertTrue(check(False)["upstream_moved"])
        fixture["repos/a/b/git/ref/heads/main"]["object"]["sha"] = HEAD
        self.assertFalse(check(True)["upstream_moved"])

        new_head = "d" * 40
        self.record("next", "pr", cycle="02", number=8, base="main", parent=HEAD,
                    head=new_head, tree=TREE)
        fixture["pr8"] = dict(pr, number=8, state="OPEN", headRefName="auto-maintain/demo/02",
                              baseRefOid=HEAD, headRefOid=new_head)
        fixture["repos/a/b/git/commits/" + new_head] = {"tree":{"sha":TREE}, "parents":[{"sha":HEAD}]}
        for endpoint in ("pulls/8/comments", "issues/8/comments", "pulls/8/reviews"):
            fixture["repos/a/b/" + endpoint] = [[]]
        check(True)

        tip = "e" * 40
        self.record("stacked", "pr", cycle="03", number=9, base="auto-maintain/demo/02",
                    parent=new_head, head=tip, tree=TREE)
        fixture["pr9"] = dict(fixture["pr8"], number=9, headRefName="auto-maintain/demo/03",
                              headRefOid=tip, baseRefName="auto-maintain/demo/02", baseRefOid=new_head)
        fixture["repos/a/b/git/commits/" + tip] = {"tree":{"sha":TREE}, "parents":[{"sha":new_head}]}
        for endpoint in ("pulls/9/comments", "issues/9/comments", "pulls/9/reviews"):
            fixture["repos/a/b/" + endpoint] = [[]]
        check(True)
        fixture["pr9"]["baseRefOid"] = HEAD
        self.assertIn("stack parent moved", check(False)["prs"][-1]["errors"])

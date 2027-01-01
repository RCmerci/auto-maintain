"""A verified tip repair advances the original PR without rewriting its history."""

import subprocess

from test_operations import sha
from test_publication import BRANCH, PublicationFixture


class TipRepair(PublicationFixture):
    visual = False

    def record(self, key, kind, ok=True, **data):
        if kind == "verification":
            data.pop("comparisons")
            data.update(user_perceptible=False, impact_reason="Internal cleanup")
        return super().record(key, kind, ok=ok, **data)

    def setUp(self):
        super().setUp()
        parent = self.perform(self.permit("commit", message="First change"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=parent))
        self.perform(self.permit("push", head=parent))
        self.perform(self.permit("create", head=parent, title="One change", body="A stable PR"))
        self.cli("leader", "record-pr", self.run, "01")
        (self.bin / "gh").rename(self.bin / "original-gh")
        self.fake("gh", """
import subprocess
p=root/"pr.json"
pr=json.loads(p.read_text())
branch=pr["head"]["ref"]
head=subprocess.check_output([os.environ["REAL_GIT"],"-C",root/"remote.git","rev-parse",branch],text=True).strip()
pr["head"]["sha"]=head
pr["changed_files"]=2 if (root/"second").exists() else 1
if args[:2]==["pr","view"]:
    value=dict(number=4,baseRefName="main",baseRefOid=pr["base"]["sha"],headRefName=branch,
               headRefOid=head,state="OPEN",isDraft=False,isCrossRepository=False,mergeable="MERGEABLE",
               statusCheckRollup=[dict(name="ci",status="PENDING")])
elif args[:2]==["pr","list"]:
    value=[dict(number=4,state="OPEN",headRefOid=head,baseRefName="main")]
elif "repos/owner/repo/pulls?state=open" in args:
    value=[[dict(base=dict(ref=branch))]] if (root/"child").exists() else [[]]
elif "repos/owner/repo/pulls/4" in args:
    value=pr
elif "repos/owner/repo/pulls/4/files" in args:
    value=[[dict(filename="source"),dict(filename="second")]]
elif args[0]=="api" and "--paginate" in args:
    value=[[]]
else:
    os.execv(root/"tools/original-gh", ["gh",*args])
print(json.dumps(value))
""")
        self.parent = parent
        proof = self.cli("leader", "run-manifest", "show", self.run)["events"]["proof"]
        (self.repo / "second").write_text("repair")
        self.git("add", "second")
        tree = self.git("write-tree")
        diff = subprocess.check_output(["git", "-C", self.repo, "diff", "--full-index", "--binary",
                                        parent, tree, "--"], env=self.env)
        self.git("restore", "--staged", "second")
        self.new("candidate", "opportunity", item="fix", mode="bugfix", area="open", priority="normal",
                 status="candidate", change_kind="bugfix", contract="Open must preserve state", revision=parent, evidence="review")
        self.new("review", "triage", token="comment", item="fix", pr=4, decision="blocking")
        self.new("cases", "checklist", item="fix", parent=parent, cases={"check": "new-verify"},
                 timing_sensitive=False)
        self.new("writer", "task", phase="implement", item="fix", agent="write")
        self.new("freeze", "freeze", item="fix", implementer="new-writer", parent=parent, tree=tree,
                 index=self.tree, paths=["second"], digest=sha(diff), evidence="pack")
        self.new("verify", "task", phase="verify", agent="test")
        self.new("check", "result", case="check", task="new-verify", tree=tree, parent=parent,
                 build="app", evidence="retained", verdict="pass")
        proof.update(cycle="02", item="fix", parent=parent, candidate=tree, verified=tree,
                     implementer="new-writer", verifier="new-verify")
        self.cli("leader", "run-manifest", "record", self.run, "new-proof", data=proof)

    def new(self, key, kind, ok=True, **data):
        self.cli("leader", "run-manifest", "record", self.run, "new-" + key, ok=ok,
                 data=dict(cycle="02", kind=kind, **data))

    def request(self, action, ok=True, **fields):
        vm = action == "commit"
        return self.cli("leader", "permit", self.run, "02", ok=ok, data=dict(
            authorization="allowed" if vm else "local", actor="publisher", action=action,
            location="vm" if vm else "leader", repo=str(self.repo if vm else self.bare), **fields))

    def prepare_push(self):
        self.new("repair", "repair", number=4, token="comment")
        ticket = self.request("commit", message="Repair original PR")
        self.assertEqual(ticket["branch"], BRANCH)
        head = self.perform(ticket)["head"]
        self.perform(self.request("fetch", head=head, source=self.source))
        self.request("create", head=head, title="Duplicate", body="Never", ok=False)
        return self.request("push", head=head)

    def test_append_replay_and_readback(self):
        ticket = self.prepare_push()
        (self.root / "second").touch()
        receipt = self.perform(ticket)
        head = receipt["head"]
        self.assertEqual(self.git("rev-parse", head + "^"), self.parent)
        self.assertEqual(self.cli("leader", "inspect-publication", self.run, data=ticket)["number"], 4)
        self.assertEqual(self.cli("leader", "finish", self.run)["tip"], self.parent)
        self.cli("leader", "record-pr", self.run, "02")
        self.cli("leader", "record-pr", self.run, "02")
        self.new("resolved", "triage", token="comment", decision="addressed", verification="new-proof")
        report = self.cli("leader", "check-stack", self.run)
        self.assertEqual([(p["number"], p["head"], p["check_status"]) for p in report["prs"]],
                         [(4, head, "pending")])
        self.assertEqual((self.root / "writes").read_text().splitlines(), ["create"])
        result = self.cli("leader", "finish", self.run)
        self.assertEqual(result["incomplete"], {})
        self.assertEqual(result["unpublished"], [])
        self.assertEqual(result["tip"], head)

    def test_wrong_review_or_new_dependent_pr(self):
        self.new("invalid", "repair", number=5, token="comment", ok=False)
        self.new("unlinked", "repair", number=4, token="different", ok=False)
        ticket = self.prepare_push()
        (self.root / "child").touch()
        self.perform(ticket, ok=False)
        self.assertEqual(self.git("-C", str(self.root / "remote.git"), "rev-parse", BRANCH), self.parent)

    def test_remote_tip_moves_before_push(self):
        ticket = self.prepare_push()
        self.git("-C", str(self.root / "remote.git"), "update-ref", "refs/heads/" + BRANCH, self.base)
        self.perform(ticket, ok=False)
        self.assertEqual(self.git("-C", str(self.root / "remote.git"), "rev-parse", BRANCH), self.base)

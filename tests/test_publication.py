"""Publication through a local bare Git remote and an offline PR service."""

import json
import shutil
import subprocess
from pathlib import Path

from comparison_fixture import comparison, uv_env
from test_operations import ORIGIN, Sandbox, sha

BRANCH = "auto-maintain/demo/01"


class PublicationFixture(Sandbox):
    recordings = False
    extra_case = False
    visual = True

    def setUp(self):
        super().setUp()
        self.env.update(uv_env())
        remote = self.root / "remote.git"
        self.git("clone", "-q", "--bare", str(self.repo), str(remote))
        self.env["REAL_GIT"] = shutil.which("git")
        self.fake(
            "git",
            """
if "fetch" in args:
    assert args[-2]=="ssh://user@machine/path/to/checkout"
    args[-2]=str(root/"repo")
if "push" in args:
    assert "credential.helper=" in args and "credential.helper=!gh auth git-credential" in args
    assert "GH_TOKEN" not in os.environ
if "ls-remote" in args or "push" in args:
    i=args.index("origin")
    args[i]=str(root/"remote.git")
os.execv(os.environ["REAL_GIT"],[os.environ["REAL_GIT"],*args])
""",
        )
        self.fake(
            "gh",
            """
import subprocess
def ref(name):
    return subprocess.check_output([os.environ["REAL_GIT"],"-C",root/"remote.git","rev-parse",name],text=True).strip()
p=root/"pr.json"
def read():
    return json.loads(p.read_text())
if args[0]=="api":
    path=next(x for x in args[1:] if x.startswith("repos/") or x=="user")
    if path=="user":
        assert "GH_TOKEN" not in os.environ
        value=dict(login=os.environ.get("TEST_LOGIN", "publisher"), id=int(os.environ.get("TEST_ID", 1234)))
    elif path=="repos/owner/repo": value=dict(id=78,full_name="owner/repo",permissions=dict(push=True))
    elif path.endswith("/git/ref/heads/main"): value=dict(object=dict(sha=ref("main")))
    elif path.endswith("/pulls/4/files"): value=[[dict(filename="source")]]
    elif path.endswith("/pulls/4"): value=read()
    elif path.startswith("repos/owner/repo/git/commits/"):
        value=dict(author=dict(name="publisher", email="1234+publisher@users.noreply.github.com"),committer=dict(name="publisher", email="1234+publisher@users.noreply.github.com"),tree=dict(sha=ref(path.split("/")[-1]+"^{tree}")),parents=[dict(sha=ref(path.split("/")[-1]+"^"))])
    else: raise SystemExit(path)
elif args[:2]==["pr","list"]:
    value=[] if not p.exists() else [dict(number=4,state="OPEN",headRefOid=read()["head"]["sha"],baseRefName="main")]
elif "--help" in args: print("--attach"); sys.exit(0)
elif args[:2] in (["pr","create"],["pr","edit"]):
    if args[1]=="create": assert not p.exists()
    head="auto-maintain/demo/01"
    body=Path(args[args.index("--body-file")+1]).read_text()
    html=body
    for i,s in enumerate(args):
        if s=="--attach":
            src=args[i+1]
            url="https://github.com/user-attachments/assets/"+Path(src).stem
            body=body.replace(src,url)
            if src.endswith(".mp4") and (root/"signed").exists():
                body=body.replace("![]("+url+")",url)
                player = "https://private-user-images.githubusercontent.com/12/34-" + Path(src).stem + ".mp4?signature=private"
                html=html.replace("![]("+src+")",'<video src="'+player+'"></video>')
            else:
                html=html.replace("!["+Path(src).stem+"]("+src+")",'<img src="'+url+'">')
    for slot in ("comparison","search","counterexample"):
        url="https://github.com/user-attachments/assets/"+slot
        html=html.replace("!["+slot+"]("+url+")",'<img src="'+url+'">')
    title=args[args.index("--title")+1] if args[1]=="create" else read()["title"]
    pr=dict(number=4,title=title,base=dict(ref="main",sha=ref("main"),repo=dict(id=78)),state="open",draft=False,
            head=dict(sha=ref(head),ref=head,repo=dict(id=78)),user=dict(login="publisher"),
            body=body,body_html=html,changed_files=1,html_url="https://github.com/owner/repo/pull/4")
    p.write_text(json.dumps(pr))
    with (root/"writes").open("a") as out: print(args[1],file=out)
    print(pr["html_url"])
    sys.exit(0)
else: raise SystemExit(str(args))
print(json.dumps(value))
""",
        )
        self.fake(
            "curl",
            r"""
assert "--location" not in args and "--disable" in args
url=next(x for x in args if x.startswith("https://"))
dest=Path(args[args.index("--output")+1])
headers=Path(args[args.index("--dump-header")+1])
redirect=root/"redirect-host"
if redirect.exists() and "/user-attachments/assets/" in url:
    headers.write_text(f"HTTP/2 302\nLocation: https://{redirect.read_text()}/{url.split('/')[-1]}\n\n")
    print("302")
elif (root/"redirect").exists():
    headers.write_text("HTTP/2 302\nLocation: https://unrelated.example/data\n\n")
    print("302")
else:
    stem=url.split("/")[-1].split("?")[0]
    payload=next(p for p in root.glob(stem+".*") if p.suffix != ".json").read_bytes()
    if (root/("corrupt-"+stem)).exists():
        payload=payload[:-1]+b"!"
    dest.write_bytes(payload)
    headers.write_text("HTTP/2 200\nContent-type: image/png\n\n")
    print("200")
""",
        )
        self.lock = self.cli(
            "operations",
            "lock",
            data=dict(repo=str(self.repo), context=self.ctx, head=self.base, branch="main"),
        )
        self.git("switch", "-q", "-c", BRANCH)
        self.index = self.git("write-tree")
        (self.repo / "source").write_text("updated")
        self.git("add", "source")
        self.tree = self.git("write-tree")
        self.git("restore", "--staged", "source")
        self.files = ["source"]
        self.audit = dict(repo=str(self.repo), parent=self.base, tree=self.tree, paths=self.files)
        self.digest = sha(
            subprocess.check_output(
                [
                    "git",
                    "-C",
                    self.repo,
                    "diff",
                    "--no-ext-diff",
                    "--no-textconv",
                    "--ignore-submodules=none",
                    "--submodule=short",
                    "--full-index",
                    "--binary",
                    self.base,
                    self.tree,
                    "--",
                ],
                env=self.env,
            )
        )
        self.record(
            "issue",
            "opportunity",
            item="q",
            mode="bugfix",
            area="open",
            priority="normal",
            status="candidate",
            change_kind="bugfix", contract="Open the selected result",
            revision=self.base,
            evidence="original",
        )
        cases = {"comparison": "verify"}
        if self.extra_case:
            cases["search"] = "verify"
        self.record("cases", "checklist", timing_sensitive=False, item="q", parent=self.base, cases=cases)
        self.record("implement", "task", phase="implement", item="q", agent="implement")
        self.record(
            "freeze",
            "freeze",
            item="q",
            implementer="implement",
            parent=self.base,
            tree=self.tree,
            index=self.index,
            paths=self.files,
            digest=self.digest,
            evidence="reviewed pack",
        )
        capture = "recordings" if self.recordings else "screenshots"
        self.record("verify", "task", phase="verify", agent="verify", capture=capture if self.visual else "none")
        self.media, comparisons = {}, {}
        for case in cases:
            fields = {}
            if self.visual:
                ext = ".mp4" if self.recordings else ".png"
                item, digest = comparison(self.root, case, "verify", suffix=ext)
                fields["comparison_sha256"] = digest
                comparisons[case] = item
                out = item["receipt"]["output"]
                self.media[case] = dict(path=str(self.root / out["name"]), sha256=out["sha256"])
            self.record("observed-" + case, "result", task="verify", case=case, parent=self.base,
                        tree=self.tree, build="app", evidence="observation", verdict="pass", **fields)
        self.record(
            "proof",
            "verification",
            item="q",
            parent=self.base,
            candidate=self.tree,
            verified=self.tree,
            implementer="implement",
            verifier="verify",
            verdict="pass",
            evidence="report",
            user_perceptible=True,
            comparisons=comparisons,
            app_checks=[
                dict(
                    platform="desktop",
                    data="real",
                    steps="open",
                    observed="visible",
                    expected="visible",
                    evidence="screenshot",
                    verdict="pass",
                )
            ],
        )
        self.grant = dict(
            actor="publisher",
            committer="publisher",
            location="vm",
            repo_id=78,
            run_id="demo",
            actions=["commit"],
            destination="github.com/owner/repo",
            evidence="explicit decision",
        )
        self.record("allowed", "authorization", **self.grant)
        self.source = "ssh://user@machine/path/to/checkout"
        self.bare = self.root / "bare"
        self.git("init", "--bare", "-q", str(self.bare))
        self.git("-C", str(self.bare), "remote", "add", "origin", ORIGIN)
        self.record(
            "local", "authorization",
            **dict(self.grant, location="leader", source=self.source,
                   actions=["fetch", "push", "create", "edit", "attach"]),
        )
        self.body = "Comparison\n![comparison](./comparison.png)"

    def permit(self, action, ok=True, **extras):
        vm = action == "commit"
        request = dict(
            authorization="allowed" if vm else "local",
            actor="publisher",
            location="vm" if vm else "leader",
            repo=str(self.repo if vm else self.bare),
            action=action,
            **extras,
        )
        return self.cli("leader", "permit", self.run, "01", data=request, ok=ok)

    def perform(self, permit, ok=True):
        command = ("publish", "--apply") if permit["request"]["action"] == "commit" else (
            "leader", "apply-publication", self.run
        )
        reply = self.cli(*command, data=permit, ok=ok)
        if ok:
            self.cli("leader", "run-manifest", "record", self.run, permit["intent"] + "-receipt", data=reply)
        return reply


class SeveralComparisons(PublicationFixture):
    extra_case = True

    def test_all_cases_required_and_retained(self):
        head = self.perform(self.permit("commit", message="two"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        body = "Comparison: comparison\n![comparison](./comparison.png)\nComparison: search\n![search](./search.png)"
        self.permit("create", head=head, title="Fix", body=body, media={"search": self.media["search"]}, ok=False)
        receipt = self.perform(self.permit("create", head=head, title="Fix", body=body, media=self.media))
        self.assertEqual(set(receipt["comparison_urls"]), set(self.media))
        body = json.loads((self.root / "pr.json").read_text())["body"]
        edit = dict(head=head, number=4, previous=receipt["body_digest"])
        self.permit("edit", **edit, body=body.replace(receipt["comparison_urls"]["search"], ""), ok=False)
        changed = self.perform(self.permit("edit", **edit, body="Reviewed\n" + body))
        self.assertEqual(changed["comparison_urls"], receipt["comparison_urls"])
        self.cli("leader", "record-pr", self.run, "01")


class RecordingInspection(PublicationFixture):
    recordings = True

    def test_signed_video_readback(self):
        head = self.perform(self.permit("commit", message="recording"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        (self.root / "signed").touch()
        ticket = self.permit("create", head=head, title="Fix", body="Comparison\n![](./comparison.mp4)", media=self.media)
        receipt = self.perform(ticket)
        self.assertTrue(receipt["comparison_urls"]["comparison"].endswith("/comparison"))
        self.assertNotIn("signature=", json.dumps(receipt))

    def test_accept_rewritten_video_slots_without_accepting_a_changed_body(self):
        head = self.perform(self.permit("commit", message="a"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        body = "Comparison\n![](./comparison.mp4)"
        ticket = self.permit("create", head=head, title="Fix", body=body, media=self.media)
        self.perform(ticket, ok=False)
        path = self.root / "pr.json"
        pr = json.loads(path.read_text())
        link = "https://github.com/user-attachments/assets/comparison"
        pr["body"] = pr["body"].replace("![](" + link + ")", link)
        signed = "https://private-user-images.githubusercontent.com/12/34-comparison.mp4?signature=private"
        pr["body_html"] = pr["body_html"].replace(
            "![](./comparison.mp4)", f'<video controls src="{signed}"></video>'
        )
        path.write_text(json.dumps(pr))
        args = ("leader", "inspect-publication", self.run)
        report = self.cli(*args, data=ticket)
        self.assertTrue(report["matches"])
        path.write_text(json.dumps(dict(pr, body=pr["body"] + " unrelated edit")))
        self.assertIn("body", self.cli(*args, data=ticket, ok=False)["differences"])
        self.assertEqual(report["signed_players"], ["comparison"])
        self.assertNotIn("signature=", json.dumps(report))
        pr["body_html"] = pr["body_html"].replace("34-comparison", "34-unrelated")
        path.write_text(json.dumps(pr))
        self.assertIn("media", self.cli(*args, data=ticket, ok=False)["differences"])


class Publication(PublicationFixture):
    def test_exited_reader_cleanup_remains_outstanding_after_publication(self):
        self.record("scan", "task", phase="investigate", agent="scan", vm="vm2", terminal="p2")
        self.permit("commit", message="a", ok=False)
        self.record("scan-exit", "resource", task="scan", status="exited")
        self.perform(self.permit("commit", message="a"))
        self.assertIn("scan", self.cli("leader", "finish", self.run, ok=False)["outstanding"])

    def test_approval_scope_and_hold(self):
        commit = dict(message="a", paths=["extra"])
        self.permit("commit", ok=False, **commit)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_wrong_actor_revoked_and_held(self):
        for change in (dict(actor="wrong"), dict(location="leader"), dict(authorization="bad")):
            self.cli(
                "leader",
                "permit",
                self.run,
                "01",
                data=dict(
                    dict(
                        action="commit",
                        authorization="allowed",
                        actor="publisher",
                        location="vm",
                        repo=str(self.repo),
                        message="x",
                    ),
                    **change,
                ),
                ok=False,
            )
        self.record(
            "superseding", "authorization", **dict(self.grant, supersedes="allowed", actions=[])
        )
        self.permit("commit", message="x", ok=False)
        self.record("pending", "triage", token="problem", decision="blocking")
        self.permit("commit", message="x", ok=False)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_verify_uploaded_bytes_without_publishing(self):
        media = self.media["comparison"]
        args = (
            "media",
            "verify-upload",
            media["path"],
            "https://github.com/user-attachments/assets/comparison",
            "--host",
            "github.com",
            "--sha256",
            media["sha256"],
        )
        self.assertTrue(self.cli(*args)["verified"])
        (self.root / "redirect").touch()
        self.cli(*args, ok=False)
        self.assertFalse((self.root / "writes").exists())

    def test_default_attachment_redirect_is_specific_to_github(self):
        media = self.media["comparison"]
        redirect = self.root / "redirect-host"
        storage = "github-production-user-asset-6210df.s3.amazonaws.com"

        def verify(host, *extra, ok=True):
            return self.cli(
                "media", "verify-upload", media["path"],
                f"https://{host}/user-attachments/assets/comparison",
                "--host", host, "--sha256", media["sha256"], *extra, ok=ok,
            )

        redirect.write_text(storage)
        self.assertTrue(verify("github.com")["verified"])
        verify("enterprise.example", ok=False)
        self.assertTrue(verify("enterprise.example", "--redirect-host", storage)["verified"])
        redirect.write_text(storage + ".example")
        verify("github.com", ok=False)

    def test_read_only_pr_inspection_and_explicit_journal_steps(self):
        head = self.perform(self.permit("commit", message="a"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        ticket = self.permit("create", head=head, title="Fix", body=self.body, media=self.media)
        inspect = ("leader", "inspect-publication", self.run)
        self.assertFalse(self.cli(*inspect, data=ticket, ok=False)["matches"])
        receipt = self.cli("leader", "apply-publication", self.run, data=ticket)
        path = self.root / "pr.json"
        pr = json.loads(path.read_text())
        baseline = (self.run / "run.json").read_bytes()
        self.assertTrue(self.cli(*inspect, data=ticket)["matches"])
        pr["body"] += "\n<!-- devin-review-badge-begin -->badge<!-- devin-review-badge-end -->"
        path.write_text(json.dumps(pr))
        facts = self.cli(*inspect, data=ticket, ok=False)
        self.assertTrue(facts["badge_marker"])
        self.assertIn("body", facts["differences"])
        self.assertTrue(facts["links"]["comparison"].endswith("comparison"))
        pr["head"]["sha"] = self.base
        path.write_text(json.dumps(pr))
        self.assertIn("head", self.cli(*inspect, data=ticket, ok=False)["differences"])
        self.assertEqual((self.run / "run.json").read_bytes(), baseline)
        self.assertEqual((self.root / "writes").read_text().splitlines(), ["create"])
        self.cli("leader", "record-receipt", self.run, data=dict(receipt, head=self.base), ok=False)
        self.cli("leader", "record-receipt", self.run, data=receipt)
        self.cli("leader", "record-receipt", self.run, data=receipt)
        self.assertEqual(self.cli("leader", "progress", self.run)["prs"], [])
        self.cli("leader", "record-pr", self.run, "01")
        self.assertEqual(self.cli("leader", "progress", self.run)["prs"][0]["number"], 4)

    def test_unrelated_target_advance_keeps_verified_parent_through_publication(self):
        remote = str(self.root / "remote.git")
        moved = self.git("-C", remote, "commit-tree", self.index, "-p", self.base, "-m", "Unrelated")
        self.git("-C", remote, "update-ref", "refs/heads/main", moved)
        self.permit("commit", message="a", ok=False)
        review = dict(base=self.base, tip=self.base, upstream=moved, decision="unrelated",
                      evidence="The upstream commit changes no files.")
        self.record("conflict", "upstream", **review, conflict=True, ok=False)
        self.record("assess", "upstream", **review)
        stack = self.cli("leader", "check-stack", self.run)
        self.assertEqual(stack["tested_base"], self.base)
        self.assertTrue(stack["reviewed_upstream"])
        ticket = self.permit("commit", message="a")
        self.assertEqual(ticket["upstream"], moved)
        head = self.perform(ticket)["head"]
        self.assertEqual(self.git("rev-parse", head + "^"), self.base)
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        create = self.permit("create", head=head, title="Fix", body=self.body, media=self.media)
        self.perform(create)
        self.assertTrue(self.cli("leader", "inspect-publication", self.run, data=create)["matches"])
        self.cli("leader", "record-pr", self.run, "01")
        pr = json.loads((self.root / "pr.json").read_text())
        self.assertEqual(pr["base"]["sha"], moved)
        edit = self.permit("edit", head=head, number=4, body="Updated\n" + pr["body"],
                           previous=sha(pr["body"].encode()))
        self.perform(edit)

    def test_target_change_after_unrelated_assessment_invalidates_commit_permit(self):
        remote = str(self.root / "remote.git")
        moved = self.git("-C", remote, "commit-tree", self.index, "-p", self.base, "-m", "Unrelated")
        self.git("-C", remote, "update-ref", "refs/heads/main", moved)
        self.record("review", "upstream", base=self.base, tip=self.base, upstream=moved,
                    decision="unrelated", evidence="No changed files")
        permit = self.permit("commit", message="a")
        self.git("-C", remote, "update-ref", "refs/heads/main", self.base)
        self.perform(permit, ok=False)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_round_trip(self):
        (self.root / "redirect-host").write_text("github-production-user-asset-6210df.s3.amazonaws.com")
        permit = self.permit("commit", message="a")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.perform(dict(permit, tree="c" * 40), ok=False)
        commit = self.perform(permit)["head"]
        self.assertEqual(self.git("rev-parse", commit + "^{tree}"), self.tree)
        self.assertEqual(self.git("rev-parse", commit + "^"), self.base)
        self.perform(self.permit("fetch", source=self.source, head=commit))
        self.perform(self.permit("push", head=commit))
        self.perform(self.permit("push", head=commit))
        request = dict(head=commit, title="Fix", body=self.body, media=self.media)
        res = self.perform(self.permit("create", **request))
        self.assertEqual(res["number"], 4)
        self.assertEqual(self.perform(self.permit("create", **request))["number"], 4)
        self.assertEqual((self.root / "writes").read_text().splitlines(), ["create"])
        self.assertEqual(self.git("diff", "--name-only", self.base, commit), "source")
        pr = json.loads((self.root / "pr.json").read_text())
        edit = dict(head=commit, number=4, body="Updated\n" + pr["body"], previous=sha(pr["body"].encode()))
        stale = self.permit("edit", **dict(edit, previous="a" * 64))
        self.perform(stale, ok=False)
        self.record(
            "checked",
            "receipt",
            intent=stale["intent"],
            fingerprint=stale["fingerprint"],
            evidence="Confirmed the PR still has its original body.",
        )
        self.perform(self.permit("edit", **edit))
        self.assertEqual((self.root / "writes").read_text().splitlines(), ["create", "edit"])

    def test_media_and_changed_base_stop_before_writes(self):
        commit = self.perform(self.permit("commit", message="test"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=commit))
        self.perform(self.permit("push", head=commit))
        request = dict(head=commit, title="Fix", body=self.body, media=self.media)
        permit = self.permit("create", **request)
        (self.root / "comparison.png").write_bytes(b"wrong")
        self.perform(permit, ok=False)
        self.assertFalse((self.root / "writes").exists())
        self.record(
            "reconcile",
            "receipt",
            intent=permit["intent"],
            fingerprint=permit["fingerprint"],
            evidence="Inspected the remote. No PR was created.",
        )
        self.git("--git-dir=" + str(self.root / "remote.git"), "update-ref", "refs/heads/main", commit)
        self.permit("push", head=commit, ok=False)

    def test_interrupted_receipt_and_duplicate_operation(self):
        permit = self.permit("commit", message="approved")
        first = self.cli("publish", "--apply", data=permit)
        self.permit("commit", message="again", ok=False)
        receipt = Path(self.env["XDG_STATE_HOME"]) / "auto-maintain/publications" / permit["fingerprint"] / "receipt.json"
        self.assertEqual(json.loads(receipt.read_text()), first)
        self.assertFalse((self.root / ".local/state/auto-maintain/publications").exists())
        self.assertEqual(self.cli("publish", "--apply", data=permit), first)
        self.assertEqual(self.git("rev-list", "--count", "HEAD"), "2")
        self.cli("leader", "run-manifest", "record", self.run, "ack", data=first)
        self.cli("leader", "run-manifest", "record", self.run, "ack", data=first)
        self.assertEqual(self.cli("leader", "progress", self.run)["pending_writes"], {})
        self.assertEqual(
            self.cli("leader", "progress", self.run)["publication"]["01"]["commit"]["head"], first["head"]
        )

    def test_unrelated_block_can_never_produce_a_permit(self):
        self.record("pending", "triage", token="problem", decision="blocking")
        self.permit("commit", message="test", ok=False)
        self.record(
            "clear",
            "triage",
            token="problem",
            decision="dismissed",
            evidence="unrelated false alarm",
            revision=self.base,
        )
        self.permit("edit", number=4, head=self.base, body="x", previous="f" * 64, ok=False)

    def test_only_leader_can_publish_the_fetched_commit(self):
        for action in ("push", "create", "edit", "attach"):
            self.record("invalid", "authorization", ok=False, **dict(self.grant, actions=[action]))
        head = self.perform(self.permit("commit", message="approved"))["head"]
        self.permit("push", head=head, ok=False)
        self.permit("fetch", source=self.source + "2", head=head, ok=False)
        ticket = self.permit("fetch", source=self.source, head=head)
        self.cli("publish", "--apply", data=ticket, ok=False)
        self.assertEqual(self.perform(ticket)["head"], head)
        push = self.permit("push", head=head)
        self.cli("publish", "--apply", data=push, ok=False)
        self.env["GH_TOKEN"] = "ignored"
        self.assertEqual(self.perform(push)["head"], head)

    def test_revoked_leader_grant_blocks_outstanding_permit(self):
        head = self.perform(self.permit("commit", message="approved"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        ticket = self.permit("push", head=head)
        self.record("revoke", "authorization", **dict(
            self.grant, location="leader", supersedes="local", actions=[]
        ))
        self.perform(ticket, ok=False)
        self.assertEqual(self.git("-C", str(self.root / "remote.git"), "branch", "--list", BRANCH), "")

    def test_ssh_push_url_cannot_bypass_gh(self):
        head = self.perform(self.permit("commit", message="approved"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.git("-C", str(self.bare), "remote", "set-url", "--push", "origin", "git@github.com:owner/repo.git")
        self.perform(self.permit("push", head=head), ok=False)
        self.assertEqual(self.git("-C", str(self.root / "remote.git"), "branch", "--list", BRANCH), "")

    def test_changed_leader_login_blocks_push(self):
        head = self.perform(self.permit("commit", message="approved"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        ticket = self.permit("push", head=head)
        self.env["TEST_LOGIN"] = "other"
        self.perform(ticket, ok=False)
        self.assertEqual(self.git("-C", str(self.root / "remote.git"), "branch", "--list", BRANCH), "")

    def test_sensitive_attachment_never_enters_tree(self):
        self.assertEqual(
            self.cli(
                "operations", "audit", data=dict(self.audit, excluded_digests=[sha(b"updated")]), ok=False
            ),
            None,
        )
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_receipts_are_required_and_bound_to_the_proof(self):
        pr = dict(
            number=4,
            base="main",
            parent=self.base,
            head="c" * 40,
            tree=self.tree,
            comparison_urls={"comparison":"https://example.invalid/b"},
        )
        self.record("pr", "pr", ok=False, **pr)
        pending = self.permit("commit", message="fix")
        self.record("pr", "pr", ok=False, **pr)
        bad = dict(
            intent=pending["intent"],
            fingerprint=pending["fingerprint"],
            evidence="wrong tree",
            action="commit",
            head="c" * 40,
            tree=self.base,
            parent=self.base,
        )
        self.record("bad", "receipt", ok=False, **bad)
        head = self.perform(pending)["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        receipt = self.perform(
            self.permit("create", head=head, title="Fix", media=self.media, body=self.body)
        )
        self.record("wrong", "pr", ok=False, **dict(pr, head=head))
        self.record("wrong", "pr", ok=False, **dict(pr, number=42))
        result = {k: receipt[k] for k in pr}
        self.record("pr", "pr", **result)
        self.assertEqual(self.cli("leader", "plan", self.run)["tip"], head)
        self.record("fail", "evidence", item="q", verdict="fail", evidence="late finding")
        self.assertEqual(self.cli("leader", "plan", self.run)["affected_prs"], {"4": [4]})
        pr = json.loads((self.root / "pr.json").read_text())
        warning = "Do not merge alone.\n" + pr["body"]
        self.perform(self.permit("edit", number=4, head=head, previous=receipt["body_digest"], body=warning))
        self.assertEqual(json.loads((self.root / "pr.json").read_text())["body"], warning)

    def test_failed_application_cannot_be_replayed_even_if_obstacle_disappears(self):
        head = self.perform(self.permit("commit", message="fix"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        request = self.permit("create", head=head, title="Fix", media=self.media, body=self.body)
        path = self.root / "comparison.png"
        original = path.read_bytes()
        path.write_bytes(b"unexpected")
        self.perform(request, ok=False)
        path.write_bytes(original)
        self.perform(request, ok=False)
        self.assertFalse((self.root / "writes").exists())

    def test_requested_actor_and_commit_metadata(self):
        request = self.permit("commit", message="approved")
        result = self.perform(request)
        self.assertEqual(result["subject"], "approved")
        self.assertEqual(result["committer"], "publisher")
        self.assertEqual(result["author"], "publisher")
        self.assertEqual(result["tree"], self.tree)
        self.assertEqual(result["parent"], self.base)

    def test_unapproved_redirect_and_title_drift_block_readback(self):
        head = self.perform(self.permit("commit", message="test"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        request = dict(head=head, title="Fix", media=self.media, body=self.body)
        permit = self.permit("create", **request)
        (self.root / "redirect").touch()
        self.perform(permit, ok=False)
        self.assertTrue((self.root / "pr.json").is_file())
        self.permit("create", ok=False, **request)
        self.record(
            "inspect",
            "receipt",
            intent=permit["intent"],
            fingerprint=permit["fingerprint"],
            evidence="Creation observed. Repeat only exact readback.",
        )
        (self.root / "redirect").unlink()
        self.perform(self.permit("create", **dict(request, title="Different")), ok=False)
        self.assertEqual((self.root / "writes").read_text().splitlines(), ["create"])

    def test_disallow_ambiguous_capture_slots_before_upload(self):
        head = self.perform(self.permit("commit", message="test"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        self.permit("create", head=head, title="Fix", body=self.body, media={}, ok=False)
        self.permit("create", head=head, title="Fix", body=self.body,
                    media={"before": self.media["comparison"], "after": self.media["comparison"]}, ok=False)
        swapped = self.body + self.body
        request = dict(head=head, title="Fix", media=self.media, body=swapped)
        self.perform(self.permit("create", **request), ok=False)
        self.assertFalse((self.root / "pr.json").exists())

    def test_rejected_request_does_not_leave_an_intent(self):
        self.permit("commit", ok=False)
        self.permit("commit", message="  ", ok=False)
        self.permit("commit", message="x", ok=False, extra=True)
        self.assertEqual(self.cli("leader", "progress", self.run)["pending_writes"], {})

    def test_private_vm_source_cannot_embed_credentials(self):
        self.record(
            "secret",
            "authorization",
            ok=False,
            **dict(
                self.grant, location="leader", supersedes="local", source="ssh://user:password@machine/repo", actions=["fetch"]
            ),
        )
        self.record(
            "drift",
            "authorization",
            ok=False,
            **dict(
                self.grant, location="leader", supersedes="local", source="ssh://user@machine/repo/../other", actions=["fetch"]
            ),
        )

    def test_leader_identity_overrides_both_vm_identities(self):
        self.env["GH_TOKEN"] = "ignored"
        request = self.permit("commit", message="approved")
        self.env.update(GIT_COMMITTER_NAME="Unrelated", GIT_AUTHOR_NAME="VM",
                        GIT_AUTHOR_EMAIL="vm@example.org", GIT_COMMITTER_EMAIL="other@example.org")
        self.perform(request)
        self.assertEqual(self.git("show", "-s", "--format=%an <%ae>%n%cn <%ce>").splitlines(),
                         ["publisher <1234+publisher@users.noreply.github.com>"] * 2)
        self.assertEqual(self.git("var", "GIT_AUTHOR_IDENT").split(" <")[0], "VM")

    def test_account_id_change_blocks_fetch(self):
        head = self.perform(self.permit("commit", message="approved"))["head"]
        self.env["TEST_ID"] = "1235"
        self.permit("fetch", source=self.source, head=head, ok=False)

    def test_login_mismatch_stops_before_staging(self):
        self.env["TEST_LOGIN"] = "other"
        self.permit("commit", message="approved", ok=False)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertEqual(self.git("write-tree"), self.index)

    def test_video_counterexample_with_retained_image(self):
        head = self.perform(self.permit("commit", message="image"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        receipt = self.perform(self.permit("create", head=head, title="Fix", media=self.media, body=self.body))
        body = json.loads((self.root / "pr.json").read_text())["body"]
        body += "\nCounterexample\n![](./counterexample.mp4)"
        (self.root / "signed").touch()
        folder = self.root / "video"
        folder.mkdir()
        comparison(folder, "counterexample", "review", suffix=".mp4")
        video = self.root / "counterexample.mp4"
        shutil.copyfile(folder / video.name, video)
        media = {"counterexample": dict(path=str(video), sha256=sha(video.read_bytes()))}
        edit = self.permit("edit", number=4, head=head, previous=receipt["body_digest"], body=body, media=media)
        changed = self.perform(edit)
        self.assertEqual(changed["comparison_urls"], receipt["comparison_urls"])
        self.assertTrue(changed["counterexample_url"].endswith("counterexample"))

    def test_check_bytes_for_retained_attachments(self):
        head = self.perform(self.permit("commit", message="approved"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        receipt = self.perform(
            self.permit("create", head=head, title="Fix", media=self.media, body=self.body)
        )
        body = "Reviewed\n" + json.loads((self.root / "pr.json").read_text())["body"]
        ticket = self.permit("edit", head=head, number=4, previous=receipt["body_digest"], body=body)
        self.perform(ticket)
        inspect = ("leader", "inspect-publication", self.run)
        self.assertTrue(self.cli(*inspect, data=ticket)["matches"])
        (self.root / "redirect").touch()
        self.assertIn("media", self.cli(*inspect, data=ticket, ok=False)["differences"])
        (self.root / "redirect").unlink()
        corrupt = self.root / "corrupt-comparison"
        corrupt.touch()
        failure = self.cli(*inspect, data=ticket, ok=False)
        self.assertIn("Downloaded bytes differ", failure["differences"]["media"])
        corrupt.unlink()
        source = Path(self.media["comparison"]["path"])
        original = source.read_bytes()
        source.write_bytes(original[:-1] + b"!")
        self.assertIn("media", self.cli(*inspect, data=ticket, ok=False)["differences"])
        source.write_bytes(original)
        self.assertEqual((self.root / "writes").read_text().splitlines(), ["create", "edit"])

    def test_pending_pr_edit_must_keep_the_approved_attachments(self):
        head = self.perform(self.permit("commit", message="approved"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        receipt = self.perform(
            self.permit("create", head=head, title="Fix", media=self.media, body=self.body)
        )
        edit = dict(number=4, head=head, previous=receipt["body_digest"])
        self.permit("edit", **edit, body="No captures", ok=False)
        self.permit(
            "edit", **edit, body=self.body, media={"comparison": dict(self.media["comparison"], sha256="f"*64)}, ok=False
        )
        self.assertEqual(self.cli("leader", "progress", self.run)["pending_writes"], {})

    def test_late_failure_keeps_incomplete_commit_visible(self):
        self.perform(self.permit("commit", message="approved"))
        self.record("bad", "evidence", item="q", evidence="counterexample", verdict="fail")
        view = self.cli("leader", "progress", self.run)
        self.assertNotIn("q", view["current_proofs"])
        self.assertEqual(view["incomplete"]["01"]["observed"], ["verification", "commit"])
        self.assertFalse(view["incomplete"]["01"]["current"])

    def test_lock_identity_checked_again_before_commit(self):
        ticket = self.permit("commit", message="approved")
        lock = self.repo.with_name(self.repo.name + ".lock") / "owner.json"
        lock.write_text(json.dumps(dict(json.loads(lock.read_text()), run_id="other")))
        self.perform(ticket, ok=False)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertEqual(self.git("write-tree"), self.index)


class NoMedia(PublicationFixture):
    visual = False

    def record(self, key, kind, ok=True, **data):
        if kind == "verification":
            data.pop("comparisons")
            data.update(user_perceptible=False, impact_reason="No change to visible behavior.")
        if kind == "authorization":
            data["actions"] = [x for x in data["actions"] if x != "attach"]
        return super().record(key, kind, ok=ok, **data)

    def test_deployed_tools_can_publish_without_capture_support(self):
        tool = self.bin / "gh"
        tool.write_text(tool.read_text().replace('print("--attach")', 'print("no flag")'))
        vm = self.root / "vm"
        self.cli("operations", "install", data=dict(directory=str(vm)))
        for cmd in ("operations.py", "verification.py", "publish.py", "vm.py"):
            subprocess.run(
                [vm / cmd, "--help"], env=self.env, stdout=subprocess.PIPE, check=True, cwd=self.root
            )

        def step(action, **data):
            permit = self.permit(action, **data)
            out = subprocess.run(
                [vm / "publish.py", "--apply"],
                env=self.env,
                cwd=self.root,
                input=json.dumps(permit),
                capture_output=True,
                text=True,
            )
            self.assertEqual(out.returncode, 0, out.stderr)
            response = json.loads(out.stdout)
            self.cli("leader", "run-manifest", "record", self.run, "ack-" + action, data=response)
            return response

        head = step("commit", message="Keep the result stable")["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        receipt = self.perform(self.permit(
            "create", head=head, title="Stable output", body="Confirmed the existing behavior."
        ))
        self.record("closed", "pr", **{k: receipt[k] for k in ("number", "base", "parent", "head", "tree")})
        view = self.cli("leader", "finish", self.run)
        self.assertEqual(view["tip"], head)
        self.assertEqual(view["incomplete"], {})
        self.assertEqual(view["comparisons"], {})
        self.assertEqual(view["release"]["head"], head)
        self.cli(
            "operations",
            "unlock",
            data=dict(
                repo=str(self.repo),
                context=self.ctx,
                head=head,
                branch=BRANCH,
                tree=self.tree,
                release=view["release"],
            ),
        )
        self.assertFalse(Path(self.lock["lock"]).exists())

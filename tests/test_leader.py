import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from comparison_fixture import comparison

LEADER = Path(__file__).resolve().parents[1] / "skills/auto-maintain-mode/scripts/leader.py"
ANALYZE = LEADER.parents[2] / "auto-maintain-analyze/scripts/analyze.py"
BASE, HEAD, TREE = (c * 40 for c in "abc")


APP_CHECK = dict(platform="web", data="real", steps="Cancel a pending search",
                 expected="No stale entries", observed="Results stayed empty",
                 evidence="verify/cancel.mov", verdict="pass")


class LeaderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.use_state("state")
        self.context = dict(run_id="demo", host="github.com", repo="a/b", repo_id=42,
                            branch="main", base=BASE, skills_sha=BASE, started_at="2026-01-01T11:00:00Z",
                            deadline="2026-01-01T12:00:00Z", authorization="VM only")
        self.call("run-manifest", "init", self.run, data=self.context)

    def use_state(self, name):
        self.state_home = self.root / name
        self.run = self.state_home / "auto-maintain/runs/demo"

    def call(self, *args, data=None, success=True):
        result = subprocess.run(
            [LEADER, *args], input=json.dumps(data), text=True, capture_output=True,
            env=dict(os.environ, XDG_STATE_HOME=str(self.state_home), PATH=str(self.root) + ":" + os.environ["PATH"]),
            cwd=self.root, timeout=20)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout

    def fake(self, name, body):
        script = self.root / name
        script.write_text("#!/usr/bin/env python3\nimport sys,json\nfrom pathlib import Path\n" + body)
        script.chmod(0o700)

    def record(self, key, kind, success=True, flags=(), **data):
        self.call("run-manifest", "record", self.run, key, *flags,
                  data=dict({"kind": kind, "cycle": "01"}, **data), success=success)

    def test_recovery_is_idempotent_and_cannot_replace_context(self):
        for _ in range(2):
            self.record("start", "task", terminal="p1", phase="investigate")
        self.record("start", "task", terminal="p2", success=False)
        self.call("run-manifest", "init", self.run, data=self.context, success=False)
        state = json.loads(self.call("run-manifest", "show", self.run))
        self.assertEqual(state["context"], self.context)
        self.assertEqual(list(state["events"]), ["start"])

    def test_journal_readers_reject_invalid_objects_before_use(self):
        path = self.run / "run.json"
        for payload, error in (
            ('{"events":{"task":1,"task":2}}', "Repeated JSON field"),
            ('{"events":[NaN]}', "Invalid JSON number"),
            ('{"events":[-Infinity]}', "Invalid JSON number"),
            ('{"events":[1e999]}', "Invalid JSON number"),
            ("[]", "Supply a JSON object"),
        ):
            path.write_text(payload)
            for args in ([LEADER, "run-manifest", "show"], [ANALYZE]):
                with self.subTest(payload=payload, reader=args[0]):
                    result = subprocess.run([sys.executable, *args, self.run.resolve()],
                                            env=dict(os.environ, XDG_STATE_HOME=str(self.state_home)),
                                            capture_output=True, text=True, timeout=20)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(error, result.stderr)

    def opportunity(self, key, item, mode, area, priority, status, **kwargs):
        if status == "candidate":
            kwargs.setdefault("change_kind", "bugfix" if mode == "bugfix" else "maintenance")
        self.record(key, "opportunity", item=item, mode=mode, area=area,
                    priority=priority, status=status, revision=kwargs.pop("revision", BASE),
                    evidence=kwargs.pop("evidence", "report/" + key), **kwargs)

    def plan(self):
        return json.loads(self.call("plan", self.run))

    def test_change_scope_uses_evidence_and_requires_explicit_feature_request(self):
        fields = dict(item="query", area="search", mode="bugfix", priority="normal",
                      status="candidate", revision=BASE, evidence="reproduction")
        for extra in ({}, dict(change_kind="invalid"), dict(change_kind="feature", request="missing"),
                      dict(change_kind="feature", request="initial", requested_behavior="Add fuzzy search")):
            self.record("invalid", "opportunity", success=False, **fields, **extra)
        self.record("extension", "opportunity", **fields, change_kind="contract-extension")
        self.record("request", "steer", prompt="Add fuzzy search to query.")
        self.record("feature", "opportunity", **fields, change_kind="feature", request="request",
                    requested_behavior="Add fuzzy search")

    def test_adjacent_fixes_prompt_a_local_mode_review(self):
        for cycle, parent, head, branch in (("01", BASE, HEAD, "main"),
                                            ("02", HEAD, "d"*40, "auto-maintain/demo/01")):
            self.opportunity("idea"+cycle, "item"+cycle, "bugfix", "search", "normal", "candidate",
                             cycle=cycle, revision=parent)
            self.verify_item("item"+cycle, cycle, "proof"+cycle, baseline=parent, parent=parent)
            self.publish("pr"+cycle, cycle=cycle, number=int(cycle)+6, base=branch,
                         parent=parent, head=head, tree=TREE)
        self.assertEqual(self.plan()["mode_reviews"], [
            dict(area="search", reason="adjacent_bugfixes", cycles=["01", "02"])
        ])
        self.opportunity("again", "another", "bugfix", "search", "normal", "candidate",
                         cycle="03", revision="d"*40)
        self.opportunity("switch", "another", "simplify", "search", "normal", "candidate",
                         cycle="03", revision="d"*40)
        self.assertEqual(self.plan()["queue"][-1]["mode"], "simplify")

    def test_multiple_failures_in_a_single_freeze_count_once(self):
        self.opportunity("idea", "query", "bugfix", "search", "normal", "candidate")
        for cycle in ("01", "02"):
            self.assign("query", cycle)
            for attempt in ("first", "second"):
                self.record(attempt + cycle, "result", cycle=cycle, case="primary", task="observer" + cycle,
                            parent=BASE, tree=TREE, build="app-1", verdict="fail", evidence="stale output")
            if cycle == "01":
                self.assertEqual(self.plan()["mode_reviews"], [])
        self.assertEqual(self.plan()["mode_reviews"][0]["cycles"], ["01", "02"])

    def test_rejected_freezes_require_new_cycle_but_leave_mode_to_leader(self):
        self.opportunity("idea", "query", "bugfix", "search", "normal", "candidate")
        for cycle in ("01", "02"):
            self.assign("query", cycle)
            self.record("reject"+cycle, "candidate_rejected", cycle=cycle, tree=TREE, evidence="manual regression")
            self.verify_item("query", cycle, assigned=True, success=False)
        self.assertEqual(self.plan()["mode_reviews"][0]["item"], "query")
        self.assign("query", "03")

    def test_steering_survives_progress_checks_and_is_consumed_once(self):
        self.opportunity("idea", "query", "bugfix", "search", "normal", "candidate")
        self.record("plan", "checklist", item="query", parent=BASE, cases={"test": "v"}, timing_sensitive=False)
        self.record("writer", "task", phase="implement", item="query", agent="writer")
        original = self.plan()
        for _ in range(2):
            self.record("request", "steer", prompt="Check cancellation.\nReplay late results.")
        self.record("second", "steer", prompt="Check startup latency.")
        snapshot = (self.run / "run.json").read_bytes()
        for _ in range(2):
            plan = self.plan()
            self.assertEqual(plan["queue"], original["queue"])
            self.assertEqual(plan["pending_steers"], [
                dict(key="request", cycle="01", prompt="Check cancellation.\nReplay late results."),
                dict(key="second", cycle="01", prompt="Check startup latency."),
            ])
        self.assertEqual((self.run / "run.json").read_bytes(), snapshot)
        self.opportunity("probe", "cancel", "bugfix", "search", "explore", "planned", cycle="02")
        self.record("skip", "phase", cycle="02", phase="deferred", steer="second",
                    reason="The newer request needs a device that is unavailable.")
        self.assertEqual([s["key"] for s in self.plan()["pending_steers"]], ["request"])
        for _ in range(2):
            self.record("dispatch", "phase", cycle="02", phase="selected", steer="request", item="cancel")
        self.record("repeat", "phase", cycle="03", phase="selected", steer="request",
                    item="cancel", success=False)
        self.assertEqual(self.plan()["pending_steers"], [])

    def test_steering_respects_receipt_time_and_holds(self):
        self.record("empty", "steer", prompt="  ", success=False)
        self.record("request", "steer", prompt="Check cancellation.")
        self.opportunity("probe", "cancel", "bugfix", "search", "explore", "planned")
        selection = dict(phase="selected", steer="request", item="cancel")
        self.record("early", "phase", cycle="00", **selection, success=False)
        self.record("hold", "triage", token="review", decision="blocking")
        self.record("blocked", "phase", cycle="02", **selection, success=False)
        self.assertEqual(self.plan()["pending_steers"][0]["key"], "request")
        self.record("clear", "triage", token="review", decision="dismissed",
                    revision=BASE, evidence="Replay disproved the report.")
        self.record("update", "refresh", base=HEAD, evidence="Upstream advanced.")
        self.record("stale", "phase", cycle="02", **selection, success=False)
        self.opportunity("recheck", "cancel", "bugfix", "search", "explore", "planned",
                         cycle="02", revision=HEAD)
        self.record("ready", "phase", cycle="02", **selection)
        self.assertEqual(self.plan()["pending_steers"], [])

    def assign(self, target, cycle="01", parent=BASE, tree=TREE, extra=None):
        self.record(
            "cases" + cycle,
            "checklist",
            timing_sensitive=False,
            cycle=cycle,
            item=target,
            parent=parent,
            cases={"primary": "observer" + cycle, **(extra or {})},
        )
        self.record("author" + cycle, "task", cycle=cycle, phase="implement", item=target, agent="writer")
        self.record(
            "freeze" + cycle,
            "freeze",
            cycle=cycle,
            item=target,
            implementer="author" + cycle,
            parent=parent,
            tree=tree,
            index=BASE,
            paths=["source"],
            digest="d" * 64,
            evidence="frozen pack",
        )
        capture = getattr(self, "capture", {}) if cycle == "01" else {}
        self.record("observer" + cycle, "task", cycle=cycle, phase="verify", agent="reader",
                    capture=capture.get("kind", "none"))
        self.record(
            "result" + cycle,
            "result",
            cycle=cycle,
            case="primary",
            task="observer" + cycle,
            parent=parent,
            tree=tree,
            build="app-1",
            **capture.get("fields", {}),
            evidence="log",
            verdict="pass",
        )

    def verify_item(self, target, cycle="01", proof_key="proof", **overrides):
        if not overrides.pop("assigned", False):
            self.assign(target, cycle, overrides.pop("baseline", BASE), overrides.pop("observed_tree", TREE))
        event = dict(
            cycle=cycle,
            item=target,
            parent=BASE,
            candidate=TREE,
            verified=TREE,
            implementer="author" + cycle,
            verifier="observer" + cycle,
            verdict="pass",
            evidence="verify/report",
            app_checks=[APP_CHECK],
            user_perceptible=False,
        )
        event.update(overrides)
        if event.get("user_perceptible") is False:
            event.setdefault("impact_reason", "Only internal scheduling changed.")
        for field in ("app_checks", "user_perceptible"):
            if event.get(field) is None:
                del event[field]
        self.record(proof_key, "verification", **event)

    def publish(self, key, **data):
        """Supply an observed creation receipt before accepting a simulated PR."""
        cycle = data.get("cycle", "01")
        request = key + "-create"
        self.record(
            request,
            "intent",
            cycle=cycle,
            action="create",
            fingerprint="f" * 64,
            head=data["head"],
            base=data["base"],
        )
        self.record(
            request + "-receipt",
            "receipt",
            intent=request,
            action="create",
            fingerprint="f" * 64,
            evidence="Test readback",
            url=f"https://github.com/a/b/pull/{data['number']}",
            **data,
        )
        self.record(key, "pr", **data)

    def prepare_pr(self, cycle, parent):
        item = "search" + cycle
        self.opportunity(
            item, item, "simplify", "search", "normal", "candidate", cycle=cycle, revision=parent
        )
        self.verify_item(item, cycle, parent=parent, baseline=parent, proof_key="proof" + cycle)

    def test_app_evidence_required_before_acceptance_and_publication(self):
        self.opportunity("idea", "query", "testing", "search", "normal", "candidate")
        self.record("pr", "pr", number=7, base="main", parent=BASE, head=HEAD, tree=TREE,
                    success=False)
        for checks in (None, [], [dict(APP_CHECK, platform="cli")], [dict(APP_CHECK, steps=" ")],
                       [dict(APP_CHECK, data="synthetic")], [dict(APP_CHECK, observed="")],
                       [dict(APP_CHECK, evidence="")], [APP_CHECK, dict(APP_CHECK, verdict="fail")]):
            self.verify_item("query", app_checks=checks, success=False)
        self.verify_item("query", app_checks=[APP_CHECK, dict(APP_CHECK, platform="simulator",
                         data="synthetic", reason="No real record triggers the boundary")])

    def test_non_gui_checks_require_rationale_and_preserve_mixed_app_obligations(self):
        self.opportunity("idea", "query", "testing", "search", "normal", "candidate")
        checks = [dict(APP_CHECK, platform=kind, reason="Only this entry point consumes the changed output.")
                  for kind in ("cli", "api", "service", "library", "build", "test")]
        for invalid in ([dict(checks[0], reason=" ")], [dict(checks[0], evidence="")],
                        [dict(checks[0], verdict="fail")], [*checks, APP_CHECK], None):
            self.verify_item("query", user_perceptible=True, app_checks=invalid, success=False)
        self.verify_item("query", user_perceptible=True, app_checks=checks)
        self.publish("pr", number=7, base="main", parent=BASE, head=HEAD, tree=TREE)

    def comparison(self, kind="screenshots", suffix=None):
        ext = suffix or (".mp4" if kind == "recordings" else ".png")
        item, digest = comparison(self.root, "primary", "observer01", suffix=ext)
        self.capture = dict(kind=kind, fields=dict(comparison_sha256=digest))
        return {"primary": item}

    def test_user_perceptible_fix_requires_composite(self):
        self.opportunity("idea", "query", "bugfix", "search", "normal", "candidate")
        media = self.comparison()
        item = media["primary"]
        for change in (dict(task="writer"), dict(run_id="other"), dict(cycle="02"), dict(case="other"),
                       dict(renderer="changed"), dict(kind="recordings")):
            bad = dict(item, receipt=dict(item["receipt"], **change))
            self.verify_item("query", user_perceptible=True, comparisons={"primary": bad}, success=False)
        for bad in (None, {}, {"wrong": item}):
            self.verify_item("query", user_perceptible=True, comparisons=bad, success=False)
        for path in ("primary.png", "red.png", "blue.png", "primary.png.json"):
            file = self.root / path
            original = file.read_bytes()
            file.write_bytes(b"\x89PNG\r\n\x1a\n")
            self.verify_item("query", user_perceptible=True, comparisons=media, success=False)
            file.write_bytes(original)
        self.verify_item("query", user_perceptible=True, comparisons=media)
        pr = dict(number=7, base="main", parent=BASE, head=HEAD, tree=TREE)
        self.record("pr", "pr", **pr, success=False)
        self.record("pr", "pr", **pr, comparison_urls={"primary":"local.png"}, success=False)
        self.publish("pr", **pr, comparison_urls={"primary":"https://github.com/user-attachments/assets/comparison"})

    def test_worker_receipt_must_match_result(self):
        self.opportunity("idea", "query", "bugfix", "search", "normal", "candidate")
        media = self.comparison()
        self.capture["fields"]["comparison_sha256"] = "a" * 64
        self.verify_item("query", user_perceptible=True, comparisons=media, success=False)

    def test_impact_is_required_outside_bugfix(self):
        self.opportunity("idea", "startup", "state-machine", "feed", "regression", "candidate")
        media = self.comparison(suffix=".webp")
        self.verify_item("startup", user_perceptible=None, success=False)
        self.verify_item("startup", impact_reason="  ", success=False)
        self.verify_item("startup", user_perceptible=True, success=False)
        self.verify_item("startup", user_perceptible=True,
                         comparisons=media)

    def test_prose_exemption_requires_the_frozen_git_diff(self):
        self.opportunity("idea", "guide", "docs", "guide", "normal", "candidate")
        self.verify_item("guide", app_checks=None, prose_only="app/journal_time.ml", success=False)
        self.verify_item("guide", app_checks=None, prose_only=["README.md"], success=False)

    def test_check_prose_paths_on_the_frozen_tree(self):
        repo = self.root / "candidate repo"
        repo.mkdir()

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

        git("init", "-q")
        (repo / "run.py").write_text("print(1)")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "-qm", "base")
        base = git("rev-parse", "HEAD")
        self.use_state("docs-run")
        self.call("run-manifest", "init", self.run, data=dict(self.context, base=base))
        self.opportunity("idea", "guide", "docs", "guide", "normal", "candidate", revision=base)
        doc = repo / "README.md"
        doc.write_text("Instructions")
        git("add", ".")
        docs = git("write-tree")
        git("rm", "-q", "run.py")
        mixed = git("write-tree")
        git("update-index", "--chmod=+x", "README.md")
        git("restore", "--staged", "run.py")
        executable = git("write-tree")
        link = repo / "link.md"
        link.symlink_to("README.md")
        git("add", "link.md")
        git("update-index", "--chmod=-x", "README.md")
        symlink = git("write-tree")
        flags = ("--prose-repo", repo)
        self.assign("guide", parent=base, tree=docs)
        for tree, paths in [(mixed, ["README.md"]), (mixed, ["run.py", "README.md"]),
                            (executable, ["README.md"]), (symlink, ["README.md", "link.md"]),
                            (docs, ["other.md"]), (git("rev-parse", "HEAD^{tree}"), [])]:
            self.verify_item("guide", assigned=True, parent=base, candidate=tree, verified=tree, app_checks=None,
                             prose_only=paths, flags=flags, success=False)
        self.verify_item("guide", assigned=True, parent=base, candidate=docs, verified=docs, app_checks=None,
                         prose_only=["README.md"], flags=flags, impact_reason="README spelling only")
        self.opportunity("done", "guide", "docs", "guide", "normal", "improved",
                         revision=base, verification="proof")

    def test_improved_requires_independent_verification_and_matching_publication(self):
        item = ("query", "performance", "search", "normal")
        self.opportunity("idea", *item, "candidate")
        self.opportunity("bad", *item, "improved", success=False)
        for overrides in (dict(verifier="author01"), dict(verified=BASE), dict(verdict="fail"),
                          dict(item="other"), dict(parent=HEAD)):
            self.verify_item("query", success=False, **overrides)
        self.verify_item("query")
        self.opportunity("wrong", *item, "improved", verification="proof",
                         revision=HEAD, success=False)
        self.opportunity("done", *item, "improved", verification="proof")
        self.assertEqual(self.plan()["modes"]["performance"], "improved")
        self.assertEqual(self.plan()["unpublished"], ["query"])
        self.record("pr", "pr", number=7, base="main", parent=BASE, head=HEAD, tree=BASE,
                    success=False)
        self.publish("pr", number=7, base="main", parent=BASE, head=HEAD, tree=TREE)
        self.assertEqual(self.plan()["unpublished"], [])

    def test_verifier_cannot_be_any_of_the_writers(self):
        self.opportunity("idea", "query", "performance", "search", "normal", "candidate")
        self.record("cases01", "checklist", item="query", parent=BASE,
                    cases={"primary": "observer01"}, timing_sensitive=False)
        self.record("other-writer", "task", phase="implement", item="query", agent="reader")
        self.verify_item("query", success=False)
        self.assertEqual(self.plan()["modes"]["performance"], "investigated")

    def test_unlinked_review_cannot_use_an_unrelated_repair(self):
        self.opportunity("bad", "lost", "bugfix", "save", "regression", "candidate")
        self.record("block", "triage", token="review", decision="blocking")
        self.assertEqual(self.plan()["queue"], [])
        self.record("dismiss", "triage", token="review", decision="dismissed",
                    revision=BASE, evidence="report/negative")
        self.verify_item("lost")
        self.publish("pr", number=7, base="main", parent=BASE, head=HEAD, tree=TREE)
        self.record("second", "triage", token="different", decision="blocking")
        self.record("resolve", "triage", token="different", decision="addressed",
                    verification="proof", success=False)

    def test_reopened_regression_rejects_previous_acceptance(self):
        item = ("lost", "reliability", "save", "regression")
        self.opportunity("bad", *item, "candidate")
        self.verify_item("lost")
        self.publish("pr", number=7, base="main", parent=BASE, head=HEAD, tree=TREE)
        self.opportunity("done", *item, "improved", verification="proof", revision=HEAD)
        self.opportunity("again", *item, "candidate", cycle="02", revision=HEAD)
        self.opportunity("reuse", *item, "improved", verification="proof", revision=HEAD,
                         success=False)
        self.record("block", "triage", token="reopened", decision="blocking", item="lost")
        self.record("reuse-review", "triage", token="reopened", decision="addressed",
                    verification="proof", success=False)
        self.assertEqual(self.plan()["holds"], ["lost", "reopened"])

    def test_regression_hold_survives_downgrade_and_is_shared_with_triage(self):
        self.opportunity("plan", "query", "performance", "search", "explore", "planned")
        self.opportunity("bad", "lost", "bugfix", "save", "regression", "candidate")
        self.opportunity("delay", "lost", "bugfix", "save", "normal", "deferred")
        self.assertEqual(self.plan()["holds"], ["lost"])
        self.assertEqual(self.plan()["queue"], [])
        self.opportunity("deny", "lost", "bugfix", "save", "normal", "no_change", success=False)
        self.opportunity("deny", "lost", "bugfix", "save", "normal", "no_change",
                         resolution="disproved")
        self.record("block", "triage", token="review", decision="blocking")
        self.assertEqual(self.plan()["queue"], [])
        self.record("downgrade", "triage", token="review", decision="deferred", success=False)
        self.record("resolve", "triage", token="review", decision="addressed", success=False)
        self.record("resolve", "triage", token="review", decision="dismissed",
                    revision=BASE, evidence="case/negative")
        self.assertEqual([o["item"] for o in self.plan()["queue"]], ["query"])

    def test_linked_review_only_allows_its_verified_repair(self):
        self.opportunity("other", "query", "performance", "search", "explore", "planned")
        self.opportunity("bad", "lost", "bugfix", "save", "regression", "candidate")
        self.record("block", "triage", token="risk", item="lost", decision="blocking")
        self.assertEqual([o["item"] for o in self.plan()["queue"]], ["lost"])
        self.verify_item("lost")
        self.opportunity("done", "lost", "bugfix", "save", "normal", "improved", verification="proof")
        self.assertEqual(self.plan()["queue"], [])
        self.record("fix", "triage", token="risk", decision="addressed", verification="proof", success=False)
        self.publish("pr", number=7, base="main", parent=BASE, head=HEAD, tree=TREE)
        self.record("fix", "triage", token="risk", decision="addressed", verification="proof")
        self.assertEqual(self.plan()["holds"], [])
        self.assertEqual([o["item"] for o in self.plan()["queue"]], ["query"])

    def test_invalid_transitions_leave_saved_state_unchanged(self):
        self.prepare_pr("01", BASE)
        self.publish("pr", number=7, base="main", parent=BASE, head=HEAD, tree=TREE)
        self.prepare_pr("02", HEAD)
        before = (self.run / "run.json").read_bytes()
        self.record("fresh", "refresh", base=TREE, evidence="changed", success=False)
        self.record("resume", "resume", number=6, base=TREE, evidence="irrelevant",
                    authorization="wrong PR", success=False)
        self.record("child", "pr", cycle="02", number=8, base="main", parent=HEAD,
                    head="d"*40, tree=TREE, success=False)
        self.record("child", "pr", cycle="02", number=8, base="auto-maintain/demo/01",
                    parent=BASE, head="d"*40, tree=TREE, success=False)
        self.assertEqual((self.run / "run.json").read_bytes(), before)
        self.assertEqual(self.plan()["tip"], HEAD)
        self.publish("child", cycle="02", number=8, base="auto-maintain/demo/01",
                    parent=HEAD, head="d"*40, tree=TREE)
        self.assertEqual(self.plan()["tip"], "d"*40)

    def test_budget_merges_parallel_intervals_across_restarts(self):
        def stamp(minute):
            return f"2026-01-01T11:{minute:02d}:00Z"
        for key, mode, start, end in [("x", "performance", 0, 6), ("y", "state-machine", 2, 9),
                                      ("z", "performance", 4, 7), ("w", "testing", 12, 14)]:
            self.record(key, "discovery_start", mode=mode, at=stamp(start))
            self.record(key+"-end", "discovery_end", start=key, at=stamp(end))
        budget = self.plan()["budget"]
        self.assertEqual(budget["used_seconds"], 660)
        self.assertEqual(budget["mode_seconds"]["performance"], 420)
        self.assertEqual(budget["last_end"], "2026-01-01T11:14:00+00:00")
        self.record("twice", "discovery_end", start="x", at=stamp(9), success=False)
        self.record("open", "discovery_start", mode="docs", at=stamp(20))
        self.record("reverse", "discovery_end", start="open", at=stamp(17), success=False)
        self.assertEqual(self.plan()["budget"]["active"], ["open"])
        self.record("done", "discovery_end", start="open", at=stamp(23))
        self.assertEqual(self.plan()["budget"]["used_seconds"], 840)

    def test_late_close_records_exit_without_extending_discovery_budget(self):
        self.record("late", "discovery_start", mode="docs", at="2026-01-01T11:59:00Z")
        self.record("end", "discovery_end", start="late", at="2026-01-01T12:03:00Z")
        budget = self.plan()["budget"]
        self.assertEqual(budget["active"], [])
        self.assertEqual(budget["used_seconds"], 60)
        self.assertEqual(budget["last_end"], "2026-01-01T12:03:00+00:00")
        self.record("expired", "discovery_start", mode="docs", at="2026-01-01T12:03:00Z", success=False)

    def test_plan_reports_ratings_and_reclassification_without_ranking(self):
        self.opportunity("early", "cache", "performance", "startup", "normal", "candidate")
        self.opportunity("late", "tap", "bugfix", "editor", "critical", "candidate", impact="high")
        self.opportunity("revise", "cache", "reliability", "sync", "normal", "candidate")
        cache, tap = self.plan()["queue"]
        self.assertEqual((cache["item"], cache["mode"], cache["area"]), ("cache", "reliability", "sync"))
        self.assertEqual((tap["priority"], tap["impact"]), ("critical", "high"))
        self.record("plan", "opportunity", item="logs", mode="dx", area="build", status="planned",
                    revision=BASE, evidence="Build diagnostics are truncated")
        self.record("found", "opportunity", item="logs", mode="dx", area="build", status="candidate",
                    change_kind="maintenance", revision=BASE, evidence="Build log", cost="one local build")
        self.assertEqual(self.plan()["queue"][-1]["cost"], "one local build")

    def test_cycle_notes_survive_replay_and_closeout(self):
        note = dict(title="Verification", lines=["Replayed #123", "No stale results"])
        for _ in range(2):
            self.record("proof", "note", **note)
        self.record("proof", "note", cycle="02", success=False, **note)
        self.record("summary", "note", cycle="02", title="Summary", lines=["Verified startup"])
        final = json.loads(self.call("finish", self.run))
        self.assertEqual(final["counts"]["notes"], 2)
        self.assertEqual(final["release"]["last_event"], "summary")
        events = json.loads(self.call("run-manifest", "show", self.run))["events"]
        self.assertEqual(events["proof"], dict(kind="note", cycle="01", **note))
        self.assertEqual(events["summary"]["cycle"], "02")

    def test_invalid_notes_leave_journal_unchanged(self):
        for title, lines in [(" ", ["text"]), ("Result", []), ("Result", [" "]),
                             ("Result", "text"), ("Result", ["one\ntwo"])]:
            self.record("result", "note", title=title, lines=lines, success=False)
        self.assertEqual(json.loads(self.call("run-manifest", "show", self.run))["events"], {})

    def test_specialist_discovery_competes_with_known_bugs(self):
        self.opportunity("bug", "one", "bugfix", "export", "normal", "candidate")
        self.opportunity("fsm", "two", "state-machine", "editor", "explore", "planned")
        self.opportunity("perf", "three", "performance", "search", "explore", "planned")
        self.opportunity("small", "four", "simplify", "export", "marginal", "candidate")
        plan = self.plan()
        self.assertEqual([x["item"] for x in plan["queue"]], ["one", "two", "three", "four"])
        self.assertEqual(plan["modes"]["performance"], "unexplored")
        self.assertEqual(plan["areas"]["export"]["bugfix"], "investigated")
        self.assertEqual(plan["modes"]["docs"], "unexplored")
        specialists = {p.parent.name[len("auto-maintain-"):-len("-mode")]
                       for p in LEADER.parents[2].glob("auto-maintain-*-mode/SKILL.md")}
        self.assertEqual(set(plan["modes"]), specialists)

        self.opportunity("fsm-done", "two", "state-machine", "editor", "explore", "no_change")
        self.opportunity("perf-blocked", "three", "performance", "search", "explore", "blocked")
        self.opportunity("defer", "four", "simplify", "export", "marginal", "deferred")
        self.verify_item("one", cycle="02")
        self.publish("publish", cycle="02", number=7, base="main", parent=BASE, head=HEAD, tree=TREE)
        plan = self.plan()
        self.assertEqual(plan["modes"]["state-machine"], "investigated")
        self.assertEqual(plan["modes"]["performance"], "unexplored")
        self.assertEqual(plan["modes"]["simplify"], "investigated")
        self.assertEqual([x["item"] for x in plan["queue"]], ["one"])
        self.assertTrue(plan["queue"][0]["needs_recheck"])
        self.opportunity("done", "one", "bugfix", "export", "normal", "improved",
                         revision=HEAD, cycle="02", verification="proof")
        self.assertEqual(self.plan()["modes"]["bugfix"], "improved")
        self.assertEqual(self.plan()["queue"], [])

    def test_serious_regression_preempts_other_investigations(self):
        self.opportunity("perf", "query", "performance", "search", "explore", "planned")
        self.opportunity("loss", "lost", "reliability", "save", "critical", "candidate")
        self.assertEqual([x["item"] for x in self.plan()["queue"]], ["query", "lost"])
        self.opportunity("reg", "broken", "bugfix", "sync", "regression", "candidate")
        self.assertEqual([x["item"] for x in self.plan()["queue"]], ["broken"])
        self.opportunity("stop", "broken", "bugfix", "sync", "regression", "blocked")
        self.assertEqual(self.plan()["queue"], [])
        self.assertEqual(self.plan()["holds"], ["broken"])

    def test_opportunity_records_require_consistent_evidence(self):
        self.opportunity("ask", "query", "performance", "search", "explore", "planned")
        for key, mode, priority, status, proof in [
            ("unknown", "speed", "normal", "candidate", "trace"),
            ("empty", "performance", "explore", "no_change", ""),
            ("bad-priority", "performance", "unknown", "planned", "trace"),
        ]:
            self.opportunity(key, "query", mode, "search", priority, status, evidence=proof,
                             success=False)
        self.opportunity("urgent", "query", "performance", "search", "critical", "planned")
        self.assertEqual(self.plan()["modes"]["performance"], "unexplored")

    def stack_fixture(self, kind="recordings"):
        self.opportunity("idea", "query", "bugfix", "search", "normal", "candidate")
        self.verify_item("query", user_perceptible=True,
                         comparisons=self.comparison(kind))
        links = dict(comparison_urls={"primary":"https://github.com/user-attachments/assets/comparison"})
        self.publish("publish", number=7, base="main", parent=BASE, head=HEAD, tree=TREE, **links)
        self.fake("gh", """
args = sys.argv[1:]
fixture = json.loads(Path("fixture").read_text())
if args[:2] == ["pr", "view"]:
    print(json.dumps(fixture["pr" + args[2]]))
else:
    assert args[0] == "api"
    endpoint = next(a for a in args if a.startswith("repos/") or a == "user")
    if endpoint == "repos/a/b/pulls/7":
        assert "Accept: application/vnd.github.html+json" in args
    print(json.dumps(fixture[endpoint]))
""")
        pr = dict(number=7, baseRefName="main", baseRefOid=BASE, headRefName="auto-maintain/demo/01",
                  headRefOid=HEAD, state="OPEN", isDraft=False, isCrossRepository=False,
                  mergeable="MERGEABLE", statusCheckRollup=[{"conclusion":"SUCCESS"}])
        fixture = {"user":dict(login="p",id=1234),"pr7":pr, "repos/a/b":{"id":42},
                   "repos/a/b/git/ref/heads/main":{"object":{"sha":BASE}},
                   "repos/a/b/git/commits/"+HEAD:{"tree":{"sha":TREE},"parents":[{"sha":BASE}]},
                   "repos/a/b/pulls/7/comments":[[]], "repos/a/b/issues/7/comments":[[]],
                   "repos/a/b/pulls/7/reviews":[[]]}
        fixture["repos/a/b/pulls/7"] = dict(number=7, head={"sha": HEAD}, body_html="")
        return fixture, pr, links

    def test_stack_validation_and_new_review_triage(self):
        fixture, pr, links = self.stack_fixture()
        rendered = fixture["repos/a/b/pulls/7"]
        def check(ok):
            (self.root / "fixture").write_text(json.dumps(fixture))
            return json.loads(self.call("check-stack", self.run, success=ok))
        check(False)
        pr["body"] = links["comparison_urls"]["primary"]
        check(False)
        rendered["body_html"] = f'<h3>Comparison</h3><video src="{links["comparison_urls"]["primary"]}"></video>'
        check(True)
        self.opportunity("broken", "stop", "reliability", "import", "regression", "blocked",
                         revision=HEAD)
        self.assertEqual(check(False)["blocking"], ["stop"])
        self.opportunity("clear", "stop", "reliability", "import", "regression", "no_change",
                         revision=HEAD, resolution="disproved")
        check(True)
        comment = dict(id=1, updated_at="2026-01-01", html_url="https://example.invalid/comment")
        fixture["repos/a/b/pulls/7/comments"].append([comment])
        token = check(False)["prs"][0]["unseen"][0]["token"]
        self.record("review", "triage", token=token, decision="blocking")
        self.assertEqual(check(False)["blocking"], self.plan()["holds"])
        self.record("fixed", "triage", token=token, decision="dismissed",
                    revision=HEAD, evidence="report/negative")
        check(True)
        comment["updated_at"] = "2026-01-02"
        check(False)
        fixture["repos/a/b/pulls/7/comments"] = [[]]
        pr["statusCheckRollup"] = [{"conclusion":"FAILURE"}]
        self.assertEqual(check(True)["prs"][0]["check_status"], "failed")
        pr["statusCheckRollup"] = [{"status":"IN_PROGRESS"}]
        self.assertEqual(check(True)["prs"][0]["checks"], [dict(name=None, status="IN_PROGRESS", url=None)])
        pr["headRefOid"] = BASE
        self.assertEqual(check(False)["prs"][0]["errors"][0]["field"], "PR head")
        pr["headRefOid"] = HEAD
        fixture["repos/a/b/git/commits/"+HEAD]["parents"] = [{"sha":TREE}]
        check(False)
        fixture["repos/a/b/git/commits/"+HEAD]["parents"] = [{"sha":BASE}]
        pr["state"] = "MERGED"
        self.assertIn("merged tip needs reconciliation", check(False)["prs"][0]["errors"])
        resume = dict(number=7, base=HEAD, evidence="included", authorization="explicit continuation")
        self.record("resume", "resume", success=False, **resume)
        fixture["repos/a/b/git/ref/heads/main"]["object"]["sha"] = HEAD
        refs = "repos/a/b/git/matching-refs/heads/auto-maintain/demo/01"
        fixture[refs] = [{"ref":"refs/heads/auto-maintain/demo/01"}]
        check(False)
        self.record("resume", "resume", success=False, **resume)
        fixture["repos/a/b/pulls?state=open"] = [[]]
        check(False)
        self.record("resume", "resume", success=False, **resume)
        self.record("continue", "authorization", actor="tester", location="leader",
                    repo_id=42, run_id="demo", actions=["resume"], destination="github.com/a/b",
                    evidence="Explicit continuation")
        resume["authorization"] = "continue"
        fixture["repos/a/b/pulls?state=open"] = [[], [{"base": {"ref": "auto-maintain/demo/01"}}]]
        check(False)
        self.record("resume", "resume", success=False, **resume)
        fixture["repos/a/b/pulls?state=open"] = [[]]
        check(False)
        self.record("resume", "resume", **resume)
        self.assertFalse(check(True)["upstream_moved"])

        new_head = "d" * 40
        self.prepare_pr("02", HEAD)
        self.publish("next", cycle="02", number=8, base="main", parent=HEAD,
                    head=new_head, tree=TREE)
        fixture["pr8"] = dict(pr, number=8, state="OPEN", headRefName="auto-maintain/demo/02",
                              baseRefOid=HEAD, headRefOid=new_head)
        fixture["repos/a/b/git/commits/" + new_head] = {"tree":{"sha":TREE}, "parents":[{"sha":HEAD}]}
        for endpoint in ("pulls/8/comments", "issues/8/comments", "pulls/8/reviews"):
            fixture["repos/a/b/" + endpoint] = [[]]
        check(True)

        tip = "e" * 40
        self.prepare_pr("03", new_head)
        self.publish("stacked", cycle="03", number=9, base="auto-maintain/demo/02",
                    parent=new_head, head=tip, tree=TREE)
        fixture["pr9"] = dict(fixture["pr8"], number=9, headRefName="auto-maintain/demo/03",
                              headRefOid=tip, baseRefName="auto-maintain/demo/02", baseRefOid=new_head)
        fixture["repos/a/b/git/commits/" + tip] = {"tree":{"sha":TREE}, "parents":[{"sha":new_head}]}
        for endpoint in ("pulls/9/comments", "issues/9/comments", "pulls/9/reviews"):
            fixture["repos/a/b/" + endpoint] = [[]]
        check(True)
        moved = "f" * 40
        fixture["repos/a/b/git/ref/heads/main"]["object"]["sha"] = moved
        fixture["pr8"]["baseRefOid"] = moved
        self.record("docs", "upstream", base=HEAD, tip=tip, upstream=moved,
                    decision="unrelated", evidence="Only documentation changed")
        self.assertTrue(check(True)["reviewed_upstream"])
        fixture["pr9"]["baseRefOid"] = HEAD
        self.assertIn("stack parent moved", check(False)["prs"][-1]["errors"])

    def test_only_rendered_exact_screenshots_count(self):
        fixture, pr, links = self.stack_fixture("screenshots")
        url = links["comparison_urls"]["primary"]
        pr["body"] = f"Comparison {url}"
        good = f'<p>Comparison</p><img src="https://camo.example/image" data-canonical-src="{url}">'
        for html in (f'<!-- {good} -->', good.replace(url, url + ".removed"),
                     good.replace("Comparison", ""), f'<pre>{good}</pre>',
                     f'Comparison <a href="{url}">A</a>', good.replace("<img", "<img hidden"), good):
            with self.subTest(html=html):
                fixture["repos/a/b/pulls/7"]["body_html"] = html
                (self.root / "fixture").write_text(json.dumps(fixture))
                self.call("check-stack", self.run, success=html == good)

    def test_recordings_require_visible_links_or_video_sources(self):
        fixture, pr, links = self.stack_fixture()
        url = links["comparison_urls"]["primary"]
        pr["body"] = f"Comparison {url}"
        link = f'<a href="{url}">watch</a>'
        video = f'<video controls><source src="{url}"></video>'
        for media in (link.replace("watch", ""), video.replace("video", "picture"),
                      link.replace("watch", "<span hidden>watch</span>"), link, video):
            with self.subTest(media=media):
                fixture["repos/a/b/pulls/7"]["body_html"] = "Comparison " + media
                (self.root / "fixture").write_text(json.dumps(fixture))
                self.call("check-stack", self.run, success=media in (link, video))

    def test_stack_signed_images_match_only_approved_assets(self):
        fixture, _, _ = self.stack_fixture("screenshots")
        for suffix, valid in (("comparison.png", True), ("comparison.webp", True),
                              ("other.png", False), ("comparison.mp4", False)):
            src = f"https://private-user-images.githubusercontent.com/12/34-{suffix}?signature=private"
            for url in (src, src.replace(".com/", ".com.invalid/")):
                fixture["repos/a/b/pulls/7"]["body_html"] = (
                    f'<h3>Comparison</h3><a href="{url}"><img src="{url}"></a>'
                )
                (self.root / "fixture").write_text(json.dumps(fixture))
                self.call("check-stack", self.run, success=valid and url == src)

    def test_stack_signed_video_matches_only_the_approved_asset(self):
        fixture, _, _ = self.stack_fixture()
        for asset in ("comparison", "unrelated"):
            fixture["repos/a/b/pulls/7"]["body_html"] = (
                '<h3>Comparison</h3><video src="https://private-user-images.githubusercontent.com/'
                f'12/34-{asset}.mp4?signature=secret"></video>'
            )
            (self.root / "fixture").write_text(json.dumps(fixture))
            self.call("check-stack", self.run, success=asset == "comparison")

    def test_new_media_must_match_the_published_pr_and_supersede_current_links(self):
        fixture, pr, links = self.stack_fixture()
        old, new = links["comparison_urls"]["primary"], "https://github.com/user-attachments/assets/replaced"
        update = dict(number=7, previous="publish", reason="Replaced expired clip",
                      evidence="verified/playback", comparison_urls={"primary":new})
        rendered = fixture["repos/a/b/pulls/7"]
        def show(url):
            rendered["body_html"] = f'<h3>Comparison</h3><a href="{url}">Watch</a>'
            (self.root / "fixture").write_text(json.dumps(fixture))
        show(old)
        self.record("replace", "media_update", success=False, **update)
        show(new)
        self.record("unapproved","media_update",success=False,**update)
        def media_receipt(key,url):
            self.record(key+"-edit","intent",action="edit",head=HEAD,number=7,base="main",fingerprint="a"*64)
            self.record(key+"-read","receipt",action="edit",intent=key+"-edit",head=HEAD,tree=TREE,
                        parent=BASE,base="main",number=7,url="https://github.com/a/b/pull/7",
                        comparison_urls={"primary":url},evidence="Test edit readback",fingerprint="a"*64)
        media_receipt("first",new)
        for change in (dict(number=8), dict(cycle="02"), dict(previous="wrong"), dict(reason=""),
                       dict(comparison_urls={"primary":"file:///clip"}), dict(evidence="")):
            self.record("replace", "media_update", success=False, **{**update, **change})
        rendered["head"]["sha"] = BASE
        show(new)
        self.record("replace", "media_update", success=False, **update)
        rendered["head"]["sha"] = HEAD
        show(new)
        self.call("check-stack", self.run, success=False)
        self.record("replace", "media_update", **update)
        self.record("replace", "media_update", **update)
        self.call("check-stack", self.run)
        self.record("stale", "media_update", success=False, **update)
        events = json.loads(self.call("run-manifest", "show", self.run))["events"]
        self.assertEqual(events["publish"]["comparison_urls"]["primary"], old)
        self.assertEqual(events["replace"]["comparison_urls"]["primary"], new)
        show(old)
        self.call("check-stack", self.run, success=False)
        media_receipt("second",old)
        self.record("restore", "media_update", **dict(update, previous="replace", comparison_urls={"primary":old}))
        self.call("check-stack", self.run)

    def test_gate_never_uses_historical_acceptance(self):
        self.opportunity("bug", "q", "bugfix", "search", "critical", "candidate")
        self.verify_item("q")
        self.assertEqual(self.plan()["unpublished"], ["q"])
        self.opportunity("fixed", "q", "bugfix", "search", "critical", "improved", verification="proof")
        self.opportunity("again", "q", "bugfix", "search", "regression", "blocked")
        self.record("pr", "pr", number=1, base="main", parent=BASE, tree=TREE, head=HEAD, success=False)
        plan = self.plan()
        self.assertEqual(plan["modes"]["bugfix"], "improved")
        self.assertEqual(plan["current"]["q"]["status"], "blocked")
        self.assertEqual(plan["holds"], ["q"])

    def test_unrelated_hold_blocks_acceptance_and_publication(self):
        self.opportunity("bug", "q", "testing", "search", "normal", "candidate")
        self.opportunity("stop", "lost", "bugfix", "sync", "regression", "blocked")
        self.verify_item("q", success=False)
        self.opportunity("clear", "lost", "bugfix", "sync", "normal", "no_change", resolution="disproved")
        self.verify_item("q")
        self.record("stop2", "triage", token="a", decision="blocking")
        self.record("pr", "pr", number=1, base="main", parent=BASE, tree=TREE, head=HEAD, success=False)

    def test_verifiers_and_contradictions_are_accounted_for(self):
        self.opportunity("bug", "q", "testing", "search", "normal", "candidate")
        self.assign("q", extra={"control": "other"})
        self.record("other", "task", phase="verify", agent="observer")
        self.verify_item("q", assigned=True, success=False)
        control = dict(case="control", task="other", parent=BASE, tree=TREE, build="app-2", evidence="x")
        self.record("mismatch", "result", verdict="pass", **dict(control, task="observer01"), success=False)
        self.record("red", "result", verdict="inconclusive", **control)
        self.record("rerun", "result", verdict="pass", **control)
        self.verify_item("q", assigned=True, success=False)
        self.record("resolve", "resolution", previous="red", replacement="rerun", evidence="bad sampler")
        self.record("failure", "evidence", task="other", item="q", verdict="fail", evidence="failure")
        self.verify_item("q", assigned=True, success=False)
        self.record("control", "result", verdict="pass", **control)
        self.record("disproof", "resolution", previous="failure", replacement="control", evidence="trace")
        self.verify_item("q", assigned=True)
        self.record("late", "evidence", item="q", verdict="fail", evidence="contradiction")
        self.record("pr", "pr", number=1, base="main", parent=BASE, tree=TREE, head=HEAD, success=False)

    def test_plan_propagates_only_along_parent_edges(self):
        parent = BASE
        for n, cycle in enumerate(("01", "02", "03"), 1):
            self.prepare_pr(cycle, parent)
            head = str(n) * 40
            self.publish(
                "publish" + cycle,
                cycle=cycle,
                number=n,
                parent=parent,
                head=head,
                base="main" if n == 1 else f"auto-maintain/demo/0{n - 1}",
                tree=TREE,
            )
            parent = head
        self.opportunity(
            "stop", "search02", "simplify", "search", "regression", "blocked", cycle="04", revision=parent
        )
        self.assertEqual(self.plan()["affected_prs"], {"2": [2], "3": [2]})
        self.opportunity(
            "dup",
            "duplicate",
            "docs",
            "guide",
            "normal",
            "deferred",
            consolidated_into="search02",
            cycle="04",
            revision=parent,
        )
        self.assertEqual([item["item"] for item in self.plan()["gaps"]], ["search02"])

    def test_no_verifier_can_be_missing_from_the_assignment(self):
        self.opportunity("bug", "q", "testing", "search", "normal", "candidate")
        self.assign("q")
        self.record("more", "task", phase="verify", agent="observer")
        self.verify_item("q", assigned=True, success=False)

    def test_stack_check_status_and_comparison_header(self):
        fixture, pr, links = self.stack_fixture("screenshots")
        url = links["comparison_urls"]["primary"]

        def check(label, ok):
            fixture["repos/a/b/pulls/7"]["body_html"] = (
                f'<table><tr><th>{label}</th></tr><tr><td><img src="{url}"></td></tr></table>'
            )
            (self.root / "fixture").write_text(json.dumps(fixture))
            return json.loads(self.call("check-stack", self.run, success=ok))["prs"][0]

        self.assertTrue(check("Counterexample", False)["errors"])
        pr["statusCheckRollup"] = []
        self.assertEqual(check("Comparison", True)["check_status"], "missing")
        pr["statusCheckRollup"] = [{"name": "build", "status": "IN_PROGRESS"}]
        self.assertEqual(check("Comparison", True)["check_status"], "pending")

    def test_progress_readback_and_timing(self):
        self.record("phase", "phase", phase="prepare")
        self.record("phase", "phase", phase="prepare")
        before = (self.run / "run.json").read_bytes()
        view = json.loads(self.call("progress", self.run))
        self.assertIn("phase", view["timestamps"])
        self.assertEqual(view["clock"]["remaining_seconds"], 0)
        self.assertEqual(self.plan()["clock"]["deadline"], view["clock"]["deadline"])
        self.assertEqual((self.run / "run.json").read_bytes(), before)

    def test_incomplete_result_cannot_be_replaced_by_an_unrelated_tree(self):
        self.opportunity("bug", "q", "testing", "search", "normal", "candidate")
        self.assign("q")
        self.record("failure", "evidence", item="q", task="observer01", verdict="fail", evidence="lost")
        self.record(
            "wrong",
            "result",
            case="primary",
            task="observer01",
            parent=BASE,
            tree=BASE,
            build="unrelated",
            evidence="file",
            verdict="pass",
            success=False,
        )
        self.record(
            "resolve",
            "resolution",
            previous="failure",
            replacement="result01",
            evidence="old proof",
            success=False,
        )
        self.verify_item("q", assigned=True, success=False)

    def test_readiness_does_not_follow_a_failed_previous_observation(self):
        self.prepare_pr("01", BASE)
        self.publish("pr", number=7, base="main", parent=BASE, head=HEAD, tree=TREE)
        self.record(
            "problem", "evidence", cycle="02", item="search01", verdict="fail", pr=7, evidence="a replay"
        )
        self.assertEqual(self.plan()["affected_prs"], {"7": [7]})
        self.opportunity("other", "b", "bugfix", "save", "normal", "candidate", cycle="02", revision=HEAD)
        self.verify_item("b", cycle="02", baseline=HEAD, parent=HEAD, proof_key="second", success=False)
        self.assertIn("problem", self.plan()["unresolved"])

    def test_late_finding_requires_explicit_current_disproof(self):
        self.prepare_pr("01", BASE)
        self.publish("pr", number=7, base="main", parent=BASE, head=HEAD, tree=TREE)
        self.record("red", "evidence", item="search01", verdict="fail", evidence="trace")
        self.assertNotIn("search01", self.plan()["current_proofs"])
        self.assertEqual(self.plan()["unresolved"], ["red"])
        self.opportunity(
            "deny",
            "search01",
            "simplify",
            "search",
            "normal",
            "no_change",
            resolution="disproved",
            revision=HEAD,
        )
        self.record(
            "conclude",
            "resolution",
            previous="red",
            replacement="deny",
            evidence="Current-tip recreation and controls",
        )
        self.assertEqual(self.plan()["unresolved"], [])

    def test_linked_review_propagates_and_cannot_use_an_older_proof(self):
        self.prepare_pr("01", BASE)
        self.publish("pr", number=7, base="main", parent=BASE, head=HEAD, tree=TREE)
        self.record("hold", "triage", token="unfixed", decision="blocking", item="search01")
        self.assertEqual(self.plan()["affected_prs"], {"7": [7]})
        self.record(
            "fix", "triage", token="unfixed", decision="addressed", verification="proof01", success=False
        )

    def test_saved_snapshot_is_factual_and_loses_freshness_on_change(self):
        fixture, pr, links = self.stack_fixture()
        fixture["repos/a/b/pulls/7"]["body_html"] = (
            f'<h3>Comparison</h3><a href="{links["comparison_urls"]["primary"]}">Watch</a>'
        )
        (self.root / "fixture").write_text(json.dumps(fixture))
        raw = self.call("check-stack", self.run, "--save", "snapshot", "--cycle", "01")
        self.assertEqual(json.loads(raw)["prs"][0]["head"], HEAD)
        facts = json.loads(self.call("progress", self.run))
        self.assertEqual(facts["stack"]["status"], "recorded")
        self.assertIn("observed_at", facts["stack"])
        self.assertEqual(facts["stack"]["prs"][0]["check_status"], "success")
        self.assertEqual(facts["prs"][0]["url"], "https://github.com/a/b/pull/7")
        self.record("todo", "steer", prompt="Check latency")
        saved = (self.run / "run.json").read_bytes()
        facts = json.loads(self.call("finish", self.run))
        self.assertEqual(facts["stack"]["status"], "stale")
        self.assertEqual(facts["counts"]["prs"], 1)
        self.assertEqual(facts["pending_steers"][0]["key"], "todo")
        self.assertEqual(facts["release"]["run_id"], "demo")
        self.assertEqual(facts["release"]["head"], HEAD)
        self.assertEqual((self.run / "run.json").read_bytes(), saved)

    def test_optional_result_platform_uses_the_same_keys_as_the_proof(self):
        self.opportunity("q", "q", "testing", "search", "normal", "candidate")
        self.assign("q")
        result = dict(case="primary", task="observer01", parent=BASE, tree=TREE,
                      build="app-1", evidence="check", verdict="pass")
        self.record("wrong", "result", **result, platform="desktop ", success=False)
        self.record("desktop", "result", **result, platform="desktop")
        self.record("extra-log", "result", **result)
        self.verify_item("q", assigned=True, success=False)
        self.verify_item("q", assigned=True, app_checks=[dict(APP_CHECK, platform="desktop")])

    def test_invalid_checklist_inputs_and_obligations(self):
        self.opportunity("q", "q", "testing", "search", "normal", "candidate")
        requirements = {"control": dict(platform="web", fixture="clean", artifacts=["log"])}
        for platform in ("desktop ", "Desktop", "unknown"):
            self.record("bad-platform", "checklist", item="q", parent=BASE, timing_sensitive=False,
                        cases={"control": "observer01"},
                        requirements={"control": dict(requirements["control"], platform=platform)},
                        success=False)
        self.record(
            "wrong",
            "checklist",
            timing_sensitive=False,
            item="q",
            parent=BASE,
            cases={"screen": "observer01"},
            requirements=requirements,
            success=False,
        )
        self.record(
            "plan",
            "checklist",
            timing_sensitive=False,
            item="q",
            parent=BASE,
            cases={"control": "observer01"},
            requirements=requirements,
        )
        self.record("author01", "task", phase="implement", item="q", agent="writer")
        self.record(
            "freeze",
            "freeze",
            item="q",
            implementer="author01",
            parent=BASE,
            tree=TREE,
            index=BASE,
            paths=["source"],
            digest="d" * 64,
            evidence="frozen",
        )
        self.record("observer01", "task", phase="verify", agent="reader")
        result = dict(
            case="control",
            task="observer01",
            parent=BASE,
            tree=TREE,
            build="build-1",
            evidence="x",
            verdict="pass",
        )
        self.record("unbound", "result", **result, success=False)
        self.record(
            "other",
            "result",
            **result,
            platform="device",
            fixture="clean",
            artifacts={"log": "path"},
            success=False,
        )
        self.record("bound", "result", **result, platform="web", fixture="clean", artifacts={"log": "path"})

        cli = dict(APP_CHECK, platform="cli", reason="Command output")
        self.verify_item("q", assigned=True, user_perceptible=True, app_checks=[cli], success=False)
        self.verify_item("q", assigned=True, app_checks=[cli], success=False)
        self.verify_item("q", assigned=True, app_checks=[APP_CHECK, cli])

    def test_progress_shows_publication_gaps_without_deciding_to_retry(self):
        self.prepare_pr("01", BASE)
        facts = json.loads(self.call("progress", self.run))
        self.assertEqual(facts["incomplete"]["01"]["observed"], ["verification"])
        self.assertEqual(facts["stack"]["status"], "unknown")
        self.assertNotIn("approved", facts)
        self.record("pending", "intent", action="commit")
        facts = json.loads(self.call("finish", self.run, success=False))
        self.assertIsNone(facts["release"])
        self.assertIn("pending", facts["pending_writes"])

    def test_comparison_slots_ignore_prose_in_captions(self):
        fixture, _, links = self.stack_fixture("screenshots")
        url = links["comparison_urls"]["primary"]
        body = f'<h3>Comparison: after reopening</h3><p>After a restart the draft disappeared.</p><img src="{url}">'
        for html in (body, body.replace("Comparison:", "Counterexample:"), body.replace("Comparison:", "Try")):
            fixture["repos/a/b/pulls/7"]["body_html"] = html
            (self.root / "fixture").write_text(json.dumps(fixture))
            self.call("check-stack", self.run, success=html == body)

    def test_media_must_be_in_the_named_cell_or_section(self):
        fixture, _, links = self.stack_fixture("screenshots")
        image = f'<img src="{links["comparison_urls"]["primary"]}">'
        for html in (
            f"<table><tr><th>Other</th><th>Comparison</th></tr><tr><td>{image}</td><td></td></tr></table>",
            f"<h3>Comparison</h3><h3>Counterexample</h3>{image}",
            f"<span>Comparison</span>{image}{image}",
        ):
            fixture["repos/a/b/pulls/7"]["body_html"] = html
            (self.root / "fixture").write_text(json.dumps(fixture))
            self.call("check-stack", self.run, success=False)

    def test_writer_freeze_precedes_observer_and_matches_identity(self):
        self.opportunity("q", "q", "testing", "search", "normal", "candidate")
        self.record("plan", "checklist", item="q", parent=BASE, cases={"primary": "observer01"}, timing_sensitive=False)
        self.record("author01", "task", phase="implement", item="q", agent="writer")
        self.record("observer01", "task", phase="verify", agent="reader")
        outcome = dict(
            case="primary",
            task="observer01",
            parent=BASE,
            tree=TREE,
            build="one",
            evidence="report",
            verdict="pass",
        )
        self.record("too-early", "result", **outcome, success=False)
        freeze = dict(
            item="q",
            implementer="author01",
            parent=BASE,
            tree=TREE,
            index=BASE,
            paths=["source"],
            digest="d" * 64,
            evidence="writer-pack",
        )
        self.record("wrong", "freeze", **dict(freeze, implementer="observer01"), success=False)
        self.record("writer", "freeze", **freeze)
        self.record("writer2", "freeze", **freeze, success=False)
        self.record("result", "result", **outcome)
        self.record("different", "result", **dict(outcome, build="other"), success=False)
        self.verify_item("q", assigned=True)

    def test_manual_writer_cannot_reuse_a_diagnosis_after_parent_change(self):
        diagnosis = dict(
            evidence="Replay log shows a stale result returned after cancellation",
            cause="Cancellation left the old generation valid",
        )
        self.opportunity("initial", "q", "bugfix", "search", "normal", "candidate", diagnosis=diagnosis)
        self.record("plan", "checklist", item="q", parent=BASE, cases={"primary": "observer01"},
                    timing_sensitive=True, confirmed_diagnosis="initial")
        self.record("refresh", "refresh", base=HEAD, evidence="Upstream advanced")
        self.record("writer", "task", phase="implement", item="q", agent="writer", success=False)

    def test_item_revision_replaces_unaccepted_checklist(self):
        self.opportunity("initial", "q", "testing", "search", "normal", "candidate")
        self.assign("q")
        self.opportunity("revised", "q", "testing", "search", "normal", "candidate", evidence="revised")
        self.verify_item("q", assigned=True, success=False)

    def test_unrelated_target_is_reviewed_across_new_tips_until_held_or_changed(self):
        moved = "e" * 40
        review = dict(base=BASE, tip=BASE, upstream=moved, decision="unrelated", evidence="Docs only")
        self.record("unrelated", "upstream", **review)
        fixture, pr, links = self.stack_fixture()
        fixture["repos/a/b/pulls/7"]["body_html"] = (
            f'<h3>Comparison</h3><a href="{links["comparison_urls"]["primary"]}">Watch</a>'
        )
        target = fixture["repos/a/b/git/ref/heads/main"]["object"]

        def check(sha):
            target["sha"] = pr["baseRefOid"] = sha
            (self.root / "fixture").write_text(json.dumps(fixture))
            return json.loads(self.call("check-stack", self.run))["reviewed_upstream"]

        self.assertTrue(check(moved))
        self.assertFalse(check("f" * 40))
        self.record("pause", "upstream", **dict(review, tip=HEAD, decision="hold", evidence="New dependency"))
        self.assertFalse(check(moved))

    def test_upstream_review_applies_only_to_the_reviewed_pair(self):
        self.use_state("long")
        self.call(
            "run-manifest",
            "init",
            self.run,
            data=dict(
                self.context,
                started_at="2020-01-01T00:00:00Z",
                deadline="2099-01-01T00:00:00Z",
                required_checks=["lint", "tests"],
            ),
        )
        fixture, pr, links = self.stack_fixture()
        fixture["repos/a/b/pulls/7"]["body_html"] = (
            f'<h3>Comparison</h3><a href="{links["comparison_urls"]["primary"]}">Watch</a>'
        )
        pr["statusCheckRollup"] = [{"name": "lint", "conclusion": "SUCCESS"}]
        upstream = fixture["repos/a/b/git/ref/heads/main"]["object"]
        upstream["sha"] = "e" * 40
        (self.root / "fixture").write_text(json.dumps(fixture))
        snapshot = json.loads(self.call("check-stack", self.run))
        self.assertEqual(snapshot["prs"][0]["required"], {"lint": "success", "tests": "missing"})
        self.assertFalse(snapshot["reviewed_upstream"])
        self.record(
            "authorization",
            "authorization",
            cycle="02",
            actor="p",
            location="vm",
            repo_id=42,
            run_id="demo",
            actions=["commit"],
            committer="p",
            destination="github.com/a/b",
            evidence="approved",
        )
        self.prepare_pr("02", HEAD)
        request = dict(
            actor="p",
            location="vm",
            authorization="authorization",
            action="commit",
            message="approved",
            repo="/vm/repo",
        )
        args = ("permit", self.run, "02")
        self.call(*args, data=request, success=False)
        review = dict(
            cycle="02",
            base=BASE,
            upstream=upstream["sha"],
            tip=HEAD,
            decision="continue",
            conflict=False,
            merged_tree=TREE,
            evidence="merge-tree and tested contracts",
        )
        self.record("bad", "upstream", **dict(review, tip=BASE), success=False)
        self.record("bad", "upstream", **dict(review, conflict=True), success=False)
        self.record("assess", "upstream", **review)
        upstream["sha"] = "f" * 40
        (self.root / "fixture").write_text(json.dumps(fixture))
        self.call(*args, data=request, success=False)
        upstream["sha"] = "e" * 40
        (self.root / "fixture").write_text(json.dumps(fixture))
        permit = json.loads(self.call(*args, data=request))
        self.assertEqual(permit["upstream"], upstream["sha"])

    def test_ci_is_reported_at_closeout_without_blocking_the_next_publication(self):
        self.use_state("ci")
        self.call("run-manifest", "init", self.run, data=dict(
            self.context, started_at="2020-01-01T00:00:00Z", deadline="2099-01-01T00:00:00Z",
            required_checks=["build"],
        ))
        fixture, pr, links = self.stack_fixture()
        fixture["repos/a/b/pulls/7"]["body_html"] = (
            f'<h3>Comparison</h3><a href="{links["comparison_urls"]["primary"]}">Watch</a>'
        )
        self.record("approval", "authorization", actor="p", location="vm", repo_id=42,
                    run_id="demo", actions=["commit"], committer="p",
                    destination="github.com/a/b", evidence="approved")
        self.prepare_pr("02", HEAD)
        request = dict(actor="p", location="vm", authorization="approval",
                       action="commit", message="approved", repo="/vm/repo")
        for check, status in [("QUEUED", "pending"), ("CANCELLED", "failed")]:
            pr["statusCheckRollup"] = [{"name": "build", "status": check}]
            (self.root / "fixture").write_text(json.dumps(fixture))
            report = json.loads(self.call("check-stack", self.run, "--save", check, "--cycle", "02"))
            self.assertEqual(report["blocking"], [])
            facts = json.loads(self.call("finish", self.run))
            saved = facts["stack"]["prs"][0]
            self.assertEqual(saved["required"], {"build": status})
            self.assertEqual(saved["checks"], [dict(name="build", status=check, url=None)])
            self.assertEqual(saved["errors"], [])
        args = ("permit", self.run, "02")
        pr["mergeable"] = "CONFLICTING"
        (self.root / "fixture").write_text(json.dumps(fixture))
        self.call(*args, data=request, success=False)
        pr["mergeable"] = "MERGEABLE"
        (self.root / "fixture").write_text(json.dumps(fixture))
        self.call(*args, data=request)

    def test_finish_keeps_each_check_name_status_and_link_without_required_checks(self):
        fixture, pr, links = self.stack_fixture()
        fixture["repos/a/b/pulls/7"]["body_html"] = (
            f'<h3>Comparison</h3><a href="{links["comparison_urls"]["primary"]}">Watch</a>'
        )
        pr["statusCheckRollup"] = [
            dict(name="macOS", status="QUEUED", detailsUrl="https://example.invalid/1"),
            dict(name="macOS", status="COMPLETED", conclusion="CANCELLED", detailsUrl="https://example.invalid/2"),
            dict(context="Linux", state="SUCCESS", targetUrl="https://example.invalid/3"),
        ]
        (self.root / "fixture").write_text(json.dumps(fixture))
        self.call("check-stack", self.run, "--save", "final", "--cycle", "01")
        saved = json.loads(self.call("finish", self.run))["stack"]["prs"][0]
        self.assertEqual(saved["required"], {})
        self.assertEqual(saved["checks"], [
            dict(name="macOS", status="QUEUED", url="https://example.invalid/1"),
            dict(name="macOS", status="CANCELLED", url="https://example.invalid/2"),
            dict(name="Linux", status="SUCCESS", url="https://example.invalid/3"),
        ])

    def test_edited_ci_failure_has_a_new_repair_token(self):
        fixture, pr, links = self.stack_fixture()
        fixture["repos/a/b/pulls/7"]["body_html"] = (
            f'<h3>Comparison</h3><a href="{links["comparison_urls"]["primary"]}">Watch</a>'
        )

        def token(name):
            pr["statusCheckRollup"] = [{"name": name, "conclusion": "FAILURE"}]
            (self.root / "fixture").write_text(json.dumps(fixture))
            return json.loads(self.call("check-stack", self.run))["prs"][0]["failure_token"]

        self.assertNotEqual(token("lint"), token("build"))

    def test_stack_limits_concurrency_and_preserves_review_order(self):
        from threading import Barrier, Event, Lock
        from unittest.mock import patch

        with patch.object(sys, "path", [str(LEADER.parent), *sys.path]):
            import stack
            from run_state import RunState

        state = RunState(dict(context=self.context, events={}, timestamps={}))
        responses = {"repos/a/b": {"id": 42}, "repos/a/b/git/ref/heads/main": {"object": {"sha": BASE}}}
        base, parent = "main", BASE
        numbers = [9, 7, 5, 3, 1]
        for number in numbers:
            cycle = str(number)
            branch, head = state.branch(cycle), str(number) * 40
            state.active.append(cycle)
            state.prs[cycle] = dict(number=number, base=base, head=head, parent=parent, tree=TREE)
            responses[cycle] = dict(number=number, baseRefName=base, baseRefOid=parent, headRefName=branch,
                                    headRefOid=head, state="OPEN", isDraft=False, isCrossRepository=False,
                                    mergeable="MERGEABLE", statusCheckRollup=[])
            responses["repos/a/b/git/commits/" + head] = dict(tree={"sha": TREE}, parents=[{"sha": parent}])
            responses[f"repos/a/b/pulls/{number}/comments"] = [[]]
            responses[f"repos/a/b/issues/{number}/comments"] = [[]]
            reviews = [dict(id=number, html_url="review")] if number in (9, 3) else []
            responses[f"repos/a/b/pulls/{number}/reviews"] = [reviews]
            base, parent = branch, head

        lock, release = Lock(), Event()
        first_batch = Barrier(4, timeout=3)
        active = peak = 0
        calls = []

        def query(*args):
            nonlocal active, peak
            key = args[3] if args[1] == "pr" else args[4]
            with lock:
                calls.append(key)
                active += 1
                peak = max(peak, active)
            try:
                if key in ("9", "7", "5", "3"):
                    first_batch.wait()
                if key in ("9", "7", "5"):
                    self.assertTrue(release.wait(3), "Fourth PR could not finish concurrently")
                if key == "repos/a/b/pulls/3/reviews":
                    release.set()
                response = responses[key]
                if isinstance(response, Exception):
                    raise response
                return response
            finally:
                with lock:
                    active -= 1

        with patch.object(stack, "output", query):
            report = stack.inspect_stack(state)
            self.assertEqual(peak, 4)
            self.assertCountEqual(calls, responses.keys())
            self.assertEqual([pr["number"] for pr in report["prs"]], numbers)
            self.assertEqual(report["blocking"], [9, 3])
            self.assertFalse(any(pr["errors"] for pr in report["prs"]))
            for error in (subprocess.TimeoutExpired("gh", 60), subprocess.CalledProcessError(1, "gh"),
                          json.JSONDecodeError("Invalid response", "", 0)):
                responses["repos/a/b/pulls/3/reviews"] = error
                with self.subTest(error=error), self.assertRaises(type(error)):
                    stack.inspect_stack(state)

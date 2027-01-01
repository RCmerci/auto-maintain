import datetime
import json

from test_operations import BASE, TOOLS, Sandbox, sha


class Workers(Sandbox):
    def setUp(self):
        super().setUp()
        self.fake(
            "hc",
            """
if args[0]=='exec':
    import subprocess
    assert args[:5]==['exec','--on','vm1','-i','--']
    sys.exit(subprocess.call(args[5:]))
assert args.pop(0)=='--json'
op=args.pop(0)
p=root/'active'
a=json.loads(p.read_text()) if p.exists() else None
if op=='ls':
    terminals=[dict(address='vm1/t'+str(i+10)) for i in range(int(os.getenv('BUSY','0')))]
    if a: terminals.append(a)
    out=dict(machines=[dict(name='vm1',state=os.getenv('VM_STATE','connected'))], terminals=terminals)
elif op=='run':
    assert not a and args[:4]==['--bg','--on','vm1','--name']
    assert args[5:7]==['--cwd',os.environ['TEST_WORKSPACE']]
    assert args[-5:-3]==['--','env'] and args[-2:]==['pi','--no-session']
    assert args[-3].startswith('AM_WORKER_POLICY=')
    import hashlib
    token=args[-3].split('=',1)[1]
    marker='am-'+hashlib.sha256((token+os.environ['GUARD_HASH']).encode()).hexdigest()[:20]
    (root/'marker').write_text(marker)
    count=root/'terminals'
    n=int(count.read_text())+1 if count.exists() else 1
    count.write_text(str(n))
    out=dict(address='vm1/t'+str(n), name=args[4], cwd=args[6], state='live',agent='pi', status='idle')
    p.write_text(json.dumps(out))
elif op=='wait':
    if '--output' in args:
        assert not a
        out=dict(reason=os.getenv("EXIT_REASON","exit"),exit_code=0)
    else:
        assert args[0]==a['address']
        out=dict(reason='status',status='idle')
elif op=='send':
    assert args[:4]==[a['address'],'--if','idle','--']
    (root/'sent').write_text(args[4])
    out=dict(started=json.loads(os.getenv("STARTED","true")))
elif op=='read':
    assert args[0]==a['address']
    if args[1:]==['--lines','0']:
        text=a.get('visible',(root/'marker').read_text())
    else:
        assert args[1:]==['--lines','200']
        text=a.get("text","task report")
    complete=a.get("complete", True)
    out=dict(text=text,complete=complete,how="stitched" if complete else "screen")
elif op=='keys':
    assert args==[a['address'],'ctrl+d']
    p.unlink()
    out={}
elif op=='rm':
    assert not a
    out=dict(removed=args[0])
else: raise ValueError(args)
print(json.dumps(out))
""",
        )
        self.env["GUARD_HASH"] = sha((TOOLS / "worker-guard.js").read_bytes())
        self.env["TEST_WORKSPACE"] = str(self.root / BASE)
        self.request = dict(
            cycle="01",
            task="case1",
            vm="vm1",
            workspace=self.env["TEST_WORKSPACE"],
            agent="one",
            phase="baseline",
            poteto="/opt/poteto-mode",
            goal="Check dependencies",
            scope="Inspect only",
            acceptance="Report versions",
            repo="/vm/checkout",
            directory="/vm/tasks/case1",
            leases=["build:x"],
            paths=[],
            deadline=(
                datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=10)
            ).isoformat(),
        )

    def worker_call(self, action, ok=True, **overrides):
        return self.cli("leader", "worker", self.run, action, data=dict(self.request, **overrides), ok=ok)

    def test_dispatch_requires_connected_remote_and_capacity(self):
        self.worker_call("start", vm="local", ok=False)
        self.env["VM_STATE"] = "disconnected"
        self.worker_call("start", ok=False)
        self.env.update(VM_STATE="connected", BUSY="4")
        self.worker_call("start", ok=False)
        self.assertFalse((self.root / "active").exists())
        self.env["BUSY"] = "3"
        self.assertEqual(self.worker_call("start")["terminal"], "vm1/t1")

    def test_guard_mismatch_withholds_prompt(self):
        self.env["GUARD_HASH"] = "0" * 64
        self.worker_call("start", ok=False)
        self.assertFalse((self.root / "sent").exists())

    def test_observe_managed_vm_resources(self):
        folder = self.root / "remote tools"
        target = dict(vm="vm1", directory=str(folder))
        self.cli("operations", "deploy", data=target)
        deploy = self.root / "deploy.json"
        task = self.root / "tasks/case1"
        self.cli("vm", "scratch-manager", "create", self.root, "case1")
        self.worker_call("start", directory=str(task))
        (task / "evidence/report.md").write_text("evidence")
        args = ("leader", "observe", self.run, "--deploy", deploy)
        deploy.write_text(json.dumps(dict(target, vm="vm2")))
        self.cli(*args, ok=False)
        deploy.write_text(json.dumps(target))
        facts = self.cli(*args)["tasks"]["case1"]
        self.assertEqual(facts["latest_evidence"], ["report.md"])
        self.assertGreater(facts["free_bytes"], 0)
        (folder / "vm.py").write_text("changed")
        self.cli(*args, ok=False)

    def test_observe_and_close_by_recorded_identity(self):
        self.worker_call("start")
        run = self.run
        before = (run / "run.json").read_bytes()
        info = self.cli("leader", "observe", run, "--task", "case1")["tasks"]["case1"]
        self.assertEqual(info["agent_status"], "idle")
        self.assertIn("task report", info["tail"])
        self.assertEqual((run / "run.json").read_bytes(), before)
        self.cli("leader", "close-task", run, "case1", ok=False)
        self.cli("leader", "worker", run, "status", data={"task": "case1"})
        self.assertFalse(self.cli("leader", "observe", run, "--changes-only")["tasks"])
        active = self.root / "active"
        saved = active.read_text()
        active.write_text(json.dumps(dict(json.loads(saved), text="new evidence")))
        self.assertIn("case1", self.cli("leader", "observe", run, "--changes-only")["tasks"])
        self.cli("leader", "close-task", run, "case1", ok=False)
        active.write_text(saved.replace("vm1/t1", "vm1/t2"))
        self.cli("leader", "observe", run, ok=False)
        self.cli("leader", "close-task", run, "case1", ok=False)
        active.write_text(saved)
        clearance = self.cli("leader", "close-task", run, "case1", "--services-empty")
        self.assertEqual(clearance["exit"], "case1-exited")
        self.assertIn("case1-cleanup", self.cli("leader", "progress", run)["pending_writes"])
        receipt = dict(task=clearance["task"], intent=clearance["intent"], released=True)
        self.cli("leader", "record-release", run, "case1", data=receipt)
        self.assertEqual(self.cli("leader", "finish", run)["outstanding"], [])

    def test_unconfirmed_turn_keeps_intent_and_never_resends(self):
        self.env["STARTED"] = "false"
        self.worker_call("start", ok=False)
        self.assertTrue((self.root / "sent").exists())
        self.assertIn("case1-intent", self.cli("leader", "progress", self.run)["pending_writes"])
        self.worker_call("start", ok=False)

    def test_partial_screen_is_visible_but_cannot_authorize_close(self):
        self.worker_call("start")
        active = self.root / "active"
        initial = active.read_text()
        close = ("leader", "close-task", self.run, "case1")
        self.worker_call("status")
        active.write_text(json.dumps(dict(json.loads(initial), complete=False)))
        info = self.cli("leader", "observe", self.run, "--changes-only")["tasks"]["case1"]
        self.assertFalse(info["complete"])
        self.assertEqual(info["how"], "screen")
        self.cli(*close, ok=False)
        self.assertFalse(self.worker_call("status")["complete"])
        active.write_text(initial)
        self.cli(*close, ok=False)
        self.assertTrue(self.worker_call("status")["complete"])
        self.assertEqual(self.cli(*close)["status"], "exited")

    def test_terminal_padding_does_not_hide_evidence_or_change_the_archive(self):
        self.worker_call("start")
        active = self.root / "active"
        text = "case passed\n" + ("─" * 310 + "\n\n") * 2 + "usage"
        active.write_text(json.dumps(dict(json.loads(active.read_text()), text=text)))
        info = self.cli("leader", "observe", self.run)["tasks"]["case1"]
        self.assertEqual(info["tail"], "case passed\nusage")
        saved = self.worker_call("status")
        self.assertEqual((self.run / saved["transcript"]).read_text(), text)

    def test_status_records_every_read_and_reuses_unchanged_archive(self):
        self.worker_call("start")
        first = self.worker_call("status")
        self.assertEqual(self.worker_call("status"), first)
        self.assertEqual(self.worker_call("status"), first)
        self.assertEqual([str(p) for p in self.run.glob("case1-*.txt")], [first["transcript"]])
        report = self.cli("../../auto-maintain-analyze/scripts/analyze", self.run)
        task = report["tasks"]["case1"]
        ready = task["after_ready"]
        self.assertEqual((task["observations"], ready["rereads"], ready["changed"]), (3, 2, 0))

    def test_close_archives_changes_and_requires_review_of_exact_version(self):
        self.worker_call("start")
        self.worker_call("status")
        active = self.root / "active"
        agent = json.loads(active.read_text())
        active.write_text(json.dumps(dict(agent, text="new evidence")))
        args = ("leader", "close-task", self.run, "case1", "--services-empty")
        self.worker_call("stop", ok=False)
        self.assertTrue(active.exists())
        change = self.cli(*args, ok=False)
        self.assertEqual(change["status"], "review_required")
        archive = self.run / ("case1-" + change["sha256"] + ".txt")
        self.assertEqual(archive.read_text().strip(), "new evidence")
        self.assertEqual(self.cli(*args, ok=False), change)
        active.write_text(json.dumps(dict(agent, text="newer evidence")))
        latest = self.cli(*args, "--reviewed-sha256", change["sha256"], ok=False)
        self.assertNotEqual(latest["sha256"], change["sha256"])
        self.assertTrue(active.exists())
        result = self.cli(*args, "--reviewed-sha256", latest["sha256"])
        self.assertEqual(result["exit"], "case1-exited")

    def test_close_checks_consumers_before_exit(self):
        self.worker_call("start")
        self.worker_call("status")
        args = ("leader", "close-task", self.run, "case1", "--services-empty")
        self.record("reader", "task", phase="baseline", vm="vm2", agent="reader", terminal="reader")
        before = (self.run / "run.json").read_bytes()
        for consumer in ("missing", "reader", "case1"):
            self.cli(*args, "--consumer", consumer, ok=False)
            self.assertTrue((self.root / "active").exists())
            self.assertEqual((self.run / "run.json").read_bytes(), before)
        self.record("reader-exited", "resource", task="reader", status="exited")
        self.record(
            "dependent", "task", phase="baseline", vm="vm2", agent="other", terminal="other", uses=["case1"]
        )
        self.cli(*args, ok=False)
        self.assertTrue((self.root / "active").exists())
        self.record("dependent-exited", "resource", task="dependent", status="exited")
        clearance = self.cli(*args, "--consumer", "reader")
        self.assertEqual(clearance["consumers"], {"reader": "reader-exited", "dependent": "dependent-exited"})
        self.cli(*args, ok=False)

    def test_close_and_release_recover_lost_acknowledgements(self):
        self.worker_call("start")
        self.worker_call("status")
        args = ("leader", "close-task", self.run, "case1", "--services-empty")
        clearance = self.cli(*args)
        journal = self.run / "run.json"
        before = journal.read_bytes()
        self.assertEqual(self.cli(*args), clearance)
        self.assertEqual(journal.read_bytes(), before)
        receipt = dict(task=clearance["task"], intent=clearance["intent"], released=True)
        release = ("leader", "record-release", self.run, "case1")
        self.assertEqual(self.cli(*release, data=receipt), receipt)
        done = journal.read_bytes()
        self.assertEqual(self.cli(*release, data=receipt), receipt)
        self.cli(*release, data=dict(receipt, released=False), ok=False)
        self.cli(*args, ok=False)
        self.assertEqual(journal.read_bytes(), done)

    def test_record_release_resumes_between_events(self):
        self.worker_call("start")
        self.worker_call("status")
        clearance = self.cli("leader", "close-task", self.run, "case1", "--services-empty")
        receipt = dict(task=clearance["task"], intent=clearance["intent"], released=True)
        self.record("case1-release", "resource", task="case1", status="released", receipt=receipt)
        release = ("leader", "record-release", self.run, "case1")
        self.cli(*release, data=dict(receipt, task="/vm/tasks/wrong"), ok=False)
        self.assertIn("case1-cleanup", self.cli("leader", "progress", self.run)["pending_writes"])
        self.assertEqual(self.cli(*release, data=receipt), receipt)
        self.assertFalse(self.cli("leader", "finish", self.run)["pending_writes"])

    def test_case_checks_reach_writers_and_only_the_assigned_verifier(self):
        self.candidate()
        checks = {"tap": "Tap during saving and confirm a single insertion."}
        for invalid in ({"missing": "Check insertion"}, {"tap": " "}, ["tap"]):
            self.checklist(timing_sensitive=False, checks=invalid, ok=False)
        self.checklist(timing_sensitive=False, checks=checks)
        other = "Reopen and confirm the draft is empty."
        self.record("more", "checklist", item="tap", parent=self.base,
                    cases={"reopen": "second"}, checks={"reopen": other})
        writer = self.worker_call("brief", phase="implement", mode="bugfix", item="tap", paths=["src"])["brief"]
        self.assertIn("targeted self-checks", writer)
        self.assertIn(checks["tap"], writer)
        self.assertIn(other, writer)
        reader = self.worker_call("brief", phase="verify", task="reader", mode="bugfix", item="tap")["brief"]
        self.assertNotIn("targeted self-checks", reader)
        self.assertIn("frozen tree", reader)
        self.assertIn("digest", reader)
        self.assertIn("blocking findings", reader)
        self.assertIn(checks["tap"], reader)
        self.assertNotIn(other, reader)

    def test_visual_evidence_briefs(self):
        self.candidate()
        self.checklist(timing_sensitive=False)
        skill = self.request["workspace"] + "/.pi/skills/before-after/SKILL.md"
        for phase in ("baseline", "investigate", "verify"):
            options = {} if phase == "baseline" else dict(mode="bugfix", item="tap")
            for capture in ("screenshots", "recordings"):
                prompt = self.worker_call("brief", phase=phase, app="Tap", capture=capture, **options)["brief"]
                self.assertIn(skill, prompt)
                self.assertIn("After" if phase == "verify" else "Before", prompt)
                self.assertEqual("side-by-side" in prompt, phase == "verify")
            self.assertNotIn("before-after", self.worker_call("brief", phase=phase, app="Tap", **options)["brief"])
        self.worker_call("brief", capture="screenshots", app="Tap", workspace="/wrong", ok=False)

    def test_specialist_brief_limits_evidence_and_mode(self):
        self.candidate()
        self.checklist(timing_sensitive=False)
        for phase in ("investigate", "implement", "verify"):
            paths = ["source"] if phase == "implement" else []
            prompt = self.worker_call("brief", phase=phase, mode="bugfix", item="tap", paths=paths)["brief"]
            self.assertIn(f"Follow the {phase} section only.", prompt)
            self.assertEqual(prompt.count("Supply only your role's share of the cycle evidence."), 1)
            self.assertIn("auto-maintain-bugfix-mode/SKILL.md", prompt)
            self.assertIn("Product edits: source." if paths else "Product edits: none.", prompt)
        for phase in ("baseline", "publish"):
            prompt = self.worker_call("brief", phase=phase)["brief"]
            self.assertNotIn("cycle evidence", prompt)
            self.assertNotIn("switch modes", prompt)

    def test_role_specific_limits(self):
        pub = self.worker_call("brief", phase="publish")["brief"]
        self.assertEqual(
            pub.splitlines()[:2],
            [
                "Read /opt/poteto-mode/worker.md before anything else.",
                "Use $poteto-mode from /opt/poteto-mode/SKILL.md for this task.",
            ],
        )
        self.assertIn("am-run commit", pub)
        self.worker_call("brief", phase="publish", recipes={"check": "a" * 64}, ok=False)
        self.worker_call("brief", recipes={"commit": "a" * 64}, ok=False)
        self.worker_call("brief", recipes={"test > file": "a" * 64}, ok=False)
        self.worker_call("brief", recipes={"check": "missing"}, ok=False)
        self.assertIn("am-run check", self.worker_call("brief", recipes={"check": "a" * 64})["brief"])
        self.assertNotIn("Before / After", pub)
        self.assertIn("Do not spawn", pub)
        self.worker_call("brief", phase="publish", capture="recordings", ok=False)
        self.worker_call("brief", phase="verify", mode="testing", paths=["src"], ok=False)
        self.worker_call("brief", phase="investigate", mode="unknown", ok=False)
        self.worker_call("brief", phase="implement", mode="testing", paths=[], ok=False)
        self.worker_call("start", deadline="2020-01-01T12:00:00Z", ok=False)
        self.assertFalse((self.root / "sent").exists())

    def candidate(self, **fields):
        self.record("idea", "opportunity", item="tap", mode="bugfix", area="scroll",
                    revision=self.base, priority="normal", status="candidate", change_kind="bugfix", contract="Tap updates the view", evidence="Lost tap", **fields)

    def checklist(self, **fields):
        self.record("plan", "checklist", item="tap", parent=self.base, cases={"tap": "reader"}, **fields)

    def diagnosis(self):
        return dict(cause="Dragging stayed true after release",
                    evidence="probe/taps.json records both coasting and settled taps")

    def test_timing_diagnosis_precedes_writer_dispatch(self):
        writer = dict(phase="implement", mode="bugfix", paths=["source"], item="tap")
        diagnosis = self.diagnosis()
        self.candidate(diagnosis=diagnosis)
        self.worker_call("brief", ok=False, **writer)
        self.worker_call("start", ok=False, timing_sensitive=True, diagnosis=dict(diagnosis, parent=self.base),
                         **writer)
        self.checklist(timing_sensitive=False, ok=False)
        self.checklist(timing_sensitive=True, ok=False)
        self.checklist(timing_sensitive=True, confirmed_diagnosis="another", ok=False)
        self.checklist(timing_sensitive=True, confirmed_diagnosis="idea")
        self.worker_call("start", ok=False, timing_sensitive=False, **writer)
        self.worker_call("start", ok=False, diagnosis=diagnosis, **writer)
        self.assertFalse((self.root / "sent").exists())
        self.assertFalse(self.cli("leader", "progress", self.run)["pending_writes"])
        self.worker_call("start", **writer)
        prompt = (self.root / "sent").read_text()
        self.assertIn(diagnosis["cause"], prompt)
        self.assertIn(diagnosis["evidence"], prompt)

    def test_reassess_timing_before_dispatch_in_same_cycle(self):
        self.candidate()
        self.checklist(timing_sensitive=False)
        self.record("new", "opportunity", item="tap", mode="state-machine", area="scroll",
                    revision=self.base, priority="normal", status="candidate", change_kind="bugfix", contract="Tap updates the view", evidence="New findings",
                    diagnosis=self.diagnosis())
        self.record("revised", "checklist", item="tap", parent=self.base, cases={"tap": "reader"},
                    timing_sensitive=True, confirmed_diagnosis="new")
        brief = self.worker_call("brief", phase="implement", mode="bugfix", item="tap", paths=["source"])
        self.assertIn(self.diagnosis()["cause"], brief["brief"])

    def test_diagnosis_requires_evidence_and_cause(self):
        d = self.diagnosis()
        for invalid in (dict(d, cause=" "), dict(d, evidence=""), {}, "unsupported"):
            with self.subTest(invalid=invalid):
                self.candidate(diagnosis=invalid, ok=False)
        self.candidate()
        self.checklist(timing_sensitive=True, confirmed_diagnosis="idea", ok=False)
        self.checklist(timing_sensitive=False, diagnosis=d, ok=False)
        self.checklist(timing_sensitive="false", ok=False)
        self.checklist()

    def test_manual_writer_requires_current_checklist_and_cannot_override_diagnosis(self):
        self.candidate(diagnosis=self.diagnosis())
        writer = dict(phase="implement", agent="writer", item="tap")
        self.record("writer", "task", **writer, timing_sensitive=True, ok=False)
        self.record("writer", "task", **writer, ok=False)
        self.checklist(timing_sensitive=True, confirmed_diagnosis="idea")
        self.record("extra", "checklist", item="tap", parent=self.base, cases={"extra": "more"},
                    timing_sensitive=False, ok=False)
        self.record("extra", "checklist", item="tap", parent=self.base, cases={"extra": "more"})
        self.record("writer", "task", **writer, timing_sensitive=False, ok=False)
        self.record("writer", "task", **dict(writer, item="different"), ok=False)
        self.record("writer", "task", **writer)
        self.record("updated", "opportunity", item="tap", mode="bugfix", area="scroll",
                    revision=self.base, priority="normal", status="candidate", change_kind="bugfix", contract="Tap updates the view", evidence="New findings",
                    diagnosis=self.diagnosis())
        self.record("retry", "task", **writer, ok=False)
        self.worker_call("brief", phase="implement", mode="bugfix", item="tap", paths=["source"], ok=False)
        self.cli("leader", "run-manifest", "record", self.run, "again", ok=False, data=dict(
            kind="checklist", cycle="02", item="tap", parent=self.base, cases={"tap": "reader2"},
            timing_sensitive=True, confirmed_diagnosis="idea",
        ))

    def test_idle_after_ctrl_d_does_not_confirm_exit(self):
        self.worker_call("start")
        self.worker_call("status")
        self.env["EXIT_REASON"] = "status"
        self.cli("leader", "close-task", self.run, "case1", "--services-empty", ok=False)
        facts = self.cli("leader", "progress", self.run)
        self.assertIn("case1-stop", facts["pending_writes"])
        self.assertEqual(facts["tasks"]["case1"]["status"], "running")

    def test_confirm_exit_before_release_and_never_resend(self):
        self.worker_call("start")
        self.worker_call("start", ok=False)
        self.worker_call("start", task="other", agent="other", directory="/vm/tasks/other", ok=False)
        close = ("leader", "close-task", self.run, "case1")
        release = ("leader", "record-release", self.run, "case1")
        receipt = dict(task="/vm/tasks/case1", intent="case1-cleanup", released=True)
        self.cli(*release, data=receipt, ok=False)
        self.worker_call("status", vm="vm2", ok=False)
        self.assertEqual(self.worker_call("status")["agent_status"], "idle")
        facts = self.cli("leader", "progress", self.run)
        self.assertEqual(facts["tasks"]["case1"]["observation"]["agent_status"], "idle")
        p = self.root / "active"
        original = json.loads(p.read_text())
        for change in [dict(status="working"), dict(address="vm1/t9"), dict(agent="sh"), dict(cwd="/other")]:
            p.write_text(json.dumps(dict(original, **change)))
            self.cli(*close, ok=False)
            self.assertTrue(p.exists())
        p.write_text(json.dumps(original))
        self.cli(*close)
        self.assertFalse(p.exists())
        self.cli("leader", "finish", self.run, ok=False)
        self.cli(*close, ok=False)
        self.cli(*close, "--services-empty", "--consumer", "missing", ok=False)
        clearance = self.cli(*close, "--services-empty")
        self.assertEqual(clearance["exit"], "case1-exited")
        self.cli(*release, data=dict(task="/vm/tasks/case1", released=True), ok=False)
        self.cli(*release, data=receipt)
        final = self.cli("leader", "finish", self.run)
        self.assertEqual(final["outstanding"], [])
        self.assertEqual(final["tasks"]["case1"]["status"], "released")

    def test_specialist_can_verify_a_different_mode_during_wrap_up(self):
        self.candidate()
        self.checklist(timing_sensitive=False)
        self.record("writer", "task", phase="implement", item="tap", agent="a")
        self.record("frozen", "freeze", item="tap", implementer="writer", parent=self.base,
                    tree=BASE, index=BASE, paths=["source"], digest="b" * 64, evidence="reviewed")
        verifier = dict(task="reader", directory="/vm/tasks/reader", phase="verify",
                        item="tap", mode="testing", app="Check the tooltip")
        deadline = datetime.datetime.fromisoformat(self.ctx["deadline"])
        self.worker_call("start", **verifier, deadline=(deadline + datetime.timedelta(seconds=1)).isoformat(),
                         ok=False)
        self.worker_call("start", **verifier, deadline=self.ctx["deadline"])
        prompt = (self.root / "sent").read_text()
        self.assertIn("auto-maintain-testing-mode/SKILL.md", prompt)
        self.assertNotIn("Inspect persisted changes after reopening.", prompt)

    def test_isolated_investigation_can_overlap_a_writer_in_either_order(self):
        self.candidate()
        self.checklist(timing_sensitive=False)
        self.record("reader", "task", phase="investigate", agent="reader", vm="vm2", terminal="p",
                    leases=["fixture"])
        writer_id = dict(checkout="/vm/checkout", device=1, inode=32)
        writer = dict(phase="implement", item="tap", mode="state-machine", paths=["source"],
                      checkout_identity=writer_id)
        self.worker_call("start", **writer, leases=["fixture"], ok=False)
        self.worker_call("start", **writer)
        peer = dict(kind="task", cycle="02", phase="investigate", agent="peer", terminal="p2")
        for conflict in (dict(vm="vm3", leases=["build:x"]), dict(vm="vm1", repo="/vm/checkout"),
                         dict(vm="vm1", repo="/vm/checkout/sub"), dict(vm="vm1", repo="/vm")):
            self.cli("leader", "run-manifest", "record", self.run, "peer", data=dict(peer, **conflict), ok=False)
        self.cli("leader", "run-manifest", "record", self.run, "peer",
                 data=dict(peer, vm="vm1", repo="/vm/snapshot"), ok=False)
        for alias in ("//vm/checkout", "/vm/alias"):
            self.cli("leader", "run-manifest", "record", self.run, "peer",
                     data=dict(peer, vm="vm1", repo=alias, checkout_identity=dict(writer_id, checkout=alias)), ok=False)
        self.cli("leader", "run-manifest", "record", self.run, "peer",
                 data=dict(peer, vm="vm1", repo="/vm/snapshot",
                           checkout_identity=dict(checkout="/vm/snapshot", device=1, inode=33)))

    def test_stale_investigation_and_concurrent_roles(self):
        self.record(
            "stale",
            "opportunity",
            item="idea",
            mode="bugfix",
            area="x",
            priority="explore",
            status="planned",
            revision=BASE,
            evidence="question",
        )
        self.worker_call(
            "start", phase="investigate", item="idea", mode="bugfix", workspace="/workspace/" + BASE, ok=False
        )
        self.assertNotIn("case1-intent", self.cli("leader", "run-manifest", "show", self.run)["events"])
        self.candidate()
        self.checklist(timing_sensitive=False)
        self.record("writer", "task", phase="implement", item="tap", agent="a", vm="vm1", terminal="p", paths=["src"])
        self.record("reader", "task", phase="verify", agent="b", vm="vm2", terminal="v", ok=False)

    def test_lease_block_and_reconcile(self):
        self.candidate()
        self.checklist(timing_sensitive=False)
        self.record("t", "task", phase="implement", item="tap", agent="a", vm="vm1", terminal="p", paths=["src"])
        self.record(
            "other", "task", phase="implement", item="tap", agent="b", vm="vm1", terminal="q", paths=["src/x"], ok=False
        )
        self.record("another", "task", phase="implement", item="tap", agent="b", vm="vm1", terminal="q", paths=["src2"])
        facts = self.cli("leader", "reconcile", self.run, data={"workers": [], "head": BASE}, ok=False)
        self.assertIn("head", facts["differences"])


class ManagedCache(Sandbox):
    def test_release_receipt_and_immutable_inputs(self):
        task = self.root / "tasks/job"
        self.cli("vm", "scratch-manager", "create", self.root, "job")
        folder = task / "work/cache"
        clearance = dict(task=str(task), intent="job-cleanup", exit="job-exited", services=[], consumers={})
        unknown = task / "work/unregistered"
        unknown.mkdir()
        self.cli(
            "vm",
            "cache-preview",
            data=dict(task=str(task), paths=["unregistered"], clearance=clearance),
            ok=False,
        )
        self.cli("vm", "scratch-manager", "cache", task, "cache")
        (folder / "object").write_text("compiled")
        spec = dict(task=str(task), paths=["cache"], clearance=clearance)
        preview = self.cli("vm", "cache-preview", data=spec)
        (folder / "more").touch()
        self.cli("vm", "cache-release", data=preview, ok=False)
        self.assertTrue(folder.exists())
        self.cli("vm", "cache-release", data=self.cli("vm", "cache-preview", data=spec))
        self.assertFalse(folder.exists())
        self.cli("vm", "cache-preview", data=dict(task=str(task), paths=["../evidence"]), ok=False)
        result = self.cli("vm", "scratch-manager", "release", task, data=clearance)
        self.assertTrue(result["released"])

    def test_cache_key_covers_all_declared_inputs(self):
        cache = self.root / "deps"
        cache.mkdir()
        (cache / "library").write_text("object")
        key = dict(lock="a", toolchain="b", source=BASE, platform="c", configuration="d")
        first = self.cli("vm", "cache-key", cache, data=key)
        second = self.cli("vm", "cache-key", cache, data=dict(key, configuration="e"))
        self.assertNotEqual(first["key"], second["key"])
        self.cli("vm", "cache-key", cache, data={}, ok=False)


class Recovery(Sandbox):
    def test_reconcile_checks_last_event_and_preserves_unknowns(self):
        self.record("entry", "phase", phase="setup")
        live = dict(
            workers=[],
            dirty=False,
            refs={},
            lock_owner="demo",
            head=self.base,
            repo_id=78,
            run_id="demo",
            last_event="entry",
            upstream=self.base,
        )
        self.assertEqual(self.cli("leader", "reconcile", self.run, data=live)["differences"], [])
        error = self.cli(
            "leader", "reconcile", self.run, data=dict(live, last_event="missing", upstream=BASE), ok=False
        )
        self.assertEqual(set(error["differences"]), {"upstream", "last_event"})

        self.record("review", "upstream", base=self.base, tip=self.base, upstream=BASE,
                    decision="unrelated", evidence="Only the documentation changed.")
        live.update(last_event="review", upstream=BASE)
        self.assertEqual(self.cli("leader", "reconcile", self.run, data=live)["differences"], [])
        live["upstream"] = self.base
        error = self.cli("leader", "reconcile", self.run, data=live, ok=False)
        self.assertEqual(error["differences"], ["upstream"])

    def test_worker_lifecycle_and_ownership_have_timed_endpoints(self):
        self.record("job", "task", phase="baseline", vm="vm1", agent="a", terminal="p")
        facts = self.cli("leader", "progress", self.run)
        self.assertEqual(facts["outstanding"], ["job"])
        self.assertIsNone(facts["task_seconds"]["job"])
        self.record("exit", "resource", task="job", status="exited")
        self.record("released", "resource", task="job", status="released")
        facts = self.cli("leader", "finish", self.run)
        self.assertGreaterEqual(facts["task_seconds"]["job"], 0)
        self.assertEqual(facts["release"]["outstanding"], [])

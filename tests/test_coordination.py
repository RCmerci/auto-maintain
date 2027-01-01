import datetime
import json

from test_operations import BASE, TOOLS, Sandbox, sha


class Workers(Sandbox):
    def setUp(self):
        super().setUp()
        self.worker = self.fake(
            "worker.py",
            """
assert args[0]=='vm1'
if '--start' in args:
    name, kind, pane=args[2:]
    assert not (root/'active').exists()
    (root/'active').write_text(json.dumps(dict(name=name,pane_id=pane,agent_status='idle')))
print(json.dumps(dict(available=4)))
""",
        )
        self.fake(
            "herdr",
            """
assert args[:2]==['--machine','vm1']
op=args[2:4]
p=root/'active'
a=json.loads(p.read_text()) if p.exists() else None
if op==['agent','list']: out=dict(agents=[a] if a else [])
elif op==['tab','create']:
    assert '--no-focus' in args
    count=root/'panes'
    n=int(count.read_text())+1 if count.exists() else 1
    count.write_text(str(n))
    out={'root_pane':{'pane_id':'p'+str(n)}}
elif op==['pane','process-info']:
    out={'process_info':{'foreground_processes':[{'name':'zsh','cwd':os.environ['TEST_WORKSPACE']}]}}
elif op==['pane','run']:
    import hashlib
    assert args[5].startswith('export AM_WORKER_POLICY=')
    token=args[5].split('=',1)[1]
    marker='am-'+hashlib.sha256((token+os.environ['GUARD_HASH']).encode()).hexdigest()[:20]
    (root/'marker').write_text(marker)
    out={}
elif op==['agent','prompt']:
    assert a['name']==args[4]
    (root/'sent').write_text(args[5])
    out={}
elif op==['agent','read']:
    if args[5:]==['--source','visible']:
        out, raw=a.get('visible',(root/'marker').read_text()), a.get('visible_raw')
    else:
        assert args[5:]==['--source','recent-unwrapped','--lines','200']
        out, raw=a.get("text","task report"), a.get('text_raw')
    if raw: sys.stdout.write(out)
    else: print(out)
    sys.exit(0)
elif op==['agent','send-keys']:
    assert args[4:]==[a['name'],'ctrl+d']
    p.unlink()
    out={}
elif op==['pane','close']: out={}
else: raise ValueError(args)
print(json.dumps(dict(result=out)))
""",
        )
        self.env["GUARD_HASH"] = sha((TOOLS / "worker-guard.js").read_bytes())
        self.env["TEST_WORKSPACE"] = str(self.root / BASE)
        self.request = dict(
            cycle="01",
            task="case1",
            vm="vm1",
            workspace=self.env["TEST_WORKSPACE"],
            workspace_id="w1",
            helper=str(self.worker),
            helper_sha256=sha(self.worker.read_bytes()),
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

    def test_guard_mismatch_withholds_prompt(self):
        self.env["GUARD_HASH"] = "0" * 64
        self.worker_call("start", ok=False)
        self.assertFalse((self.root / "sent").exists())

    def test_observe_managed_vm_resources(self):
        self.fake(
            "ssh",
            """
import subprocess
assert args[:4] == ["-o", "BatchMode=yes", "--", "user@vm"]
sys.exit(subprocess.call(["sh", "-c", args[4]]))
""",
        )
        folder = self.root / "remote tools"
        target = dict(vm="user@vm", directory=str(folder))
        self.cli("operations", "deploy", data=target)
        deploy = self.root / "deploy.json"
        deploy.write_text(json.dumps(target))
        task = self.root / "tasks/case1"
        self.cli("vm", "scratch-manager", "create", self.root, "case1")
        self.worker_call("start", directory=str(task))
        (task / "evidence/report.md").write_text("evidence")
        args = ("leader", "observe", self.run, "--deploy", deploy)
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
        active.write_text(saved.replace("p1", "p2"))
        self.cli("leader", "observe", run, ok=False)
        self.cli("leader", "close-task", run, "case1", ok=False)
        active.write_text(saved)
        clearance = self.cli("leader", "close-task", run, "case1", "--services-empty")
        self.assertEqual(clearance["exit"], "case1-exited")
        self.assertIn("case1-cleanup", self.cli("leader", "progress", run)["pending_writes"])
        receipt = dict(task=clearance["task"], intent=clearance["intent"], released=True)
        self.cli("leader", "record-release", run, "case1", data=receipt)
        self.assertEqual(self.cli("leader", "finish", run)["outstanding"], [])

    def test_close_accepts_only_disappearing_terminal_scrollbar(self):
        self.worker_call("start")
        active = self.root / "active"
        agent = json.loads(active.read_text())
        lines = ["result " + str(n) for n in range(30)]
        lines[1] = "\u7ed3\u679c \uff11"
        footer = ["", "─" * 119, "", "─" * 119, "workspace", "usage"]
        decorated = [line.ljust(118) + bar for line, bar in zip(lines, "│" * 28 + "┃┃")]
        decorated[1] = lines[1] + " " * (118 - 7) + "│"

        def show(rows, history="history", visible=None):
            text = "\n".join([history.ljust(118) + "│"] + rows)
            viewport = "\n".join(rows if visible is None else visible)
            active.write_text(json.dumps(dict(agent, text=text, visible=viewport)))

        show(decorated + footer)
        self.worker_call("status")
        args = ("leader", "close-task", self.run, "case1")
        for changed in (
            ["different"] + lines[1:] + footer,
            [lines[0], "\u7ed3\u679c \uff12"] + lines[2:] + footer,
            lines + footer[:-1] + ["new usage"],
            decorated[:-1] + lines[-1:] + footer,
            decorated[:-4] + lines[-4:] + footer,
            lines + [""] + footer,
        ):
            show(changed)
            self.assertEqual(self.cli(*args, ok=False)["status"], "review_required")
            self.assertTrue(active.exists())
        show(lines + footer, history="changed")
        self.assertEqual(self.cli(*args, ok=False)["status"], "review_required")
        show(lines + footer, visible=["changed"] + lines[1:] + footer)
        self.assertEqual(self.cli(*args, ok=False)["status"], "review_required")
        show(lines + footer)
        self.assertEqual(self.cli(*args)["status"], "exited")

    def test_close_accepts_reappearing_scrollbar_in_raw_viewport(self):
        active = self.root / "active"
        footer = ["", "─" * 90, "", "─" * 90, "~/work (main)", "usage"]
        body = ["result " + str(n) for n in range(10)]
        decorated = [line.ljust(89) + bar for line, bar in zip(body, "│" * 8 + "┃┃")]

        def show(agent, text, visible):
            active.write_text(
                json.dumps(dict(agent, text=text, visible=visible, text_raw=True, visible_raw=True))
            )

        for key, name, history, newline in (
            ("case1", "one", [], ""),
            ("case2", "two", ["history " + str(n) for n in range(184)], "\n"),
        ):
            options = (
                {}
                if key == "case1"
                else dict(task=key, agent=name, directory="/vm/tasks/" + key, leases=["build:" + key])
            )
            self.worker_call("start", **options)
            agent = json.loads(active.read_text())
            reviewed = "\n".join(history + decorated + footer) + newline
            live = "\n".join(history + body + footer) + newline
            viewport = "\n".join(decorated + footer) + "\n"
            show(agent, reviewed, viewport)
            self.worker_call("status", **options)
            args = ("leader", "close-task", self.run, key)
            if key == "case1":
                changed_footer = live.replace("usage", "usage 2")
                changed_body = live.replace("result 5", "result X")
                mixed = "\n".join(decorated[:5] + body[5:] + footer) + "\n"
                for text, visible in (
                    (changed_body, viewport),
                    (changed_footer, viewport),
                    (live, mixed),
                    (live, reviewed.replace("result 5", "result X") + "\n"),
                    (live + "\n\n", viewport),
                    (live, live.replace("result 4", "result X")),
                    (live, viewport.split("\n", 1)[1]),
                ):
                    show(agent, text, visible)
                    self.assertEqual(self.cli(*args, ok=False)["status"], "review_required")
                    self.assertTrue(active.exists())
            show(agent, live, viewport)
            self.assertEqual(self.cli(*args)["status"], "exited")

    def scrollback_fixture(self):
        width = 119
        footer = ["", "─" * width, "", "─" * width, "workspace", "usage"]
        scroll = [
            ("history " + str(n)).ljust(width - 1) + ("┃" if (n // 4) % 2 == 0 else "│")
            for n in range(160)
        ]
        return scroll, ["result " + str(n) for n in range(34)] + footer

    @staticmethod
    def swap_thumb(rows, indices=range(44)):
        return [
            row[:-1] + ("│" if row[-1] == "┃" else "┃") if n in indices else row
            for n, row in enumerate(rows)
        ]

    def show_transcript(self, text, visible):
        active = self.root / "active"
        agent = json.loads(active.read_text())
        active.write_text(
            json.dumps(
                dict(
                    agent,
                    text="\n".join(text) + "\n",
                    visible="\n".join(visible) + "\n",
                    text_raw=True,
                    visible_raw=True,
                )
            )
        )

    def test_close_accepts_scrollback_thumb_redraw_only(self):
        self.worker_call("start")
        scroll, viewport = self.scrollback_fixture()
        swapped = self.swap_thumb(scroll)
        self.show_transcript(scroll + viewport, viewport)
        self.worker_call("status")
        args = ("leader", "close-task", self.run, "case1")
        history = list(swapped)
        history[10] = history[10].replace("history", "changed")
        for label, text, visible in (
            ("history", history + viewport, viewport),
            ("body", swapped + ["changed"] + viewport[1:], viewport),
            ("view", swapped + viewport, ["changed"] + viewport[1:]),
            ("footer", swapped + viewport[:-1] + ["usage 2"], viewport[:-1] + ["usage 2"]),
            ("bar", swapped[:5] + [swapped[5][:-1] + " "] + swapped[6:] + viewport, viewport),
            ("width", swapped[:7] + [swapped[7][:-1]] + swapped[8:] + viewport, viewport),
            ("truncated", swapped + viewport, viewport[-6:]),
            ("empty", swapped + viewport, [""]),
        ):
            self.show_transcript(text, visible)
            self.assertEqual(self.cli(*args, ok=False)["status"], "review_required", label)
            self.assertTrue((self.root / "active").exists(), label)
        width = len(viewport[-5])
        decorated = [
            line.ljust(width - 1) + bar
            for line, bar in zip(viewport[:-6], "│" * 28 + "┃" * 6)
        ]
        altered = list(decorated)
        altered[3] = altered[3].replace("result 3", "result X")
        partial = list(decorated)
        partial[5] = partial[5][:-1] + " "
        for label, shown in (
            ("decorated-body", altered + viewport[-6:]),
            ("decorated-partial", partial + viewport[-6:]),
            ("decorated-footer", decorated + viewport[-6:-1] + ["usage 2"]),
        ):
            self.show_transcript(swapped + viewport, shown)
            self.assertEqual(self.cli(*args, ok=False)["status"], "review_required", label)
            self.assertTrue((self.root / "active").exists(), label)
        self.show_transcript(swapped + viewport, decorated + viewport[-6:])
        self.assertEqual(self.cli(*args)["status"], "exited")

    def test_close_rejects_invalid_scrollback_track_structures(self):
        self.worker_call("start")
        scroll, viewport = self.scrollback_fixture()
        incomplete = scroll[:100] + [scroll[100][:-1] + " "] + scroll[101:]
        narrow = scroll[:100] + [scroll[100][:-1]] + scroll[101:]
        border = [row[:-1] + "│" for row in scroll]
        footer = ["", "─" * 90, "", "─" * 90, "workspace", "usage"]
        bad_footer = ["result " + str(n) for n in range(34)] + footer
        args = ("leader", "close-task", self.run, "case1")
        for label, before, view in (
            ("incomplete", incomplete, viewport),
            ("width", narrow, viewport),
            ("footer-width", scroll, bad_footer),
            ("single-bar", border, viewport),
        ):
            self.show_transcript(before + view, view)
            self.worker_call("status")
            self.show_transcript(self.swap_thumb(before) + view, view)
            self.assertEqual(self.cli(*args, ok=False)["status"], "review_required", label)
            self.assertTrue((self.root / "active").exists(), label)

    def test_close_accepts_combined_scrollback_thumb_and_viewport_scrollbar(self):
        width = 119
        footer = ["", "─" * width, "", "─" * width, "workspace", "usage"]
        body = ["result " + str(n) for n in range(34)]
        decorated = [line.ljust(width - 1) + bar for line, bar in zip(body, "│" * 28 + "┃" * 6)]
        scroll, _ = self.scrollback_fixture()
        swapped = self.swap_thumb(scroll, set(range(44)) | {100, 120, 140, 159})
        for key, name, visible in (
            ("case1", "one", decorated + footer),
            ("case2", "two", body + footer),
        ):
            options = (
                {}
                if key == "case1"
                else dict(task=key, agent=name, directory="/vm/tasks/" + key, leases=["build:" + key])
            )
            self.worker_call("start", **options)
            self.show_transcript(scroll + decorated + footer, decorated + footer)
            self.worker_call("status", **options)
            args = ("leader", "close-task", self.run, key)
            if key == "case1":
                for label, text, shown in (
                    (
                        "history",
                        swapped[:20]
                        + [swapped[20].replace("history", "changed")]
                        + swapped[21:]
                        + body
                        + footer,
                        visible,
                    ),
                    ("body", swapped + ["changed"] + body[1:] + footer, ["changed"] + body[1:] + footer),
                    ("footer", swapped + body + footer[:-1] + ["usage 2"], body + footer[:-1] + ["usage 2"]),
                    ("view", swapped + body + footer, ["changed"] + body[1:] + footer),
                ):
                    self.show_transcript(text, shown)
                    self.assertEqual(self.cli(*args, ok=False)["status"], "review_required", label)
                    self.assertTrue((self.root / "active").exists(), label)
            self.show_transcript(swapped + body + footer, visible)
            self.assertEqual(self.cli(*args)["status"], "exited")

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
        self.record("reader", "task", phase="baseline", vm="vm2", agent="reader", pane="reader")
        before = (self.run / "run.json").read_bytes()
        for consumer in ("missing", "reader", "case1"):
            self.cli(*args, "--consumer", consumer, ok=False)
            self.assertTrue((self.root / "active").exists())
            self.assertEqual((self.run / "run.json").read_bytes(), before)
        self.record("reader-exited", "resource", task="reader", status="exited")
        self.record(
            "dependent", "task", phase="baseline", vm="vm2", agent="other", pane="other", uses=["case1"]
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

    def test_confirm_exit_before_release_and_never_resend(self):
        self.worker_call("start", helper_sha256="a" * 64, ok=False)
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
        for change in [dict(agent_status="running"), dict(pane_id="alien")]:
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
        self.record("reader", "task", phase="investigate", agent="reader", vm="vm2", pane="p",
                    leases=["fixture"])
        writer_id = dict(checkout="/vm/checkout", device=1, inode=32)
        writer = dict(phase="implement", item="tap", mode="state-machine", paths=["source"],
                      checkout_identity=writer_id)
        self.worker_call("start", **writer, leases=["fixture"], ok=False)
        self.worker_call("start", **writer)
        peer = dict(kind="task", cycle="02", phase="investigate", agent="peer", pane="p2")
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
        self.record("writer", "task", phase="implement", item="tap", agent="a", vm="vm1", pane="p", paths=["src"])
        self.record("reader", "task", phase="verify", agent="b", vm="vm2", pane="v", ok=False)

    def test_lease_block_and_reconcile(self):
        self.candidate()
        self.checklist(timing_sensitive=False)
        self.record("t", "task", phase="implement", item="tap", agent="a", vm="vm1", pane="p", paths=["src"])
        self.record(
            "other", "task", phase="implement", item="tap", agent="b", vm="vm1", pane="q", paths=["src/x"], ok=False
        )
        self.record("another", "task", phase="implement", item="tap", agent="b", vm="vm1", pane="q", paths=["src2"])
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
        self.record("job", "task", phase="baseline", vm="vm1", agent="a", pane="p")
        facts = self.cli("leader", "progress", self.run)
        self.assertEqual(facts["outstanding"], ["job"])
        self.assertIsNone(facts["task_seconds"]["job"])
        self.record("exit", "resource", task="job", status="exited")
        self.record("released", "resource", task="job", status="released")
        facts = self.cli("leader", "finish", self.run)
        self.assertGreaterEqual(facts["task_seconds"]["job"], 0)
        self.assertEqual(facts["release"]["outstanding"], [])

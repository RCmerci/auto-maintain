import datetime
import json

from test_operations import BASE, Sandbox, sha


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
    out={'root_pane':{'pane_id':'p1'}}
elif op==['pane','process-info']:
    out={'process_info':{'foreground_processes':[{'name':'zsh','cwd':str(root/'workspace')}]}}
elif op==['agent','prompt']:
    assert a['name']==args[4]
    (root/'sent').write_text(args[5])
    out={}
elif op==['agent','read']:
    print("task report")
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
        self.request = dict(
            cycle="01",
            task="case1",
            vm="vm1",
            workspace=str(self.root / "workspace"),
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

    def test_role_specific_limits(self):
        pub = self.worker_call("brief", phase="publish")["brief"]
        self.assertEqual(
            pub.splitlines()[:2],
            [
                "Read /opt/poteto-mode/worker.md before anything else.",
                "Use $poteto-mode from /opt/poteto-mode/SKILL.md for this task.",
            ],
        )
        self.assertNotIn("Before / After", pub)
        self.assertIn("Do not spawn", pub)
        self.worker_call("brief", phase="publish", capture="recordings", ok=False)
        self.worker_call("brief", phase="verify", mode="testing", paths=["src"], ok=False)
        self.worker_call("brief", phase="investigate", mode="unknown", ok=False)
        self.worker_call("brief", phase="implement", mode="testing", paths=[], ok=False)
        self.worker_call("start", deadline="2020-01-01T12:00:00Z", ok=False)
        self.assertFalse((self.root / "sent").exists())

    def test_confirm_exit_before_release_and_never_resend(self):
        self.record("binding", "page", page="maintain-cycle-0001", page_id=12)
        self.worker_call("start", helper_sha256="a" * 64, ok=False)
        self.worker_call("start")
        self.worker_call("start", ok=False)
        self.worker_call("start", task="other", agent="other", directory="/vm/tasks/other", ok=False)
        self.worker_call("release", ok=False)
        self.worker_call("status", vm="vm2", ok=False)
        self.assertEqual(self.worker_call("status")["agent_status"], "idle")
        facts = self.cli("leader", "progress", self.run)
        self.assertEqual(facts["tasks"]["case1"]["observation"]["agent_status"], "idle")
        p = self.root / "active"
        original = json.loads(p.read_text())
        for change in [dict(agent_status="running"), dict(pane_id="alien")]:
            p.write_text(json.dumps(dict(original, **change)))
            self.worker_call("stop", ok=False)
            self.assertTrue(p.exists())
        p.write_text(json.dumps(original))
        self.worker_call("stop")
        self.assertFalse(p.exists())
        self.cli("leader", "finish", self.run, ok=False)
        self.worker_call("cleanup", services=["unknown"], ok=False)
        self.worker_call("cleanup", services=[], consumers=["missing"], ok=False)
        clearance = self.worker_call("cleanup", services=[])
        self.assertEqual(clearance["exit"], "case1-exited")
        self.worker_call("release", receipt=dict(task="/vm/tasks/case1", released=True), ok=False)
        self.worker_call(
            "release", receipt=dict(task="/vm/tasks/case1", intent=clearance["intent"], released=True)
        )
        final = self.cli("leader", "finish", self.run)
        self.assertEqual(final["outstanding"], [])
        self.assertEqual(final["tasks"]["case1"]["status"], "released")

    def test_stale_investigation_and_concurrent_roles(self):
        self.record("binding", "page", page="maintain-cycle-0001", page_id=12)
        self.record(
            "idea",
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
        self.record("writer", "task", phase="implement", agent="a", vm="vm1", pane="p", paths=["src"])
        self.record("reader", "task", phase="verify", agent="b", vm="vm2", pane="v", ok=False)

    def test_lease_block_and_reconcile(self):
        self.record("t", "task", phase="implement", agent="a", vm="vm1", pane="p", paths=["src"])
        self.record(
            "other", "task", phase="implement", agent="b", vm="vm1", pane="q", paths=["src/x"], ok=False
        )
        self.record("another", "task", phase="implement", agent="b", vm="vm1", pane="q", paths=["src2"])
        facts = self.cli("leader", "reconcile", self.run, data={"workers": [], "head": BASE}, ok=False)
        self.assertIn("head", facts["differences"])


class Pages(Sandbox):
    def test_missing_graph_is_not_an_implicit_destination(self):
        self.cli(
            "leader", "run-manifest", "init", self.root / "unknown", data=dict(self.ctx, graph=" "), ok=False
        )
        self.cli("leader", "pages", self.run, "audit", data={"graph": "other"}, ok=False)

    def test_serial_allocation_history_and_readback(self):
        self.fake(
            "logseq",
            """
assert args[args.index("--graph")+1]=="Temporary maintenance graph"
p=root/"page"
if args[0]=="query":
    out={"result":[[5,"maintain-cycle-0009"]]+([[6,"maintain-cycle-0010"]] if p.exists() else [])}
elif args[:2]==["upsert","page"]:
    assert not p.exists()
    p.write_text(json.dumps({"db/id":6,"block/name":args[args.index("--page")+1],"block/children":[]}))
    out={}
elif args[0]=="show":
    out={"root":json.loads(p.read_text())}
else:
    assert args[:2]==["upsert","block"]
    heading,*lines=args[args.index("--blocks")+1].splitlines()
    page=json.loads(p.read_text())
    page["block/children"].append({"block/title":heading[2:],
        "block/children":[{"block/title":l[4:]} for l in lines]})
    p.write_text(json.dumps(page))
    out={}
print(json.dumps(dict(status="ok",data=out)))
""",
        )
        spec = dict(cycle="01", lines=["测试环境"])
        for _ in range(2):
            result = self.cli("leader", "pages", self.run, "open", data=spec)
            self.assertEqual(result["page"], "maintain-cycle-0010")
        self.record("note", "note", title="检查", page=result["page"], lines=["完成"])
        self.cli("leader", "pages", self.run, "audit", data={}, ok=False)
        self.cli("leader", "write-cycle", self.run, "note", "--apply")
        self.cli("leader", "pages", self.run, "audit", data={})
        history = self.cli("leader", "pages", self.run, "history", data={"pages": [result["page"]]})
        self.assertIn("完成", str(history))
        page = self.root / "page"
        original = json.dumps(json.loads(page.read_text()), ensure_ascii=False)
        page.write_text(original.replace("测试环境", "changed"))
        self.cli("leader", "pages", self.run, "audit", data={}, ok=False)
        page.write_text(original.replace("开始 ", "Unknown "))
        history = self.cli("leader", "pages", self.run, "history", data={"pages": [result["page"]]})
        self.assertEqual(history["matches"], [])
        self.assertIn(result["page"], history["unclassified"])
        page.write_text(original.replace("demo", "other"))
        self.cli("leader", "pages", self.run, "audit", data={}, ok=False)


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
